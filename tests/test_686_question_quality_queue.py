from tests.test_674_evaluator_room import client, _setup, _post  # noqa


def test_quality_queue_flags_hard_questions_from_approved_exam_results():
    program, course, exam, q, ws, hdr = _setup()
    eid = exam["id"]
    bank = client.post("/api/question-bank", json={"course_id": course["id"], "question_type": "mcq", "text": "Kuyruk sorusu?", "default_points": 100,
                       "correct_answer": "B", "choices": {"A": "x", "B": "y"}, "learning_outcome_code": "Ö1"}).json()
    # sınav sorusunu bankaya bağla ve herkesi yanlış yaptır -> çok zor
    from app.db import SessionLocal
    from app import models as m
    with SessionLocal() as db:
        qq = db.get(m.Question, q["id"]); qq.bank_question_id = bank["id"]; db.commit()
    client.post(f"/api/exams/{eid}/status", json={"status": "ready"}); client.post(f"/api/exams/{eid}/status", json={"status": "grading"})
    for es in client.get(f"/api/exams/{eid}/students").json():
        _post(f"/api/exams/{eid}/students/{es['id']}/responses", {"responses": [{"question_id": q["id"], "answer_text": "A"}]})
    assert client.post(f"/api/exams/{eid}/status", json={"status": "approved"}).status_code == 200
    assert client.get("/api/question-bank/quality-queue", params={"course_id": course["id"]}).json()["total"] == 0  # henüz ölçülmedi
    r = client.post("/api/question-bank/quality-refresh", params={"course_id": course["id"]}); assert r.status_code == 200, r.text
    assert r.json()["exams"] == 1 and r.json()["updated_bank_questions"] == 1
    qq = client.get("/api/question-bank/quality-queue", params={"course_id": course["id"]}).json()
    assert qq["total"] == 1 and qq["review"] == 1
    item = qq["items"][0]
    assert item["id"] == bank["id"] and item["quality_status"] == "review" and any("Çok zor" in x for x in item["reasons"])
    # emekliye ayrılan soru kuyruktan düşer
    assert client.post(f"/api/question-bank/{bank['id']}/review", json={"status": "review"}).status_code == 200
    client.post(f"/api/question-bank/{bank['id']}/review", json={"status": "revision"})
    assert client.get("/api/question-bank/quality-queue", params={"course_id": 999999}).json()["total"] == 0
