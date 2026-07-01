"""
Heuristic geocoding, categorization, and NLP-based scale estimation.
Uses static lookups + regex NLP (no external API) so the pipeline runs offline.

NLP extractions added:
  - extract_crowd_from_text()     : regex for "5 lakh", "50,000 people", "2 crore"
  - extract_duration_days()       : "3-day expo", "Nov 13 to 16", "week-long"
  - extract_project_budget_crore(): "₹500 crore project", "Rs 2,000 crore tender"
  - extract_diesel_signals()      : DG set / generator / power backup mentions
  - extract_organizer()           : "hosted by AIRIA", "Ministry of Agriculture"
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from src.core.models import EventCandidate, LatLong

# ── Geocoding tables ─────────────────────────────────────────────────────────

_CITY_COORDS: Dict[str, LatLong] = {
    "mumbai": (19.0760, 72.8777),
    "navi mumbai": (19.0330, 73.0297),
    "thane": (19.2183, 72.9781),
    "pune": (18.5204, 73.8567),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "gurugram": (28.4595, 77.0266),
    "gurgaon": (28.4595, 77.0266),
    "noida": (28.5355, 77.3910),
    "ghaziabad": (28.6692, 77.4538),
    "faridabad": (28.4089, 77.3178),
    "kolkata": (22.5726, 88.3639),
    "chennai": (13.0827, 80.2707),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "ahmedabad": (23.0225, 72.5714),
    "jaipur": (26.9124, 75.7873),
    "lucknow": (26.8467, 80.9462),
    "patna": (25.5941, 85.1376),
    "indore": (22.7196, 75.8577),
    "nagpur": (21.1458, 79.0882),
    "bhopal": (23.2599, 77.4126),
    "kanpur": (26.4499, 80.3319),
    "surat": (21.1702, 72.8311),
    "varanasi": (25.3176, 82.9739),
    "prayagraj": (25.4358, 81.8463),
    "raipur": (21.2514, 81.6296),
    "guwahati": (26.1445, 91.7362),
    "chandigarh": (30.7333, 76.7794),
    "coimbatore": (11.0168, 76.9558),
    "kochi": (9.9312, 76.2673),
    "kozhikode": (11.2588, 75.7804),
    "thiruvananthapuram": (8.5241, 76.9366),
    "visakhapatnam": (17.6868, 83.2185),
    "vijayawada": (16.5062, 80.6480),
    "mysuru": (12.2958, 76.6394),
    "mysore": (12.2958, 76.6394),
    "amritsar": (31.6340, 74.8723),
    "ludhiana": (30.9010, 75.8573),
    "jodhpur": (26.2389, 73.0243),
    "ranchi": (23.3441, 85.3096),
    "shimla": (31.1048, 77.1734),
    "dehradun": (30.3165, 78.0322),
    "agra": (27.1767, 78.0081),
    "vadodara": (22.3072, 73.1812),
    "rajkot": (22.3039, 70.8022),
    "gandhinagar": (23.2156, 72.6369),
    "moga": (30.8242, 75.1686),
    "nashik": (19.9975, 73.7898),
    "malappuram": (11.0510, 76.0711),
    "dwarka": (28.5921, 77.0460),
}

_STATE_COORDS: Dict[str, LatLong] = {
    "andhra pradesh": (15.9129, 79.7400),
    "arunachal pradesh": (28.2180, 94.7278),
    "assam": (26.2006, 92.9376),
    "bihar": (25.0961, 85.3131),
    "chhattisgarh": (21.2787, 81.8661),
    "goa": (15.2993, 74.1240),
    "gujarat": (22.2587, 71.1924),
    "haryana": (29.0588, 76.0856),
    "himachal pradesh": (31.1048, 77.1734),
    "jharkhand": (23.6102, 85.2799),
    "karnataka": (15.3173, 75.7139),
    "kerala": (10.8505, 76.2711),
    "madhya pradesh": (22.9734, 78.6569),
    "maharashtra": (19.7515, 75.7139),
    "manipur": (24.6637, 93.9063),
    "meghalaya": (25.4670, 91.3662),
    "mizoram": (23.1645, 92.9376),
    "nagaland": (26.1584, 94.5624),
    "odisha": (20.9517, 85.0985),
    "punjab": (31.1471, 75.3412),
    "rajasthan": (27.0238, 74.2179),
    "sikkim": (27.5330, 88.5122),
    "tamil nadu": (11.1271, 78.6569),
    "telangana": (18.1124, 79.0193),
    "tripura": (23.9408, 91.9882),
    "uttar pradesh": (26.8467, 80.9462),
    "uttarakhand": (30.0668, 79.0193),
    "west bengal": (22.9868, 87.8550),
    "jammu and kashmir": (33.7782, 76.5762),
    "jammu & kashmir": (33.7782, 76.5762),
    "ladakh": (34.1526, 77.5770),
    "delhi ncr": (28.6139, 77.2090),
}

# ── Category rules ───────────────────────────────────────────────────────────

_CATEGORY_RULES: List[Tuple[str, str, List[str]]] = [
    ("political_rally_election", "Political / election",
     ["election", "poll", "eci", "assembly", "vote", "campaign", "rally", "roadshow"]),
    ("agriculture_farmer", "Agriculture / farmers",
     ["farmer", "kisan", "krishi", "agri", "crop", "mandi", "agriculture", "grain",
      "procurement", "msp", "rabi", "kharif", "harvest"]),
    ("infrastructure_tender", "Infrastructure / procurement",
     ["tender", "highway", "rail", "metro", "construction", "infrastructure", "corridor",
      "epc", "rrts", "expressway", "bridge", "flyover"]),
    ("religious_festival", "Religious / festival",
     ["kumbh", "mela", "festival", "holi", "temple", "religious", "vrat", "jathra",
      "pilgrimage", "yatra", "rath"]),
    ("trade_expo", "Trade fair / expo",
     ["expo", "exhibition", "trade fair", "tradefair", "summit", "conference", "conclave",
      "b2b", "fair", "show"]),
    ("power_energy", "Power / energy",
     ["diesel", "generator", "dg set", "genset", "power", "outage", "solar", "mnre",
      "fuel supply", "backup power"]),
    ("disaster_relief", "Disaster / relief",
     ["relief", "cyclone", "flood", "relief camp", "earthquake", "landslide", "rescue"]),
    ("social_gathering", "Social / public gathering",
     ["wedding", "concert", "gathering", "march", "protest", "demonstration", "morcha"]),
]

_SCALE_KEYWORDS_HIGH = (
    "kumbh", "nationwide", "lakhs", "lakh", "million", "crore",
    "mega", "massive", "record", "national", "statewide",
)
_SCALE_KEYWORDS_MED = (
    "expo", "summit", "fair", "festival", "rally", "march",
    "election", "assembly", "tender", "highway", "metro",
)
_SCALE_KEYWORDS_LOW = (
    "meeting", "conference", "seminar", "ipo", "board", "egm",
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


# ── NLP extraction functions ─────────────────────────────────────────────────

def extract_crowd_from_text(text: str) -> Optional[int]:
    """
    NLP-based numeric crowd extraction using Indian number system patterns.

    Handles:
      "5 lakh pilgrims"     → 500,000
      "50,000 farmers"      → 50,000
      "2 crore attendees"   → 20,000,000
      "1.5 million visitors"→ 1,500,000
      "over 10 thousand"    → 10,000

    Returns the largest plausible crowd size found, or None.
    """
    t = text.lower()

    # (pattern, multiplier) ordered by specificity
    _PATTERNS: List[Tuple[str, float]] = [
        # Indian: crore (10M) — check before lakh
        (r"(\d[\d,]*(?:\.\d+)?)\s*(?:lakh\s+crore|lakh-crore)", 1e7),   # rare
        (r"(\d[\d,]*(?:\.\d+)?)\s*crore",                               1e7),
        # Indian: lakh (100k)
        (r"(\d[\d,]*(?:\.\d+)?)\s*(?:lakh|lakhs)",                      1e5),
        # International: million
        (r"(\d[\d,]*(?:\.\d+)?)\s*million",                             1e6),
        # Thousand
        (r"(\d[\d,]*(?:\.\d+)?)\s*thousand",                            1e3),
        # Bare number + attendance noun (must follow to avoid matching year/ID)
        (r"(\d[\d,]+)\s*(?:people|attendees|visitors|pilgrims|farmers|"
         r"participants|delegates|protestors|protesters|spectators|workers)", 1.0),
    ]

    best: Optional[int] = None
    for pattern, mult in _PATTERNS:
        for m in re.finditer(pattern, t):
            try:
                raw = float(m.group(1).replace(",", ""))
                val = int(raw * mult)
                if 100 <= val <= 100_000_000:          # sanity: 100 to 10 crore
                    if best is None or val > best:
                        best = val
            except (ValueError, OverflowError):
                pass
    return best


def extract_duration_days(text: str) -> Optional[float]:
    """
    NLP-based duration extraction.

    Handles:
      "from Nov 13 to 16"     → 4 days
      "6-8 May 2026"          → 3 days
      "4-day expo"            → 4 days
      "3 days"                → 3 days
      "week-long festival"    → 7 days
      "two-day summit"        → 2 days
    """
    t = text.lower()

    # "from <Month> D1 to D2" — same month, e.g. "from Nov 13 to 16"
    _MONTHS = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
               r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|"
               r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
    m = re.search(
        rf"from\s+{_MONTHS}\s+(\d{{1,2}})\s+to\s+(\d{{1,2}})", t
    )
    if m:
        d1, d2 = int(m.group(1)), int(m.group(2))
        if d2 > d1:
            return float(d2 - d1 + 1)

    # "6-8 May 2026" — date range with month
    m = re.search(
        rf"(\d{{1,2}})\s*[–\-]\s*(\d{{1,2}})\s+{_MONTHS}", t
    )
    if m:
        d1, d2 = int(m.group(1)), int(m.group(2))
        if d2 >= d1:
            return float(d2 - d1 + 1)

    # "November 13 to 16" — month + range
    m = re.search(
        rf"{_MONTHS}\s+(\d{{1,2}})\s+to\s+(\d{{1,2}})", t
    )
    if m:
        d1, d2 = int(m.group(1)), int(m.group(2))
        if d2 > d1:
            return float(d2 - d1 + 1)

    # "3-day", "4-days", "four-day"
    _WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                  "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    m = re.search(r"(\d+)\s*[-–]?\s*days?\b", t)
    if m:
        val = int(m.group(1))
        if 1 <= val <= 90:
            return float(val)
    for word, num in _WORD_NUMS.items():
        if re.search(rf"\b{word}[-\s]day", t):
            return float(num)

    # "week-long" / "week long" / "week-long"
    if re.search(r"\bweek[- ]long\b", t):
        return 7.0
    if re.search(r"\btwo[- ]week\b", t):
        return 14.0

    # "for N days" / "over N days"
    m = re.search(r"(?:for|over)\s+(\d+)\s+days?", t)
    if m:
        val = int(m.group(1))
        if 1 <= val <= 90:
            return float(val)

    return None


def extract_project_budget_crore(text: str) -> Optional[float]:
    """
    Extract project/tender budget value in crores (INR).

    Handles:
      "₹500 crore"          → 500.0
      "Rs 2,000 crore"      → 2000.0
      "INR 1.5 lakh crore"  → 100000.0
      "500-crore project"   → 500.0
    """
    t = text.lower()

    # INR prefix variants: rs, rs., inr, ₹
    _CURRENCY = r"(?:rs\.?\s*|inr\s*|₹\s*)"

    patterns_and_mult: List[Tuple[str, float]] = [
        # lakh crore (trillion-scale)
        (rf"{_CURRENCY}(\d[\d,]*(?:\.\d+)?)\s*lakh\s*crore", 1e5),
        (rf"{_CURRENCY}(\d[\d,]*(?:\.\d+)?)\s*crore", 1.0),
        # no currency prefix — "500 crore project/tender/budget/investment"
        (r"(\d[\d,]*(?:\.\d+)?)\s*crore\s+(?:project|tender|budget|investment|bid|contract)", 1.0),
        (r"(\d[\d,]*(?:\.\d+)?)\s*[-–]crore", 1.0),
    ]

    for pattern, mult in patterns_and_mult:
        m = re.search(pattern, t)
        if m:
            try:
                val = float(m.group(1).replace(",", "")) * mult
                if val > 0:
                    return round(val, 2)
            except ValueError:
                pass
    return None


def extract_diesel_signals(text: str) -> Dict[str, Any]:
    """
    Scan text for explicit diesel / generator / power-demand mentions.

    Returns a dict:
      {
        "strength":  int  (0=none, 1=weak, 2=medium, 3=strong),
        "signals":   List[str]  (matched keywords),
        "dg_sets_mentioned": bool,
      }
    """
    t = text.lower()

    strong = [
        "dg set", "diesel generator", "genset", "generator set",
        "diesel tanker", "fuel supply", "diesel pump set",
        "mobile genset", "hired generator",
    ]
    medium = [
        "generator", "power backup", "backup power", "standby power",
        "diesel pump", "diesel consumption", "fuel requirement",
    ]
    weak = [
        "power supply", "power cut", "load shedding", "electricity",
        "grid failure", "power outage", "no power",
    ]

    found: List[str] = []
    for kw in strong:
        if kw in t:
            found.append(kw)
    for kw in medium:
        if kw in t and kw not in found:
            found.append(kw)
    for kw in weak:
        if kw in t and kw not in found:
            found.append(kw)

    strength = 0
    if any(kw in t for kw in strong):
        strength = 3
    elif any(kw in t for kw in medium):
        strength = 2
    elif any(kw in t for kw in weak):
        strength = 1

    dg_mentioned = any(kw in t for kw in ("dg set", "diesel generator", "genset", "generator set"))

    return {
        "strength": strength,
        "signals": found,
        "dg_sets_mentioned": dg_mentioned,
    }


def extract_organizer(text: str) -> Optional[str]:
    """
    Extract organiser name using regex patterns.

    Handles:
      "hosted by AIRIA"
      "organised by Ministry of Agriculture"
      "PHDCCI to host..."  (title prefix)
    """
    # Pattern: action verb + "by" + Org Name
    m = re.search(
        r"(?:hosted|organised|organized|presented|conducted|convened|held)\s+by\s+"
        r"([A-Z][A-Za-z &'\-\.]{3,60}?)(?:\s*[,\.\n]|$)",
        text,
    )
    if m:
        return m.group(1).strip()

    # Pattern: known abbreviation at start of title "AIRIA to host..."
    m = re.match(
        r"^([A-Z][A-Z0-9 &\-\.]{2,30}?)\s+(?:to\s+)?(?:host|organis|organiz|present|conduct|hold)",
        text,
    )
    if m:
        return m.group(1).strip()

    # Pattern: "Ministry of X" / "Department of X"
    m = re.search(
        r"((?:Ministry|Department|Bureau|Commission|Authority|Board|Council)"
        r"\s+of\s+[A-Za-z &]{3,50})",
        text,
    )
    if m:
        return m.group(1).strip()

    return None


# ── Core helpers ─────────────────────────────────────────────────────────────

def geocode_from_location_text(location_text: str) -> Tuple[Optional[LatLong], Optional[str]]:
    """Return (lat_lon, precision) with precision in city|state|unknown."""
    if not location_text or "pending" in location_text.lower():
        return None, None
    head = location_text.split(",")[0].strip().lower()
    if head in _CITY_COORDS:
        return _CITY_COORDS[head], "city"
    blob = _norm(location_text)
    for state, coords in _STATE_COORDS.items():
        if state in blob:
            return coords, "state"
    for token in re.split(r"[,/&]+", location_text.lower()):
        t = token.strip()
        if t in _CITY_COORDS:
            return _CITY_COORDS[t], "city"
    return None, None


def categorize_event(event: EventCandidate) -> Tuple[str, List[str]]:
    """Primary category label + subcategory tag ids."""
    text = _norm(f"{event.event_name} {event.metadata.get('rss_title_original', '')}")
    tags: List[str] = []
    primary = event.event_type.replace("_", " ").title()
    for tag_id, label, keywords in _CATEGORY_RULES:
        if any(kw in text for kw in keywords):
            tags.append(tag_id)
    if not tags:
        tags.append(f"type_{event.event_type}")
    for _tag_id, label, keywords in _CATEGORY_RULES:
        if any(kw in text for kw in keywords):
            primary = label
            break
    return primary, tags


def _parse_iso_day(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def estimate_duration_hours(event: EventCandidate) -> Optional[float]:
    """
    Duration estimation with NLP-based extraction taking priority.

    Priority order:
      1. Metadata period_start/period_end (set during discovery date parsing)
      2. NLP extraction from event title via extract_duration_days()
      3. Heuristic fallback by event_type
    """
    md = event.metadata
    ps = _parse_iso_day(md.get("event_period_start"))
    pe = _parse_iso_day(md.get("event_period_end"))
    if ps and pe and pe >= ps:
        days = (pe - ps).days + 1
        return float(min(days * 18.0, 24.0 * 14))

    # NLP extraction from title
    title = event.event_name
    nlp_days = extract_duration_days(title)
    if nlp_days is not None:
        return float(min(nlp_days * 18.0, 24.0 * 14))

    # Heuristic fallback
    if event.event_type in {"political", "religious"}:
        return 10.0
    if event.event_type in {"infrastructure", "government_event"}:
        return 8.0
    if event.event_type in {"agricultural", "general", "social"}:
        return 6.0
    return 8.0


def estimate_crowd_and_infra(event: EventCandidate) -> Tuple[str, Optional[int], float]:
    """
    Crowd band, point estimate, and infrastructure scale 0–10.

    Now uses NLP-based numeric extraction from title as the primary signal;
    keyword-band matching is the fallback.
    """
    text = _norm(f"{event.event_name} {event.metadata.get('rss_title_original', '')}")

    # ── Infrastructure scale ────────────────────────────────────────────────
    infra = 5.0
    if any(k in text for k in ("highway", "metro", "rail", "corridor", "rrts",
                                "tender", "construction", "expressway", "bridge")):
        infra = 8.0
    elif any(k in text for k in ("expo", "summit", "fair", "stadium", "convention")):
        infra = 7.0
    elif any(k in text for k in ("meeting", "board", "ipo", "egm")):
        infra = 3.0

    # Boost infra score if a large budget is mentioned
    budget = extract_project_budget_crore(event.event_name)
    if budget is not None:
        if budget >= 10_000:
            infra = min(10.0, infra + 2.5)
        elif budget >= 1_000:
            infra = min(10.0, infra + 1.5)
        elif budget >= 100:
            infra = min(10.0, infra + 0.8)

    # ── Crowd size: NLP numeric extraction first ────────────────────────────
    nlp_crowd = extract_crowd_from_text(event.event_name)

    if nlp_crowd is not None:
        # Map extracted number to band
        if nlp_crowd >= 500_000:
            band, mid = "50k+", nlp_crowd
        elif nlp_crowd >= 50_000:
            band, mid = "50k+", nlp_crowd
        elif nlp_crowd >= 10_000:
            band, mid = "10k-50k", nlp_crowd
        elif nlp_crowd >= 2_000:
            band, mid = "2k-10k", nlp_crowd
        elif nlp_crowd >= 500:
            band, mid = "500-2k", nlp_crowd
        else:
            band, mid = "<500", nlp_crowd
        infra_final = min(10.0, infra + (1.5 if nlp_crowd >= 50_000 else 0.5))
        return band, mid, infra_final

    # ── Fallback: keyword-band matching ────────────────────────────────────
    if any(k in text for k in _SCALE_KEYWORDS_HIGH):
        return "50k+", 75_000, min(10.0, infra + 2.0)
    if any(k in text for k in _SCALE_KEYWORDS_MED):
        return "2k-10k", 5_000, infra
    if any(k in text for k in _SCALE_KEYWORDS_LOW):
        return "<500", 250, max(2.0, infra - 1.0)

    # ── Event-type defaults ─────────────────────────────────────────────────
    if event.event_type == "religious":
        return "10k-50k", 20_000, 8.0
    if event.event_type == "political":
        return "2k-10k", 5_000, 6.0
    if event.event_type == "infrastructure":
        return "500-2k", 1_000, 8.0
    if event.event_type == "agricultural":
        return "2k-10k", 4_000, 5.0
    return "500-2k", 1_200, 5.0


def composite_scale_score(
    crowd_mid: Optional[int],
    infra_0_10: float,
    duration_h: float,
    event_type: str,
) -> float:
    """Single 0–100 scale for downstream demand heuristics."""
    crowd_part = 0.0
    if crowd_mid:
        crowd_part = min(40.0, (crowd_mid / 100_000.0) * 40.0)
    infra_part = min(35.0, infra_0_10 * 3.5)
    dur_part = min(25.0, (duration_h / 72.0) * 25.0)
    type_boost = {"infrastructure": 8, "political": 6, "religious": 5}.get(event_type, 0)
    return min(100.0, crowd_part + infra_part + dur_part + type_boost)


def build_enrichment_metadata(
    event: EventCandidate,
    *,
    geocode_precision: Optional[str],
    category_primary: str,
    subcats: List[str],
) -> Dict[str, Any]:
    """
    Build the full enrichment metadata block, now including NLP-extracted signals.
    """
    out = dict(event.metadata)

    # NLP signals on the raw title
    diesel_sigs = extract_diesel_signals(event.event_name)
    organizer = extract_organizer(event.event_name)
    budget_cr = extract_project_budget_crore(event.event_name)
    nlp_crowd = extract_crowd_from_text(event.event_name)
    nlp_duration_days = extract_duration_days(event.event_name)

    out["enrichment"] = {
        "geocode_precision": geocode_precision,
        "category_primary": category_primary,
        "subcategories": subcats,
        "source_agent": "enrichment_agent",
        # NLP-extracted fields
        "nlp_crowd_extracted": nlp_crowd,
        "nlp_duration_days_extracted": nlp_duration_days,
        "nlp_project_budget_crore": budget_cr,
        "nlp_diesel_signal": diesel_sigs,
        "nlp_organizer": organizer,
    }
    return out
