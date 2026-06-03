"""Core normalisation logic: caliber classification, round-count extraction,
price parsing, and spec (brand / grain / bullet type / casing) extraction.

This is the heart of the app -- everything else is plumbing. The functions here
are deliberately conservative: when in doubt about a round count we return None
(the listing is then flagged "unknown count") rather than guess and pollute the
price-per-round ranking.
"""
from __future__ import annotations

import re
from typing import Optional, Tuple

# --------------------------------------------------------------------------- #
# Calibre sections shown in the UI. Order matters for display.
# --------------------------------------------------------------------------- #
CALIBERS = [
    {"key": "5.56_223", "label": "5.56 NATO / .223 Rem"},
    {"key": "22lr", "label": ".22 LR"},
    {"key": "9mm", "label": "9mm"},
    {"key": "12ga", "label": "12 Gauge"},
]
CALIBER_KEYS = [c["key"] for c in CALIBERS]


# --------------------------------------------------------------------------- #
# Calibre classification
# --------------------------------------------------------------------------- #
# Ordered list of (key, compiled_regex). We test 5.56/.223 BEFORE .22 LR so that
# ".223" is never mis-caught by a ".22" pattern. Each regex is written to avoid
# obvious neighbours (e.g. .22 LR must say LR / "long rifle" so it won't swallow
# .22-250, .220 Swift, .22 WMR, or .223).
_CALIBER_PATTERNS = [
    (
        "5.56_223",
        re.compile(
            # 5.56 / 5.56x45 / 5.56 NATO. The (?!\s?gr(?:ain)?\b) guard stops a
            # bullet/pellet *weight* like "5.56gr" or "5.56 grain" (e.g. a .177
            # air-gun pellet) from being read as the 5.56 NATO cartridge.
            r"(?:5[.\s]?56(?!\s?gr(?:ain)?\b)(?:\s?x\s?45)?(?:\s?nato)?)"
            r"|(?<!\d)(?:\.?223)(?!\s?gr(?:ain)?\b)(?:\s?rem(?:ington)?)?(?!\d)",  # .223 / 223 Rem
            re.IGNORECASE,
        ),
    ),
    (
        "22lr",
        re.compile(
            r"(?<!\d)\.?22\s?(?:lr|l\.r\.|long\s?rifle)(?!\w)",  # .22LR / 22 long rifle
            re.IGNORECASE,
        ),
    ),
    (
        "9mm",
        re.compile(
            r"(?<!\d)9\s?mm(?!\s?mak)"   # 9mm  (not 9mm Makarov, not "...x39mm")
            r"|(?<!\d)9\s?x\s?19"        # 9x19
            r"|(?<!\d)9\s?mm\s?(?:luger|para)",  # 9mm Luger / Para
            re.IGNORECASE,
        ),
    ),
    (
        "12ga",
        re.compile(
            r"(?<!\d)12\s?(?:ga\b|ga\.|gauge|g\.a\.)",  # 12ga / 12 gauge
            re.IGNORECASE,
        ),
    ),
]


def classify_caliber(text: str) -> Optional[str]:
    """Return one of CALIBER_KEYS if the text clearly references that calibre,
    else None. Tests calibres in priority order (5.56/.223 first)."""
    if not text:
        return None
    for key, pattern in _CALIBER_PATTERNS:
        if pattern.search(text):
            return key
    return None


