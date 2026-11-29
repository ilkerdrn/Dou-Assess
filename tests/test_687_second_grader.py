import uuid
from tests.test_674_evaluator_room import client, _setup, _post, _mkuser  # noqa


def test_second_grader_blind_scores_agreement_and_adjudication():
    program, course, exam, q, ws, hdr = _setup()
    eid = exam["id"]
    client.patch(f"/api/exams/{eid}/questions/{q['id']}", json={"points": 60})
    qc = _post(f"/api/exams/{eid}/questions", {"order_no": 2, "question_type": "classic", "text": "Açıklayınız", "points": 40, "learning_outcome_code": "Ö1",
               "expected_answer": "x", "rubric": {"criteria": [{"id": "a", "label": "Doğruluk", "max_points": 20, "outcome_codes": ["Ö1"]}, {"id": "b", "label": "Anlatım", "max_points": 20, "outcome_codes": ["Ö1"]}]}})
    client.post(f"/api/exams/{eid}/status", json={"status": "ready"}); client.post(f"/api/exams/{eid}/status", json={"status": "grading"})
    studs = client.get(f"/api/exams/{eid}/students").json()
    firsts = [{"a": 18, "b": 18}, {"a": 5, "b": 5}]
    for es, sc in zip(studs, firsts):
        _post(f"/api/exams/{eid}/students/{es['id']}/responses", {"responses": [{"question_id": q["id"], "answer_text": "B"}, {"question_id": qc["id"], "answer_text": "cevap", "rubric_scores": sc}]})
    base = f"/api/exams/{eid}/questions/{qc['id']}"
    # birinci puanlayıcı kendi cevabını ikinci kez puanlayamaz: listede görünmez, kaydı reddedilir
    assert client.get(base + "/second-grid").json()["rows"] == []
    # ikinci puanlayıcı: ayrı kullanıcı
    tag = uuid.uuid4().hex[:6]; second = f"ikinci-{tag}@dogus.edu.tr"
    _mkuser(second, "İkinci Puanlayıcı", "admin")
    h2 = {"X-DOU-Pilot-User": second}
    g = client.get(base + "/second-grid", headers=h2).json()
    assert len(g["rows"]) == 2 and all(not r["entered"] and not r["rubric_scores"] for r in g["rows"])  # birincinin puanı görünmez
    assert "awarded" not in str(g["rows"])
    rid = {r["student_no"]: r["response_id"] for r in g["rows"]}
    nos = sorted(rid)
    # eksik kriter -> 422; geçerli kayıt
    bad = client.post(base + "/second-scores", headers=h2, json={"rows": [{"response_id": g["rows"][0]["response_id"], "rubric_scores": {"a": 10}}]}); assert bad.status_code == 422
    ok = client.post(base + "/second-scores", headers=h2, json={"rows": [{"response_id": rid[nos[0]], "rubric_scores": {"a": 17, "b": 18}}, {"response_id": rid[nos[1]], "rubric_scores": {"a": 18, "b": 17}}]})
    assert ok.status_code == 200 and ok.json()["saved"] == 2
    own = client.post(base + "/second-scores", json={"rows": [{"response_id": rid[nos[0]], "rubric_scores": {"a": 1, "b": 1}}]}); assert own.status_code == 422
    ag = client.get(base + "/grader-agreement").json()
    assert ag["pairs"] == 2 and ag["agreement_percent"] == 50.0  # 36 vs 35 uyumlu, 10 vs 35 uyuşmazlık
    assert len(ag["disagreements"]) == 1 and ag["disagreements"][0]["diff"] == 25.0
    # hakem kararı asıl puanı günceller, puan geçmişine "adjudication" yazılır ve uyuşmazlık kapanır
    dis_no = ag["disagreements"][0]["student_no"]
    student_id = next(x["id"] for x in studs if x["student_no"] == dis_no)
    res = client.post(base + "/second-scores/resolve", json={"student_id": student_id, "rubric_scores": {"a": 17, "b": 17}, "note": "Hakem"})
    assert res.status_code == 200 and res.json()["awarded_points"] == 34.0
    ag2 = client.get(base + "/grader-agreement").json()
    assert ag2["disagreements"] == [] and ag2["agreement_percent"] == 100.0
    hist = client.get(f"/api/exams/{eid}/students/{student_id}/grade-history").json()
    assert any(h["source"] == "adjudication" and h["new_awarded_points"] == 34.0 for h in hist)
    # kilit sonrası değişiklik yok
    client.post(f"/api/exams/{eid}/grade-lock", json={"note": "ok"})
    assert client.post(base + "/second-scores", headers=h2, json={"rows": [{"response_id": rid[nos[0]], "rubric_scores": {"a": 1, "b": 1}}]}).status_code == 409
