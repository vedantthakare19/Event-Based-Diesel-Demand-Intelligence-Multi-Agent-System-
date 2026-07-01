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


class GeneralEventsSourceAgent(BaseAgent):
    """
    Retrieves events from general portals such as news sites and event listings.
    Current implementation is synthetic scaffolding with source annotations.
    """

    @property
    def name(self) -> str:
        return "general_events_source_agent"

    def run(self, payload: Optional[dict] = None) -> List[EventCandidate]:
        payload = payload or {}
        today = payload.get("today", date.today())
        max_items = int(payload.get("max_items_per_query", 20))
        query_cap = int(payload.get("query_cap_per_source", 40))
        month_markers = [
            (today + timedelta(days=30 * i)).strftime("%B %Y") for i in range(1, 6)
        ]

        queries = [
            "India religious gathering mela upcoming",
            "India large construction event project launch",
            "India exhibition event generator power requirement",
            "India industrial expo upcoming dates",
            "India festival event calendar upcoming",
            "India agriculture expo upcoming dates",
            "India krishi mela upcoming",
            "India agri summit dates",
            "India crop festival event",
            "India farmer fair schedule",
            "India expo event on April 2026",
            "India trade fair in May 2026",
            "India mega event schedule June 2026",
            "India cultural festival July 2026 dates",
            "India religious fair August 2026",
            "India conference from April to June 2026",
        ]
        for marker in month_markers:
            queries.append(f"India festival calendar {marker}")
            queries.append(f"India expo event schedule {marker}")
        queries = queries[:query_cap]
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

        def _one_query(query: str) -> List[EventCandidate]:
            return build_candidates_from_rss(
                google_news_rss_url(query),
                source="general_events",
                source_channel="news_and_listing",
                retrieval_strategy="google_news_rss_with_user_agent_rotation",
                default_event_type="general",
                max_items=max_items,
                **rss_opts,
            )

        discovered: List[EventCandidate] = []
        _log.info(
            "general_events: %d RSS queries (up to %d items/query, parallel_workers=%s)",
            len(queries),
            max_items,
            parallel if parallel > 1 else "sequential",
        )
        t0 = time.perf_counter()
        if parallel > 1:
            discovered = run_rss_query_batches_parallel(
                queries, _one_query, max_workers=parallel
            )
        else:
            for qi, query in enumerate(queries):
                discovered.extend(_one_query(query))
                if qi == 0 or (qi + 1) % 4 == 0 or qi + 1 == len(queries):
                    _log.info(
                        "general_events: query %d/%d — %d candidates so far (%.0fs)",
                        qi + 1,
                        len(queries),
                        len(discovered),
                        time.perf_counter() - t0,
                    )
        _log.info("general_events: done %d candidates in %.1fs", len(discovered), time.perf_counter() - t0)

        if discovered:
            return discovered

        # Safe fallback when network/feed parsing fails.
        return [
            EventCandidate(
                event_name="State Infrastructure Expo",
                event_date=today + timedelta(days=10),
                location_text="Lucknow, Uttar Pradesh",
                event_type="infrastructure",
                source="general_events",
                metadata={
                    "source_channel": "news_or_listing",
                    "source_url": "fallback://synthetic/general/infra-expo-lucknow",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
            EventCandidate(
                event_name="Kumbh Planning Congregation",
                event_date=today + timedelta(days=21),
                location_text="Prayagraj, Uttar Pradesh",
                event_type="religious",
                source="general_events",
                metadata={
                    "source_channel": "calendar_or_news",
                    "source_url": "fallback://synthetic/general/kumbh-planning",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
            EventCandidate(
                event_name="Industrial Machinery Showcase",
                event_date=today + timedelta(days=14),
                location_text="Nagpur, Maharashtra",
                event_type="industrial",
                source="general_events",
                metadata={
                    "source_channel": "event_platform",
                    "source_url": "fallback://synthetic/general/industrial-showcase",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
        ]