# --------------------------------------------------------------------------- #
# Round-count extraction
# --------------------------------------------------------------------------- #
# These patterns require an explicit "count" keyword adjacent to the number, so
# grain weights ("124gr"), velocities ("1200fps"), calibres ("5.56", ".223"),
# and "+P" never get mistaken for a round count.
#
# Patterns are split into two tiers. TRUSTWORTHY patterns have an unambiguous
# count keyword ("box of N", "N rounds") and are tried first. LOOSE patterns
# ("xN", "N pk", "qty N") can collide with calibres / part numbers, so they are
# only consulted as a fallback when no trustworthy match exists. Mixing the two
# in one max() let a stray "X 223" (calibre) or "box  147" (grain) beat the real
# pack size -- the tiering below prevents that.
_COUNT_PATTERNS_TRUSTWORTHY = [
    # "box of 50", "case of 1000", "brick of 500", "carton of 250", "tin of 50",
    # and French: "boîte de 50", "caisse de 1000", "paquet de 25"
    re.compile(
        r"(?:box|case|brick|carton|tin|pack|sleeve|flat|bo[iî]te|caisse|paquet)\s*(?:of\s*|de\s*)?(\d[\d,]*)",
        re.IGNORECASE,
    ),
    # "1000rds", "500 rounds", "20 rd", "250 rnds", "50 cartridges", "25 shells",
    # and French: "200 balles", "100 cartouches", "50 coups"
    re.compile(
        r"(\d[\d,]*)\s*(?:rds?|rnds?|rounds?|cartridges?|shells?|count|ct|balles?|cartouches?|coups?)\b",
        re.IGNORECASE,
    ),
    # "20rd box", "50 round box" (number precedes 'rd/round' which precedes box)
    re.compile(
        r"(\d[\d,]*)\s*(?:rd|round)s?\s*(?:box|case|pack)",
        re.IGNORECASE,
    ),
]
_COUNT_PATTERNS_LOOSE = [
    # "qty 50", "qty: 1000"
    re.compile(r"qty\.?\s*:?\s*(\d[\d,]*)", re.IGNORECASE),
    # "x50", "x 1000"  (only 2-5 digit groups to avoid catching part numbers)
    re.compile(r"\bx\s?(\d{2,5})\b", re.IGNORECASE),
    # "- 50pk", "100 pk", "50-pack"
    re.compile(r"(\d[\d,]*)\s*-?\s*(?:pk|pack)\b", re.IGNORECASE),
]

# A number immediately followed by a grain marker ("147 gr", "55 grain") is a
# bullet weight, never a round count -- used to reject such matches.
_GRAIN_AFTER = re.compile(r"^\s*gr(?:ain)?s?\b", re.IGNORECASE)
# Calibre tokens that the loose "xN" pattern would otherwise swallow ("X 223",
# "x 308"); if the captured number equals one of these it's a calibre, not a count.
_CALIBER_NUMBERS = {223, 556, 308, 762, 9, 12, 22, 45, 40, 380, 357, 38}


def _to_int(raw: str) -> Optional[int]:
    try:
        n = int(raw.replace(",", ""))
        return n if n > 0 else None
    except (ValueError, AttributeError):
        return None


def _collect(text: str, patterns, *, drop_calibers: bool = False) -> list:
    """Return plausible round counts matched by `patterns` in `text`."""
    out = []
    for pattern in patterns:
        for m in pattern.finditer(text):
            n = _to_int(m.group(1))
            if n is None:
                continue
            # A grain weight directly after the number is not a round count.
            if _GRAIN_AFTER.match(text[m.end(1):]):
                continue
            if drop_calibers and n in _CALIBER_NUMBERS:
                continue
            # Sanity bounds: ammo packs run from ~5 to ~10,000 rounds.
            if 1 <= n <= 10000:
                out.append(n)
    return out


def parse_round_count(*texts: str) -> Optional[int]:
    """Extract the most plausible round count from one or more text fields
    (title first, then description/variant). Returns None if nothing reliable
    is found -> the listing is flagged 'unknown count'.

    Strategy: prefer the TRUSTWORTHY patterns ("box of N", "N rounds/rds"). Only
    if a text has no trustworthy match do we fall back to the LOOSE patterns
    ("xN", "N pk", "qty N"), which can collide with calibres and grain weights.
    Among matches of the same tier we take the largest plausible value, which is
    almost always the pack quantity."""
    for text in texts:
        if not text:
            continue
        trustworthy = _collect(text, _COUNT_PATTERNS_TRUSTWORTHY)
        if trustworthy:
            return max(trustworthy)
        loose = _collect(text, _COUNT_PATTERNS_LOOSE, drop_calibers=True)
        if loose:
            return max(loose)
    return None


# --------------------------------------------------------------------------- #
# Price parsing
# --------------------------------------------------------------------------- #
_PRICE_RE = re.compile(r"(?:CAD|C\$|\$)?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)")


