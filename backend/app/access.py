from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Assignment, Course, Enrollment, Submission, User


def get_course(db: Session, course_id: int, user: User) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(404, "Course not found")
    if user.role == "teacher":
        if course.teacher_id != user.id:
            raise HTTPException(403, "Not your course")
    else:
        enrolled = db.scalar(
            select(Enrollment).where(Enrollment.course_id == course_id, Enrollment.user_id == user.id)
        )
        if enrolled is None:
            raise HTTPException(403, "You are not enrolled in this course")
    return course


def get_assignment(db: Session, assignment_id: int, user: User) -> Assignment:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(404, "Assignment not found")
    get_course(db, assignment.course_id, user)
    if user.role == "student" and not assignment.published:
        raise HTTPException(404, "Assignment not found")
    return assignment


def get_submission(db: Session, submission_id: int, user: User) -> Submission:
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(404, "Submission not found")
    if user.role == "student":
        if sub.student_id != user.id:
            raise HTTPException(404, "Submission not found")
    else:
        get_course(db, sub.assignment.course_id, user)
    return sub
