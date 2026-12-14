import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="hwcai-test-"))
os.environ.update(
    DATABASE_URL=f"sqlite:///{(_tmp / 'test.db').as_posix()}",
    DATA_DIR=str(_tmp / "data"),
    AI_PROVIDER="mock",
    SANDBOX_MODE="local",
    JOBS_INLINE="1",
    TEACHER_INVITE_CODE="staff-code",
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def teacher(client):
    r = client.post("/api/auth/register", json={"email": "t@college.edu", "name": "Teacher", "password": "secret1", "role": "teacher", "invite_code": "staff-code"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="session")
def student(client):
    r = client.post("/api/auth/register", json={"email": "s@college.edu", "name": "Student", "password": "secret1", "role": "student"})
    assert r.status_code == 200, r.text
    return r.json()["token"]
