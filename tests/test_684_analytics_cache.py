from tests.test_674_evaluator_room import client, _setup, _post  # noqa
from app.db import SessionLocal
from app.services import analytics


def test_exam_analytics_cached_until_data_changes(monkeypatch):
    analytics.clear_analytics_cache()
    program, course, exam, q, ws, hdr = _setup()
    eid = exam["id"]
    client.post(f"/api/exams/{eid}/status", json={"status": "ready"}); client.post(f"/api/exams/{eid}/status", json={"status": "grading"})
    studs = client.get(f"/api/exams/{eid}/students").json()
    _post(f"/api/exams/{eid}/students/{studs[0]['id']}/responses", {"responses": [{"question_id": q["id"], "answer_text": "B"}]})
    calls = []
    real = analytics._exam_analytics_compute
    monkeypatch.setattr(analytics, "_exam_analytics_compute", lambda db, e: calls.append(e) or real(db, e))
    with SessionLocal() as db:
        a = analytics.exam_analytics(db, eid)
        b = analytics.exam_analytics(db, eid)
        assert len(calls) == 1 and a == b and a is not b  # ikinci çağrı önbellekten, kopya döner
        b["learning_outcomes"].clear()
        assert analytics.exam_analytics(db, eid)["learning_outcomes"]  # önbellek dışarıdan bozulamaz
    _post(f"/api/exams/{eid}/students/{studs[1]['id']}/responses", {"responses": [{"question_id": q["id"], "answer_text": "A"}]})
    with SessionLocal() as db:
        c = analytics.exam_analytics(db, eid)
        assert len(calls) == 2 and c != a  # yeni cevap -> yeniden hesaplandı
