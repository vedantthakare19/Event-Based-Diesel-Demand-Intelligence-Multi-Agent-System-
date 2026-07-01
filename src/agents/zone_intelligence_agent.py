import re
from collections import defaultdict
from typing import Any, Dict, List, Union

from src.agents.base_agent import BaseAgent
from src.core.models import DemandEstimate, EnrichedEvent, ZoneIntelligence

# ---------------------------------------------------------------------------
# Zone normalisation — collapse city name variants into a single grouping key
# so that "New Delhi", "Delhi NCR", "Delhi" all land in one zone, and
# "Bangalore" / "Bengaluru" don't split into two half-sized zones.
# ---------------------------------------------------------------------------
_ZONE_ALIASES: Dict[str, str] = {
    "new delhi":   "delhi",
    "delhi ncr":   "delhi",
    "ncr":         "delhi",
    "bangalore":   "bengaluru",
    "gurgaon":     "gurugram",
    "bombay":      "mumbai",
}


def _normalize_zone_key(location_text: str) -> str:
    """
    Canonical grouping key for a location string.

    Steps:
      1. Take the first token before the first comma (city name).
      2. Strip trailing " NCR" / " (NCR)" variants.
      3. Apply _ZONE_ALIASES to collapse known duplicates.
    """
    if not location_text:
        return location_text
    city = location_text.split(",")[0].strip().lower()
    city = re.sub(r"\s*\(?ncr\)?\s*$", "", city).strip()
    return _ZONE_ALIASES.get(city, city)


class ZoneIntelligenceAgent(BaseAgent):
    """
    Aggregates event-level demand scores into zone-level intelligence.

    Accepts a dict payload with keys:
        'enriched'  -> List[EnrichedEvent]
        'estimates' -> List[DemandEstimate]

    For backward compatibility, also accepts a bare List[EnrichedEvent]
    (falls back to count-based scoring).
    """

    @property
    def name(self) -> str:
        return "zone_intelligence_agent"

    def run(
        self,
        payload: Union[Dict[str, Any], List[EnrichedEvent]],
    ) -> List[ZoneIntelligence]:
        # ── unpack payload ────────────────────────────────────────────────────
        if isinstance(payload, dict):
            enriched: List[EnrichedEvent] = payload.get("enriched", [])
            estimates: List[DemandEstimate] = payload.get("estimates", [])
        else:
            # Legacy: bare list of enriched events (no real demand scores)
            enriched = payload
            estimates = []

        # ── build lookup: normalised zone key → list of (demand_score, …) ──
        # We group by _normalize_zone_key so that "Bangalore", "Bengaluru",
        # "New Delhi", "Delhi NCR" etc. collapse into the same zone bucket.
        # zone_display holds the first-seen original string for human-readable output.
        zone_data: Dict[str, List[Dict]] = defaultdict(list)
        zone_display: Dict[str, str] = {}   # normalised key → display name

        if estimates:
            for ev, est in zip(enriched, estimates):
                zk = _normalize_zone_key(ev.location_text)
                if zk not in zone_display:
                    zone_display[zk] = ev.location_text
                zone_data[zk].append(
                    {
                        "diesel_score": est.diesel_demand_score,
                        "confidence": est.confidence_score,
                        "event_name": ev.event_name,
                        "event_type": ev.event_type,
                        "category": ev.category or ev.event_type,
                    }
                )
        else:
            # Fallback when no estimates are paired
            for ev in enriched:
                zk = _normalize_zone_key(ev.location_text)
                if zk not in zone_display:
                    zone_display[zk] = ev.location_text
                zone_data[zk].append(
                    {
                        "diesel_score": 5.0,
                        "confidence": 80.0,
                        "event_name": ev.event_name,
                        "event_type": ev.event_type,
                        "category": ev.category or ev.event_type,
                    }
                )

        results: List[ZoneIntelligence] = []
        for zone, records in zone_data.items():
            count = len(records)
            total_demand = round(sum(r["diesel_score"] for r in records), 2)
            avg_demand = round(total_demand / count, 2)
            avg_conf = round(sum(r["confidence"] for r in records) / count, 1)

            # Priority: HIGH if total diesel score ≥ 30 OR avg score ≥ 7,
            #           LOW  if total < 10 AND count == 1,
            #           else MEDIUM.
            if total_demand >= 30 or avg_demand >= 7.0:
                priority = "HIGH"
            elif total_demand < 10 and count == 1:
                priority = "LOW"
            else:
                priority = "MEDIUM"

            # Top event by diesel score
            top = max(records, key=lambda r: r["diesel_score"])
            top_name = top["event_name"][:60] + ("…" if len(top["event_name"]) > 60 else "")

            # Category breakdown for insight
            cat_counts: Dict[str, int] = defaultdict(int)
            for r in records:
                cat_counts[r["event_type"]] += 1
            dominant_cat = max(cat_counts, key=lambda c: cat_counts[c])

            if count == 1:
                key_insight = (
                    f"Single event: {top_name}. "
                    f"Diesel={top['diesel_score']:.1f}/10, Conf={avg_conf:.0f}%."
                )
            else:
                key_insight = (
                    f"{count} events; total diesel demand {total_demand:.1f} pts, "
                    f"avg {avg_demand:.1f}/10, avg conf {avg_conf:.0f}%. "
                    f"Dominant category: {dominant_cat}. "
                    f"Top opportunity: {top_name} (score {top['diesel_score']:.1f})."
                )

            results.append(
                ZoneIntelligence(
                    zone_name=zone_display.get(zone, zone),
                    event_count=count,
                    total_demand_score=total_demand,
                    priority=priority,
                    key_insight=key_insight,
                )
            )

        # Sort zones by total demand descending
        results.sort(key=lambda z: z.total_demand_score, reverse=True)
        return results
