import argparse
import logging
import os
import sys
import time
from pathlib import Path

from src.pipelines.run_pipeline import run_pipeline


def _configure_pipeline_logging() -> None:
    """INFO logs show progress during slow live discovery (many RSS + article fetches)."""
    level_name = os.environ.get("PIPELINE_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
        force=True,
    )


def _configure_stdout_utf8() -> None:
    """Avoid UnicodeEncodeError on Windows when event titles contain non-Latin text."""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def _default_discovery_file() -> str | None:
    env = os.environ.get("DISCOVERY_FROM_FILE", "").strip()
    return env or None


def main() -> None:
    _configure_stdout_utf8()
    _configure_pipeline_logging()

    parser = argparse.ArgumentParser(
        description="Event-based diesel demand intelligence pipeline.",
    )
    parser.add_argument(
        "--discovery-file",
        type=str,
        default=_default_discovery_file(),
        help=(
            "Path to JSON array of raw events (same shape as agent_01_discovery.json). "
            "Skips live RSS/API discovery. Example: data/outputs/discovery_output_full.json"
        ),
    )
    parser.add_argument(
        "--fast-discovery",
        action="store_true",
        help=(
            "Live discovery only: skip opening article pages (RSS text only), use smaller caps, "
            "parallel RSS fetches, shorter timeouts — much faster; slightly rougher titles/locations."
        ),
    )
    parser.add_argument(
        "--parallel-discovery",
        type=int,
        default=None,
        metavar="N",
        help=(
            "Live discovery: thread pool size for Google News RSS queries per source (0=sequential). "
            "Default with --fast-discovery is 8; omit to use defaults."
        ),
    )
    parser.add_argument(
        "--parallel-article-fetches",
        type=int,
        default=None,
        metavar="N",
        help=(
            "Live discovery: threads for prefetching article HTML per RSS feed (0=serial, default=6). "
            "Higher values speed up full mode where article fetching is the main bottleneck."
        ),
    )
    args = parser.parse_args()
    discovery_path = args.discovery_file

    log = logging.getLogger("main")
    t_pipeline = time.perf_counter()
    if not discovery_path:
        if args.fast_discovery or os.environ.get("PIPELINE_FAST_DISCOVERY", "").strip().lower() in (
            "1",
            "true",
            "yes",
        ):
            log.info(
                "Fast live discovery: RSS-only (no per-article HTML), parallel fetches, smaller caps."
            )
        else:
            log.info(
                "Full live discovery: many RSS queries and optional article HTML fetches "
                "(each up to ~8–10s). Often 30–90+ minutes — use --fast-discovery for speed."
            )
    print("Pipeline started (see timestamped [logger] lines for progress)...", flush=True)

    rp_kwargs: dict = {"export_outputs": True, "discovery_events_file": discovery_path}
    if args.fast_discovery:
        rp_kwargs["fast_discovery"] = True
    if args.parallel_discovery is not None:
        rp_kwargs["parallel_rss_workers"] = args.parallel_discovery
    if args.parallel_article_fetches is not None:
        rp_kwargs["parallel_article_fetches"] = args.parallel_article_fetches
    state = run_pipeline(**rp_kwargs)

    log.info(
        "Total pipeline time: %.1fs (raw=%d enriched=%d leads=%d)",
        time.perf_counter() - t_pipeline,
        len(state.raw_events),
        len(state.enriched_events),
        len(state.ranked_leads),
    )

    print("=== Event-Based Diesel Demand Intelligence ===")
    out_abs = Path("data/outputs").resolve()
    print(f"JSON output folder (absolute): {out_abs}")
    if discovery_path:
        print(f"Discovery source: file ({Path(discovery_path).resolve()})")
    else:
        print("Discovery source: live (DiscoveryAgent)")
    print("JSON exports: agent_01_discovery.json … agent_05_lead_prioritization.json (+ discovery_output_full.json)")
    print(f"Raw events discovered: {len(state.raw_events)}")
    print(f"Enriched events: {len(state.enriched_events)}")
    print(f"Demand estimates: {len(state.demand_estimates)}")
    print(f"Zone intelligence rows: {len(state.zone_intelligence)}")
    print(f"Ranked leads: {len(state.ranked_leads)}")
    print()
    for idx, lead in enumerate(state.ranked_leads, start=1):
        print(
            f"{idx}. {lead.event_name} | {lead.location_text} | "
            f"Diesel={lead.estimated_diesel_demand_score:.1f} | "
            f"Lead={lead.lead_score:.1f} ({lead.tier}) | "
            f"Conf={lead.confidence_score:.0f}%"
        )
    print()
    print("Execution completed successfully")


if __name__ == "__main__":
    main()
