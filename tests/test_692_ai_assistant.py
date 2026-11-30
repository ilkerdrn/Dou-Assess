import uuid
from tests.test_674_evaluator_room import client, _setup, _post, _mkuser  # noqa


def _bank(course, text, **kw):
    r = client.post("/api/question-bank", json={"course_id": course["id"], "question_type": "classic", "text": text, "default_points": 10, "expected_answer": "x",
                    "rubric": {"criteria": [{"id": "a", "label": "Doğruluk", "max_points": 10}]}, "bloom_level": "remember", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_bloom_and_outcome_suggestions_need_human_decision_and_keep_version_history():
    program, course, exam, q, ws, hdr = _setup()
    outcomes = client.get(f"/api/courses/{course['id']}/outcomes").json()["learning_outcomes"]
    qa = _bank(course, "İki sıralama algoritmasını karşılaştırın ve analiz ediniz.")
    qb = _bank(course, "Yeni bir sistem tasarlayınız.")
    scan = client.post("/api/ai-assistant/bloom/scan", params={"course_id": course["id"]}).json()
    assert scan["created"] >= 2 and "karar sizindir" in scan["disclaimer"]
    # tekrar tarama aynı öneriyi çoğaltmaz
    assert client.post("/api/ai-assistant/bloom/scan", params={"course_id": course["id"]}).json()["created"] == 0
    items = client.get("/api/ai-assistant/suggestions", params={"kind": "bloom", "course_id": course["id"]}).json()["items"]
    sa = next(x for x in items if "karşılaştırın" in x["question_text"])
    assert sa["proposed"]["bloom_level"] == "analyze" and sa["status"] == "proposed" and sa["confidence"] >= 0.6
    # öneri kabul edilmeden soru DEĞİŞMEZ
    cur = client.get("/api/question-bank", params={"course_id": course["id"]}).json()
    assert next(x for x in cur if x["id"] == qa["id"])["bloom_level"] == "remember"
    ok = client.post(f"/api/ai-assistant/suggestions/{sa['id']}/decide", json={"decision": "accept", "note": "doğru"}); assert ok.status_code == 200 and ok.json()["status"] == "accepted"
    cur = client.get("/api/question-bank", params={"course_id": course["id"]}).json()
    assert next(x for x in cur if x["id"] == qa["id"])["bloom_level"] == "analyze"
    vers = client.get(f"/api/question-bank/{qa['id']}/versions").json()
    assert [v["version_no"] for v in vers["versions"]] == [2, 1] and vers["versions"][1]["source"] == "ai-suggestion"  # eski sürüm saklandı
    # ikinci karar reddedilir; reddedilen öneri veriyi değiştirmez
    assert client.post(f"/api/ai-assistant/suggestions/{sa['id']}/decide", json={"decision": "reject"}).status_code == 409
    sb = next(x for x in items if "tasarlayınız" in x["question_text"])
    assert client.post(f"/api/ai-assistant/suggestions/{sb['id']}/decide", json={"decision": "reject", "note": "gerek yok"}).json()["status"] == "rejected"
    assert next(x for x in client.get("/api/question-bank", params={"course_id": course["id"]}).json() if x["id"] == qb["id"])["bloom_level"] == "remember"
    assert client.post("/api/ai-assistant/bloom/scan", params={"course_id": course["id"]}).json()["created"] == 0  # reddedilen yeniden önerilmez


def test_outcome_mapping_suggestion_applies_codes_only_after_accept():
    program, course, exam, q, ws, hdr = _setup()
    lo = client.get(f"/api/courses/{course['id']}/outcomes").json()["learning_outcomes"][0]
    from app.db import SessionLocal
    from app import models as m
    with SessionLocal() as db:
        x = db.get(m.LearningOutcome, lo["id"]); x.description = "Koşul ve döngülerle algoritma geliştirir"; db.commit()
    qb = _bank(course, "Döngüler kullanarak bir algoritma geliştiriniz.")
    sc = client.post("/api/ai-assistant/outcomes/scan", params={"course_id": course["id"]}).json()
    assert sc["created"] >= 1
    sug = next(x for x in client.get("/api/ai-assistant/suggestions", params={"kind": "outcomes", "course_id": course["id"]}).json()["items"] if "algoritma" in x["question_text"])
    assert lo["code"] in sug["proposed"]["codes"] and sug["current"]["outcomes"] == []
    assert client.post(f"/api/ai-assistant/suggestions/{sug['id']}/decide", json={"decision": "accept"}).status_code == 200
    got = next(x for x in client.get("/api/question-bank", params={"course_id": course["id"]}).json() if x["id"] == qb["id"])
    assert lo["code"] in (got.get("learning_outcome_codes") or [got.get("learning_outcome_code")])


def test_exam_anomaly_pairs_are_signals_with_disclaimer_and_scoped():
    program, course, exam, q, ws, hdr = _setup()
    eid = exam["id"]
    for n in range(2, 9):
        _post(f"/api/exams/{eid}/questions", {"order_no": n, "question_type": "mcq", "text": f"S{n}", "points": 1, "correct_answer": "B", "choices": {"A": "a", "B": "b", "C": "c"}, "learning_outcome_code": "Ö1"})
    client.patch(f"/api/exams/{eid}/questions/{q['id']}", json={"points": 93})
    qs = client.get(f"/api/exams/{eid}").json()["questions"]
    client.post(f"/api/exams/{eid}/status", json={"status": "ready"}); client.post(f"/api/exams/{eid}/status", json={"status": "grading"})
    studs = client.get(f"/api/exams/{eid}/students").json()
    for i, es in enumerate(studs):
        _post(f"/api/exams/{eid}/students/{es['id']}/responses", {"responses": [{"question_id": x["id"], "answer_text": "A"} for x in qs]})  # ikisi de hep aynı yanlış
    r = client.get(f"/api/exams/{eid}/anomalies").json()
    assert r["students"] == 2 and len(r["pairs"]) == 1 and r["pairs"][0]["identical_wrong"] >= 5 and "suçlama değildir" in r["disclaimer"]


def test_bloom_rules_avoid_known_false_positives():
    from app.services.ai_assist import suggest_bloom
    # isim/pasif biçimler (liste, yazılım, sayı, kullanılır) yanlış düzey üretmemeli
    assert suggest_bloom("Bir istisnayı yakalamak için hangi yapı kullanılır?")[0] is None
    assert suggest_bloom("Sayılar kümesinde hangisi asaldır?")[0] is None
    assert suggest_bloom("Yazılım geliştirme modeli nedir?")[0] == "remember"
    assert suggest_bloom("Liste sonuna eleman ekleyen metot hangisidir?")[0] == "remember"
    assert suggest_bloom("Which list is sorted?")[0] is None
    # emir kipi doğru düzeyi verir
    assert suggest_bloom("Algoritmanın karmaşıklığını hesaplayınız.")[0] == "apply"
    assert suggest_bloom("İki yöntemi karşılaştırın ve analiz ediniz.")[0] == "analyze"
    assert suggest_bloom("Yeni bir arayüz tasarlayınız.")[0] == "create"
