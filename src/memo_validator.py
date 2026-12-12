"""Check that every number in a memo can be traced back to results.json.

Two steps, both must pass:
  1. memo -> payload: every number in the memo must match a number in the
     payload the model was given (already in display units, e.g. "18.28%").
     Checking against this small set, not all of results.json, stops a
     wrong number passing just because some unrelated value is close.
  2. payload -> results.json: every number in the payload must match a
     value in results.json (as itself, or x100 for rates written as %),
     or a documented context fact (e.g. the dataset year).

Matching rules: signs are ignored ("a drop of $241.83" for -241.83), and a
number with d decimal places matches if it equals the source rounded to d
places (tolerance half a unit in the last place). So "$770" matches
"$769.83", but "$780" does not.

Style checks (em dashes, American spellings, buzzwords, length) and light
semantic checks (over-strong words, unconditional profit claims, 'gender')
are warnings only.
"""

import re

# Numbers like 1,234.56 / 0.77 / 64,000 / 2008, with optional R$ or $ before
# and %, "pt", "points" after. A Unicode minus is treated as a minus.
NUMBER_RE = re.compile(
    r"(?P<cur>R\$|\$)?\s?(?P<sign>[-−])?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<unit>\s?%|\s?(?:percentage\s+)?points?\b|\s?pt\b)?",
    re.IGNORECASE,
)
# Markdown list markers ("1. ", "2) ") and heading numbers are layout, not data
LIST_MARKER_RE = re.compile(r"^\s*\d+[.)]\s+", re.MULTILINE)

AMERICAN_SPELLINGS = {
    "analyze": "analyse", "analyzed": "analysed", "optimize": "optimise",
    "optimized": "optimised", "prioritize": "prioritise", "behavior": "behaviour",
    "color": "colour", "favor": "favour", "center": "centre", "program ": "programme ",
    "organization": "organisation", "randomized": "randomised", "randomization": "randomisation",
    "utilize": "use", "summarize": "summarise", "recognize": "recognise",
}
BUZZWORDS = ["leverage", "synergy", "game-changer", "game changer", "unlock", "robust",
             "cutting-edge", "seamless", "actionable insights", "delve", "holistic",
             "paradigm", "best-in-class", "supercharge", "empower"]


def extract_numbers(text: str) -> list[dict]:
    """Every number in the text, with its decimals and what was written."""
    clean = LIST_MARKER_RE.sub("", text)
    found = []
    for m in NUMBER_RE.finditer(clean):
        raw = m.group("num")
        # Skip digits that are part of a word or model name, e.g. "gemini-3"
        start = m.start("num")
        if start > 0 and (clean[start - 1].isalpha() or clean[start - 1] in "-_/") and not m.group("cur"):
            continue
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        found.append({"text": m.group(0).strip(), "value": float(raw.replace(",", "")),
                      "decimals": decimals})
    return found


def collect_source_numbers(obj, out=None) -> set:
    """All numbers in a nested dict/list, including numbers inside strings."""
    if out is None:
        out = set()
    if isinstance(obj, bool) or obj is None:
        return out
    if isinstance(obj, (int, float)):
        out.add(abs(float(obj)))
    elif isinstance(obj, str):
        for n in extract_numbers(obj):
            out.add(n["value"])
    elif isinstance(obj, dict):
        for k, v in obj.items():
            collect_source_numbers(k, out)
            collect_source_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_source_numbers(v, out)
    return out


def matches(value: float, decimals: int, sources: set, allow_x100: bool = False) -> bool:
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    return any(abs(value - c) <= tol or (allow_x100 and abs(value - c * 100) <= tol)
               for c in sources)


def check_numbers(text_or_obj, sources: set, allow_x100: bool) -> list[dict]:
    """Extract numbers (from text, or from every string/number in a dict)
    and flag each as matched or not."""
    if isinstance(text_or_obj, str):
        numbers = extract_numbers(text_or_obj)
    else:
        numbers = [{"text": str(v), "value": v, "decimals": _decimals_of(v)}
                   for v in sorted(collect_source_numbers(text_or_obj))]
    return [{**n, "matched": matches(n["value"], n["decimals"], sources, allow_x100)}
            for n in numbers]


def _decimals_of(v: float) -> int:
    s = f"{v:.10f}".rstrip("0")
    return len(s.split(".")[1]) if "." in s and s.split(".")[1] else 0


MAX_WORDS = 450  # roughly one page


def style_warnings(text: str) -> list[str]:
    warnings = []
    n_words = len(re.findall(r"[A-Za-z0-9$%][\w$%.,'-]*", text))
    if n_words > MAX_WORDS + 50:
        warnings.append(f"long: about {n_words} words (target {MAX_WORDS})")
    if "—" in text:
        warnings.append(f"em dash used {text.count(chr(0x2014))} time(s)")
    lower = text.lower()
    for us, uk in AMERICAN_SPELLINGS.items():
        if re.search(rf"\b{re.escape(us.strip())}\b", lower):
            warnings.append(f"American spelling '{us.strip()}' (use '{uk.strip()}')")
    for word in BUZZWORDS:
        if word in lower:
            warnings.append(f"buzzword '{word}'")
    return warnings


SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
TARGETING_RE = re.compile(r"\b(target\w*|segment\w*|personali[sz]\w*|tailor\w*|split by|send\w* to (men|women))\b")


def semantic_warnings(text: str) -> list[str]:
    """Light wording checks, sentence by sentence (warnings, not failures):
    over-strong claims, profit claims without the assumption, and 'gender'
    (Mens/Womens are the merchandise in the email, not the recipient)."""
    warnings = []
    for sentence in (s.strip() for s in SENTENCE_RE.split(text) if s.strip()):
        low = sentence.lower()
        for word in ("proven", "guaranteed"):
            if re.search(rf"\b{word}\b", low):
                warnings.append(f"over-strong word '{word}': \"{sentence}\"")
        if re.search(r"\bprofitab(le|ility)\b", low) and "assum" not in low:
            warnings.append(f"'profitable' without the word 'assumed': \"{sentence}\"")
        # Only a problem when gender is linked to targeting; a disclaimer
        # such as "gender is not in the data" is fine
        if re.search(r"\bgender\b", low) and TARGETING_RE.search(low):
            warnings.append(f"links 'gender' to targeting (Mens/Womens = merchandise, not recipient): \"{sentence}\"")
    return warnings


def validate_memo(memo: str, payload: dict, results: dict) -> dict:
    # Step 1: memo numbers against the payload (display units, no x100)
    payload_numbers = collect_source_numbers(payload)
    memo_checked = check_numbers(memo, payload_numbers, allow_x100=False)
    memo_bad = [c for c in memo_checked if not c["matched"]]

    # Step 2: payload numbers against results.json (+ documented context facts)
    result_numbers = collect_source_numbers(results)
    collect_source_numbers(payload.get("context", {}), result_numbers)
    payload_payload = {k: v for k, v in payload.items() if k != "context"}
    payload_checked = check_numbers(payload_payload, result_numbers, allow_x100=True)
    payload_bad = [c for c in payload_checked if not c["matched"]]

    ok = not memo_bad and not payload_bad
    return {
        "status": "PASS" if ok else "FAIL",
        "n_numbers_checked": len(memo_checked),
        "n_mismatches": len(memo_bad),
        "mismatches": memo_bad,
        "checked": memo_checked,
        "payload_numbers_checked": len(payload_checked),
        "payload_mismatches": payload_bad,
        "style_warnings": style_warnings(memo),
        "semantic_warnings": semantic_warnings(memo),
    }
