from typing import List, Optional

from src.agents.base_agent import BaseAgent
from src.agents.enrichment_helpers import (
    build_enrichment_metadata,
    categorize_event,
    composite_scale_score,
    estimate_crowd_and_infra,
    estimate_duration_hours,
    geocode_from_location_text,
)
from src.core.models import EnrichedEvent, EventCandidate


class EnrichmentAgent(BaseAgent):
    """
    Enhances raw discovery events: geolocation tagging, categorization,
    and scale estimates (crowd band, infrastructure intensity, duration).
    """

    @property
    def name(self) -> str:
        return "enrichment_agent"

    def run(self, payload: Optional[List[EventCandidate]] = None) -> List[EnrichedEvent]:
        events = payload or []
        enriched: List[EnrichedEvent] = []
        for idx, event in enumerate(events, start=1):
            lat_lon, geo_prec = geocode_from_location_text(event.location_text)
            category, subcats = categorize_event(event)
            duration_h = estimate_duration_hours(event)
            crowd_band, crowd_mid, infra_10 = estimate_crowd_and_infra(event)
            scale = composite_scale_score(
                crowd_mid, infra_10, duration_h, event.event_type
            )

            meta = build_enrichment_metadata(
                event,
                geocode_precision=geo_prec,
                category_primary=category,
                subcats=subcats,
            )
            em = meta.setdefault("enrichment", {})
            em.update(
                {
                    "crowd_size_band": crowd_band,
                    "crowd_size_point_estimate": crowd_mid,
                    "infrastructure_scale_0_10": infra_10,
                    "estimated_duration_hours": duration_h,
                    "composite_scale_0_100": round(scale, 2),
                }
            )

            enriched.append(
                EnrichedEvent(
                    event_name=event.event_name,
                    event_date=event.event_date,
                    location_text=event.location_text,
                    location_lat_long=lat_lon,
                    event_type=event.event_type,
                    source=event.source,
                    estimated_scale=round(scale, 2),
                    estimated_duration_hours=round(duration_h, 2),
                    category=category,
                    metadata=meta,
                    subcategories=subcats,
                    crowd_size_band=crowd_band,
                    crowd_size_point_estimate=crowd_mid,
                    infrastructure_scale_0_10=round(infra_10, 2),
                    geocode_precision=geo_prec,
                    event_id=idx,
                )
            )
        return enriched
