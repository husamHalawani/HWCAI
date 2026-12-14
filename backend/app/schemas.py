from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth ----
class RegisterIn(BaseModel):
    email: str
    name: str = Field(min_length=1)
    password: str = Field(min_length=6)
    role: Literal["teacher", "student"]
    invite_code: str = ""

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v:
            raise ValueError("invalid email")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(ORM):
    id: int
    email: str
    name: str
    role: str


class TokenOut(BaseModel):
    token: str
    user: UserOut


# ---- courses ----
class CourseIn(BaseModel):
    name: str = Field(min_length=1)
    code: str = ""


class CourseOut(ORM):
    id: int
    name: str
    code: str
    join_code: str | None = None
    teacher: UserOut


class JoinIn(BaseModel):
    join_code: str


# ---- assignments ----
CheckType = Literal["test", "files", "ai_rubric"]


class CheckIn(BaseModel):
    type: CheckType
    name: str = Field(min_length=1)
    weight: float = Field(ge=0)
    config: dict = {}


class CheckOut(ORM):
    id: int
    type: str
    name: str
    weight: float
    config: dict


class AssignmentIn(BaseModel):
    title: str = Field(min_length=1)
    description: str = ""
    due_at: datetime | None = None
    published: bool = True
    ai_questions_count: int = Field(default=0, ge=0, le=20)
    ai_questions_weight: float = Field(default=0, ge=0)
    ai_questions_focus: str = ""
    teacher_questions: list[str] = []
    checks: list[CheckIn] = []


class AssignmentOut(ORM):
    id: int
    course_id: int
    title: str
    description: str
    due_at: datetime | None
    published: bool
    ai_questions_count: int
    ai_questions_weight: float
    ai_questions_focus: str
    teacher_questions: list[str]
    checks: list[CheckOut]
    resources: list[str] = []


class StudentCheckOut(BaseModel):
    """What a student sees about the checks: names and weights, not hidden test commands."""

    type: str
    name: str
    weight: float


class StudentAssignmentOut(BaseModel):
    id: int
    course_id: int
    title: str
    description: str
    due_at: datetime | None
    ai_questions_count: int
    ai_questions_weight: float
    checks: list[StudentCheckOut]


# ---- submissions ----
class CheckResultOut(ORM):
    name: str
    type: str
    weight: float
    score: float
    feedback: str
    output: str


class QuestionOut(ORM):
    id: int
    position: int
    source: str
    text: str
    answer: str | None
    score: float | None
    feedback: str


class SubmissionOut(BaseModel):
    id: int
    assignment_id: int
    assignment_title: str
    student: UserOut
    version: int
    status: str
    error: str
    file_count: int
    created_at: datetime
    released: bool
    computed_score: float | None
    override_score: float | None
    final_score: float | None
    teacher_comment: str
    results: list[CheckResultOut]
    questions: list[QuestionOut]
    files: list[str] = []


class AnswersIn(BaseModel):
    answers: dict[int, str]  # question id -> answer text


class ReviewIn(BaseModel):
    override_score: float | None = Field(default=None, ge=0, le=100)
    teacher_comment: str | None = None
    released: bool | None = None
