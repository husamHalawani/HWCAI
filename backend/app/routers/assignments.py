import shutil

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import jobs
from ..access import get_assignment, get_course
from ..db import get_db
from ..models import Assignment, Check, User
from ..schemas import AssignmentIn, AssignmentOut, CheckIn, StudentAssignmentOut, StudentCheckOut
from ..security import current_user, require_teacher
from ..storage import list_files, resource_dir, save_uploads, submission_dir

router = APIRouter(prefix="/api", tags=["assignments"])


def _validate_check(c: CheckIn) -> None:
    if c.type == "test" and not str(c.config.get("command", "")).strip():
        raise HTTPException(422, f"Check '{c.name}': a test check needs a command")
    if c.type == "files":
        paths = [str(p).strip() for p in c.config.get("paths") or [] if str(p).strip()]
        if not paths:
            raise HTTPException(422, f"Check '{c.name}': a files check needs at least one path")
        c.config = {**c.config, "paths": paths}
    if c.type == "ai_rubric" and not str(c.config.get("instruction", "")).strip():
        raise HTTPException(422, f"Check '{c.name}': an AI rubric check needs an instruction")


def _out(a: Assignment, user: User) -> AssignmentOut | StudentAssignmentOut:
    if user.role == "teacher":
        out = AssignmentOut.model_validate(a)
        out.resources = list_files(resource_dir(a.id))
        return out
    return StudentAssignmentOut(
        id=a.id,
        course_id=a.course_id,
        title=a.title,
        description=a.description,
        due_at=a.due_at,
        ai_questions_count=a.ai_questions_count,
        ai_questions_weight=a.ai_questions_weight,
        checks=[StudentCheckOut(type=c.type, name=c.name, weight=c.weight) for c in a.checks],
    )


def _apply(a: Assignment, body: AssignmentIn) -> None:
    for c in body.checks:
        _validate_check(c)
    a.title = body.title
    a.description = body.description
    a.due_at = body.due_at
    a.published = body.published
    a.ai_questions_count = body.ai_questions_count
    a.ai_questions_weight = body.ai_questions_weight
    a.ai_questions_focus = body.ai_questions_focus
    a.teacher_questions = [q.strip() for q in body.teacher_questions if q.strip()]
    a.checks = [
        Check(position=i, type=c.type, name=c.name, weight=c.weight, config=c.config) for i, c in enumerate(body.checks)
    ]


@router.get("/courses/{course_id}/assignments")
def list_assignments(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    get_course(db, course_id, user)
    q = select(Assignment).where(Assignment.course_id == course_id).order_by(Assignment.id)
    if user.role == "student":
        q = q.where(Assignment.published.is_(True))
    return [_out(a, user) for a in db.scalars(q).all()]


@router.post("/courses/{course_id}/assignments", response_model=AssignmentOut)
def create_assignment(
    course_id: int, body: AssignmentIn, user: User = Depends(require_teacher), db: Session = Depends(get_db)
):
    get_course(db, course_id, user)
    a = Assignment(course_id=course_id)
    _apply(a, body)
    db.add(a)
    db.commit()
    return _out(a, user)


@router.get("/assignments/{assignment_id}")
def assignment_detail(assignment_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(get_assignment(db, assignment_id, user), user)


@router.put("/assignments/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: int, body: AssignmentIn, user: User = Depends(require_teacher), db: Session = Depends(get_db)
):
    a = get_assignment(db, assignment_id, user)
    _apply(a, body)
    db.commit()
    return _out(a, user)


@router.delete("/assignments/{assignment_id}")
def delete_assignment(assignment_id: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    a = get_assignment(db, assignment_id, user)
    submission_ids = [s.id for s in a.submissions]
    if any(jobs.is_active(sid) for sid in submission_ids):
        raise HTTPException(409, "Some submissions are still being graded; try again in a minute")
    db.delete(a)  # cascades to checks, submissions, their results and questions
    db.commit()
    shutil.rmtree(resource_dir(assignment_id), ignore_errors=True)
    for sid in submission_ids:
        shutil.rmtree(submission_dir(sid), ignore_errors=True)
    return {"ok": True}


@router.post("/assignments/{assignment_id}/resources", response_model=list[str])
def upload_resources(
    assignment_id: int,
    files: list[UploadFile] = File(...),
    user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    """Teacher-only files (e.g. hidden tests) copied next to the student's files before test checks run."""
    get_assignment(db, assignment_id, user)
    save_uploads(files, resource_dir(assignment_id))
    return list_files(resource_dir(assignment_id))


@router.delete("/assignments/{assignment_id}/resources", response_model=list[str])
def clear_resources(assignment_id: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    get_assignment(db, assignment_id, user)
    shutil.rmtree(resource_dir(assignment_id), ignore_errors=True)
    return []
