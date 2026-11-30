from pathlib import Path

S = Path(__file__).resolve().parents[1] / "app" / "static"


def test_org_management_ui_wired():
    html = (S / "index.html").read_text(encoding="utf-8")
    js = (S / "app.js").read_text(encoding="utf-8")
    for el in ("orgCard", "orgForm", "orgList", "orgCode", "orgName"):
        assert f'id="{el}"' in html
    assert "loadOrganizations" in js and "/api/organizations" in js


def test_dialogs_and_server_messages_translated():
    i18n = (S / "i18n.js").read_text(encoding="utf-8")
    assert "['confirm','alert','prompt']" in i18n
    html = (S / "index.html").read_text(encoding="utf-8")
    assert "i18n-en-server.js" in html
    server = (S / "i18n-en-server.js").read_text(encoding="utf-8")
    for tr in ("Sınav bulunamadı", "Puanlar kilitli", "Soruyu silmek istediğinize emin misiniz?"):
        assert f'"{tr}"' in server
