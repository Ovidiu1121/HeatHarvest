"""Checks every model answer before it reaches the user.

1. Every number must come from FACTS, the knowledge cards actually sent, or the user's own words.
2. Claims HeatHarvest must never make (recoverable heat, ROI, guaranteed feasibility, …) are blocked
   unless the sentence negates them, as in "this is not recoverable heat".
3. Citations and fact ids must be ones the request actually provided.
"""

import re
from collections.abc import Iterable

from app.assistant.context import Fact
from app.assistant.knowledge import Card

# A number that is not part of an identifier such as p99, RH-10, plo_001, Landsat 8/9 or a date.
_NUMBER = re.compile(r"(?<![A-Za-z_\-/\d.,])[-+−]?\d+(?:[.,]\d+)*(?![A-Za-z_\d\-/])")
_NEGATION = re.compile(
    r"\b(not|no|never|cannot|can't|doesn't|does not|isn't|aren't|without|neither|nor|unable|nu|niciun|nicio|"
    r"fara|fără|nici|impossible|imposibil|outside|excluded|excludes|exclude|beyond|in afara|în afara)\b", re.I)

BANNED: list[tuple[str, re.Pattern[str]]] = [
    ("recoverable heat estimate", re.compile(
        r"(recoverable|recuperabil\w*|waste heat|caldura reziduala|căldură reziduală)[^.\n]{0,60}"
        r"\d[\d.,]*\s*(mw|mwh|gwh|kw|kwh|gj|tj)\b|"
        r"\d[\d.,]*\s*(mw|mwh|gwh|kw|kwh|gj|tj)\b[^.\n]{0,40}(recoverable|recuperabil\w*|waste heat|"
        r"caldura reziduala|căldură reziduală)", re.I)),
    ("power or energy derived from temperature", re.compile(
        r"(temperature|temperatur\w*|contrast|°c)[^.\n]{0,80}\b(corresponds? to|equals?|means?|translates? to|"
        r"echivalent\w*|inseamna|înseamnă|corespunde)\b[^.\n]{0,30}\d[\d.,]*\s*(mw|mwh|gwh|kw|kwh)\b", re.I)),
    ("confidence percentage", re.compile(
        r"(\d[\d.,]*\s*%\s*(confidence|confident|certain|sigur|incredere|încredere))|"
        r"((confidence|incredere|încredere|certainty|probabilit)\w*[^.\n%\d]{0,20}\d[\d.,]*\s*%)", re.I)),
    ("financial return or emissions claim", re.compile(
        r"\b(roi|return on investment|payback|amortizare|profit\w*|rentabil\w*|co2|co₂|emission savings|"
        r"economii de emisii|net savings|economii nete)\b", re.I)),
    ("guarantee", re.compile(r"\b(guarantee\w*|garant\w*|certainly profitable|sigur profitabil)\b", re.I)),
    ("feasibility or suitability claim", re.compile(
        r"\b(is|are|este|sunt|e)\s+(technically\s+|economically\s+|legally\s+)?"
        r"(feasible|viable|fezabil\w*|viabil\w*|suitable for construction|buildable|construibil\w*|"
        r"potrivit\w* pentru construc\w*)\b|\bapproved for construction\b", re.I)),
    ("live measurement claim", re.compile(r"\b(live|real[- ]time|in timp real|în timp real)\b", re.I)),
    ("investment recommendation", re.compile(
        r"\b(you should invest|we recommend investing|recommend (an )?investment|investiti in|investiți în|"
        r"recomand\w* (sa|să) investi\w*)\b", re.I)),
]


def _readings(token: str) -> list[tuple[float, int]]:
    """Possible (value, decimals) readings: "8,000" may be eight thousand or 8.000; "0,29" is 0.29."""
    token = token.replace("−", "-")
    sign = -1.0 if token.startswith("-") else 1.0
    digits = token.lstrip("+-")
    readings: list[tuple[float, int]] = []
    if re.fullmatch(r"[1-9]\d{0,2}([.,]\d{3})+", digits):
        readings.append((float(re.sub(r"[.,]", "", digits)), 0))
    separators = digits.count(",") + digits.count(".")
    if separators <= 1:
        normal = digits.replace(",", ".")
        readings.append((float(normal), len(normal.split(".")[1]) if "." in normal else 0))
    elif "," in digits and "." in digits:  # 1,234.5 or 1.234,5
        last = max(digits.rfind(","), digits.rfind("."))
        whole = re.sub(r"[.,]", "", digits[:last])
        readings.append((float(f"{whole}.{digits[last + 1:]}"), len(digits) - last - 1))
    return [(sign * value, decimals) for value, decimals in readings]


def numbers_in(text: str) -> list[tuple[str, list[tuple[float, int]]]]:
    found = []
    for match in _NUMBER.finditer(text):
        token = match.group(0).rstrip(".,")
        readings = _readings(token)
        if readings:
            found.append((token, readings))
    return found


def _walk(value: object) -> Iterable[str]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        yield repr(value)
    elif isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item)


def allowed_numbers(facts: list[Fact], cards: list[Card], user_texts: list[str]) -> set[float]:
    texts: list[str] = list(user_texts)
    for fact in facts:
        texts.extend(_walk(fact.value))
        texts.extend(filter(None, [fact.label, fact.note, fact.unit, fact.source]))
    for card in cards:
        texts.extend([card.title, card.body])
    allowed: set[float] = set()
    for text in texts:
        for _, readings in numbers_in(text):
            for value, _ in readings:
                allowed.add(abs(value))
                allowed.add(round(abs(value) * 100, 6))  # fractions are often read back as percentages
    return allowed


def unsupported_numbers(answer: str, allowed: set[float]) -> list[str]:
    bad = []
    for token, readings in numbers_in(answer):
        ok = False
        for value, decimals in readings:
            if 0 <= value <= 10 and float(value).is_integer():
                ok = True  # list numbering, "two steps", small counts
            else:
                tolerance = 0.5 * 10 ** (-decimals) + 1e-9
                ok = any(abs(abs(value) - candidate) <= tolerance for candidate in allowed)
            if ok:
                break
        if not ok:
            bad.append(token)
    return bad


def banned_claims(answer: str) -> list[str]:
    found = []
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", answer):
        if not sentence.strip() or _NEGATION.search(sentence):
            continue
        for name, pattern in BANNED:
            if pattern.search(sentence):
                found.append(name)
    return sorted(set(found))


def check(answer: str, facts: list[Fact], cards: list[Card], user_texts: list[str]) -> str | None:
    """Return a short description of the first problem, or None when the answer may be shown."""
    unsupported = unsupported_numbers(answer, allowed_numbers(facts, cards, user_texts))
    if unsupported:
        return "numbers not found in FACTS: " + ", ".join(unsupported[:5])
    claims = banned_claims(answer)
    if claims:
        return "prohibited claim: " + ", ".join(claims)
    return None


def known_ids(ids: Iterable[str], allowed: set[str]) -> list[str]:
    seen: list[str] = []
    for item in ids:
        if item in allowed and item not in seen:
            seen.append(item)
    return seen
