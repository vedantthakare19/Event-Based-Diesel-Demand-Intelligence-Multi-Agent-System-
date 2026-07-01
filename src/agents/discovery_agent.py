from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
import logging
import re
import time
from typing import Dict, List, Optional, Tuple

from src.agents.base_agent import BaseAgent
from src.agents.discovery_sources.general_events_source_agent import GeneralEventsSourceAgent
from src.agents.discovery_sources.government_portals_source_agent import (
    GovernmentPortalsSourceAgent,
)
from src.agents.discovery_sources.india_news_direct_rss_agent import IndiaNewsDirectRSSAgent
from src.agents.discovery_sources.retrieval_utils import LOCATION_PENDING
from src.agents.discovery_sources.social_events_source_agent import SocialEventsSourceAgent
from src.core.models import EventCandidate

_log = logging.getLogger(__name__)

# Generic placeholder must not count as an India signal (substring "india").
_LOCATION_PENDING_LOWER = LOCATION_PENDING.lower()

# Title-only: foreign venues / US-local stories (strict). Phrases checked with substring; words use word boundaries.
_NON_INDIA_TITLE_PHRASES = [
    "across the u.s.",
    "across the us",
    "across america",
    "in the u.s.",
    "in the us",
    "united states",
    "u.s. protest",
    "no kings",
    "los angeles",
    "new york",
    "san francisco",
    "washington dc",
    "silicon valley",
    "hong kong",
    "new zealand",
    "south korea",
    "north korea",
    "saudi arabia",
    "south africa",
    "sri lanka",
    "united kingdom",
    "costa rica",
    "puerto rico",
    "latin america",
    "middle east",
    "las vegas",
    "indian wells",
]

_NON_INDIA_TITLE_WORDS = [
    "london",
    "paris",
    "berlin",
    "rome",
    "madrid",
    "dublin",
    "ireland",
    "scotland",
    "wales",
    "england",
    "britain",
    "shanghai",
    "beijing",
    "shenzhen",
    "guangzhou",
    "taipei",
    "tokyo",
    "osaka",
    "seoul",
    "singapore",
    "bangkok",
    "jakarta",
    "manila",
    "dubai",
    "doha",
    "sydney",
    "melbourne",
    "toronto",
    "vancouver",
    "montreal",
    "chicago",
    "philadelphia",
    "philly",
    "houston",
    "phoenix",
    "dallas",
    "austin",
    "denver",
    "seattle",
    "boston",
    "atlanta",
    "miami",
    "detroit",
    "portland",
    "nashville",
    "regina",
    "orlando",
    "pittsburgh",
    "cleveland",
    "brooklyn",
    "manhattan",
    "wwdc",
    "california",
    "texas",
    "florida",
    "pennsylvania",
    "ohio",
    "michigan",
    "illinois",
    "arizona",
    "massachusetts",
    "tennessee",
    "colorado",
    "missouri",
    "maryland",
    "wisconsin",
    "minnesota",
    "louisiana",
    "alabama",
    "kentucky",
    "oklahoma",
    "connecticut",
    "utah",
    "nevada",
    "iowa",
    "arkansas",
    "mississippi",
    "kansas",
    "afghanistan",
    "australia",
    "bangladesh",
    "bhutan",
    "brazil",
    "canada",
    "china",
    "france",
    "germany",
    "indonesia",
    "iran",
    "iraq",
    "italy",
    "japan",
    "malaysia",
    "mexico",
    "myanmar",
    "nepal",
    "pakistan",
    "qatar",
    "russia",
    "spain",
    "thailand",
    "turkey",
    "uae",
    "uk",
    "ukraine",
    "vietnam",
    "usa",
    "nigeria",
    "kenya",
    "egypt",
    "israel",
    "poland",
    "sweden",
    "norway",
    "denmark",
    "finland",
    "belgium",
    "austria",
    "portugal",
    "greece",
    "czech",
    "romania",
    "hungary",
    "chile",
    "colombia",
    "peru",
    "venezuela",
    "argentina",
]


