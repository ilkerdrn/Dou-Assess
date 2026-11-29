from sqlalchemy import select
from tests.test_674_evaluator_room import client, _setup  # noqa
from app.db import SessionLocal
from app import models as m


def test_wizard_preview_then_start_creates_application_milestones_and_evidence_tasks():
    program, course, exam, q, ws, hdr = _setup()
    fw = next(x for x in client.get("/api/quality360/frameworks").json() if x["framework_family"] == "MÜDEK" and x["version"] == "3.1")
    params = {"program_id": program["id"], "framework_profile_id": fw["id"], "academic_year": "2026-2027", "application_type": "general"}
    before = len(client.get(f"/api/compliance/programs/{program['id']}/applications").json())  # _setup zaten bir başvuru açar
    pv = client.get("/api/compliance/wizard/preview", params=params)
    assert pv.status_code == 200, pv.text
    p = pv.json()
    assert p["framework"]["family"] == "MÜDEK" and p["program"]["id"] == program["id"] and "readiness_percent" in p and isinstance(p["gaps"], list)
    assert set(p["suggested_dates"]) == {"self_evaluation_due", "correction_due", "visit_date"}
    # önizleme kayıt oluşturmaz
    assert len(client.get(f"/api/compliance/programs/{program['id']}/applications").json()) == before
    assert p["duplicate_warning"] is True and p["existing_applications"]  # aynı program+çerçeve+yıl için etkin başvuru var
    body = {**{k: v for k, v in params.items()}, "owner": "kalite@dogus.edu.tr", "evidence_owner": "kanit@dogus.edu.tr", "evaluation_mode": "site_visit",
            "self_evaluation_due": p["suggested_dates"]["self_evaluation_due"], "correction_due": p["suggested_dates"]["correction_due"], "visit_date": p["suggested_dates"]["visit_date"], "max_tasks": 5}
    dup = client.post("/api/compliance/wizard/start", json=body)  # _setup aynı kombinasyonu açtı -> açık Türkçe 409
    assert dup.status_code == 409 and "zaten var" in dup.text
    body["academic_year"] = "2027-2028"; params["academic_year"] = "2027-2028"
    r = client.post("/api/compliance/wizard/start", json=body)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["application"]["program_id"] == program["id"] and out["milestones"] == 3 and 0 <= out["evidence_tasks"] <= 5
    assert out["next_steps"]
    apps = client.get(f"/api/compliance/programs/{program['id']}/applications").json()
    assert len(apps) == before + 1 and apps[0]["id"] == out["application"]["id"] and apps[0]["stage"] == "preparation"
    with SessionLocal() as db:
        evs = db.scalars(select(m.QualityCalendarEvent).where(m.QualityCalendarEvent.related_entity_id == out["application"]["id"])).all()
        assert len(evs) == out["milestones"] + out["evidence_tasks"]
        assert any(e.title == "Öz değerlendirme raporu teslimi" and e.owner == "kalite@dogus.edu.tr" for e in evs)
        assert all(e.owner == "kanit@dogus.edu.tr" for e in evs if e.title.startswith("Kanıt topla"))
