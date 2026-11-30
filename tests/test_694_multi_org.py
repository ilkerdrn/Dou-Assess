import re
import uuid

from tests.test_674_evaluator_room import client, _setup, _post  # noqa
from app.main import app


def _flat(routes, prefix=""):
    for r in routes:
        if type(r).__name__ == "_IncludedRouter":
            yield from _flat(r.original_router.routes, prefix + (getattr(r.include_context, "prefix", "") or ""))
        else:
            yield prefix, r


def _param_less_get_paths():
    return sorted({p + r.path for p, r in _flat(app.routes) if getattr(r, "methods", None) and "GET" in r.methods and "{" not in (p + r.path)
                   and (p + r.path).startswith("/api") and "export" not in r.path and ".xlsx" not in r.path and ".docx" not in r.path and "/public/" not in (p + r.path)})


def _org_b():
    tag = uuid.uuid4().hex[:6]
    r = client.post("/api/organizations", json={"code": f"ORGB{tag}", "name": f"Kurum B {tag}"}); assert r.status_code == 201, r.text
    org = r.json()
    a = client.post(f"/api/organizations/{org['id']}/admins", json={"email": f"admin-b-{tag}@kurum-b.edu", "display_name": "B Yöneticisi"}); assert a.status_code == 201, a.text
    return tag, org, {"X-DOU-Pilot-User": a.json()["email"]}


def test_organization_isolation_no_cross_org_leak_across_all_listing_routes():
    program_a, course_a, exam_a, q_a, ws, hdr = _setup()
    marker_a = program_a["code"]
    tag, org, hb = _org_b()
    marker_b = f"ZZB{tag.upper()}"
    # B kendi akademik verisini oluşturur
    pb = client.post("/api/programs", headers=hb, json={"code": marker_b, "name": f"B Programı {marker_b}", "faculty": "B Fakültesi", "department": "B Bölümü"}); assert pb.status_code == 201, pb.text
    cb = client.post("/api/courses", headers=hb, json={"program_id": pb.json()["id"], "code": f"{marker_b}-101", "name": "B Dersi", "academic_year": "2026-2027", "term": "Güz", "instructor_email": f"hoca@{marker_b.lower()}.edu", "instructor_name": "B Hoca"})
    assert cb.status_code == 201, cb.text
    sb = client.post("/api/students", headers=hb, json={"program_id": pb.json()["id"], "student_no": f"{marker_b}01", "full_name": f"Öğrenci {marker_b}", "class_name": "1"}); assert sb.status_code == 201, sb.text
    # her kurum yalnız kendi programını listeler
    la = [x["code"] for x in client.get("/api/programs").json()]; lb = [x["code"] for x in client.get("/api/programs", headers=hb).json()]
    assert marker_a in la and marker_b not in la
    assert marker_b in lb and marker_a not in lb and len(lb) == 1
    # Sızıntı taraması: parametresiz TÜM GET uçları iki yönde de diğer kurumun işaretini içermemeli
    leaks = []
    for path in _param_less_get_paths():
        for hdrs, other in ((None, marker_b), (hb, marker_a)):
            r = client.get(path, headers=hdrs) if hdrs else client.get(path)
            assert r.status_code < 500 or r.status_code == 503, (path, r.status_code)
            if other in r.text: leaks.append(f"{'A' if hdrs is None else 'B'} -> {path} kurum {other} verisini döndürdü")
    assert not leaks, "\n".join(leaks)


def test_cross_org_access_by_id_and_platform_only_endpoints_are_blocked():
    program_a, course_a, exam_a, q_a, ws, hdr = _setup()
    tag, org, hb = _org_b()
    for path in (f"/api/courses/{course_a['id']}/outcomes", f"/api/exams/{exam_a['id']}/students", f"/api/exams/{exam_a['id']}/analytics", f"/api/exams/{exam_a['id']}/readiness"):
        assert client.get(path, headers=hb).status_code in (403, 404), path
    # B, A'nın programı altında ders/öğrenci/sınav oluşturamaz
    assert client.post("/api/courses", headers=hb, json={"program_id": program_a["id"], "code": "X-1", "name": "x", "academic_year": "2026-2027", "term": "Güz"}).status_code in (403, 404)
    assert client.post("/api/students", headers=hb, json={"program_id": program_a["id"], "student_no": "XB1", "full_name": "x", "class_name": "1"}).status_code in (403, 404)
    assert client.post("/api/exams", headers=hb, json={"course_id": course_a["id"], "title": "x", "exam_type": "Vize", "exam_date": "2026-11-01", "duration_minutes": 50, "instructions": "", "sync_students": False}).status_code in (403, 404)
    # kullanıcı yönetimi kuruma özgü
    users_b = [u["email"] for u in client.get("/api/users", headers=hb).json()]
    assert users_b == [hb["X-DOU-Pilot-User"]]
    assert all(hb["X-DOU-Pilot-User"] not in u["email"] for u in client.get("/api/users").json())
    uid_a = client.get("/api/users").json()[0]["id"]
    assert client.patch(f"/api/users/{uid_a}", headers=hb, json={"display_name": "ele geçirildi"}).status_code == 404
    # platform düzeyi uçlar kurum yöneticisine kapalı
    for path in ("/api/security/events", "/api/organizations", "/api/integrations/sync-runs", "/api/institution-settings", "/api/pilot/status"):
        assert client.get(path, headers=hb).status_code == 403, path
    assert any(o["id"] == org["id"] for o in client.get("/api/organizations").json())  # platform yöneticisi görür
    # denetim kaydı kuruma göre süzülür: B yalnız kendi eylemlerini görür, A'nın verisi yok
    own = client.get("/api/audit-logs", headers=hb)
    assert own.status_code == 200 and program_a["code"] not in own.text
    # pasif kurum erişemez
    assert client.patch(f"/api/organizations/{org['id']}", json={"is_active": False}).status_code == 200
    assert client.get("/api/programs", headers=hb).status_code == 403
    client.patch(f"/api/organizations/{org['id']}", json={"is_active": True})
    assert client.get("/api/programs", headers=hb).status_code == 200


def test_excel_import_creates_programs_in_callers_org_and_cannot_touch_other_org():
    from tests.test_674_evaluator_room import _workbook
    program_a, course_a, exam_a, q_a, ws, hdr = _setup()
    tag, org, hb = _org_b()
    code_b = f"IMP{tag.upper()}"
    r = client.post("/api/import/pilot-workbook", headers=hb, files={"file": ("b.xlsx", _workbook(code_b), "application/octet-stream")})
    assert r.status_code == 200, r.text
    lb = [x["code"] for x in client.get("/api/programs", headers=hb).json()]
    la = [x["code"] for x in client.get("/api/programs").json()]
    assert code_b in lb and code_b not in la  # içe aktarılan program B kurumuna yazıldı
    # B, A'nın program koduyla içe aktarmaya kalkarsa A'nın verisi değişmez (program kod kurumlar arası benzersizdir -> reddedilir)
    before = client.get(f"/api/courses/{course_a['id']}/outcomes").json()
    bad = client.post("/api/import/pilot-workbook", headers=hb, files={"file": ("x.xlsx", _workbook(program_a["code"]), "application/octet-stream")})
    assert bad.status_code >= 400
    assert client.get(f"/api/courses/{course_a['id']}/outcomes").json() == before
    assert program_a["code"] not in [x["code"] for x in client.get("/api/programs", headers=hb).json()]
