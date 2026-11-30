# Çok kurumlu (multi-organization) çalışma — kapsam, güvenceler ve sınırlar

Amaç: aynı DOU Assess kurulumunda birden fazla üniversite/kurumun akademik verisini **birbirinden ayırmak**.
Mevcut tek-kurumlu kurulumlar **değişmeden** çalışır: `organization_id = NULL` olan her kayıt "varsayılan kurum"a (platformu işleten kurum) aittir.

## Model
- `organizations(id, code, name, is_active)`; `app_users.organization_id` ve `programs.organization_id` (NULL = varsayılan kurum).
- **Program**, tüm akademik verinin kökü: ders, öğrenci, sınav, soru, çıktı, kanıt, akreditasyon başvurusu programa bağlıdır; bu yüzden izolasyon program üzerinden sağlanır (115 tabloya tek tek `tenant_id` eklenmedi).
- Yetki katmanı (`authz.py`): `can_access_program/course/exam`, `require_student_access`, `visible_program_id_select`, `visible_course_id_select` **her rolde (admin dâhil)** kurum eşleşmesini ilk koşul olarak ister.

## Yönetim (platform = varsayılan kurum yöneticisi)
```bash
# kurum oluştur
curl -X POST $BASE/api/organizations -H 'Content-Type: application/json' -d '{"code":"UNI-B","name":"B Üniversitesi"}'
# kurumun ilk yöneticisini oluştur (yalnız kendi kurumunun verisini yönetir)
curl -X POST $BASE/api/organizations/2/admins -H 'Content-Type: application/json' -d '{"email":"admin@uni-b.edu","display_name":"B Yöneticisi"}'
# pasifleştir / yeniden etkinleştir (pasif kurum tüm API'den 403 alır)
curl -X PATCH $BASE/api/organizations/2 -H 'Content-Type: application/json' -d '{"is_active":false}'
```
(Gerçek ortamda çağrılar yönetici oturumuyla yapılır.) Kurum yöneticileri kendi kurumlarında kullanıcı/rol yönetir; başka kurumun kullanıcısını göremez, değiştiremez (404).

## Doğrulanan güvenceler (otomatik testler: `tests/test_694_multi_org.py`)
1. **Sızıntı dedektörü:** iki kurumda veri varken, parametresiz **tüm GET uçları** (≈70) her iki yönde çağrılır; bir kurumun yanıtı diğer kurumun işaretini içeremez.
2. Kimlikle erişim: başka kurumun ders/sınav/öğrenci kimliğine okuma ve **yazma** (ders/öğrenci/sınav oluşturma) 403/404.
3. Excel içe aktarma: program kurumu çağıranın kurumuna yazılır; başka kurumun program koduyla içe aktarma reddedilir, veri değişmez.
4. Kullanıcı listesi/güncelleme/rol atama kuruma özgüdür; denetim kaydı eylemi yapan kullanıcının kurumuna göre süzülür.
5. Platform düzeyi uçlar (`/api/security/`, `/api/system/`, `/api/integrations/`, `/api/operations/`, `/api/pilot/`, `/api/institution-settings`, `/api/feedback`, `/api/organizations`, `/api/archive/`, `/api/privacy/`, `/api/production-acceptance`, `/api/ai-scoring/`) kurum yöneticilerine **kapalıdır** (403).

## Bilinen sınırlar (dürüst liste)
- **Program kodu ve öğrenci numarası küresel benzersizdir.** İki kurumun aynı program kodu/öğrenci numarasını kullanması şimdilik 409 verir (veri karışmaz ama çakışır). Kurum öneki önerilir (örn. `UNIB-BP`). Kuruma özgü benzersizlik ayrı bir şema değişikliği gerektirir.
- **Paylaşılan kataloglar:** akademik dönem/birim listeleri ve akreditasyon çerçeveleri (MÜDEK/MEDEK/YÖKAK profilleri) kurumlar arasında ortak ve salt okunur kabul edilir.
- **Kurum ayarları (`institution-settings`), OBS/Proliz bağlantısı, e-posta/SMTP ayarları platform düzeyindedir**; ikinci kurum için ayrı OBS bağlantısı bu sürümde yoktur (OBS girişi ve connector'lar varsayılan kuruma yazar).
- Veri tabanı düzeyinde satır güvenliği (PostgreSQL RLS) yoktur; izolasyon uygulama katmanındadır. Yeni bir uç eklenirse sızıntı dedektörü testi onu da kapsar (parametresiz GET ise); parametreli uçlar için yetki fonksiyonlarını (`require_*_access`, `visible_*`) kullanın.
- Arama/yedek/geri yükleme platform düzeyindedir (tek veritabanı); kurum bazlı yedek ve dışa verme yoktur.
- Bu bir **sızma testi değildir**; ticari kullanım öncesi bağımsız güvenlik testi önerilir (`docs/commercial/GUVENLIK-TESTI-PLANI.md`).
