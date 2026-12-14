import io
import sys
import zipfile

from conftest import auth


def _course(client, teacher, student):
    course = client.post("/api/courses", json={"name": "Intro to Programming", "code": "CS101"}, headers=auth(teacher)).json()
    r = client.post("/api/courses/join", json={"join_code": course["join_code"]}, headers=auth(student))
    assert r.status_code == 200, r.text
    assert r.json()["join_code"] is None  # students never see the join code
    return course


def test_full_grading_flow(client, teacher, student):
    course = _course(client, teacher, student)
    py = sys.executable.replace("\\", "/")
    body = {
        "title": "Add two numbers",
        "description": "Write add(a, b) in solution.py.",
        "ai_questions_count": 2,
        "ai_questions_weight": 20,
        "ai_questions_focus": "edge cases",
        "teacher_questions": ["What does your add function return for strings?"],
        "checks": [
            {"type": "files", "name": "Has solution and README", "weight": 10, "config": {"paths": ["solution.py", "README.md"]}},
            {"type": "test", "name": "Hidden tests", "weight": 50, "config": {"command": f'"{py}" check_add.py', "timeout": 30}},
            {"type": "ai_rubric", "name": "Readable code", "weight": 20, "config": {"instruction": "Code is readable."}},
        ],
    }
    a = client.post(f"/api/courses/{course['id']}/assignments", json=body, headers=auth(teacher))
    assert a.status_code == 200, a.text
    aid = a.json()["id"]

    # Hidden test file uploaded by the teacher
    r = client.post(
        f"/api/assignments/{aid}/resources",
        files=[("files", ("check_add.py", b"from solution import add\nassert add(2, 3) == 5\nprint('ok')\n"))],
        headers=auth(teacher),
    )
    assert r.json() == ["check_add.py"]

    # The student view does not expose test commands
    sa = client.get(f"/api/assignments/{aid}", headers=auth(student)).json()
    assert "config" not in sa["checks"][0]

    # Student uploads a folder (relative paths) -> files check 50%, test passes
    r = client.post(
        f"/api/assignments/{aid}/submissions",
        files=[("files", ("hw/solution.py", b"def add(a, b):\n    return a + b\n"))],
        headers=auth(student),
    )
    assert r.status_code == 200, r.text
    sub = client.get(f"/api/submissions/{r.json()['id']}", headers=auth(student)).json()
    assert sub["files"] == ["hw/solution.py"]
    # solution.py is inside hw/, so the test can't import it: this upload fails the test.
    assert sub["status"] == "awaiting_answers"
    assert sub["final_score"] is None  # hidden from the student until released

    # Second version uploaded as a zip at the root
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("solution.py", "def add(a, b):\n    return a + b\n")
        zf.writestr("README.md", "# Add\n")
        zf.writestr("../evil.txt", "nope")
    r = client.post(
        f"/api/assignments/{aid}/submissions",
        files=[("files", ("work.zip", buf.getvalue()))],
        headers=auth(student),
    )
    sub = r.json()
    assert sub["version"] == 2
    assert sorted(sub["files"]) == ["README.md", "solution.py"]

    s_results = client.get(f"/api/submissions/{sub['id']}", headers=auth(student)).json()["results"]
    assert all(r["output"] == "" for r in s_results if r["type"] == "test")  # hidden test output not shown

    sub = client.get(f"/api/submissions/{sub['id']}", headers=auth(teacher)).json()
    results = {x["name"]: x for x in sub["results"]}
    assert "ok" in results["Hidden tests"]["output"]
    assert results["Has solution and README"]["score"] == 1
    assert results["Hidden tests"]["score"] == 1, results["Hidden tests"]["output"]
    assert results["Readable code"]["score"] == 1
    assert sub["status"] == "awaiting_answers"
    assert len(sub["questions"]) == 3
    assert sub["questions"][0]["source"] == "teacher"

    # Answering: one long answer (mock -> 1.0) and two short ones (mock -> 0.5)
    qs = sub["questions"]
    r = client.post(f"/api/submissions/{sub['id']}/answers", json={"answers": {str(qs[0]["id"]): "x"}}, headers=auth(student))
    assert r.status_code == 400  # must answer all
    answers = {str(qs[0]["id"]): "It concatenates them because + works on strings.", str(qs[1]["id"]): "short", str(qs[2]["id"]): "short"}
    r = client.post(f"/api/submissions/{sub['id']}/answers", json={"answers": answers}, headers=auth(student))
    assert r.status_code == 200, r.text

    sub = client.get(f"/api/submissions/{sub['id']}", headers=auth(teacher)).json()
    assert sub["status"] == "graded"
    # checks: 10 + 50 + 20 = 80 of 80; QA: mean(1, .5, .5) = 2/3 of 20 -> 13.33; total 93.33/100
    assert sub["computed_score"] == 93.33

    # Student cannot see the grade until released
    s_view = client.get(f"/api/submissions/{sub['id']}", headers=auth(student)).json()
    assert s_view["final_score"] is None
    r = client.patch(f"/api/submissions/{sub['id']}/review", json={"override_score": 95, "teacher_comment": "Nice", "released": True}, headers=auth(teacher))
    assert r.status_code == 200
    s_view = client.get(f"/api/submissions/{sub['id']}", headers=auth(student)).json()
    assert s_view["final_score"] == 95
    assert s_view["teacher_comment"] == "Nice"


def test_permissions(client, teacher, student):
    r = client.post("/api/courses", json={"name": "X"}, headers=auth(student))
    assert r.status_code == 403
    other = client.post("/api/auth/register", json={"email": "o@college.edu", "name": "Other", "password": "secret1", "role": "student"}).json()["token"]
    course = client.post("/api/courses", json={"name": "Private"}, headers=auth(teacher)).json()
    assert client.get(f"/api/courses/{course['id']}/assignments", headers=auth(other)).status_code == 403
    assert client.get("/api/courses", headers={}).status_code == 401
