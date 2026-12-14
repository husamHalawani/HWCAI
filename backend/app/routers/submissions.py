import shutil
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import jobs
from ..access import get_assignment, get_submission
from ..db import get_db
from ..grading import pipeline
from ..models import Submission, User
from ..schemas import AnswersIn, CheckResultOut, QuestionOut, ReviewIn, SubmissionOut, UserOut
from ..security import current_user, require_teacher
from ..storage import list_files, safe_relpath, save_uploads, submission_dir

router = APIRouter(prefix="/api", tags=["submissions"])


def _result_out(result, user: User) -> CheckResultOut:
    out = CheckResultOut.model_validate(result)
    if user.role == "student" and result.type == "test":
        # Test output can quote the teacher's hidden test files, so students only see pass/fail.
        out.output = ""
    return out


def _out(sub: Submission, user: User, with_files: bool = False) -> SubmissionOut:
    show_grade = user.role == "teacher" or sub.released
    return SubmissionOut(
        id=sub.id,
        assignment_id=sub.assignment_id,
        assignment_title=sub.assignment.title,
        student=UserOut.model_validate(sub.student),
        version=sub.version,
        status=sub.status,
        error=sub.error,
        file_count=sub.file_count,
        created_at=sub.created_at,
        released=sub.released,
        computed_score=sub.computed_score if show_grade else None,
        override_score=sub.override_score if show_grade else None,
        final_score=sub.final_score if show_grade else None,
        teacher_comment=sub.teacher_comment if show_grade else "",
        results=[_result_out(r, user) for r in sub.results],
        questions=[QuestionOut.model_validate(q) for q in sub.questions],
        files=list_files(submission_dir(sub.id)) if with_files else [],
    )


@router.post("/assignments/{assignment_id}/submissions", response_model=SubmissionOut)
def submit(
    assignment_id: int,
    files: list[UploadFile] = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user.role != "student":
        raise HTTPException(403, "Only students submit work")
    assignment = get_assignment(db, assignment_id, user)
    due = assignment.due_at
    if due is not None:
        if due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > due:
            raise HTTPException(400, "The deadline for this assignment has passed")

    previous = db.scalar(
        select(func.max(Submission.version)).where(
            Submission.assignment_id == assignment_id, Submission.student_id == user.id
        )
    )
    sub = Submission(assignment_id=assignment_id, student_id=user.id, version=(previous or 0) + 1)
    db.add(sub)
    db.flush()
    folder = submission_dir(sub.id)
    # A folder left over from an earlier failed upload must not leak into this submission.
    shutil.rmtree(folder, ignore_errors=True)
    try:
        sub.file_count = save_uploads(files, folder)
        if sub.file_count == 0:
            raise HTTPException(400, "No files were uploaded")
    except Exception:
        db.rollback()
        shutil.rmtree(folder, ignore_errors=True)
        raise
    db.commit()
    jobs.submit(pipeline.run_checks, sub.id)
    db.refresh(sub)
    return _out(sub, user, with_files=True)


@router.get("/assignments/{assignment_id}/submissions", response_model=list[SubmissionOut])
def list_submissions(assignment_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_assignment(db, assignment_id, user)
    q = select(Submission).where(Submission.assignment_id == assignment_id)
    if user.role == "student":
        q = q.where(Submission.student_id == user.id)
    subs = db.scalars(q.order_by(Submission.student_id, Submission.version.desc())).all()
    return [_out(s, user) for s in subs]


@router.get("/submissions/{submission_id}", response_model=SubmissionOut)
def submission_detail(submission_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(get_submission(db, submission_id, user), user, with_files=True)


@router.get("/submissions/{submission_id}/files/{path:path}")
def submission_file(submission_id: int, path: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sub = get_submission(db, submission_id, user)
    rel = safe_relpath(path)
    target = submission_dir(sub.id) / rel if rel else None
    if target is None or not target.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(target, media_type="text/plain; charset=utf-8")


@router.post("/submissions/{submission_id}/answers", response_model=SubmissionOut)
def answer_questions(
    submission_id: int, body: AnswersIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    sub = get_submission(db, submission_id, user)
    if user.role != "student":
        raise HTTPException(403, "Only the student answers questions")
    if sub.status != "awaiting_answers":
        raise HTTPException(400, "This submission is not waiting for answers")
    by_id = {q.id: q for q in sub.questions}
    missing = [q.position + 1 for q in sub.questions if not body.answers.get(q.id, "").strip()]
    if missing:
        raise HTTPException(400, f"Please answer every question (missing: {', '.join(map(str, missing))})")
    for qid, text in body.answers.items():
        if qid in by_id:
            by_id[qid].answer = text.strip()
    sub.status = "grading_answers"
    db.commit()
    jobs.submit(pipeline.grade_answers, sub.id)
    db.refresh(sub)
    return _out(sub, user)


@router.patch("/submissions/{submission_id}/review", response_model=SubmissionOut)
def review(submission_id: int, body: ReviewIn, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    sub = get_submission(db, submission_id, user)
    fields = body.model_fields_set
    if "override_score" in fields:
        sub.override_score = body.override_score
    if body.teacher_comment is not None:
        sub.teacher_comment = body.teacher_comment
    if body.released is not None:
        if body.released and sub.final_score is None:
            raise HTTPException(400, "There is no grade to release yet")
        sub.released = body.released
    db.commit()
    return _out(sub, user, with_files=True)


@router.post("/submissions/{submission_id}/regrade", response_model=SubmissionOut)
def regrade(submission_id: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    """Re-run the automatic checks. Existing follow-up questions and answers are kept."""
    sub = get_submission(db, submission_id, user)
    # A busy status with no live job means the server restarted mid-grading: allow a re-run.
    if jobs.is_active(sub.id):
        raise HTTPException(400, "Grading is already in progress")
    sub.status = "queued"
    db.commit()
    jobs.submit(pipeline.run_checks, sub.id)
    db.refresh(sub)
    return _out(sub, user, with_files=True)
