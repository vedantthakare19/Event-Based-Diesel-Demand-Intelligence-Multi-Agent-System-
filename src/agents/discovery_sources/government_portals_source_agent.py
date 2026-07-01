import logging
import time
from datetime import date, timedelta
from typing import List, Optional

from src.agents.base_agent import BaseAgent
from src.agents.discovery_sources.retrieval_utils import (
    build_candidates_from_rss,
    google_news_rss_url,
    run_rss_query_batches_parallel,
)
from src.core.models import EventCandidate

_log = logging.getLogger(__name__)


class GovernmentPortalsSourceAgent(BaseAgent):
    """
    Retrieves events from government portals and procurement systems.
    Current implementation is synthetic scaffolding with source annotations.
    """

    @property
    def name(self) -> str:
        return "government_portals_source_agent"

    def run(self, payload: Optional[dict] = None) -> List[EventCandidate]:
        payload = payload or {}
        today = payload.get("today", date.today())
        max_items = int(payload.get("max_items_per_query", 20))
        query_cap = int(payload.get("query_cap_per_source", 40))
        month_markers = [
            (today + timedelta(days=30 * i)).strftime("%B %Y") for i in range(1, 6)
        ]

        discovered: List[EventCandidate] = []
        rss_opts = {
            "refine_title_from_article": bool(payload.get("refine_title_from_article", True)),
            "refine_title_timeout": float(payload.get("refine_title_timeout", 8.0)),
            "refine_location_from_article": bool(payload.get("refine_location_from_article", True)),
            "recency_days": int(payload.get("rss_recency_days", 180)),
            "rss_timeout_seconds": int(payload.get("rss_timeout_seconds", 10)),
            "rss_polite_sleep": bool(payload.get("rss_polite_sleep", True)),
            "parallel_article_fetches": int(payload.get("parallel_article_fetches", 0)),
        }
        parallel = int(payload.get("parallel_rss_workers", 0) or 0)

        t_all = time.perf_counter()
        _log.info("government_portals: fetching PIB RSS feed...")
        t0 = time.perf_counter()
        discovered.extend(
            build_candidates_from_rss(
                rss_url="https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3",
                source="government_portals",
                source_channel="pib_rss",
                retrieval_strategy="official_rss_with_user_agent_rotation",
                default_event_type="government_event",
                max_items=max_items,
                **rss_opts,
            )
        )
        _log.info(
            "government_portals: PIB done — %d candidates (%.1fs)",
            len(discovered),
            time.perf_counter() - t0,
        )

        # Tender-focused query via Google News index for government domains.
        tender_queries = [
            "site:eprocure.gov.in tender highway India",
            "site:gem.gov.in diesel generator tender India",
            "state e procurement portal tender India construction",
            "India irrigation project tender upcoming",
            "India railways infrastructure tender latest",
            "India agriculture tender procurement",
            "India fertilizer procurement tender",
            "India food grain procurement tender",
            "India mandi infrastructure tender",
            "India cold storage project tender",
            "India road project tender April 2026",
            "India diesel genset procurement May 2026",
            "India infrastructure bid submission June 2026",
            "India public works tender July 2026",
            "India EPC contract tender August 2026",
            "India government tender scheduled on",
        ]
        for marker in month_markers:
            tender_queries.append(f"India infrastructure tender {marker}")
            tender_queries.append(f"India procurement bid submission {marker}")
        tender_queries = tender_queries[:query_cap]
        _log.info(
            "government_portals: %d tender Google News RSS queries (parallel_workers=%s)...",
            len(tender_queries),
            parallel if parallel > 1 else "sequential",
        )
        t1 = time.perf_counter()

        def _one_tender(query: str) -> List[EventCandidate]:
            return build_candidates_from_rss(
                rss_url=google_news_rss_url(query),
                source="government_portals",
                source_channel="procurement_news_index",
                retrieval_strategy="google_news_rss_tender_query",
                default_event_type="infrastructure",
                max_items=max_items,
                **rss_opts,
            )

        n_before_tender = len(discovered)
        if parallel > 1:
            tender_batch = run_rss_query_batches_parallel(
                tender_queries, _one_tender, max_workers=parallel
            )
            discovered.extend(tender_batch)
        else:
            for qi, query in enumerate(tender_queries):
                discovered.extend(_one_tender(query))
                if qi == 0 or (qi + 1) % 4 == 0 or qi + 1 == len(tender_queries):
                    _log.info(
                        "government_portals: tender query %d/%d — %d total candidates (%.0fs)",
                        qi + 1,
                        len(tender_queries),
                        len(discovered),
                        time.perf_counter() - t1,
                    )
        _log.info(
            "government_portals: tender phase added %d candidates in %.1fs",
            len(discovered) - n_before_tender,
            time.perf_counter() - t1,
        )
        _log.info(
            "government_portals: finished %d candidates in %.1fs total",
            len(discovered),
            time.perf_counter() - t_all,
        )

        if discovered:
            return discovered

        # Safe fallback when network/feed parsing fails.
        return [
            EventCandidate(
                event_name="National Highway Package-4 Tender",
                event_date=today + timedelta(days=12),
                location_text="Jaipur, Rajasthan",
                event_type="infrastructure",
                source="government_portals",
                metadata={
                    "source_channel": "tender_portal",
                    "source_url": "fallback://synthetic/gov/highway-package-4",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
            EventCandidate(
                event_name="Rural Irrigation Pumping Project Tender",
                event_date=today + timedelta(days=18),
                location_text="Raipur, Chhattisgarh",
                event_type="infrastructure",
                source="government_portals",
                metadata={
                    "source_channel": "state_tender_portal",
                    "source_url": "fallback://synthetic/gov/irrigation-project",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
            # Intentional overlap with general source to test deduplication.
            EventCandidate(
                event_name="State Infrastructure Expo",
                event_date=today + timedelta(days=10),
                location_text="Lucknow, Uttar Pradesh",
                event_type="infrastructure",
                source="government_portals",
                metadata={
                    "source_channel": "pib_release",
                    "source_url": "fallback://synthetic/gov/infra-expo-note",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
        ]
