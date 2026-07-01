from __future__ import annotations

import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
import html as html_module
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.core.models import EventCandidate


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]

# Canonical placeholder; discovery drops these rows when require_resolved_location is True.
LOCATION_PENDING = "India (location pending)"

INDIA_CITY_HINTS = [
    "New Delhi",
    "Delhi NCR",
    "Gurugram",
    "Gurgaon",
    "Noida",
    "Ghaziabad",
    "Faridabad",
    "Dwarka",
    "Malappuram",
    "Coimbatore",
    "Kochi",
    "Kozhikode",
    "Thiruvananthapuram",
    "Visakhapatnam",
    "Vijayawada",
    "Mysuru",
    "Mysore",
    "Chandigarh",
    "Amritsar",
    "Ludhiana",
    "Jodhpur",
    "Ranchi",
    "Shimla",
    "Dehradun",
    "Agra",
    "Vadodara",
    "Rajkot",
    "Gandhinagar",
    "Moga",
    "Nashik",
    "Thane",
    "Navi Mumbai",
    "Delhi",
    "Mumbai",
    "Kolkata",
    "Chennai",
    "Bengaluru",
    "Bangalore",
    "Hyderabad",
    "Pune",
    "Ahmedabad",
    "Jaipur",
    "Lucknow",
    "Patna",
    "Indore",
    "Nagpur",
    "Prayagraj",
    "Varanasi",
    "Raipur",
    "Guwahati",
    "Bhopal",
    "Kanpur",
    "Surat",
]

# (lowercase phrase, display form for location_text)
INDIA_STATE_REGION: List[Tuple[str, str]] = [
    ("jammu & kashmir", "Jammu & Kashmir"),
    ("jammu and kashmir", "Jammu & Kashmir"),
    ("andhra pradesh", "Andhra Pradesh"),
    ("arunachal pradesh", "Arunachal Pradesh"),
    ("west bengal", "West Bengal"),
    ("uttar pradesh", "Uttar Pradesh"),
    ("madhya pradesh", "Madhya Pradesh"),
    ("himachal pradesh", "Himachal Pradesh"),
    ("tamil nadu", "Tamil Nadu"),
    ("uttarakhand", "Uttarakhand"),
    ("chhattisgarh", "Chhattisgarh"),
    ("telangana", "Telangana"),
    ("maharashtra", "Maharashtra"),
    ("karnataka", "Karnataka"),
    ("rajasthan", "Rajasthan"),
    ("gujarat", "Gujarat"),
    ("punjab", "Punjab"),
    ("haryana", "Haryana"),
    ("jharkhand", "Jharkhand"),
    ("odisha", "Odisha"),
    ("orissa", "Odisha"),
    ("bihar", "Bihar"),
    ("assam", "Assam"),
    ("kerala", "Kerala"),
    ("goa", "Goa"),
    ("sikkim", "Sikkim"),
    ("manipur", "Manipur"),
    ("meghalaya", "Meghalaya"),
    ("mizoram", "Mizoram"),
    ("nagaland", "Nagaland"),
    ("tripura", "Tripura"),
    ("ladakh", "Ladakh"),
]

KEYWORD_EVENT_TYPE = {
    "rally": "political",
    "election": "political",
    "kumbh": "religious",
    "mela": "religious",
    "festival": "religious",
    "tender": "infrastructure",
    "highway": "infrastructure",
    "bridge": "infrastructure",
    "construction": "infrastructure",
    "wedding": "social",
    "concert": "social",
    "generator": "power_intensive",
    "agriculture": "agricultural",
    "agri": "agricultural",
    "farmer": "agricultural",
    "crop": "agricultural",
    "harvest": "agricultural",
    "krishi": "agricultural",
    "mandi": "agricultural",
    "kisan": "agricultural",
    "food grain": "agricultural",
    "fertilizer": "agricultural",
    "flood": "disaster_response",
    "cyclone": "disaster_response",
    "relief": "disaster_response",
    "outage": "disaster_response",
}

MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def _clean_title(raw: str) -> str:
    title = raw.strip()
    if " - " in title:
        title = title.split(" - ")[0].strip()
    title = re.sub(r"\s+", " ", title)
    title = unicodedata.normalize("NFKC", title)
    # Keep printable text (PIB and other feeds use Hindi/Devanagari; ASCII-stripping
    # used to remove all letters and leave only digits/punctuation).
    title = "".join(ch for ch in title if ch.isprintable())
    return title.strip()


def _letter_count(title: str) -> int:
    return sum(1 for ch in title if unicodedata.category(ch).startswith("L"))


