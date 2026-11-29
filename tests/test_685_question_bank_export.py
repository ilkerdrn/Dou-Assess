import io
from openpyxl import load_workbook
from tests.test_674_evaluator_room import client, _setup  # noqa


def test_question_bank_export_roundtrips_through_import():
    program, course, exam, q, ws, hdr = _setup()
    r = client.post("/api/question-bank", json={"course_id": course["id"], "question_type": "mcq", "text": "Dışa aktarım sorusu?", "default_points": 5,
                    "correct_answer": "B", "choices": {"A": "bir", "B": "iki", "C": "üç"}, "learning_outcome_code": "Ö1", "topic": "Konu1", "difficulty": "hard", "bloom_level": "apply"})
    assert r.status_code == 201, r.text
    rc = client.post("/api/question-bank", json={"course_id": course["id"], "question_type": "classic", "text": "Açıklayınız", "default_points": 20, "learning_outcome_code": "Ö1",
                    "expected_answer": "Beklenen", "rubric": {"criteria": [{"id": "k1", "label": "Doğruluk", "max_points": 20, "outcome_codes": ["Ö1"]}]}})
    assert rc.status_code == 201, rc.text
    x = client.get("/api/question-bank/export.xlsx", params={"course_id": course["id"]})
    assert x.status_code == 200 and x.headers["content-type"].startswith("application/vnd.openxmlformats")
    ws_ = load_workbook(io.BytesIO(x.content)).active
    header = [c.value for c in ws_[1]]
    assert "Program Kodu" in header and "Soru Metni" in header and "A Şıkkı" in header  # Türkçe başlıklar
    body = [[c.value for c in row] for row in ws_.iter_rows(min_row=2)]
    assert len(body) == 2
    assert any("Çoktan Seçmeli" in str(v) for row in body for v in row) and any("Klasik" in str(v) for row in body for v in row)
    # gidiş-dönüş: aynı dosya içe aktarma doğrulamasından geçer (yinelenen olarak algılanır)
    v = client.post("/api/import/question-bank/validate", files={"file": ("e.xlsx", x.content, "application/octet-stream")})
    assert v.status_code == 200, v.text
    assert v.json()["rows"] == 2 and v.json()["duplicates"] == 2
    # kapsam: başka derse filtre -> boş
    assert client.get("/api/question-bank/export.xlsx", params={"course_id": 999999}).status_code == 200
