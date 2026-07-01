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


class SocialEventsSourceAgent(BaseAgent):
    """
    Retrieves grassroots event signals from social/community sources.
    Current implementation is synthetic scaffolding with source annotations.
    """

    @property
    def name(self) -> str:
        return "social_events_source_agent"

    def run(self, payload: Optional[dict] = None) -> List[EventCandidate]:
        payload = payload or {}
        today = payload.get("today", date.today())
        max_items = int(payload.get("max_items_per_query", 20))
        query_cap = int(payload.get("query_cap_per_source", 40))
        month_markers = [
            (today + timedelta(days=30 * i)).strftime("%B %Y") for i in range(1, 6)
        ]

        queries = [
            "India political rally public gathering upcoming",
            "India political campaign schedule upcoming",
            "India election roadshow date",
            "India large wedding event diesel generator",
            "India power outage relief camp setup",
            "India election campaign meeting schedule",
            "India public gathering event next month",
            "India farmer rally date",
            "India kisan protest schedule",
            "India agricultural event calendar",
            "India political rally on April 2026",
            "India election rally in May 2026",
            "India public meeting in June 2026",
            "India campaign event schedule July 2026",
            "India community gathering dates August 2026",
            "India agri expo April 2026",
            "India krishi mela May 2026",
            "India protest march scheduled on",
            "India festival crowd management event date",
        ]
        for marker in month_markers:
            queries.append(f"India political rally {marker}")
            queries.append(f"India large public event {marker}")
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
                source="social_events",
                source_channel="social_signal_proxy_from_news",
                retrieval_strategy="google_news_rss_keyword_signal",
                default_event_type="social",
                max_items=max_items,
                **rss_opts,
            )

        discovered: List[EventCandidate] = []
        _log.info(
            "social_events: %d RSS queries (up to %d items/query, article refine=%s, parallel_workers=%s)",
            len(queries),
            max_items,
            rss_opts["refine_title_from_article"],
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
                        "social_events: query %d/%d — %d candidates so far (%.0fs)",
                        qi + 1,
                        len(queries),
                        len(discovered),
                        time.perf_counter() - t0,
                    )
        _log.info("social_events: done %d candidates in %.1fs", len(discovered), time.perf_counter() - t0)

        if discovered:
            return discovered

        # Safe fallback when network/feed parsing fails.
        return [
            EventCandidate(
                event_name="Regional Political Rally",
                event_date=today + timedelta(days=7),
                location_text="Patna, Bihar",
                event_type="political",
                source="social_events",
                metadata={
                    "source_channel": "social_media_signal",
                    "source_url": "fallback://synthetic/social/rally-patna",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
            EventCandidate(
                event_name="Mega Wedding Cluster Weekend",
                event_date=today + timedelta(days=16),
                location_text="Indore, Madhya Pradesh",
                event_type="social",
                source="social_events",
                metadata={
                    "source_channel": "public_event_post",
                    "source_url": "fallback://synthetic/social/wedding-cluster-indore",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
            EventCandidate(
                event_name="Power Outage Relief Camp Setup",
                event_date=today + timedelta(days=5),
                location_text="Guwahati, Assam",
                event_type="disaster_response",
                source="social_events",
                metadata={
                    "source_channel": "community_forum",
                    "source_url": "fallback://synthetic/social/relief-camp-guwahati",
                    "retrieval_strategy": "fallback_seed_data",
                },
            ),
        ]
