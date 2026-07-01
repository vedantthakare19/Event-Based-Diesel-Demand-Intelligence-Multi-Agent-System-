"""Write each pipeline stage to its own JSON file under data/outputs/."""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

from src.core.models import (
    DemandEstimate,
    EnrichedEvent,
    EventCandidate,
    Lead,
    PipelineState,
    ZoneIntelligence,
)

AGENT_FILES = {
    "discovery": "agent_01_discovery.json",
    "enrichment": "agent_02_enrichment.json",
    "demand": "agent_03_demand_estimation.json",
    "zone": "agent_04_zone_intelligence.json",
    "leads": "agent_05_lead_prioritization.json",
}

# Legacy alias: same content as agent_01 (kept so older paths stay in sync).
DISCOVERY_FULL_FILENAME = "discovery_output_full.json"


def _json_default(obj: Any) -> Any:
    if isinstance(obj, date):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _candidate_dict(e: EventCandidate) -> Dict[str, Any]:
    d = asdict(e)
    d["event_date"] = e.event_date.isoformat()
    return d


def _enriched_dict(e: EnrichedEvent) -> Dict[str, Any]:
    d = asdict(e)
    d["event_date"] = e.event_date.isoformat()
    if e.location_lat_long:
        d["location_lat_long"] = {
            "lat": e.location_lat_long[0],
            "lon": e.location_lat_long[1],
        }
    return d


def _estimate_dict(e: DemandEstimate) -> Dict[str, Any]:
    d = asdict(e)
    if e.event_date:
        d["event_date"] = e.event_date.isoformat()
    return d


def _demand_review_row(event: EnrichedEvent, est: DemandEstimate) -> Dict[str, Any]:
    """Human-review shape aligned with assignment example."""
    ed = est.event_date or event.event_date
    date_str = ed.strftime("%d/%m/%Y") if ed else ""
    return {
        "id": est.event_id,
        "name": est.event_name,
        "date": date_str,
        "location": est.location_text,
        "category": est.category or event.event_type,
        "estimated_attendance": est.estimated_attendance,
        "duration_days": est.duration_days,
        "source_agent": est.source_agent,
        "refined_diesel_scoring": est.refined_diesel_scoring,
        "enhanced_litres_estimation": est.enhanced_litres_estimation,
        "confidence_scoring": est.confidence_scoring,
        "diesel_demand_score_0_10": est.diesel_demand_score,
        "confidence_score_0_100": est.confidence_score,
    }


def _lead_dict(lead: Lead) -> Dict[str, Any]:
    d = asdict(lead)
    d["event_date"] = lead.event_date.isoformat()
    # Flatten lat/long into a readable sub-object (or null)
    if lead.location_lat_long:
        d["location_lat_long"] = {
            "lat": lead.location_lat_long[0],
            "lon": lead.location_lat_long[1],
        }
    else:
        d["location_lat_long"] = None
    return d


def _zone_dict(z: ZoneIntelligence) -> Dict[str, Any]:
    return asdict(z)


def write_pipeline_json_outputs(
    state: PipelineState,
    output_dir: Path,
    *,
    indent: int = 2,
) -> Dict[str, str]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, str] = {}

    def dump(name: str, data: Any) -> None:
        fname = AGENT_FILES[name]
        path = output_dir / fname
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=False, default=_json_default)
        written[name] = str(path.resolve())

    discovery_list = [_candidate_dict(e) for e in state.raw_events]
    dump("discovery", discovery_list)
    full_path = output_dir / DISCOVERY_FULL_FILENAME
    with open(full_path, "w", encoding="utf-8") as f:
        json.dump(discovery_list, f, indent=indent, ensure_ascii=False, default=_json_default)
    written["discovery_full"] = str(full_path.resolve())
    dump(
        "enrichment",
        [_enriched_dict(e) for e in state.enriched_events],
    )

    demand_rows: List[Dict[str, Any]] = []
    for ev, est in zip(state.enriched_events, state.demand_estimates):
        demand_rows.append(_demand_review_row(ev, est))
    dump(
        "demand",
        {
            "review_records": demand_rows,
            "estimates_full": [_estimate_dict(e) for e in state.demand_estimates],
        },
    )

    dump(
        "zone",
        [_zone_dict(z) for z in state.zone_intelligence],
    )
    dump(
        "leads",
        [_lead_dict(lead) for lead in state.ranked_leads],
    )

    return written
