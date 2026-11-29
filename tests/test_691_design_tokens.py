import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
TOKENS = (STATIC / "tokens.css").read_text(encoding="utf-8")
STYLES = (STATIC / "styles.css").read_text(encoding="utf-8")
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
BRIDGE = (STATIC / "tokens-bridge.css").read_text(encoding="utf-8")


def _tokens() -> dict[str, str]:
    return dict(re.findall(r"(--[a-z0-9-]+):\s*([^;]+);", TOKENS))


def _lum(h: str) -> float:
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(a: str, b: str) -> float:
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def test_text_tokens_meet_wcag_aa_on_all_surfaces():
    t = _tokens()
    surfaces = [t["--gray-0"], t["--gray-50"], t["--gray-100"]]
    for name in ("--ink-900", "--ink-700", "--ink-600", "--brand-600", "--brand-700", "--success-700", "--warning-700", "--danger-700", "--info-700"):
        for bg in surfaces:
            assert _contrast(t[name], bg) >= 4.5, f"{name} {t[name]} on {bg} = {_contrast(t[name], bg):.2f}"
    # anlam renkleri kendi açık zeminlerinde de okunur
    for fg, bg in (("--success-700", "--success-50"), ("--warning-700", "--warning-50"), ("--danger-700", "--danger-50"), ("--info-700", "--info-50"), ("--brand-700", "--brand-50")):
        assert _contrast(t[fg], t[bg]) >= 4.5, (fg, bg)
    # beyaz metin marka düğmesi üzerinde
    assert _contrast(t["--gray-0"], t["--brand-600"]) >= 4.5


def test_scale_tokens_are_complete_and_ordered():
    t = _tokens()
    fs = [int(t[f"--fs-{n}"][:-2]) for n in (12, 14, 16, 18, 20, 24, 30)]
    assert fs == sorted(fs) and fs[0] == 12
    assert all(int(t[k][:-2]) % 4 == 0 for k in t if k.startswith("--sp-"))
    assert {"--r-sm", "--r-md", "--r-lg", "--r-pill", "--sh-1", "--sh-2", "--sh-3", "--focus-ring"} <= set(t)


def test_legacy_variables_bridge_to_tokens_and_tokens_load_first():
    assert INDEX.index("/tokens.css") < INDEX.index("/styles.css") < INDEX.index("/tokens-bridge.css")  # köprü en sonda
    bridge = BRIDGE
    for legacy, token in (("--muted", "--ink-600"), ("--ok", "--success-700"), ("--line", "--gray-200"), ("--red", "--brand-600")):
        assert f"{legacy}:var({token})" in bridge
    # düşük kontrastlı --muted/--ok sabit renk tanımları geri gelmesin
    for m in re.finditer(r"--muted:\s*(#[0-9a-fA-F]{6})", STYLES):
        assert _contrast(m.group(1), "#f4f6f8") >= 4.5, m.group(0)
    for m in re.finditer(r"--ok:\s*(#[0-9a-fA-F]{6})", STYLES):
        assert _contrast(m.group(1), "#ffffff") >= 4.5, m.group(0)
