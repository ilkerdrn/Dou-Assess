import re
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
APP = (STATIC / "app.js").read_text(encoding="utf-8")
EN_SRC = (STATIC / "i18n-en.js").read_text(encoding="utf-8")


def _en_keys() -> set[str]:
    body = EN_SRC[EN_SRC.index("const en={"):EN_SRC.index("const patterns=")]
    keys = set()
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"\s*:\s*"((?:[^"\\]|\\.)*)"', body):
        keys.add(re.sub(r"\s+", " ", m.group(1).encode().decode("unicode_escape", "ignore") if "\\u" in m.group(1) else m.group(1)).strip())
    return keys


def test_navigation_and_page_titles_are_fully_translated():
    keys = _en_keys()
    missing = []
    for m in re.finditer(r'data-page="[a-z0-9]+"[^>]*>.*?<b>([^<]+)</b><small>([^<]*)</small>', INDEX):
        missing += [t for t in (m.group(1), m.group(2)) if t.strip() and t.strip() not in keys]
    for m in re.finditer(r'class="nav-group-toggle"[^>]*><span><b>([^<]+)</b><small>([^<]*)</small>', INDEX):
        missing += [t for t in (m.group(1), m.group(2)) if t.strip() and t.strip() not in keys]
    for m in re.finditer(r"^\s+([a-z0-9]+):\['([^']+)','([^']+)'(?:,'([^']+)')?", APP, re.M):
        missing += [t for t in m.groups()[1:] if t and t not in keys]
    assert not missing, "Çevirisi eksik menü/başlık metinleri (i18n-en.js'e ekleyin):\n" + "\n".join(sorted(set(missing)))


def test_login_screen_texts_translated_and_switch_present():
    keys = _en_keys()
    login = INDEX[INDEX.index('<div id="loginGate"'):INDEX.index('<aside')]
    login = login[login.index('>') + 1:]

    class P(HTMLParser):
        def __init__(s): super().__init__(); s.t = []; s.skip = 0
        def handle_starttag(s, tag, a):
            if tag in ("script", "style"): s.skip += 1
        def handle_endtag(s, tag):
            if tag in ("script", "style"): s.skip -= 1
        def handle_data(s, d):
            d = re.sub(r"\s+", " ", d).strip()
            if not s.skip and len(d) >= 3 and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{3}", d): s.t.append(d)
    p = P(); p.feed(login)
    ignore = {"MEDEK", "TURAK", "MÜDEK", "YÖKAK", "DOU Assess", "EN", "OBS", "Microsoft"}
    missing = [t for t in p.t if t not in keys and t not in ignore and not re.fullmatch(r"[A-Z0-9 .&·/-]+", t)]
    assert not missing, missing
    assert "data-lang-switch" in INDEX and INDEX.index("/i18n.js") < INDEX.index("/runtime-core.js")


def test_engine_falls_back_to_turkish_and_has_no_duplicate_keys():
    body = EN_SRC[EN_SRC.index("const en={"):EN_SRC.index("const patterns=")]
    raw = [re.sub(r"\s+", " ", m.group(1)).strip() for m in re.finditer(r'"((?:[^"\\]|\\.)*)"\s*:\s*"', body)]
    dup = {k for k in raw if raw.count(k) > 1}
    assert not dup, dup
    engine = (STATIC / "i18n.js").read_text(encoding="utf-8")
    assert "localStorage" in engine and "MutationObserver" in engine and "origText" in engine  # geri dönülebilir çeviri
