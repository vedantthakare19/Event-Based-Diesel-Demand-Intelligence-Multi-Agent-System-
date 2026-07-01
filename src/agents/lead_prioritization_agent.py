import re
from typing import Dict, List

from src.agents.base_agent import BaseAgent
from src.agents.lead_scoring import build_lead_package
from src.core.models import DemandEstimate, EnrichedEvent, Lead, ZoneIntelligence

# Final relevance guard — catches non-diesel-event articles that slip through
# discovery-stage filtering (e.g. from cached discovery files or broad RSS queries).
_LEAD_DISCARD_PHRASES = (
    "gst revenue", "gaar", "cbdt", "income tax", "sebi", "rbi rate",
    "repo rate", "inflation rate", "import duty", "export duty",
    "trade deal", "pmi survey", "gdp growth", "fiscal deficit",
    "customs duty", "exchange rate",
    "high court", "supreme court", "hc orders", "hc says",
    "hc rules", "hc,", "hc verdict", "court rules", "court orders", "court verdict",
    "orders honey singh", "orders badshah",
    "textbook", "ncert", "syllabus", "school curriculum",
    "extends support for", "removes import", "notifies rules", "amends rules",
    "condolence", "obituary", "song released", "album launch",
    "film release", "ott release", "box office",
)


def _is_non_event_lead(name: str) -> bool:
    t = name.lower()
    return any(p in t for p in _LEAD_DISCARD_PHRASES)


def _title_key(name: str) -> str:
    """Normalised key for duplicate detection: lowercase, strip source suffixes,
    collapse whitespace, remove common noise words."""
    s = name.lower().strip()
    # Strip common news-source suffixes like "| Hindustan Times"
    s = re.sub(r"\s*\|.*$", "", s)
    # Collapse whitespace
    s = re.sub(r"\s+", " ", s).strip()
    return s


class LeadPrioritizationAgent(BaseAgent):
    """LeadScore = 0.6*Fit + 0.4*Opportunity; tiers A/B/C."""

    @property
    def name(self) -> str:
        return "lead_prioritization_agent"

    def run(self, payload: Dict[str, List]) -> List[Lead]:
        events: List[EnrichedEvent] = payload["events"]
        estimates: List[DemandEstimate] = payload["estimates"]
        zones: List[ZoneIntelligence] = payload.get("zone_intelligence") or []

        leads: List[Lead] = []
        for event, est in zip(events, estimates):
            # Skip articles that are clearly not diesel-demand events regardless
            # of how they scored (financial news, court rulings, education policy etc.)
            if _is_non_event_lead(event.event_name):
                continue
            pkg = build_lead_package(event, est, zones)
            tier = pkg["tier"]
            if tier == "A":
                action = (
                    "Immediate outreach: assign account owner, confirm DG capacity "
                    "and logistics within 48 hours."
                )
            elif tier == "B":
                action = (
                    "Pipeline: schedule qualification call; prepare tiered quote "
                    "for fuel supply / rental DG options."
                )
            else:
                action = (
                    "Monitor: set calendar reminder; re-score when date moves inside 90 days."
                )

            # Pull litre estimate from demand estimation stage
            litres = int(
                est.enhanced_litres_estimation.get("final_estimate_litres_per_day", 0)
            )

            leads.append(
                Lead(
                    event_id=est.event_id,
                    event_name=event.event_name,
                    event_date=event.event_date,
                    location_text=event.location_text,
                    location_lat_long=event.location_lat_long,
                    estimated_diesel_demand_score=est.diesel_demand_score,
                    estimated_diesel_liters_per_day=litres,
                    confidence_score=est.confidence_score,
                    priority_level=f"{tier} ({pkg['tier_label']})",
                    reason_for_priority=(
                        f"LeadScore={pkg['lead_score']:.1f} "
                        f"(Fit={pkg['fit_score']:.1f}, Opportunity={pkg['opportunity_score']:.1f})"
                    ),
                    suggested_action=action,
                    lead_score=pkg["lead_score"],
                    tier=tier,
                    metadata={
                        "fit_breakdown": pkg["fit_breakdown"],
                        "opportunity_breakdown": pkg["opportunity_breakdown"],
                        "matched_zone": pkg["matched_zone"],
                    },
                )
            )

        # Sort by lead score descending
        leads.sort(key=lambda x: (x.lead_score, x.estimated_diesel_demand_score), reverse=True)

        # ── Deduplication ────────────────────────────────────────────────────
        # Pass 1: exact normalised-title match (different RSS sources, same headline)
        # Pass 2: same date + same location + similar first-50-chars of title
        #         (same event reported with slightly different wording)
        seen: Dict[str, int] = {}  # any dedup key → index in deduped list
        deduped: List[Lead] = []

        def _register(key: str, idx: int) -> None:
            seen[key] = idx

        def _loc_date_key(lead: Lead) -> str:
            # Match on first-50-char prefix
            prefix = re.sub(r"\s+", " ", lead.event_name.lower()[:50])
            return f"{lead.event_date}|{lead.location_text.lower()}|{prefix}"

        def _loc_date_suffix_key(lead: Lead) -> str:
            # Match on last-45-char suffix — catches "X to host SUMMIT" vs "Y to organise SUMMIT"
            suffix = re.sub(r"\s+", " ", lead.event_name.lower()[-45:])
            return f"{lead.event_date}|{lead.location_text.lower()}|suffix:{suffix}"

        for lead in leads:
            k1 = _title_key(lead.event_name)
            k2 = _loc_date_key(lead)
            k3 = _loc_date_suffix_key(lead)
            existing_idx = seen.get(k1) or seen.get(k2) or seen.get(k3)

            if existing_idx is None:
                idx = len(deduped)
                deduped.append(lead)
                _register(k1, idx)
                _register(k2, idx)
                _register(k3, idx)
            else:
                # Merge: take the higher litre estimate into the winner
                if lead.estimated_diesel_liters_per_day > deduped[existing_idx].estimated_diesel_liters_per_day:
                    deduped[existing_idx].estimated_diesel_liters_per_day = lead.estimated_diesel_liters_per_day

        # ── Assign explicit rank ─────────────────────────────────────────────
        for i, lead in enumerate(deduped, start=1):
            lead.rank = i

        return deduped
