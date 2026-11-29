import uuid
from tests.test_674_evaluator_room import client, _setup, _post, _mkuser  # noqa


def test_executive_is_read_only_and_specialist_writes_only_assessment_work():
    program, course, exam, q, ws, hdr = _setup()
    tag = uuid.uuid4().hex[:6]
    ex, sp = f"rektor-{tag}@dogus.edu.tr", f"olcme-{tag}@dogus.edu.tr"
    _mkuser(ex, "Rektörlük", "executive"); _mkuser(sp, "Ölçme Uzmanı", "assessment_specialist")
    he, hs = {"X-DOU-Pilot-User": ex}, {"X-DOU-Pilot-User": sp}
    for h in (he, hs):  # kurumu okuyabilir
        assert client.get("/api/programs", headers=h).status_code == 200
        assert any(p["id"] == program["id"] for p in client.get("/api/programs", headers=h).json())
        assert client.get("/api/quality/dashboard", headers=h).status_code == 200
        assert client.get(f"/api/exams/{exam['id']}/analytics", headers=h).status_code == 200
        assert client.get("/api/question-bank/quality-queue", headers=h).status_code == 200
    # rektörlük hiçbir şey yazamaz
    assert client.post("/api/programs", headers=he, json={"code": "X1", "name": "x", "faculty": "f", "department": "d"}).status_code == 403
    assert client.patch(f"/api/courses/{course['id']}", headers=he, json={"name": "değişti"}).status_code in (403, 404)
    assert client.post("/api/question-bank", headers=he, json={"course_id": course["id"], "question_type": "mcq", "text": "x?", "default_points": 1, "correct_answer": "A", "choices": {"A": "a", "B": "b"}}).status_code == 403
    assert client.post(f"/api/exams/{exam['id']}/status", headers=he, json={"status": "ready"}).status_code == 403
    # ölçme uzmanı program/ders yönetemez, soru havuzunu düzenleyemez
    assert client.post("/api/programs", headers=hs, json={"code": "X2", "name": "x", "faculty": "f", "department": "d"}).status_code == 403
    assert client.post("/api/question-bank", headers=hs, json={"course_id": course["id"], "question_type": "mcq", "text": "x?", "default_points": 1, "correct_answer": "A", "choices": {"A": "a", "B": "b"}}).status_code == 403
    # ...ama sınav puanlama/kalibrasyon işinde yazabilir
    assert client.post(f"/api/exams/{exam['id']}/status", headers=hs, json={"status": "ready"}).status_code == 200
    # yetkisiz kullanıcı yeni rol almadan okuyamaz
    assert client.get("/api/auth/me", headers=he).json()["roles"][0]["role"] == "executive"


def test_assessment_dashboard_shape_and_access():
    program, course, exam, q, ws, hdr = _setup()
    tag = uuid.uuid4().hex[:6]; sp = f"olcme2-{tag}@dogus.edu.tr"
    _mkuser(sp, "Ölçme Uzmanı", "assessment_specialist")
    d = client.get("/api/dashboards/assessment", headers={"X-DOU-Pilot-User": sp})
    assert d.status_code == 200, d.text
    body = d.json()
    assert set(body) >= {"question_quality", "exam_status_counts", "grading_progress", "low_reliability_exams", "second_graded_responses"}
    assert set(body["question_quality"]) == {"review", "caution", "good", "unmeasured"}
    # sınav hazırlayan öğretim elemanı (yalnız kendi dersi) bu panoya erişemez
    inst = f"hoca-{tag}@dogus.edu.tr"
    _mkuser(inst, "Hoca", "instructor", course_id=course["id"])
    assert client.get("/api/dashboards/assessment", headers={"X-DOU-Pilot-User": inst}).status_code == 403
