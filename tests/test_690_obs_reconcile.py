import uuid
from dataclasses import replace

from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app
from app import main as main_module
from app.services import obs_proliz

Base.metadata.create_all(engine)
client = TestClient(app)


def _fake_proliz(monkeypatch, sicil, email, roster_nos, tag="x"):
    monkeypatch.setattr(main_module, "settings", replace(main_module.settings, obs_proliz_enabled=True))
    monkeypatch.setattr(obs_proliz, "check_akademik_user", lambda u, p: {"SonucDurum": "true"})
    monkeypatch.setattr(obs_proliz, "fetch_akademisyen", lambda tck=None: [{"TCK": "55555555555", "SICIL_NO": sicil, "AD": "Ece", "SOYAD": "Kara", "EPOSTA": email}])
    monkeypatch.setattr(obs_proliz, "fetch_akademik_donem", lambda: [{"ID": "20991", "AD": "2099-2100 Güz"}])
    monkeypatch.setattr(obs_proliz, "fetch_akademisyen_verdigi_ders", lambda tck, donem_id=None: [{"DERS_ID": f"D{tag}", "DERS_KOD": f"REC{tag}", "DERS_AD": "Uzlaştırma Dersi", "PROG_ID": f"P{tag}", "PROG_AD": "Uzlaştırma Programı", "FAKULTE_AD": "MYO", "BOLUM_AD": "Bölüm"}])
    monkeypatch.setattr(obs_proliz, "fetch_akademisyen_verdigi_dersi_alan_ogrenci", lambda tck, donem_id=None, ders_id=None: [{"OGR_NO": n} for n in roster_nos])


def test_reconcile_reports_differences_without_writing(monkeypatch):
    tag = uuid.uuid4().hex[:5]; sicil = f"R{tag}"; email = "pilot-admin@local"
    _fake_proliz(monkeypatch, sicil, email, [f"{tag}1", f"{tag}2", f"{tag}3"], tag)
    # kayıt yokken: ders bizde yok -> uyuşmazlık raporu, hiçbir şey yazılmaz
    before = client.get("/api/courses").json()
    r = client.post("/api/integrations/obs/reconcile", json={"username": sicil}); assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["totals"]["remote_courses"] == 1 and rep["totals"]["courses_missing_local"] == 1 and rep["totals"]["in_sync"] is False
    assert rep["courses"][0]["status"] == "missing_local" and rep["courses"][0]["missing_local"] == [f"{tag}1", f"{tag}2", f"{tag}3"]
    assert client.get("/api/courses").json() == before
    # senkron sonrası uzlaşır; yerelde fazladan kayıt "extra_local" olarak görünür
    from app.services import obs_proliz_sync as sync
    from app.db import SessionLocal
    with SessionLocal() as db:
        prof = sync.resolve_teacher_by_sicil(sicil)
        sync.sync_teacher_courses(db, prof, "20991"); db.commit()
    rep2 = client.post("/api/integrations/obs/reconcile", json={"username": sicil}).json()
    assert rep2["totals"]["in_sync"] is True and rep2["courses"][0]["status"] == "in_sync"
    _fake_proliz(monkeypatch, sicil, email, [f"{tag}1", f"{tag}2", f"{tag}4"], tag)  # kaynak değişti: 9003 çıktı, 9004 geldi
    rep3 = client.post("/api/integrations/obs/reconcile", json={"username": sicil}).json()
    c = rep3["courses"][0]
    assert c["status"] == "differs" and c["missing_local"] == [f"{tag}4"] and c["extra_local"] == [f"{tag}3"]
    assert rep3["totals"]["enrollments_missing_local"] == 1 and rep3["totals"]["enrollments_extra_local"] == 1


def test_reconcile_rejects_other_users_sicil_and_disabled(monkeypatch):
    from tests.test_674_evaluator_room import _mkuser
    tag = uuid.uuid4().hex[:5]; other = f"kalite-{tag}@dogus.edu.tr"
    _mkuser(other, "Kalite", "quality")
    _fake_proliz(monkeypatch, "RX1", "baska.hoca@dogus.edu.tr", ["1"])
    # yönetici olmayan kullanıcı başkasının siciline bakamaz
    assert client.post("/api/integrations/obs/reconcile", headers={"X-DOU-Pilot-User": other}, json={"username": "RX1"}).status_code == 403
    # yönetici bakabilir
    assert client.post("/api/integrations/obs/reconcile", json={"username": "RX1"}).status_code == 200
    # entegrasyon kapalıyken 503
    monkeypatch.setattr(main_module, "settings", replace(main_module.settings, obs_proliz_enabled=False))
    assert client.post("/api/integrations/obs/reconcile", json={"username": "RX1"}).status_code == 503