def _digit_ratio(text: str) -> float:
    alnum = sum(1 for c in text if c.isalnum())
    if alnum == 0:
        return 0.0
    return sum(1 for c in text if c.isdigit()) / alnum


def _rss_title_suggests_fetch_better_title(rss_title: str) -> bool:
    """Heuristic: RSS headline is too thin, numeric, or likely boilerplate."""
    if not rss_title.strip():
        return True
    lc = _letter_count(rss_title)
    if lc < 14:
        return True
    if _digit_ratio(rss_title) > 0.42:
        return True
    if len(rss_title.split()) < 4 and lc < 22:
        return True
    low = rss_title.lower()
    if "google news" in low and "|" in rss_title:
        return True
    return False


def _prefer_article_title(article_title: str, rss_title: str) -> bool:
    if not article_title.strip():
        return False
    a, r = _letter_count(article_title), _letter_count(rss_title or "")
    if not (rss_title or "").strip():
        return a >= 3
    if a > r + 2:
        return True
    if _rss_title_suggests_fetch_better_title(rss_title) and a >= max(r, 6):
        return True
    if len(article_title) > len(rss_title) + 12 and a >= r:
        return True
    return False


def _strip_trailing_site_brand(title: str) -> str:
    """Remove trailing ' | Publisher' from HTML document titles when the head is long enough."""
    if "|" not in title:
        return title
    head, tail = title.split("|", 1)
    head, tail = head.strip(), tail.strip()
    if len(head) >= 18 and len(tail) <= 45:
        return head
    return title


_OG_TITLE_META = (
    re.compile(
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']*)["\']',
        re.I | re.DOTALL,
    ),
    re.compile(
        r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\']og:title["\']',
        re.I | re.DOTALL,
    ),
)
_TW_TITLE_META = (
    re.compile(
        r'<meta[^>]+name=["\']twitter:title["\'][^>]+content=["\']([^"\']*)["\']',
        re.I | re.DOTALL,
    ),
    re.compile(
        r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+name=["\']twitter:title["\']',
        re.I | re.DOTALL,
    ),
)


def _first_regex_match(patterns: Tuple[re.Pattern[str], ...], html_text: str) -> Optional[str]:
    for pat in patterns:
        m = pat.search(html_text)
        if m:
            raw = html_module.unescape(m.group(1).strip())
            if raw:
                return raw
    return None


def extract_headline_from_html(html_text: str) -> Optional[str]:
    """Best-effort headline from article HTML (og:title preferred)."""
    for getter in (
        lambda h: _first_regex_match(_OG_TITLE_META, h),
        lambda h: _first_regex_match(_TW_TITLE_META, h),
    ):
        t = getter(html_text)
        if t:
            return t.strip()

    m = re.search(r"<title[^>]*>([^<]{1,600})</title>", html_text, re.I | re.DOTALL)
    if m:
        t = _strip_html(m.group(1))
        t = html_module.unescape(t).strip()
        t = _strip_trailing_site_brand(t)
        if t:
            return t

    m = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.I | re.DOTALL)
    if m:
        t = html_module.unescape(_strip_html(m.group(1))).strip()
        if t and _letter_count(t) >= 4:
            return t
    return None


def fetch_html_for_title(url: str, *, timeout_seconds: float = 8.0, max_bytes: int = 262144) -> Optional[str]:
    """Fetch start of HTML document for meta/title extraction (bounded read)."""
    for _ in range(2):
        headers = {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
        }
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                time.sleep(random.uniform(0.12, 0.45))
                return resp.read(max_bytes).decode("utf-8", errors="ignore")
        except Exception:
            time.sleep(random.uniform(0.35, 0.9))
            continue
    return None


def resolve_title_from_article_page(
    page_url: str,
    *,
    timeout_seconds: float = 8.0,
) -> Optional[str]:
    """Fetch article HTML and extract og:title / twitter:title / <title> / <h1>."""
    if not page_url or not page_url.startswith(("http://", "https://")):
        return None
    html_text = fetch_html_for_title(page_url, timeout_seconds=timeout_seconds)
    if not html_text:
        return None
    return extract_headline_from_html(html_text)


def _extract_text(elem: ET.Element, tag_names: List[str]) -> Optional[str]:
    for tag_name in tag_names:
        found = elem.find(tag_name)
        if found is not None and found.text:
            return found.text.strip()
    return None


def _parse_rss_date(date_text: Optional[str]) -> date:
    if not date_text:
        return date.today()
    try:
        return parsedate_to_datetime(date_text).date()
    except (TypeError, ValueError):
        try:
            return datetime.fromisoformat(date_text.replace("Z", "+00:00")).date()
        except ValueError:
            return date.today()

