from typing import List

from src.agents.base_agent import BaseAgent
from src.agents.demand_scoring import compute_demand_package
from src.core.models import DemandEstimate, EnrichedEvent


class DemandEstimationAgent(BaseAgent):
    """
    Diesel demand potential: factor scores 0–10, weighted raw index,
    final 0–10 score, litres/day estimate, confidence block.
    """

    @property
    def name(self) -> str:
        return "demand_estimation_agent"

    def run(self, payload: List[EnrichedEvent]) -> List[DemandEstimate]:
        estimates: List[DemandEstimate] = []
        for i, event in enumerate(payload, start=1):
            eid = event.event_id or i
            pkg = compute_demand_package(event, eid)
            refined = pkg["refined_diesel_scoring"]
            dur_h = event.estimated_duration_hours or 8.0
            duration_days = max(1.0, round(dur_h / 24.0, 2))

            drivers = [
                f"crowd={refined['crowd_score']}",
                f"duration={refined['duration_score']}",
                f"power={refined['power_intensity_score']}",
                f"infra={refined['infrastructure_score']}",
                f"regional={refined['regional_reliance_score']}",
            ]
            assumptions = [
                "Weights: 0.30*P + 0.25*C + 0.20*D + 0.15*I + 0.10*R",
                "Final score = 10 * min(1, raw_index / 0.8)",
                "Litres = avg(category_baseline, category_baseline * score/10 * 1.1)",
                "Urban/rural and baselines are heuristic until metered history is integrated.",
            ]

            estimates.append(
                DemandEstimate(
                    event_name=event.event_name,
                    diesel_demand_score=pkg["final_diesel_score"],
                    confidence_score=float(pkg["confidence_percentage"]),
                    event_id=eid,
                    event_date=event.event_date,
                    location_text=event.location_text,
                    category=event.category,
                    estimated_attendance=event.crowd_size_point_estimate,
                    duration_days=duration_days,
                    source_agent="demand_estimation_agent",
                    refined_diesel_scoring=refined,
                    enhanced_litres_estimation=pkg["enhanced_litres_estimation"],
                    confidence_scoring=pkg["confidence_scoring"],
                    key_drivers=drivers,
                    assumptions=assumptions,
                )
            )
        return estimates
