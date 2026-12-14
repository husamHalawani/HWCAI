import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access import get_course
from ..db import get_db
from ..models import Course, Enrollment, User
from ..schemas import CourseIn, CourseOut, JoinIn, UserOut
from ..security import current_user, require_teacher

router = APIRouter(prefix="/api/courses", tags=["courses"])


def _out(course: Course, user: User) -> CourseOut:
    out = CourseOut.model_validate(course)
    if user.role != "teacher":
        out.join_code = None
    return out


@router.get("", response_model=list[CourseOut])
def list_courses(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "teacher":
        courses = db.scalars(select(Course).where(Course.teacher_id == user.id).order_by(Course.id)).all()
    else:
        courses = db.scalars(
            select(Course).join(Enrollment, Enrollment.course_id == Course.id).where(Enrollment.user_id == user.id)
        ).all()
    return [_out(c, user) for c in courses]


@router.post("", response_model=CourseOut)
def create_course(body: CourseIn, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    course = Course(name=body.name, code=body.code, teacher_id=user.id, join_code=secrets.token_hex(4).upper())
    db.add(course)
    db.commit()
    return _out(course, user)


@router.get("/{course_id}", response_model=CourseOut)
def course_detail(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(get_course(db, course_id, user), user)


@router.post("/join", response_model=CourseOut)
def join_course(body: JoinIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "student":
        raise HTTPException(400, "Only students join courses")
    course = db.scalar(select(Course).where(Course.join_code == body.join_code.strip().upper()))
    if course is None:
        raise HTTPException(404, "No course with that join code")
    exists = db.scalar(select(Enrollment).where(Enrollment.course_id == course.id, Enrollment.user_id == user.id))
    if not exists:
        db.add(Enrollment(course_id=course.id, user_id=user.id))
        db.commit()
    return _out(course, user)


@router.get("/{course_id}/students", response_model=list[UserOut])
def course_students(course_id: int, user: User = Depends(require_teacher), db: Session = Depends(get_db)):
    get_course(db, course_id, user)
    return db.scalars(
        select(User).join(Enrollment, Enrollment.user_id == User.id).where(Enrollment.course_id == course_id)
    ).all()
