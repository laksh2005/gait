"""The two guardrails, in code: every number must come from the analysis, and no diagnostic or verdict language.

Both run on every summary, vet note and answer before it is returned. Nothing unchecked is shown.
"""
import re

from .terms import ALLOWED_PHRASES, BANNED, DISTANCE_UNITS

# Word boundary that also treats Devanagari letters and vowel signs as part of a word.
_B_BEFORE = r"(?<![\wऀ-ॿ])"
_B_AFTER = r"(?![\wऀ-ॿ])"


def compile_terms(patterns: list[str]) -> re.Pattern:
    return re.compile(_B_BEFORE + "(" + "|".join(f"(?:{p})" for p in patterns) + ")" + _B_AFTER, re.IGNORECASE)


_BANNED = compile_terms(BANNED)
_ALLOWED = compile_terms(ALLOWED_PHRASES)
# "l-i-m-p", "p.a.i.n", "a r t h r i t i s": letters split by separators are joined before checking
_SPACED = re.compile(r"(?<!\w)(?:\w[\s\-\.\*_]){2,}\w(?!\w)")


def normalise(text: str) -> str:
    return _SPACED.sub(lambda m: re.sub(r"[\s\-\.\*_]", "", m.group(0)), text)


def language_check(text: str) -> dict:
    """Banned terms found in text (after removing allowed boundary phrases such as 'not a diagnosis')."""
    found = set()
    for candidate in (text, normalise(text)):
        cleaned = _ALLOWED.sub(" ", candidate)
        found |= {m.group(0).lower() for m in _BANNED.finditer(cleaned)}
    return {"passed": not found, "terms": sorted(found)}


# --- numbers -------------------------------------------------------------------------------------------

_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
          "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "half": 0.5}
_NUMBER = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?|\.\d+)(?![\w])\s*(%|percent|per cent)?", re.IGNORECASE)
_WORD_NUMBER = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.IGNORECASE)
_CYCLE_ID = re.compile(r"\b[FB][LR]-\d+\b")
_WITH_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*" + DISTANCE_UNITS + r"(?![\w])", re.IGNORECASE)


def numbers_in(text: str) -> list[tuple[float, int, bool, str]]:
    """(value, decimals, is_percent, as_written) for every number in text. Cycle ids like FL-2 are not numbers."""
    text = _CYCLE_ID.sub(" ", re.sub(r"https?://\S+", " ", text))  # links are not claims
    out = []
    for m in _NUMBER.finditer(text):
        raw = m.group(1).replace(",", ".")
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        out.append((float(raw), decimals, bool(m.group(2)), m.group(0).strip()))
    for m in _WORD_NUMBER.finditer(text):
        out.append((float(_WORDS[m.group(1).lower()]), 1 if m.group(1).lower() == "half" else 0, False, m.group(0)))
    return out


def allowed_values(*sources) -> set[float]:
    """Every number found anywhere in the given dicts/lists (booleans excluded)."""
    vals: set[float] = set()

    def walk(x):
        if isinstance(x, bool) or x is None:
            return
        if isinstance(x, (int, float)):
            vals.add(float(x))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
    for s in sources:
        walk(s)
    return vals


def number_check(text: str, allowed: set[float], cycle_ids: set[str] = frozenset()) -> dict:
    """Every number must equal a value in `allowed` within its stated rounding (half a unit of its last digit).
    A percentage may also be a fraction in `allowed` times 100. Distances are never allowed (no known scale)."""
    unmatched = [m.group(0) for m in _WITH_UNIT.finditer(text)]
    unmatched += [cid for cid in _CYCLE_ID.findall(text) if cid not in cycle_ids]
    for value, decimals, is_percent, written in numbers_in(text):
        tol = 0.5 * 10 ** -decimals + 1e-9
        ok = any(abs(value - v) <= tol for v in allowed)
        if is_percent and not ok:
            ok = any(abs(value - v * 100) <= tol for v in allowed if 0 <= v <= 1)
        if not ok:
            unmatched.append(written)
    return {"passed": not unmatched, "unmatched": unmatched}