def parse_price(text: str) -> Optional[float]:
    """Pull the first currency-looking number out of a string."""
    if not text:
        return None
    m = _PRICE_RE.search(text.replace("\xa0", " "))
    if not m:
        return None
    try:
        return round(float(m.group(1).replace(",", "")), 2)
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# Spec extraction (best-effort, for the description column)
# --------------------------------------------------------------------------- #
_GRAIN_RE = re.compile(r"(\d{2,3})\s*(?:gr|grain)\b", re.IGNORECASE)

_BULLET_TYPES = [
    ("FMJ", r"\bFMJ\b|full\s*metal\s*jacket"),
    ("JHP", r"\b[A-Z]?JHP\b|jacketed\s*hollow\s*point"),
    ("HP", r"\bhollow\s*point\b|\bHP\b"),
    ("SP", r"\bsoft\s*point\b|\bSP\b"),
    ("BTHP", r"\bBTHP\b|boat\s*tail\s*hollow\s*point"),
    ("Ballistic Tip", r"ballistic\s*tip|\bBT\b"),
    ("TMJ", r"\bTMJ\b"),
    ("LRN", r"\bLRN\b|lead\s*round\s*nose"),
    ("Birdshot", r"\bbirdshot\b|#\s?\d\s?shot"),
    ("Buckshot", r"\bbuck(?:shot)?\b|00\s?buck"),
    ("Slug", r"\bslug\b"),
]
_BULLET_RES = [(name, re.compile(pat, re.IGNORECASE)) for name, pat in _BULLET_TYPES]

_CASING_RE = re.compile(r"\b(brass|steel|alumin?um|nickel)\b", re.IGNORECASE)

# Common ammo brands (first token match is good enough for a label).
_BRANDS = [
    "Federal", "Winchester", "Remington", "CCI", "Hornady", "PMC", "Sellier & Bellot",
    "Sellier", "Fiocchi", "Aguila", "Blazer", "Speer", "Norma", "Lapua", "Wolf",
    "Tula", "Magtech", "Barnaul", "Browning", "Sig Sauer", "Sig", "Geco", "S&B",
    "Igman", "Frontier", "American Eagle", "Eley", "SK", "Nosler", "Prvi", "PPU",
]
_BRAND_RE = re.compile(r"\b(" + "|".join(re.escape(b) for b in _BRANDS) + r")\b", re.IGNORECASE)


def parse_specs(*texts: str) -> dict:
    """Best-effort extraction of brand, grain weight, bullet type and casing."""
    blob = " ".join(t for t in texts if t)
    specs = {"brand": None, "grain": None, "bullet_type": None, "casing": None}

    m = _GRAIN_RE.search(blob)
    if m:
        specs["grain"] = int(m.group(1))

    for name, rgx in _BULLET_RES:
        if rgx.search(blob):
            specs["bullet_type"] = name
            break

    m = _CASING_RE.search(blob)
    if m:
        c = m.group(1).lower()
        specs["casing"] = "aluminum" if c.startswith("alum") else c

    m = _BRAND_RE.search(blob)
    if m:
        specs["brand"] = m.group(1)

    return specs


# A price-per-round below this is almost certainly a data error -- e.g. a
# variable product whose listed price is the cheapest small-box variant while the
# round count got parsed from a description that mentions a 1000rd case. The
# cheapest real ammo in Canada (bulk .22 LR / promo 12ga) sits around $0.05/rd,
# so anything under ~$0.03/rd is rejected rather than allowed to top the ranking.
MIN_PLAUSIBLE_PPR = 0.03


def compute_price_per_round(price: Optional[float], rounds: Optional[int]) -> Optional[float]:
    if price is None or not rounds:
        return None
    return round(price / rounds, 4)


def normalize_listing(title: str, price: Optional[float], description: str = "") -> Tuple[Optional[str], Optional[int], Optional[float], dict]:
    """Convenience helper used by scrapers: returns
    (caliber_key, round_count, price_per_round, specs)."""
    caliber = classify_caliber(title) or classify_caliber(description)
    rounds = parse_round_count(title, description)
    ppr = compute_price_per_round(price, rounds)
    specs = parse_specs(title, description)
    return caliber, rounds, ppr, specs
