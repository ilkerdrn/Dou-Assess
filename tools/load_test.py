"""Basit yük/ölçek testi: büyük sınıf verisi üretir, ana uçları eşzamanlı çağırıp p50/p95 süreleri ölçer.

Kullanım (yerel, ayrı bir veritabanıyla):
  DATABASE_URL=sqlite+pysqlite:////tmp/load.db python tools/load_test.py --students 500 --exams 3 --concurrency 20
Sonuç gerçek sunucu (PostgreSQL) için kesin değildir; göreli yavaşlığı bulmak içindir. --base-url ile çalışan sunucuya karşı da koşturulabilir (veri üretmeden).
"""
from __future__ import annotations

import argparse, os, statistics, sys, time, random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
HDR = {"X-DOU-Pilot-User": "pilot-admin@local"}


def seed(students: int, exams: int, questions: int):
    from app.db import Base, engine, SessionLocal
    from app import models as m
    Base.metadata.create_all(engine)
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app, headers=HDR)
    pr = c.post("/api/programs", json={"code": "LOAD", "name": "Yük Programı", "faculty": "MYO", "department": "Bölüm"}).json()
    co = c.post("/api/courses", json={"program_id": pr["id"], "code": "LOAD101", "name": "Yük Dersi", "academic_year": "2026-2027", "term": "Güz", "instructor_email": "load-admin@local", "instructor_name": "Y"}).json()
    c.post(f"/api/courses/{co['id']}/learning-outcomes", json={"code": "Ö1", "description": "Çıktı", "target_percent": 60})
    exam_ids, qids = [], {}
    for e in range(exams):
        ex = c.post("/api/exams", json={"course_id": co["id"], "title": f"Sınav {e+1}", "exam_type": "Vize", "exam_date": "2026-11-01", "duration_minutes": 50, "instructions": "", "sync_students": False}).json()
        exam_ids.append(ex["id"]); qids[ex["id"]] = []
        for n in range(1, questions + 1):
            q = c.post(f"/api/exams/{ex['id']}/questions", json={"order_no": n, "question_type": "mcq", "text": f"Soru {n}", "points": 100 / questions, "correct_answer": "B",
                       "choices": {"A": "a", "B": "b", "C": "c", "D": "d"}, "learning_outcome_code": "Ö1"}).json()
            qids[ex["id"]].append(q["id"])
    rnd = random.Random(7)
    with SessionLocal() as db:
        studs = [m.Student(program_id=pr["id"], student_no=f"L{i:05d}", full_name=f"Öğrenci {i}", class_name="1") for i in range(students)]
        db.add_all(studs); db.flush()
        db.add_all([m.Enrollment(course_id=co["id"], student_id=s.id) for s in studs]); db.flush()
        for eid in exam_ids:
            ess = [m.ExamStudent(exam_id=eid, student_id=s.id, attendance_status="attended") for s in studs]
            db.add_all(ess); db.flush()
            db.add_all([m.Response(exam_student_id=es.id, question_id=qid, answer_text="B" if rnd.random() < .6 else "A",
                                   awarded_points=0.0, is_correct=False) for es in ess for qid in qids[eid]])
        db.commit()
    return pr["id"], co["id"], exam_ids


def measure(call, n: int, workers: int):
    times, errors = [], 0
    def one(_):
        t = time.perf_counter()
        try:
            r = call()
            ok = r.status_code < 400
        except Exception:
            ok = False
        return time.perf_counter() - t, ok
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for dt, ok in ex.map(one, range(n)):
            times.append(dt); errors += (not ok)
    times.sort()
    return statistics.median(times), times[int(len(times) * .95) - 1], errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--students", type=int, default=500); ap.add_argument("--exams", type=int, default=3)
    ap.add_argument("--questions", type=int, default=20); ap.add_argument("--concurrency", type=int, default=20)
    ap.add_argument("--requests", type=int, default=60)
    ap.add_argument("--base-url", default="", help="Çalışan sunucuya karşı (gerçek HTTP) ölç; veri üretilmez, ilk ders/sınav kullanılır")
    a = ap.parse_args()
    if a.base_url:
        import httpx
        c = httpx.Client(base_url=a.base_url, headers=HDR, timeout=120.0)
        exam_ids = [x["id"] for x in c.get("/api/exams").json()]
        cid = c.get("/api/courses").json()[0]["id"]
        if not exam_ids: sys.exit("Sunucuda sınav yok; önce veri üretin (--base-url olmadan).")
        print(f"gerçek HTTP: {a.base_url}")
    else:
        t0 = time.perf_counter()
        pid, cid, exam_ids = seed(a.students, a.exams, a.questions)
        print(f"veri üretildi: {a.students} öğrenci, {a.exams} sınav × {a.questions} soru, {a.students*a.exams*a.questions} cevap ({time.perf_counter()-t0:.1f} sn)")
        from fastapi.testclient import TestClient
        from app.main import app
        c = TestClient(app, headers=HDR)
    eid = exam_ids[0]
    targets = {
        "GET /api/programs": lambda: c.get("/api/programs"),
        "GET /api/courses": lambda: c.get("/api/courses"),
        "GET /api/students?limit=50": lambda: c.get("/api/students", params={"limit": 50}),
        "GET /api/exams": lambda: c.get("/api/exams"),
        "GET /api/exams/{id}/students": lambda: c.get(f"/api/exams/{eid}/students"),
        "GET /api/exams/{id}/analytics": lambda: c.get(f"/api/exams/{eid}/analytics"),
        "GET /api/courses/{id}/outcomes": lambda: c.get(f"/api/courses/{cid}/outcomes"),
        "GET /api/question-bank": lambda: c.get("/api/question-bank", params={"limit": 50}),
        "GET /api/quality/dashboard": lambda: c.get("/api/quality/dashboard"),
    }
    print(f"{'uç':42s} {'p50':>8s} {'p95':>8s} hata")
    worst = 0.0
    for name, fn in targets.items():
        p50, p95, err = measure(fn, a.requests, a.concurrency)
        worst = max(worst, p95)
        print(f"{name:42s} {p50*1000:7.0f}ms {p95*1000:7.0f}ms {err}")
    print(f"en kötü p95: {worst*1000:.0f} ms")


if __name__ == "__main__":
    main()
