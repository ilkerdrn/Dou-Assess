"""Yerel, kural/istatistik tabanlı akıllı öneriler. Dış servise HİÇBİR veri gitmez.

İlke: bu modül yalnızca ÖNERİ üretir; kesin karar insanındır (AiSuggestion.status).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from itertools import combinations

from .answer_groups import tokens as _tokens

_TR = str.maketrans("ığüşöçİĞÜŞÖÇ", "igusocIGUSOC")

# Bloom düzeyi -> eylem ifadeleri. Türkçe kökler yalnızca EMİR KİPİ ekleriyle (açıklayınız, hesaplayın…) eşleşir; "yazılım", "sayı", "liste" gibi
# isimlerle karışmaz. İngilizce fiiller tam sözcük (+s/es/ed/ing). Çok sözcüklü ifadeler alt dize olarak aranır.
BLOOM_VERBS: dict[str, list[str]] = {
    "remember": ["tanimla", "listele", "hatirla", "adlandir", "belirt", "say", "eslestir", "define", "recall", "identify", "hangisidir", "nedir", "kimdir", "kactir", "hangisi dogrudur"],
    "understand": ["acikla", "ozetle", "yorumla", "ornekle", "tanit", "tartis", "anlat", "ifade et", "explain", "summarize", "interpret", "describe", "paraphrase", "classify"],
    "apply": ["uygula", "coz", "hesapla", "kullan", "goster", "gerceklestir", "kodla", "ciz", "sonucunu bul", "apply", "solve", "calculate", "demonstrate", "implement", "compute", "kullanarak"],
    "analyze": ["karsilastir", "incele", "ayirt et", "analiz et", "analiz edin", "analiz ediniz", "cozumle", "compare", "analyze", "differentiate", "examine"],
    "evaluate": ["degerlendir", "elestir", "savun", "yargila", "gerekcelendir", "onceliklendir", "karar ver", "evaluate", "critique", "justify", "defend", "assess"],
    "create": ["tasarla", "gelistir", "olustur", "oner", "planla", "uret", "kurgula", "yeniden yaz", "develop", "create", "propose", "construct", "formulate", "compose"],
}
_EN_STEMS = {"define", "recall", "identify", "explain", "summarize", "interpret", "describe", "paraphrase", "classify", "apply", "solve", "calculate", "demonstrate", "implement", "compute",
             "compare", "analyze", "differentiate", "examine", "evaluate", "critique", "justify", "defend", "assess", "develop", "create", "propose", "construct", "formulate", "compose"}
_WHOLE = {"hangisidir", "nedir", "kimdir", "kactir", "kullanarak"}
_IMPERATIVE = ("yiniz", "iniz", "unuz", "yunuz", "yin", "in", "un", "yun")
BLOOM_ORDER = ["remember", "understand", "apply", "analyze", "evaluate", "create"]
BLOOM_TR = {"remember": "Hatırlama", "understand": "Anlama", "apply": "Uygulama", "analyze": "Analiz", "evaluate": "Değerlendirme", "create": "Yaratma"}


def _fold(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").translate(_TR).lower())


def _matches(stem: str, words: list[str], folded: str) -> bool:
    if " " in stem:
        return stem in folded
    if stem in _EN_STEMS:
        base = stem[:-1] if stem.endswith("e") else stem
        return any(re.fullmatch(rf"{re.escape(stem)}(s|d)?|{re.escape(base)}(es|ed|ing)", w) for w in words)
    if stem in _WHOLE:
        return stem in words
    # Türkçe: kök + emir kipi eki (ör. acikla+yiniz, hesapla+yin, coz+unuz); isim/pasif biçimler (kullanilir, liste) eşleşmez
    return any(w.startswith(stem) and w[len(stem):] in _IMPERATIVE for w in words)


def suggest_bloom(text: str) -> tuple[str | None, float, list[str]]:
    """(düzey, güven 0-1, eşleşen ifadeler). Eşleşme yoksa (None, 0, [])."""
    t = _fold(text)
    words = re.findall(r"[a-z0-9]+", t)
    hits: dict[str, list[str]] = defaultdict(list)
    for level, stems in BLOOM_VERBS.items():
        for stem in stems:
            if _matches(stem, words, t):
                hits[level].append(stem)
    if not hits:
        return None, 0.0, []
    # en yüksek bilişsel düzey kazanır; güven = o düzeyin eşleşme gücü ve belirsizlik cezası
    level = max(hits, key=lambda k: (BLOOM_ORDER.index(k), len(hits[k])))
    strength = min(1.0, 0.55 + 0.15 * len(hits[level]))
    competing = [k for k in hits if k != level]
    if competing:
        strength -= 0.1 * min(2, len(competing))
    return level, round(max(0.3, min(strength, 0.95)), 2), sorted(set(hits[level]))[:4]


def suggest_outcomes(question_text: str, outcomes: list[dict], top: int = 2, threshold: float = 0.18) -> list[dict]:
    """Soru metni ile ders öğrenme çıktıları açıklamaları arasındaki sözcük örtüşmesi (TF-IDF kosinüs). outcomes: [{id, code, description}]."""
    import math
    docs = {o["id"]: Counter(_tokens(o["description"])) for o in outcomes}
    q = Counter(_tokens(question_text))
    if not q or not any(docs.values()): return []
    df = Counter(); [df.update(d.keys()) for d in docs.values()]
    n = len(docs) + 1
    idf = lambda w: math.log((1 + n) / (1 + df.get(w, 0))) + 1.0
    def vec(c): 
        v = {w: k * idf(w) for w, k in c.items()}; norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / norm for w, x in v.items()}
    qv = vec(q); scored = []
    for o in outcomes:
        dv = vec(docs[o["id"]]); s = sum(x * dv.get(w, 0.0) for w, x in qv.items())
        shared = sorted(set(q) & set(docs[o["id"]]))
        if s >= threshold and shared: scored.append({"id": o["id"], "code": o["code"], "score": round(s, 3), "shared_terms": shared[:6]})
    scored.sort(key=lambda x: -x["score"])
    return scored[:top]


def answer_pattern_anomalies(answers: dict[int, dict[int, str]], correct: dict[int, str], min_identical_wrong: int = 5, top: int = 20) -> list[dict]:
    """Aynı yanlış cevabı çok sayıda soruda veren öğrenci çiftleri. answers: {öğrenci: {soru: cevap}}, correct: {soru: doğru cevap}.
    Bu bir SUÇLAMA değil, insan incelemesi için sinyaldir; tek başına kanıt sayılmaz."""
    wrong = {s: {q: a for q, a in qa.items() if q in correct and a and a != correct[q]} for s, qa in answers.items()}
    out = []
    for s1, s2 in combinations(sorted(wrong), 2):
        w1, w2 = wrong[s1], wrong[s2]
        common_wrong = set(w1) & set(w2)
        if len(common_wrong) < min_identical_wrong: continue
        identical = [q for q in common_wrong if w1[q] == w2[q]]
        if len(identical) < min_identical_wrong: continue
        rate = len(identical) / len(common_wrong)
        if rate < 0.8: continue
        out.append({"student_a": s1, "student_b": s2, "identical_wrong": len(identical), "both_wrong": len(common_wrong), "identical_rate": round(rate, 3), "questions": sorted(identical)[:20]})
    out.sort(key=lambda x: (-x["identical_wrong"], -x["identical_rate"]))
    return out[:top]
