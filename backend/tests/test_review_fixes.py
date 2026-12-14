import io
import sys
import time
import zipfile

from conftest import auth

from app import config
from app.db import SessionLocal
from app.grading import pipeline, sandbox
from app.models import Submission
from app.storage import submission_dir


def _zip(entries: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in entries.items():
            zf.writestr(name, text)
    return buf.getvalue()


def _setup(client, teacher, student, checks=None, questions=0):
    course = client.post("/api/courses", json={"name": "Fixes"}, headers=auth(teacher)).json()
    client.post("/api/courses/join", json={"join_code": course["join_code"]}, headers=auth(student))
    checks = checks or [{"type": "files", "name": "Has solution", "weight": 1, "config": {"paths": ["solution.py"]}}]
    a = client.post(
        f"/api/courses/{course['id']}/assignments",
        json={"title": "A", "checks": checks, "ai_questions_count": questions},
        headers=auth(teacher),
    )
    assert a.status_code == 200, a.text
    return a.json()["id"]


def test_teacher_signup_needs_invite_code(client):
    body = {"email": "x@college.edu", "name": "X", "password": "secret1", "role": "teacher"}
    assert client.post("/api/auth/register", json=body).status_code == 403
    assert client.post("/api/auth/register", json={**body, "invite_code": "wrong"}).status_code == 403
    assert client.post("/api/auth/register", json={**body, "invite_code": "staff-code"}).status_code == 200
    student = {"email": "y@college.edu", "name": "Y", "password": "secret1", "role": "student"}
    assert client.post("/api/auth/register", json=student).status_code == 200


def test_zip_of_a_folder_is_unwrapped(client, teacher, student):
    aid = _setup(client, teacher, student)
    r = client.post(
        f"/api/assignments/{aid}/submissions",
        files=[("files", ("hw.zip", _zip({"hw/solution.py": "x = 1\n", "hw/README.md": "#\n"})))],
        headers=auth(student),
    )
    assert sorted(r.json()["files"]) == ["README.md", "solution.py"]
    assert r.json()["status"] == "graded"
    # A zip whose single folder has a different name is a real folder and is kept.
    r = client.post(
        f"/api/assignments/{aid}/submissions",
        files=[("files", ("work.zip", _zip({"src/solution.py": "x = 1\n"})))],
        headers=auth(student),
    )
    assert r.json()["files"] == ["src/solution.py"]


def test_failed_upload_leaves_no_files(client, teacher, student):
    aid = _setup(client, teacher, student)
    with SessionLocal() as db:
        next_id = (db.query(Submission.id).order_by(Submission.id.desc()).first() or (0,))[0] + 1
    r = client.post(
        f"/api/assignments/{aid}/submissions",
        files=[("files", ("a.py", b"print(1)\n")), ("files", ("broken.zip", b"not a zip"))],
        headers=auth(student),
    )
    assert r.status_code == 400
    assert not submission_dir(next_id).exists()


def test_blank_required_paths_rejected(client, teacher, student):
    course = client.post("/api/courses", json={"name": "Blank"}, headers=auth(teacher)).json()
    r = client.post(
        f"/api/courses/{course['id']}/assignments",
        json={"title": "B", "checks": [{"type": "files", "name": "F", "weight": 1, "config": {"paths": ["", "  "]}}]},
        headers=auth(teacher),
    )
    assert r.status_code == 422


def test_delete_assignment_with_submissions(client, teacher, student):
    aid = _setup(client, teacher, student)
    sid = client.post(
        f"/api/assignments/{aid}/submissions", files=[("files", ("solution.py", b"x = 1\n"))], headers=auth(student)
    ).json()["id"]
    assert submission_dir(sid).exists()
    r = client.delete(f"/api/assignments/{aid}", headers=auth(teacher))
    assert r.status_code == 200, r.text
    assert not submission_dir(sid).exists()
    assert client.get(f"/api/submissions/{sid}", headers=auth(teacher)).status_code == 404


def test_stuck_submission_can_be_regraded_and_recovers(client, teacher, student):
    aid = _setup(client, teacher, student)
    sid = client.post(
        f"/api/assignments/{aid}/submissions", files=[("files", ("solution.py", b"x = 1\n"))], headers=auth(student)
    ).json()["id"]
    # Simulate a restart mid-job: the row says "checking" but no job is running.
    with SessionLocal() as db:
        db.get(Submission, sid).status = "checking"
        db.commit()
    r = client.post(f"/api/submissions/{sid}/regrade", headers=auth(teacher))
    assert r.status_code == 200, r.text
    assert client.get(f"/api/submissions/{sid}", headers=auth(teacher)).json()["status"] == "graded"

    with SessionLocal() as db:
        db.get(Submission, sid).status = "queued"
        db.commit()
    assert pipeline.recover_interrupted() >= 1
    assert client.get(f"/api/submissions/{sid}", headers=auth(teacher)).json()["status"] == "graded"


def test_local_timeout_kills_child_processes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SANDBOX_MODE", "local")
    py = sys.executable.replace("\\", "/")
    child = f'"{py}" -c "import time; time.sleep(30)"'
    script = tmp_path / "spawn.py"
    script.write_text(f"import subprocess\nsubprocess.Popen({child!r}, shell=True)\nimport time\ntime.sleep(30)\n")
    start = time.monotonic()
    result = sandbox.run(f'"{py}" spawn.py', tmp_path, timeout=2)
    assert result.timed_out
    assert time.monotonic() - start < 15