class DiscoveryAgent(BaseAgent):
    """
    Discovers raw event candidates by coordinating domain-specific source agents.
    Merges and deduplicates events into a single unified output.
    """

    def __init__(self) -> None:
        self.social_events_agent = SocialEventsSourceAgent()
        self.government_portals_agent = GovernmentPortalsSourceAgent()
        self.general_events_agent = GeneralEventsSourceAgent()
        self.india_news_direct_agent = IndiaNewsDirectRSSAgent()

    @property
    def name(self) -> str:
        return "discovery_agent"

    @staticmethod
    def _event_key(event: EventCandidate) -> Tuple[str, date, str]:
        return (
            event.event_name.strip().lower(),
            event.event_date,
            event.location_text.strip().lower(),
        )

    @staticmethod
    def _merge_metadata(base: Dict, incoming: Dict) -> Dict:
        merged = dict(base)
        for key, value in incoming.items():
            if key not in merged:
                merged[key] = value
            elif merged[key] != value:
                merged[f"alt_{key}"] = value
        return merged

    # Minimum actionable lead time: events starting within this many days are already
    # too close for pre-sales outreach (DG logistics typically need ≥7 days to arrange).
    _MIN_DAYS_OUT_FLOOR: int = 7

    @staticmethod
    def _is_in_upcoming_window(
        event: EventCandidate,
        *,
        today: date,
        min_months: int,
        max_months: int,
        require_extracted_date: bool,
        min_days_out_floor: int = 7,
    ) -> bool:
        if require_extracted_date and event.metadata.get("event_date_source") == "publication_proxy":
            return False
        # Hard floor: never surface events within min_days_out_floor days — too late to act.
        min_days = max(min_days_out_floor, min_months * 30)
        max_days = max(min_days, max_months * 30)
        window_start = today + timedelta(days=min_days)
        window_end = today + timedelta(days=max_days)
        return window_start <= event.event_date <= window_end

    # ── Tiered keyword lists for relevance scoring ─────────────────────────────
    # Tier 1: direct diesel/power equipment signals — these almost always
    # indicate a real operational event that WILL consume diesel.
    _TIER1_KEYWORDS = [
        "generator", "genset", "dg set", "diesel", "fuel supply",
        "power backup", "power outage", "outage", "backup power",
    ]
    # Tier 2: strong event-type keywords — high correlation with diesel demand
    _TIER2_KEYWORDS = [
        "rally", "election", "poll", "tender", "procurement",
        "construction", "highway", "mela", "kumbh", "expo",
        "infrastructure", "kisan", "krishi", "farmer", "wedding",
        "festival", "relief", "disaster", "flood", "roadshow",
    ]
    # Tier 3: moderate context signals — commonly appear in diesel-relevant events
    _TIER3_KEYWORDS = [
        "summit", "fair", "conference", "camp", "project", "exhibition",
        "agriculture", "agri", "crop", "harvest", "mandi", "fertilizer",
        "power", "bridge", "campaign", "metro", "corridor",
        "farming", "public meeting", "inaugurat",
    ]
    # Anti-keywords: strong negative signals — these rarely accompany diesel events
    _ANTI_KEYWORDS = [
        "court order", "high court", "supreme court", "verdict", "hc order",
        "gst revenue", "gdp", "income tax", "cbdt", "sebi", "rbi rate",
        "textbook", "ncert", "syllabus", "curriculum",
        "film release", "song release", "box office", "album",
        "obituary", "condolence", "death anniversary",
        "inflation rate", "exchange rate", "repo rate",
        "stock market", "sensex", "nifty", "ipo", "share price",
        "import duty", "customs duty", "fiscal deficit",
    ]

    @staticmethod
    def _relevance_score(event: EventCandidate) -> int:
        """
        Multi-tier relevance score (range roughly -14 to +30).

        Improvements over the previous binary approach:
          - Tiered keywords: direct diesel signals (+4 each) count more than
            generic event keywords (+2 each) or contextual keywords (+1 each).
          - Cumulative: 3 keywords in a title score higher than 1 keyword
            (was capped at a flat +2 regardless of count).
          - Anti-keywords: court rulings, tax news, education policy etc.
            actively drag the score down (-3 each).
          - Graduated event_type bonus: infrastructure/political +3,
            religious/agricultural +2, social +1, general/unknown 0.
          - Source quality bonus: .gov.in +3, government_portals +2,
            india_news_direct (publisher feed) +1.
          - Description text included: catches signals absent from short titles.
        """
        title = event.event_name.lower().strip()
        desc = (event.metadata.get("description", "") or "").lower()
        text = f"{title} {desc}"
        score = 0

        # ── Tier 1: direct diesel/equipment signals (+4 each, capped +12) ────
        t1 = sum(1 for kw in DiscoveryAgent._TIER1_KEYWORDS if kw in text)
        score += min(12, t1 * 4)

        # ── Tier 2: strong event keywords (+2 each, capped +10) ──────────────
        t2 = sum(1 for kw in DiscoveryAgent._TIER2_KEYWORDS if kw in text)
        score += min(10, t2 * 2)

        # ── Tier 3: moderate context signals (+1 each, capped +5) ────────────
        t3 = sum(1 for kw in DiscoveryAgent._TIER3_KEYWORDS if kw in text)
        score += min(5, t3 * 1)

        # ── Anti-keywords (-3 each, capped -12) ─────────────────────────────
        anti = sum(1 for kw in DiscoveryAgent._ANTI_KEYWORDS if kw in text)
        score -= min(12, anti * 3)

        # ── Graduated event_type bonus ────────────────────────────────────────
        if event.event_type in {"political", "infrastructure", "disaster_response", "power_intensive"}:
            score += 3
        elif event.event_type in {"religious", "agricultural", "industrial"}:
            score += 2
        elif event.event_type in {"social"}:
            score += 1
        # "general" and "government_event" get 0

        # ── Location resolved ─────────────────────────────────────────────────
        if event.location_text and event.location_text != LOCATION_PENDING:
            score += 1

        # ── Source quality bonus ──────────────────────────────────────────────
        source_url = str(event.metadata.get("source_url", "")).lower()
        if ".gov.in" in source_url:
            score += 3
        elif event.source == "government_portals":
            score += 2
        elif event.source == "india_news_direct":
            score += 1

        # ── Title quality penalties ───────────────────────────────────────────
        alpha_count = sum(c.isalpha() for c in title)
        total_count = max(1, len(title))
        digit_ratio = sum(c.isdigit() for c in title) / total_count
        if alpha_count < 5:
            score -= 2
        if digit_ratio > 0.4:
            score -= 2

        return score

    _INDIA_GEO_TERMS = [
        "india",
        "indian",
        "bharat",
        "delhi",
        "mumbai",
        "kolkata",
        "chennai",
        "bengaluru",
        "bangalore",
        "hyderabad",
        "pune",
        "ahmedabad",
        "jaipur",
        "lucknow",
        "patna",
        "indore",
        "nagpur",
        "guwahati",
        "bhopal",
        "surat",
        "goa",
        "kerala",
        "tamil nadu",
        "karnataka",
        "maharashtra",
        "uttar pradesh",
        "bihar",
        "rajasthan",
        "odisha",
        "assam",
        "west bengal",
        "madhya pradesh",
        "andhra pradesh",
        "telangana",
        "punjab",
        "haryana",
        "jharkhand",
        "chhattisgarh",
        "jammu",
        "ladakh",
        "uttarakhand",
        "himachal",
        "meghalaya",
        "tripura",
        "manipur",
        "nagaland",
        "mizoram",
        "arunachal",
        "sikkim",
        "rbi",
        "eci",
        "rupee",
        "rupees",
        "crore",
        "crores",
        "lakh",
        "lakhs",
    ]

    @staticmethod
    def _non_india_title(title: str) -> bool:
        """True if the title clearly refers to a non-India venue (strict, title-only)."""
        name = title.lower().strip()
        for phrase in _NON_INDIA_TITLE_PHRASES:
            if phrase in name:
                return True
        for w in _NON_INDIA_TITLE_WORDS:
            if re.search(rf"\b{re.escape(w)}\b", name):
                return True
        return False

    @staticmethod
    def _india_context_text(event: EventCandidate) -> str:
        """Title plus location only when location is not the generic India placeholder."""
        title = event.event_name.lower().strip()
        loc = event.location_text.strip().lower()
        if loc == _LOCATION_PENDING_LOWER:
            return title
        return f"{title} {loc}"

    @classmethod
    def _context_has_india_signal(cls, ctx: str) -> bool:
        for term in cls._INDIA_GEO_TERMS:
            if " " in term:
                if term in ctx:
                    return True
            elif len(term) <= 5:
                if re.search(rf"\b{re.escape(term)}\b", ctx):
                    return True
            elif term in ctx:
                return True
        return False

    # ── PIB / government press-release patterns that are NOT diesel-intensive events ──
    # English patterns (lowercase substring match)
    _NON_EVENT_PHRASES_EN = [
        "parliamentary question",
        "press release on",
        "review meeting",
        "foundation day",
        "award ceremony",
        "film screening",
        "condolence",
        "cabinet approves",
        "cabinet approved",
        "policy notification",
        "notification issued",
        "budget allocation",
        "tax act",
        "amendment act",
        "ordinance",
        "lok sabha question",
        "rajya sabha question",
        "parliament question",
        # Financial / regulatory / legal news — not diesel events
        "gst revenue",
        "gaar exemption",
        "income tax",
        "cbdt",
        "sebi",
        "rbi rate",
        "repo rate",
        "inflation rate",
        "import duty",
        "export duty",
        "trade deal",
        "pmi survey",
        "gdp growth",
        "fiscal deficit",
        "customs duty",
        "exchange rate",
        # Court / legal / entertainment — not diesel events
        "high court orders",
        "supreme court",
        "hc orders",
        "hc says",
        "hc rules",
        "court rules",
        "court orders",
        "court verdict",
        "hc verdict",
        # Education / administrative — not diesel events
        "textbooks aligned",
        "new textbook",
        "ncert",
        "syllabus",
        "roll out by",
        "school curriculum",
        # Policy / governance announcements — not operational diesel events
        "extends support for",
        "removes import",
        "extends deadline",
        "notifies rules",
        "amends rules",
    ]
    # Hindi substrings found in PIB titles (non-event press releases)
    _NON_EVENT_PHRASES_HI = [
        "संसदीय प्रश्न",        # parliamentary question
        "संसद का प्रश्न",        # parliament question
        "समीक्षा बैठक",          # review meeting
        "स्थापना दिवस",          # foundation day
        "अलंकरण समारोह",        # investiture ceremony
        "विशेष स्क्रीनिंग",      # special screening
        "प्रेस विज्ञप्ति",       # press release
        "अधिसूचना जारी",         # notification issued
        "बजट आवंटन",             # budget allocation
        "कर अधिनियम",            # tax act
        "आयकर अधिनियम",         # income tax act
        "अनुमोदित",              # approved/sanctioned
        "की बैठक की अध्यक्षता", # chaired a meeting of
        "ने भेंट की",            # paid a visit (X met Y)
        "से भेंट की",            # paid a visit to Y
        "ने ली",                 # took review
        "स्व-गणना",              # self-enumeration (census form filling)
        "प्रपत्र भरा",           # filled the form
        "लेख साझा किया",         # shared an article
        "बजट का पूरा उपयोग",    # full budget utilisation (finance announcements)
        "वित्त वर्ष",            # financial year (budget circulars)
        "ने कहा",               # said / quoted (speech excerpts)
        "लागू हुआ",              # came into effect (acts/policies)
    ]

    @classmethod
    def _is_non_event_press_release(cls, event: EventCandidate) -> bool:
        """Return True if the event looks like a government press release / admin notice
        rather than a diesel-intensive operational event."""
        title = event.event_name.lower()
        for phrase in cls._NON_EVENT_PHRASES_EN:
            if phrase in title:
                return True
        # Check original (non-lowercased) title for Hindi Unicode patterns
        raw_title = event.event_name
        for phrase in cls._NON_EVENT_PHRASES_HI:
            if phrase in raw_title:
                return True
        return False

    @staticmethod
    def _is_india_relevant(event: EventCandidate) -> bool:
        if DiscoveryAgent._non_india_title(event.event_name):
            return False

        ctx = DiscoveryAgent._india_context_text(event)
        source_url = str(event.metadata.get("source_url", "")).lower()

        if DiscoveryAgent._context_has_india_signal(ctx):
            return True

        if ".gov.in" in source_url:
            return True

        return False

    @staticmethod
    def _contains_other_country_name(event_name: str) -> bool:
        """Same strict foreign-venue rules as _non_india_title (kept for payload toggles)."""
        return DiscoveryAgent._non_india_title(event_name)

    def run(self, payload: Optional[dict] = None) -> List[EventCandidate]:
        payload = payload or {}
        today = payload.get("today", date.today())
        upcoming_min_months = int(payload.get("upcoming_min_months", 0))
        upcoming_max_months = int(payload.get("upcoming_max_months", 12))
        apply_upcoming_filter = bool(payload.get("apply_upcoming_filter", True))
        require_extracted_event_date = bool(payload.get("require_extracted_event_date", False))
        apply_relevance_filter = bool(payload.get("apply_relevance_filter", True))
        min_relevance_score = int(payload.get("min_relevance_score", 3))
        apply_india_filter = bool(payload.get("apply_india_filter", True))
        exclude_other_country_names = bool(payload.get("exclude_other_country_names", True))
        require_resolved_location = bool(payload.get("require_resolved_location", True))

        fast = bool(payload.get("fast_discovery", False))
        retrieval_payload = {
            "today": today,
            "max_items_per_query": int(payload.get("max_items_per_query", 32)),
            "query_cap_per_source": int(payload.get("query_cap_per_source", 32)),
            "refine_title_from_article": bool(payload.get("refine_title_from_article", not fast)),
            "refine_title_timeout": float(payload.get("refine_title_timeout", 8.0)),
            "refine_location_from_article": bool(
                payload.get("refine_location_from_article", not fast)
            ),
            "rss_recency_days": int(payload.get("rss_recency_days", 180)),
            "rss_timeout_seconds": int(payload.get("rss_timeout_seconds", 8 if fast else 10)),
            "rss_polite_sleep": bool(payload.get("rss_polite_sleep", not fast)),
        }
        if "parallel_rss_workers" in payload:
            retrieval_payload["parallel_rss_workers"] = max(0, int(payload["parallel_rss_workers"]))
        elif fast:
            retrieval_payload["parallel_rss_workers"] = 8
        else:
            retrieval_payload["parallel_rss_workers"] = 0

        # parallel_article_fetches: number of threads for per-item article HTML prefetch.
        # Default 6 in fast mode (no-op since refine_title is off), and 6 in full mode to
        # pipeline article fetches instead of blocking serially per item.
        if "parallel_article_fetches" in payload:
            retrieval_payload["parallel_article_fetches"] = max(0, int(payload["parallel_article_fetches"]))
        else:
            retrieval_payload["parallel_article_fetches"] = 6

        if fast:
            retrieval_payload["max_items_per_query"] = min(
                retrieval_payload["max_items_per_query"], 16
            )
            retrieval_payload["query_cap_per_source"] = min(
                retrieval_payload["query_cap_per_source"], 16
            )
            _log.info(
                "DiscoveryAgent: FAST mode — no article HTML fetches, smaller caps, parallel RSS; "
                "titles/locations may be noisier than full mode."
            )

        raw_events: List[EventCandidate] = []
        t_disc = time.perf_counter()
        _log.info(
            "DiscoveryAgent: fast=%s parallel_workers=%s polite_sleep=%s max_items=%s query_cap=%s refine_title=%s parallel_article=%s",
            fast,
            retrieval_payload["parallel_rss_workers"],
            retrieval_payload["rss_polite_sleep"],
            retrieval_payload["max_items_per_query"],
            retrieval_payload["query_cap_per_source"],
            retrieval_payload["refine_title_from_article"],
            retrieval_payload["parallel_article_fetches"],
        )

        # Build list of (name, agent) for all enabled sources and run them in parallel.
        # Each source agent is I/O-bound (network), so threading gives near-linear speedup.
        _source_jobs = [
            ("social_events",     self.social_events_agent,     payload.get("enable_social_events", True)),
            ("government_portals",self.government_portals_agent, payload.get("enable_government_portals", True)),
            ("general_events",    self.general_events_agent,     payload.get("enable_general_events", True)),
            ("india_news_direct", self.india_news_direct_agent,  payload.get("enable_india_news_direct", True)),
        ]
        active_sources = [(n, a) for n, a, enabled in _source_jobs if enabled]
        _log.info("DiscoveryAgent: running %d source agents in parallel", len(active_sources))

        with ThreadPoolExecutor(max_workers=len(active_sources)) as _src_pool:
            _src_futures = {
                _src_pool.submit(agent.run, retrieval_payload): name
                for name, agent in active_sources
            }
            for _fut in as_completed(_src_futures):
                _src_name = _src_futures[_fut]
                try:
                    batch = _fut.result()
                    raw_events.extend(batch)
                    _log.info(
                        "DiscoveryAgent: source %s finished +%d candidates, total raw=%d",
                        _src_name, len(batch), len(raw_events),
                    )
                except Exception as _exc:
                    _log.warning("DiscoveryAgent: source %s raised an error: %s", _src_name, _exc)

        _log.info("DiscoveryAgent: all sources combined raw=%d in %.1fs", len(raw_events), time.perf_counter() - t_disc)

        deduped: Dict[Tuple[str, date, str], EventCandidate] = {}
        for event in raw_events:
            key = self._event_key(event)
            if key not in deduped:
                event.metadata = {
                    **event.metadata,
                    "all_detected_sources": [event.source],
                }
                deduped[key] = event
                continue

            existing = deduped[key]
            all_sources = existing.metadata.get("all_detected_sources", [existing.source])
            if event.source not in all_sources:
                all_sources.append(event.source)

            existing.metadata = self._merge_metadata(existing.metadata, event.metadata)
            existing.metadata["all_detected_sources"] = all_sources
            existing.source = "+".join(sorted(all_sources))

        merged_events = list(deduped.values())
        _log.info("DiscoveryAgent: after dedup %d unique events", len(merged_events))

        # Source-diversity score: how many distinct discovery agents independently
        # found this event. 1 = single agent (lower confidence); 2–3 = corroborated.
        _KNOWN_AGENTS = {"social_events", "government_portals", "general_events"}
        for event in merged_events:
            all_src = event.metadata.get("all_detected_sources") or [event.source]
            agent_hits = len({s for s in all_src if s in _KNOWN_AGENTS})
            event.metadata["source_diversity_score"] = agent_hits

        if apply_relevance_filter:
            relevant_events: List[EventCandidate] = []
            for event in merged_events:
                score = self._relevance_score(event)
                event.metadata = {**event.metadata, "relevance_score": score}
                if score >= min_relevance_score:
                    relevant_events.append(event)
            merged_events = relevant_events
            _log.info("DiscoveryAgent: after relevance filter %d events", len(merged_events))

        if apply_india_filter:
            india_events: List[EventCandidate] = []
            for event in merged_events:
                if self._is_india_relevant(event):
                    india_events.append(event)
            merged_events = india_events
            _log.info("DiscoveryAgent: after India filter %d events", len(merged_events))

        if exclude_other_country_names:
            merged_events = [
                event
                for event in merged_events
                if not self._contains_other_country_name(event.event_name)
            ]
            _log.info("DiscoveryAgent: after non-India title strip %d events", len(merged_events))

        # Drop government press releases / admin notices that are not operational events.
        before_pr_filter = len(merged_events)
        merged_events = [
            event for event in merged_events
            if not self._is_non_event_press_release(event)
        ]
        _log.info(
            "DiscoveryAgent: after non-event press-release filter %d events (dropped %d)",
            len(merged_events),
            before_pr_filter - len(merged_events),
        )

        if require_resolved_location:
            merged_events = [
                event
                for event in merged_events
                if (event.location_text or "").strip() != LOCATION_PENDING
            ]
            _log.info("DiscoveryAgent: after require_resolved_location %d events", len(merged_events))

        if not apply_upcoming_filter:
            _log.info("DiscoveryAgent: final %d events (upcoming filter off)", len(merged_events))
            return merged_events

        min_days_out_floor = int(payload.get("min_days_out_floor", self._MIN_DAYS_OUT_FLOOR))
        final = [
            event
            for event in merged_events
            if self._is_in_upcoming_window(
                event,
                today=today,
                min_months=upcoming_min_months,
                max_months=upcoming_max_months,
                require_extracted_date=require_extracted_event_date,
                min_days_out_floor=min_days_out_floor,
            )
        ]
        _log.info("DiscoveryAgent: final %d events after upcoming window filter", len(final))
        return final
