# Yük / ölçek testi

Araç: `tools/load_test.py` (500 öğrenci × 3 sınav × 20 soru = 30.000 cevap üretir; ana uçları eşzamanlı çağırıp p50/p95 ölçer).

```bash
# yerel, ayrı veritabanıyla (veri üretir)
DATABASE_URL=sqlite+pysqlite:////tmp/load.db AUTH_REQUIRED=false APP_ENV=pilot RATE_LIMIT_ENABLED=false \
  python tools/load_test.py --students 500 --exams 3 --concurrency 10 --requests 40
# çalışan sunucuya karşı (gerçek HTTP; mevcut ilk ders/sınavı kullanır)
python tools/load_test.py --base-url http://127.0.0.1:8080 --concurrency 10 --requests 40
```

## Sonuç (2026-11-29, yerel, SQLite, tek uvicorn süreci, 10 eşzamanlı istek)

| Uç | Önce p95 | Sonra p95 |
|---|---|---|
| `GET /api/exams/{id}/analytics` | **20.852 ms** | **415 ms** |
| `GET /api/exams/{id}/students` (500 öğrenci) | 1.712 ms | 1.742 ms |
| `GET /api/quality/dashboard` | 468 ms | 591 ms |
| Diğer listeler (programs, courses, exams, students, outcomes, question-bank) | < 240 ms | < 175 ms |

Hedef: p95 < 2 sn (hepsi karşılandı).

**Yapılan iyileştirme:** `exam_analytics` (a) öğrenci ilişkisini toplu yükler (500 ayrı sorgu yerine 1), (b) sonucu veri değişmedikçe 120 sn önbellekte tutar (imza: cevap sayısı/toplam puan/son düzenleme, katılım, soru ve eşik sürümü), (c) aynı sınav için eşzamanlı istekler tek hesaplamayı bekler.
Önbellek süreç içidir; birden fazla API süreci varsa her süreç kendi önbelleğini tutar (doğruluk etkilenmez, yalnızca ilk hesaplama süreç başına yapılır).

## Sınırlar (dürüstlük notu)
- SQLite ve geliştirme makinesi; **PostgreSQL ve sunucu donanımında sayılar farklıdır**. Sunucuda `--base-url` ile tekrar ölçün.
- 10 eşzamanlı istek; gerçek sınıf (50+ eşzamanlı kullanıcı) ve çok süreçli dağıtım ölçülmedi.
- `GET /api/exams/{id}/students` 500 satır için ~150 ms CPU harcar; eşzamanlılıkta sıralanır. Sayfalama gerekirse sonraki iş.
