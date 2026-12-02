"""Indian number, Devanagari digit, and unit normalizers."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_NUMBER_WORDS: dict[str, float] = {
    # 0 - 19
    "zero": 0, "shunya": 0, "शून्य": 0,
    "ek": 1, "one": 1, "एक": 1,
    "do": 2, "don": 2, "two": 2, "दो": 2, "दोन": 2,
    "teen": 3, "tin": 3, "three": 3, "तीन": 3,
    "chaar": 4, "char": 4, "four": 4, "चार": 4,
    "paanch": 5, "pach": 5, "panch": 5, "five": 5, "पाच": 5, "पांच": 5,
    "chhah": 6, "chhe": 6, "saha": 6, "six": 6, "सहा": 6, "छह": 6,
    "saat": 7, "sat": 7, "seven": 7, "सात": 7,
    "aath": 8, "ath": 8, "eight": 8, "आठ": 8,
    "nau": 9, "no": 9, "nine": 9, "नऊ": 9, "नौ": 9,
    "das": 10, "daha": 10, "ten": 10, "दहा": 10, "दस": 10,
    "gyarah": 11, "akra": 11, "eleven": 11, "अकरा": 11, "ग्यारह": 11,
    "barah": 12, "bara": 12, "twelve": 12, "बारा": 12, "बारह": 12,
    "terah": 13, "tera": 13, "thirteen": 13, "तेरा": 13, "तेरह": 13,
    "chaudah": 14, "chauda": 14, "fourteen": 14, "चौदा": 14, "चौदह": 14,
    "pandrah": 15, "pandhra": 15, "fifteen": 15, "पंधरा": 15, "पंद्रह": 15,
    "solah": 16, "sola": 16, "sixteen": 16, "सोळा": 16, "सोलह": 16,
    "satrah": 17, "satra": 17, "seventeen": 17, "सतरा": 17, "सत्रह": 17,
    "atharah": 18, "athra": 18, "eighteen": 18, "अठरा": 18, "अठारह": 18,
    "unnees": 19, "ekonis": 19, "nineteen": 19, "एकोणीस": 19, "उन्नीस": 19,
    # Tens
    "bees": 20, "vis": 20, "twenty": 20, "वीस": 20, "बीस": 20,
    "pachchees": 25, "pachis": 25, "panchvis": 25, "twenty five": 25, "पंचवीस": 25, "पच्चीस": 25,
    "tees": 30, "tis": 30, "thirty": 30, "तीस": 30,
    "chalis": 40, "chalees": 40, "forty": 40, "चाळीस": 40, "चालीस": 40,
    "pachas": 50, "pannaas": 50, "pannas": 50, "fifty": 50, "पन्नास": 50, "पचास": 50,
    "saath": 60, "sath": 60, "sixty": 60, "साठ": 60,
    "sattar": 70, "seventy": 70, "सत्तर": 70,
    "assi": 80, "ainshi": 80, "eighty": 80, "ऐंशी": 80, "अस्सी": 80,
    "nabbe": 90, "navvad": 90, "ninety": 90, "नव्वद": 90, "नब्बे": 90,
    # Fractional Indian words
    "dedh": 1.5, "deedh": 1.5, "दीड": 1.5, "डेढ़": 1.5,
    "dhai": 2.5, "adich": 2.5, "अडीच": 2.5, "ढाई": 2.5,
}

_FRACTION_PREFIXES: dict[str, float] = {
    "sava": 0.25, "सव्वा": 0.25, "सवा": 0.25,
    "sadhe": 0.5, "साडे": 0.5, "साढ़े": 0.5,
    "paune": -0.25, "पावणे": -0.25, "पौने": -0.25,
}

_MULTIPLIERS: dict[str, int] = {
    "sau": 100, "shambhar": 100, "hundred": 100, "सौ": 100, "शंभर": 100,
    "hazaar": 1000, "hajar": 1000, "thousand": 1000, "हजार": 1000, "हज़ार": 1000,
    "lakh": 100000, "lac": 100000, "lakhs": 100000, "लाख": 100000,
    "crore": 10000000, "crores": 10000000, "koti": 10000000, "करोड़": 10000000, "कोटी": 10000000,
}

_UNIT_MAP: dict[str, str] = {
    "nag": "pcs", "नग": "pcs", "nos": "pcs", "no": "pcs", "pcs": "pcs",
    "pc": "pcs", "piece": "pcs", "pieces": "pcs", "unit": "pcs", "units": "pcs",
    "box": "pcs", "boxes": "pcs", "carton": "pcs", "cartons": "pcs",
    "खोके": "pcs", "कार्टन": "pcs",
    "bori": "bag", "बोरी": "bag", "bag": "bag", "bags": "bag", "पोते": "bag",
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "किलो": "kg",
    "ltr": "ltr", "ltrs": "ltr", "liter": "ltr", "liters": "ltr", "litre": "ltr", "litres": "ltr", "लिटर": "ltr",
    "trip": "trip", "trips": "trip", "फेरी": "trip",
    "can": "can", "cans": "can", "कॅन": "can",
    "roll": "roll", "rolls": "roll", "रोल": "roll",
}


def normalize_digits(text: str) -> str:
    """Apply NFC normalization and convert Devanagari digits (०–९) to ASCII."""
    return unicodedata.normalize("NFC", text).translate(_DEVANAGARI_DIGITS)


def normalize_unit(raw: str) -> str:
    """Normalize an Indian or English unit string to canonical form."""
    cleaned = normalize_digits(raw).strip().lower().rstrip(".")
    return _UNIT_MAP.get(cleaned, cleaned)


def parse_indian_amount(raw: str) -> Optional[Decimal]:
    """
    Parse Indian numeric strings and spoken Hindi/Marathi/Hinglish phrases
    into a 2-decimal-place Decimal (INR). Returns None if unparseable.
    """
    if not raw or not raw.strip():
        return None

    s = normalize_digits(raw).lower()
    # Remove currency markers and trailing /-
    s = re.sub(r"(rs\.?|inr|₹|rupees?|रुपये|रुपया|/-)", " ", s)
    s = s.replace(",", "").strip()

    # Pattern 1: compact k/lakh/crore suffix attached to number, e.g. "25k", "1.5lakh"
    m_compact = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(k|hazaar|hajar|lakh|lac|lakhs|crore|cr)", s)
    if m_compact:
        num = Decimal(m_compact.group(1))
        suf = m_compact.group(2)
        mult = {
            "k": 1000,
            "hazaar": 1000,
            "hajar": 1000,
            "lakh": 100000,
            "lac": 100000,
            "lakhs": 100000,
            "crore": 10000000,
            "cr": 10000000,
        }[suf]
        return (num * Decimal(mult)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    # Pattern 2: plain numeric string (after stripping commas/currency)
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        try:
            return Decimal(s).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except InvalidOperation:
            return None

    # Pattern 3: tokenized spoken words + numbers, e.g. "चाळीस हजार", "1.5 lakh", "sadhe chaar hazaar"
    tokens = re.findall(r"\d+(?:\.\d+)?|[^\s\d.,!?]+", s)
    if not tokens:
        return None

    total = Decimal("0")
    current = Decimal("0")
    pending_fraction = Decimal("0")
    matched_any = False

    for tok in tokens:
        if tok in _FRACTION_PREFIXES:
            pending_fraction = Decimal(str(_FRACTION_PREFIXES[tok]))
            matched_any = True
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", tok):
            val = Decimal(tok)
            if pending_fraction != 0:
                val = val + pending_fraction
                pending_fraction = Decimal("0")
            current += val
            matched_any = True
            continue
        if tok in _NUMBER_WORDS:
            val = Decimal(str(_NUMBER_WORDS[tok]))
            if pending_fraction != 0:
                val = val + pending_fraction
                pending_fraction = Decimal("0")
            current += val
            matched_any = True
            continue
        if tok in _MULTIPLIERS:
            mult = Decimal(str(_MULTIPLIERS[tok]))
            if current == 0:
                current = Decimal("1")
            total += current * mult
            current = Decimal("0")
            matched_any = True
            continue

    if not matched_any:
        return None

    result = total + current
    if result <= 0:
        return None
    return result.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def extract_amounts_from_text(text: str) -> list[dict[str, str]]:
    """Find candidate numeric or spoken-amount spans in text and normalise them."""
    norm = normalize_digits(text)
    found: list[dict[str, str]] = []
    patterns = [
        r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?",
        r"\b\d+(?:\.\d+)?\s*(?:k|hazaar|hajar|lakh|lac|lakhs|crore|हजार|लाख|कोटी)\b",
        r"(?:(?:sava|sadhe|paune|सव्वा|साडे|पावणे)\s+)?(?:[a-z\u0900-\u097f]+|\d+(?:\.\d+)?)\s+(?:hazaar|hajar|lakh|lac|crore|sau|shambhar|हजार|हज़ार|लाख|शंभर|कोटी)\b",
    ]
    seen_spans: set[tuple[int, int]] = set()
    for pat in patterns:
        for m in re.finditer(pat, norm, flags=re.IGNORECASE):
            span = (m.start(), m.end())
            if any(s <= span[0] and span[1] <= e for s, e in seen_spans):
                continue
            parsed = parse_indian_amount(m.group(0))
            if parsed is not None:
                seen_spans.add(span)
                found.append({"raw": m.group(0).strip(), "normalised": str(parsed)})
    return found


def format_inr(amount: Decimal | str | float) -> str:
    """Format an amount in Indian numbering grouping (e.g. ₹4,80,000.00)."""
    dec = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    neg = dec < 0
    dec = abs(dec)
    whole, frac = f"{dec:.2f}".split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        grouped = ",".join(reversed(groups)) + "," + last3
    else:
        grouped = whole
    prefix = "-₹" if neg else "₹"
    return f"{prefix}{grouped}.{frac}"
