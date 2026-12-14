"""The grading flow for one submission.

run_checks:     files / test / AI-rubric checks -> follow-up questions (if any) -> score
grade_answers:  after the student answers, grade the answers -> score
"""
import logging
import shutil

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Assignment, CheckResult, Question, Submission
from ..storage import resource_dir, submission_dir
from . import ai, sandbox

log = logging.getLogger("hwcai.pipeline")


BUSY_STATUSES = ("queued", "checking", "grading_answers")


def recover_interrupted() -> int:
    """Re-queue submissions left mid-grading by a restart. Call once at startup."""
    from .. import jobs

    db = SessionLocal()
    try:
        stuck = db.scalars(select(Submission).where(Submission.status.in_(BUSY_STATUSES))).all()
        pending = [(s.id, s.status) for s in stuck]
    finally:
        db.close()
    for sid, status in pending:
        log.info("re-queuing submission %s (was %s)", sid, status)
        jobs.submit(grade_answers if status == "grading_answers" else run_checks, sid)
    return len(pending)


def compute_score(sub: Submission) -> float | None:
    """Weighted total on a 0-100 scale, or None if nothing carries weight."""
    earned = sum(r.score * r.weight for r in sub.results)
    total = sum(r.weight for r in sub.results)
    qa_weight = sub.assignment.ai_questions_weight
    if sub.questions and qa_weight > 0:
        scores = [q.score or 0.0 for q in sub.questions]
        earned += qa_weight * sum(scores) / len(scores)
        total += qa_weight
    if total <= 0:
        return None
    return round(100 * earned / total, 2)


def _check_summary(sub: Submission) -> str:
    return "\n".join(f"- {r.name} ({r.type}): {round(r.score * 100)}% - {r.feedback}" for r in sub.results)


def _files_check(paths: list[str], root) -> tuple[float, str]:
    found, missing = [], []
    for raw in paths:
        pattern = raw.strip().strip("/")
        if not pattern:
            continue
        ok = any(root.glob(pattern)) if any(ch in pattern for ch in "*?[") else (root / pattern).exists()
        (found if ok else missing).append(raw)
    total = len(found) + len(missing)
    if total == 0:
        return 1.0, "No paths to check."
    feedback = f"Found {len(found)} of {total} required paths."
    if missing:
        feedback += " Missing: " + ", ".join(missing)
    return len(found) / total, feedback


def _fail(db: Session, sub: Submission, message: str) -> None:
    sub.status = "error"
    sub.error = message
    db.commit()


def run_checks(submission_id: int) -> None:
    db = SessionLocal()
    workdir = None
    try:
        sub = db.get(Submission, submission_id)
        if sub is None:
            return
        assignment: Assignment = sub.assignment
        sub.status = "checking"
        sub.error = ""
        sub.results.clear()
        db.commit()

        root = submission_dir(sub.id)
        submission_text = None
        rubric_items = []

        for check in assignment.checks:
            result = CheckResult(check_id=check.id, name=check.name, type=check.type, weight=check.weight, score=0.0)
            if check.type == "files":
                result.score, result.feedback = _files_check(check.config.get("paths", []), root)
            elif check.type == "test":
                if workdir is None:
                    workdir = sandbox.prepare_workdir(root, resource_dir(assignment.id))
                run = sandbox.run(
                    check.config["command"],
                    workdir,
                    image=check.config.get("image") or None,
                    timeout=int(check.config.get("timeout") or 60),
                )
                result.score = 1.0 if run.exit_code == 0 else 0.0
                result.output = run.output
                if run.timed_out:
                    result.feedback = "Timed out."
                else:
                    result.feedback = "Passed." if run.exit_code == 0 else f"Failed (exit code {run.exit_code})."
            elif check.type == "ai_rubric":
                rubric_items.append((check.id, result))
            sub.results.append(result)

        if rubric_items:
            submission_text = ai.collect_submission(root)
            items = [(cid, r.name, next(c.config["instruction"] for c in assignment.checks if c.id == cid))
                     for cid, r in rubric_items]
            try:
                graded = ai.grade_rubric(assignment.title, assignment.description, submission_text, items)
            except ai.AIError as e:
                return _fail(db, sub, f"AI rubric grading failed: {e}")
            for cid, r in rubric_items:
                r.score = graded[cid].score
                r.feedback = graded[cid].feedback
        db.commit()

        wants_questions = assignment.ai_questions_count > 0 or bool(assignment.teacher_questions)
        if wants_questions and not sub.questions:
            submission_text = submission_text or ai.collect_submission(root)
            try:
                generated = ai.generate_questions(
                    assignment.title,
                    assignment.description,
                    submission_text,
                    assignment.ai_questions_count,
                    assignment.ai_questions_focus,
                    _check_summary(sub),
                )
            except ai.AIError as e:
                return _fail(db, sub, f"Writing follow-up questions failed: {e}")
            texts = [("teacher", t) for t in assignment.teacher_questions] + [("ai", t) for t in generated]
            for i, (source, text) in enumerate(texts):
                sub.questions.append(Question(position=i, source=source, text=text))

        if sub.questions and any(q.answer is None for q in sub.questions):
            sub.status = "awaiting_answers"
        elif sub.questions and any(q.score is None for q in sub.questions):
            # Answered earlier but never graded (e.g. the AI failed last time): grade them now.
            sub.status = "grading_answers"
            db.commit()
            db.close()
            return grade_answers(submission_id)
        else:
            sub.computed_score = compute_score(sub)
            sub.status = "graded"
        db.commit()
    except Exception as e:
        log.exception("run_checks(%s) failed", submission_id)
        db.rollback()
        sub = db.get(Submission, submission_id)
        if sub is not None:
            _fail(db, sub, f"Unexpected error while checking: {e}")
    finally:
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)
        db.close()


def grade_answers(submission_id: int) -> None:
    db = SessionLocal()
    try:
        sub = db.get(Submission, submission_id)
        if sub is None:
            return
        assignment = sub.assignment
        submission_text = ai.collect_submission(submission_dir(sub.id))
        qa = [(q.id, q.text, q.answer or "") for q in sub.questions]
        try:
            graded = ai.grade_answers(assignment.title, assignment.description, submission_text, qa)
        except ai.AIError as e:
            # Keep the answers; the teacher can regrade or grade by hand.
            return _fail(db, sub, f"Grading the answers failed: {e}")
        for q in sub.questions:
            q.score = graded[q.id].score
            q.feedback = graded[q.id].feedback
        sub.computed_score = compute_score(sub)
        sub.status = "graded"
        sub.error = ""
        db.commit()
    except Exception as e:
        log.exception("grade_answers(%s) failed", submission_id)
        db.rollback()
        sub = db.get(Submission, submission_id)
        if sub is not None:
            _fail(db, sub, f"Unexpected error while grading answers: {e}")
    finally:
        db.close()