def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


def _safe_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _infer_year(month: int, day: int, reference_day: date) -> int:
    anchor_day = max(reference_day, date.today())
    candidate = _safe_date(anchor_day.year, month, day)
    if candidate is None:
        return anchor_day.year
    if candidate < anchor_day - timedelta(days=14):
        return anchor_day.year + 1
    return anchor_day.year


def extract_event_date_and_period(text: str, publication_day: date) -> Dict[str, Optional[str]]:
    """Extract date or date range from event text."""
    normalized = re.sub(r"\s+", " ", text).strip()
    normalized_lower = normalized.lower()

    month_regex = (
        r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    )
    day_regex = r"(\d{1,2})(?:st|nd|rd|th)?"

    # Pattern: March 23 to 29, 2026
    range_same_month = re.search(
        rf"{month_regex}\s+{day_regex}\s*(?:to|-|through)\s*{day_regex}(?:,\s*(\d{{4}}))?",
        normalized_lower,
    )
    if range_same_month:
        month_name, start_day_str, end_day_str, year_str = range_same_month.groups()
        month = MONTH_MAP.get(month_name[:3], MONTH_MAP[month_name])
        start_day = int(start_day_str)
        end_day = int(end_day_str)
        year = int(year_str) if year_str else _infer_year(month, start_day, publication_day)
        start_date = _safe_date(year, month, start_day)
        end_date = _safe_date(year, month, end_day)
        if start_date and end_date:
            return {
                "event_date": start_date.isoformat(),
                "period_start": start_date.isoformat(),
                "period_end": end_date.isoformat(),
                "period_text": f"{month_name.title()} {start_day}-{end_day}, {year}",
                "event_date_source": "extracted_from_text_range",
            }

    # Pattern: January 23, 2026 / Mar 1
    month_day = re.search(
        rf"{month_regex}\s+{day_regex}(?:,\s*(\d{{4}}))?",
        normalized_lower,
    )
    if month_day:
        month_name, day_str, year_str = month_day.groups()
        month = MONTH_MAP.get(month_name[:3], MONTH_MAP[month_name])
        day = int(day_str)
        year = int(year_str) if year_str else _infer_year(month, day, publication_day)
        extracted = _safe_date(year, month, day)
        if extracted:
            return {
                "event_date": extracted.isoformat(),
                "period_start": None,
                "period_end": None,
                "period_text": None,
                "event_date_source": "extracted_from_text",
            }

    # Pattern: 30 Oct, 2026 / 14 Dec
    day_month = re.search(
        rf"{day_regex}\s+{month_regex}(?:,\s*(\d{{4}}))?",
        normalized_lower,
    )
    if day_month:
        day_str, month_name, year_str = day_month.groups()
        month = MONTH_MAP.get(month_name[:3], MONTH_MAP[month_name])
        day = int(day_str)
        year = int(year_str) if year_str else _infer_year(month, day, publication_day)
        extracted = _safe_date(year, month, day)
        if extracted:
            return {
                "event_date": extracted.isoformat(),
                "period_start": None,
                "period_end": None,
                "period_text": None,
                "event_date_source": "extracted_from_text",
            }

    # Pattern: April 2026 (month period without specific day)
    month_year = re.search(
        rf"{month_regex}\s+(\d{{4}})",
        normalized_lower,
    )
    if month_year:
        month_name, year_str = month_year.groups()
        month = MONTH_MAP.get(month_name[:3], MONTH_MAP[month_name])
        year = int(year_str)
        start_date = _safe_date(year, month, 1)
        if start_date:
            if month == 12:
                end_date = _safe_date(year + 1, 1, 1) - timedelta(days=1)
            else:
                end_date = _safe_date(year, month + 1, 1) - timedelta(days=1)
            return {
                "event_date": start_date.isoformat(),
                "period_start": start_date.isoformat(),
                "period_end": end_date.isoformat(),
                "period_text": f"{month_name.title()} {year}",
                "event_date_source": "extracted_from_text_period",
            }

    return {
        "event_date": None,
        "period_start": None,
        "period_end": None,
        "period_text": None,
        "event_date_source": "publication_proxy",
    }


def classify_event_type(text: str, default: str = "general") -> str:
    text_lower = text.lower()
    for keyword, event_type in KEYWORD_EVENT_TYPE.items():
        if keyword in text_lower:
            return event_type
    return default


def _state_match_pattern(low: str) -> str:
    parts = low.split()
    return r"\b" + r"\s+".join(re.escape(p) for p in parts) + r"\b"


