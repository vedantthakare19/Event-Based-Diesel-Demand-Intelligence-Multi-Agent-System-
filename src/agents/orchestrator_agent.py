import logging
import time
from pathlib import Path
from typing import Any, Dict, Optional

from src.agents.base_agent import BaseAgent
from src.agents.demand_estimation_agent import DemandEstimationAgent
from src.agents.discovery_agent import DiscoveryAgent
from src.agents.enrichment_agent import EnrichmentAgent
from src.agents.lead_prioritization_agent import LeadPrioritizationAgent
from src.agents.zone_intelligence_agent import ZoneIntelligenceAgent
from src.core.models import PipelineState
from src.pipelines.discovery_io import load_event_candidates_from_json

_log = logging.getLogger(__name__)


class OrchestratorAgent(BaseAgent):
    """Coordinates workflow execution and dependency flow across agents."""

    def __init__(self) -> None:
        self.discovery_agent = DiscoveryAgent()
        self.enrichment_agent = EnrichmentAgent()
        self.demand_agent = DemandEstimationAgent()
        self.zone_agent = ZoneIntelligenceAgent()
        self.lead_agent = LeadPrioritizationAgent()

    @property
    def name(self) -> str:
        return "orchestrator_agent"

    def run(self, payload: Optional[Dict[str, Any]] = None) -> PipelineState:
        payload = payload or {}
        state = PipelineState()

        dpath = payload.get("discovery_events_file")
        if dpath:
            _log.info("Loading discovery from file: %s", Path(dpath).resolve())
            t0 = time.perf_counter()
            raw = load_event_candidates_from_json(Path(dpath))
            # Apply non-event press-release filter even on cached files so the
            # pipeline produces clean output regardless of discovery mode.
            before = len(raw)
            state.raw_events = [
                e for e in raw
                if not DiscoveryAgent._is_non_event_press_release(e)
            ]
            dropped = before - len(state.raw_events)
            _log.info(
                "Loaded %d raw events (dropped %d non-event press releases) in %.2fs",
                len(state.raw_events),
                dropped,
                time.perf_counter() - t0,
            )
        else:
            _log.info("Running live discovery (slowest stage)...")
            disc_payload: Dict[str, Any] = {}
            if payload.get("fast_discovery"):
                disc_payload["fast_discovery"] = True
            if "parallel_rss_workers" in payload:
                disc_payload["parallel_rss_workers"] = int(payload["parallel_rss_workers"])
            t0 = time.perf_counter()
            state.raw_events = self.discovery_agent.run(disc_payload)
            _log.info("Discovery finished: %d raw events in %.1fs", len(state.raw_events), time.perf_counter() - t0)

        _log.info("Enrichment: %d events...", len(state.raw_events))
        t0 = time.perf_counter()
        state.enriched_events = self.enrichment_agent.run(state.raw_events)
        _log.info("Enrichment done in %.2fs", time.perf_counter() - t0)

        _log.info("Demand estimation...")
        t0 = time.perf_counter()
        state.demand_estimates = self.demand_agent.run(state.enriched_events)
        _log.info("Demand estimation done in %.2fs", time.perf_counter() - t0)

        _log.info("Zone intelligence...")
        t0 = time.perf_counter()
        state.zone_intelligence = self.zone_agent.run(
            {"enriched": state.enriched_events, "estimates": state.demand_estimates}
        )
        _log.info("Zone intelligence done in %.2fs (%d zones)", time.perf_counter() - t0, len(state.zone_intelligence))

        _log.info("Lead prioritization...")
        t0 = time.perf_counter()
        state.ranked_leads = self.lead_agent.run(
            {
                "events": state.enriched_events,
                "estimates": state.demand_estimates,
                "zone_intelligence": state.zone_intelligence,
            }
        )
        _log.info("Lead prioritization done in %.2fs", time.perf_counter() - t0)

        return state
