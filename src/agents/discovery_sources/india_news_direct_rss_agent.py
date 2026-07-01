"""
IndiaNewsDirectRSSAgent — fetches from direct publisher RSS feeds of major Indian
news outlets (not search-query-based). Each feed is a single HTTP request, so all
feeds are fetched in parallel, making this source very fast even in full mode.

Feeds covered:
  - The Hindu (National, Politics)
  - Economic Times (Politics & Nation, Economy, Infrastructure)
  - NDTV (India)
  - Hindustan Times (India)
  - Business Standard (Latest, Politics)
  - LiveMint (Politics, Economy)
  - The Print (India)
  - Financial Express (Latest)
  - Deccan Herald (National)
  - India Today (Home)
"""
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from src.agents.base_agent import BaseAgent
from src.agents.discovery_sources.retrieval_utils import (
    build_candidates_from_rss,
)
from src.core.models import EventCandidate

_log = logging.getLogger(__name__)

# (feed_url, source_channel, default_event_type)
_DIRECT_FEEDS: List[Tuple[str, str, str]] = [
    # The Hindu
    ("https://www.thehindu.com/news/national/feeder/default.rss",   "the_hindu_national",      "general"),
    ("https://www.thehindu.com/news/politics/feeder/default.rss",   "the_hindu_politics",      "political"),
    ("https://www.thehindu.com/news/cities/feeder/default.rss",     "the_hindu_cities",        "general"),
    # Economic Times
    ("https://economictimes.indiatimes.com/news/politics-and-nation/rssfeeds/20459530.cms",
     "et_politics_nation",  "political"),
    ("https://economictimes.indiatimes.com/news/economy/rssfeeds/20478209.cms",
     "et_economy",          "infrastructure"),
    ("https://economictimes.indiatimes.com/news/india/rssfeeds/20793559.cms",
     "et_india",            "general"),
    # NDTV
    ("https://feeds.feedburner.com/ndtvnews-india-news",            "ndtv_india",              "general"),
    # Hindustan Times
    ("https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml",
     "ht_india",            "general"),
    # Business Standard
    ("https://www.business-standard.com/rss/latest.rss",            "bs_latest",               "general"),
    ("https://www.business-standard.com/rss/politics-0.rss",        "bs_politics",             "political"),
    # LiveMint
    ("https://www.livemint.com/rss/politics",                        "mint_politics",           "political"),
    ("https://www.livemint.com/rss/economy",                         "mint_economy",            "infrastructure"),
    # The Print
    ("https://theprint.in/feed/",                                    "the_print",               "general"),
    # Financial Express
    ("https://www.financialexpress.com/feed/",                       "financial_express",       "infrastructure"),
    # Deccan Herald
    ("https://www.deccanherald.com/rss-feed/national-news.rss",      "deccan_herald_national",  "general"),
    # India Today
    ("https://www.indiatoday.in/rss/home",                           "india_today",             "general"),
]


class IndiaNewsDirectRSSAgent(BaseAgent):
    """
    Fetches multiple direct Indian news outlet RSS feeds in parallel.
    Unlike the Google-News-query-based agents, each entry here is a single feed
    URL — no search queries, no query caps, and all feeds run concurrently.
    """

    @property
    def name(self) -> str:
        return "india_news_direct_rss_agent"

    def run(self, payload: Optional[dict] = None) -> List[EventCandidate]:
        payload = payload or {}
        max_items = int(payload.get("max_items_per_query", 20))
        rss_opts = {
            "refine_title_from_article": bool(payload.get("refine_title_from_article", True)),
            "refine_title_timeout": float(payload.get("refine_title_timeout", 8.0)),
            "refine_location_from_article": bool(payload.get("refine_location_from_article", True)),
            "recency_days": int(payload.get("rss_recency_days", 180)),
            "rss_timeout_seconds": int(payload.get("rss_timeout_seconds", 10)),
            "rss_polite_sleep": bool(payload.get("rss_polite_sleep", True)),
            "parallel_article_fetches": int(payload.get("parallel_article_fetches", 0)),
        }

        _log.info(
            "india_news_direct: fetching %d publisher feeds in parallel (article_refine=%s)",
            len(_DIRECT_FEEDS),
            rss_opts["refine_title_from_article"],
        )
        t0 = time.perf_counter()

        def _fetch_feed(feed_url: str, channel: str, evt_type: str) -> List[EventCandidate]:
            return build_candidates_from_rss(
                feed_url,
                source="india_news_direct",
                source_channel=channel,
                retrieval_strategy="direct_publisher_rss",
                default_event_type=evt_type,
                max_items=max_items,
                **rss_opts,
            )

        discovered: List[EventCandidate] = []
        # Always run feeds in parallel — they are independent single-URL fetches.
        n_workers = min(len(_DIRECT_FEEDS), 16)
        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            futures: Dict = {
                pool.submit(_fetch_feed, url, channel, evt_type): (url, channel)
                for url, channel, evt_type in _DIRECT_FEEDS
            }
            for fut in as_completed(futures):
                url, channel = futures[fut]
                try:
                    batch = fut.result()
                    discovered.extend(batch)
                    if batch:
                        _log.debug("india_news_direct: %s +%d items", channel, len(batch))
                except Exception as exc:
                    _log.debug("india_news_direct: %s failed (%s)", channel, exc)

        _log.info(
            "india_news_direct: done — %d candidates from %d feeds in %.1fs",
            len(discovered),
            len(_DIRECT_FEEDS),
            time.perf_counter() - t0,
        )
        return discovered