def infer_location(text: str) -> str:
    """Resolve a coarse India location from free text (title, snippet, article plain text)."""
    if not text or not text.strip():
        return LOCATION_PENDING
    tl = text.lower()
    for city in sorted(INDIA_CITY_HINTS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(city.lower())}\b", tl):
            return f"{city}, India"
    for low, display in sorted(INDIA_STATE_REGION, key=lambda x: len(x[0]), reverse=True):
        if re.search(_state_match_pattern(low), tl):
            return f"{display}, India"
    return LOCATION_PENDING


def _extract_structured_location_strings(html: str) -> str:
    parts: List[str] = []
    for m in re.finditer(
        r'<script[^>]+type\s*=\s*["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.I | re.DOTALL,
    ):
        chunk = m.group(1)
        for field in ("addressLocality", "addressRegion", "streetAddress", "name"):
            for mm in re.finditer(rf'"{re.escape(field)}"\s*:\s*"([^"]*)"', chunk):
                val = html_module.unescape(mm.group(1)).strip()
                if val and len(val) < 200:
                    parts.append(val)
    return " ".join(parts)


def _html_to_plain_snippet(html: str, max_chars: int = 16000) -> str:
    t = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", html)
    t = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", t)
    t = _strip_html(t)
    t = html_module.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:max_chars]


def extract_location_context_from_html(html: str) -> str:
    """Text blobs from JSON-LD address fields and early page body for infer_location."""
    ld = _extract_structured_location_strings(html)
    plain = _html_to_plain_snippet(html)
    return f"{ld} {plain}".strip()


def fetch_text_with_rotation(
    url: str,
    timeout_seconds: int = 10,
    *,
    polite_sleep: bool = True,
) -> Optional[str]:
    for _ in range(2):
        headers = {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en;q=0.9",
        }
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                if polite_sleep:
                    time.sleep(random.uniform(0.25, 0.8))
                return resp.read().decode("utf-8", errors="ignore")
        except Exception:
            if polite_sleep:
                time.sleep(random.uniform(0.5, 1.2))
            else:
                time.sleep(random.uniform(0.05, 0.15))
            continue
    return None


def parse_rss_items(xml_text: str) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return results

    channel_items = root.findall(".//item")
    if channel_items:
        for item in channel_items:
            title = _extract_text(item, ["title"]) or ""
            link = _extract_text(item, ["link"]) or ""
            pub_date = _extract_text(item, ["pubDate", "published", "updated"])
            description = _extract_text(item, ["description"]) or ""
            if title and link:
                results.append(
                    {
                        "title": title,
                        "link": link,
                        "pub_date": pub_date or "",
                        "description": description,
                    }
                )
        return results

    atom_entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for entry in atom_entries:
        title = _extract_text(entry, ["{http://www.w3.org/2005/Atom}title"]) or ""
        link_elem = entry.find("{http://www.w3.org/2005/Atom}link")
        link = link_elem.get("href", "") if link_elem is not None else ""
        pub_date = _extract_text(
            entry,
            [
                "{http://www.w3.org/2005/Atom}published",
                "{http://www.w3.org/2005/Atom}updated",
            ],
        )
        description = _extract_text(entry, ["{http://www.w3.org/2005/Atom}summary"]) or ""
        if title and link:
            results.append(
                {
                    "title": title,
                    "link": link,
                    "pub_date": pub_date or "",
                    "description": description,
                }
            )
    return results


def google_news_rss_url(query: str) -> str:
    encoded = urllib.parse.quote_plus(query)
    return f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en"


def run_rss_query_batches_parallel(
    queries: List[str],
    worker: Callable[[str], List[EventCandidate]],
    *,
    max_workers: int,
) -> List[EventCandidate]:
    """Run independent RSS query jobs in parallel (I/O bound). max_workers<=1 keeps order and is sequential."""
    if max_workers <= 1:
        out: List[EventCandidate] = []
        for q in queries:
            out.extend(worker(q))
        return out
    out: List[EventCandidate] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(worker, q) for q in queries]
        for fut in as_completed(futures):
            out.extend(fut.result())
    return out


def build_candidates_from_rss(
    rss_url: str,
    *,
    source: str,
    source_channel: str,
    retrieval_strategy: str,
    default_event_type: str,
    max_items: int = 5,
    recency_days: int = 180,
    refine_title_from_article: bool = True,
    refine_title_timeout: float = 8.0,
    refine_location_from_article: bool = True,
    rss_timeout_seconds: int = 10,
    rss_polite_sleep: bool = True,
    parallel_article_fetches: int = 0,
) -> List[EventCandidate]:
    xml_text = fetch_text_with_rotation(
        rss_url,
        timeout_seconds=rss_timeout_seconds,
        polite_sleep=rss_polite_sleep,
    )
    if not xml_text:
        return []

    raw_items = parse_rss_items(xml_text)

    # Pre-fetch article HTMLs in parallel to eliminate serial per-item blocking.
    # Only activated when parallel_article_fetches > 1 and HTML refinement is needed.
    _prefetched: Dict[str, Optional[str]] = {}
    _need_html = refine_title_from_article or refine_location_from_article
    if _need_html and parallel_article_fetches > 1:
        _fetch_links = [
            item.get("link", "").strip()
            for item in raw_items[: max_items * 2]
            if item.get("link", "").strip().startswith(("http://", "https://"))
        ]
        if _fetch_links:
            with ThreadPoolExecutor(max_workers=min(parallel_article_fetches, len(_fetch_links))) as _pool:
                _fut_map = {
                    _pool.submit(fetch_html_for_title, u, timeout_seconds=refine_title_timeout): u
                    for u in _fetch_links
                }
                for _fut in as_completed(_fut_map):
                    _u = _fut_map[_fut]
                    try:
                        _prefetched[_u] = _fut.result()
                    except Exception:
                        _prefetched[_u] = None

    candidates: List[EventCandidate] = []
    dedupe_keys = set()
    min_allowed_date = date.today() - timedelta(days=max(1, recency_days))
    for item in raw_items:
        link = (item.get("link") or "").strip()
        rss_title_raw = _clean_title(item["title"])
        title_source = "rss"
        rss_original = rss_title_raw

        title = rss_title_raw
        page_html: Optional[str] = _prefetched.get(link) if _prefetched else None

        def _ensure_article_html() -> Optional[str]:
            nonlocal page_html
            if page_html is None and link and link.startswith(("http://", "https://")):
                page_html = fetch_html_for_title(
                    link, timeout_seconds=refine_title_timeout
                )
            return page_html

        if refine_title_from_article and link:
            need_page_title = (
                not title
                or _letter_count(title) < 3
                or _rss_title_suggests_fetch_better_title(title)
            )
            if need_page_title:
                h = _ensure_article_html()
                if h:
                    page_headline = extract_headline_from_html(h)
                    if page_headline:
                        candidate = _clean_title(page_headline)
                        if _letter_count(candidate) >= 3 and _prefer_article_title(
                            candidate, rss_title_raw
                        ):
                            title = candidate
                            title_source = "article_page"

        description_text = _strip_html(item.get("description", ""))
        merged_text = f"{title} {description_text}"
        loc = infer_location(merged_text)
        loc_source = "rss_text"
        if (
            loc == LOCATION_PENDING
            and refine_location_from_article
            and link
            and link.startswith(("http://", "https://"))
        ):
            h = _ensure_article_html()
            if h:
                loc2 = infer_location(f"{merged_text} {extract_location_context_from_html(h)}")
                if loc2 != LOCATION_PENDING:
                    loc = loc2
                    loc_source = "article_html"
        publication_day = _parse_rss_date(item.get("pub_date"))

        if not title or _letter_count(title) < 3:
            continue
        if publication_day < min_allowed_date:
            continue

        extracted = extract_event_date_and_period(merged_text, publication_day)
        event_day = (
            date.fromisoformat(extracted["event_date"])
            if extracted["event_date"]
            else publication_day
        )

        dedupe_key = (title.lower(), event_day.isoformat())
        if dedupe_key in dedupe_keys:
            continue
        dedupe_keys.add(dedupe_key)

        meta: Dict[str, Any] = {
            "source_channel": source_channel,
            "source_url": link or item.get("link"),
            "retrieval_strategy": retrieval_strategy,
            "date_is_publication_proxy": extracted["event_date_source"] == "publication_proxy",
            "event_date_source": extracted["event_date_source"],
            "event_period_start": extracted["period_start"],
            "event_period_end": extracted["period_end"],
            "event_period_text": extracted["period_text"],
            "source_publication_date": publication_day.isoformat(),
            "event_name_source": title_source,
        }
        if title_source == "article_page" and rss_original != title:
            meta["rss_title_original"] = rss_original
        meta["location_text_source"] = loc_source

        candidates.append(
            EventCandidate(
                event_name=title,
                event_date=event_day,
                location_text=loc,
                event_type=classify_event_type(merged_text, default=default_event_type),
                source=source,
                metadata=meta,
            )
        )
        if len(candidates) >= max_items:
            break
    return candidates
