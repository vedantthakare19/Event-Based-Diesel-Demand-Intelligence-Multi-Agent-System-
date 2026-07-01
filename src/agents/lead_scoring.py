"""
Lead Score = 0.6 * FitScore + 0.4 * OpportunityScore; tier A/B/C.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from src.core.models import DemandEstimate, EnrichedEvent, ZoneIntelligence

# States where grid unreliability drives high DG-set dependence → better market
_RURAL_HIGH_RELIANCE = frozenset({
    "bihar", "jharkhand", "odisha", "orissa", "chhattisgarh",
    "madhya pradesh", "uttar pradesh", "assam", "west bengal", "rajasthan",
})
# Metro locations: reliable logistics but entrenched bulk-fuel competition
_METRO_LOCS = (
    "mumbai", "delhi", "bengaluru", "bangalore", "chennai",
    "hyderabad", "pune", "kolkata", "ahmedabad", "gurugram", "gurgaon", "noida",
)


def _find_zone_for_event(
    location_text: str,
    zones: List[ZoneIntelligence],
) -> Optional[ZoneIntelligence]:
    loc = location_text.strip().lower()
    for z in zones:
        if z.zone_name.strip().lower() == loc:
            return z
    for z in zones:
        zl = z.zone_name.strip().lower()
        if loc.startswith(zl) or zl in loc:
            return z
    return zones[0] if len(zones) == 1 else None


def _zone_base_priority_pts(priority: str) -> int:
    p = (priority or "MEDIUM").upper()
    if p == "HIGH":
        return 25
    if p == "LOW":
        return 10
    return 18


def _zone_confidence_pct(zone: Optional[ZoneIntelligence]) -> float:
    if not zone:
        return 88.0
    if zone.priority.upper() == "HIGH":
        return 92.0
    if zone.priority.upper() == "LOW":
        return 84.0
    return 88.0


def compute_fit_score(
    event: EnrichedEvent,
    estimate: DemandEstimate,
    zone: Optional[ZoneIntelligence],
) -> Tuple[float, Dict[str, Any]]:
    final_d = estimate.diesel_demand_score  # 0–10
    event_demand = min(40.0, final_d * 4.0)

    zpts = _zone_base_priority_pts(zone.priority if zone else "MEDIUM")
    text = f"{event.event_name} {event.category or ''}".lower()
    if event.crowd_size_band == "50k+" or (event.crowd_size_point_estimate or 0) >= 100000:
        zpts += 5
    if event.event_type == "infrastructure" or "infrastructure" in (event.category or "").lower():
        zpts += 3
    if any(x in text for x in ("ladakh", "arunachal", "remote", "high altitude")):
        zpts = max(0, zpts - 3)
    zone_priority = min(30, zpts)

    cat = (event.category or "").lower()
    et = event.event_type
    if et == "infrastructure" or "infrastructure" in cat:
        strategic = 18.0
    elif et == "religious" or "religious" in cat or "festival" in cat:
        strategic = 16.0
    elif et == "agricultural" or "agricultural" in cat or "agri" in cat:
        # India-specific: pump sets, tractors, and rural DG sets = major diesel driver
        strategic = 15.0
    elif et == "political" or "political" in cat or "election" in cat:
        # Election machinery, generator sets for rallies = significant demand
        strategic = 14.0
    elif et == "industrial" or "industrial" in cat or "expo" in cat or "trade" in cat:
        strategic = 13.0
    else:
        strategic = 10.0

    # Zone cluster bonus: multiple high-demand events in the same zone signal
    # sustained demand — easier logistics amortization for the fuel distributor.
    cluster_bonus = 0.0
    if zone is not None:
        if zone.event_count >= 10:
            cluster_bonus = 8.0
        elif zone.event_count >= 5:
            cluster_bonus = 5.0
        elif zone.event_count >= 3:
            cluster_bonus = 3.0

    # max fit = 40 + 30 + 18 + 8 = 96
    fit = min(100.0, event_demand + zone_priority + strategic + cluster_bonus)
    detail = {
        "event_demand_component": round(event_demand, 2),
        "zone_priority_component": round(zone_priority, 2),
        "strategic_category_component": strategic,
        "cluster_bonus": cluster_bonus,
    }
    return fit, detail


def compute_opportunity_score(
    event: EnrichedEvent,
    estimate: DemandEstimate,
    zone: Optional[ZoneIntelligence],
) -> Tuple[float, Dict[str, Any]]:
    today = date.today()
    days_out = max(0, (event.event_date - today).days)
    if days_out <= 30:
        time_pts = 35.0
    elif days_out <= 90:
        time_pts = 25.0
    elif days_out <= 180:
        time_pts = 15.0
    else:
        time_pts = 8.0

    ev_conf = float(estimate.confidence_score)
    zn_conf = _zone_confidence_pct(zone)
    avg_conf = (ev_conf + zn_conf) / 2.0
    if avg_conf >= 95:
        conf_pts = 25.0
    elif avg_conf >= 90:
        conf_pts = 20.0
    elif avg_conf >= 80:
        conf_pts = 15.0
    else:
        conf_pts = 10.0

    # ── Market access score (replaces flat risk component) ──────────────────
    # Measures how accessible and attractive the market is for a fuel distributor.
    # Factors: grid-deficiency (DG reliance), logistics ease, monsoon disruption,
    # remote-area penalty, and ECI Model Code of Conduct restrictions.
    loc = event.location_text.lower()
    t = f"{event.event_name} {loc}".lower()

    if any(st in loc for st in _RURAL_HIGH_RELIANCE):
        # Grid-deficient states: higher DG dependence, less entrenched competition
        market_access = 18.0
    elif any(m in loc for m in _METRO_LOCS):
        # Metros: excellent logistics but bulk-fuel incumbents already present
        market_access = 14.0
    else:
        # Semi-urban / tier-2: moderate competition, reasonable access
        market_access = 16.0

    # Monsoon disruption: outdoor events June–Sept face delayed logistics and
    # flooded access roads — discount opportunity for field-intensive event types.
    if event.event_date.month in {6, 7, 8, 9}:
        if event.event_type in {"religious", "political", "agricultural", "social"}:
            market_access -= 4.0

    # Remote / high-altitude: significant logistics cost, not a near-term win
    if any(x in t for x in ("ladakh", "high altitude", "arunachal", "remote", "terrain", "avalanche")):
        market_access -= 6.0

    # ECI Model Code of Conduct: constrains campaign-related logistics and
    # government procurement during election season
    if event.event_type == "political" and any(x in t for x in ("election", "poll", "campaign")):
        market_access -= 2.0

    market_access = max(0.0, min(20.0, market_access))

    text = f"{event.event_name} {event.category or ''}".lower()
    if any(x in text for x in ("diwali", "durga puja", "eid", "christmas", "annual", "every year")):
        rec = 18.0
    elif event.event_type == "religious" or "religious" in text or "festival" in text:
        rec = 14.0
    elif event.event_type == "agricultural" or any(
        x in text for x in ("msp", "procurement", "kisan", "krishi", "crop", "harvest", "rabi", "kharif")
    ):
        # Seasonal agricultural cycles recur every year — reliable demand window
        rec = 14.0
    elif event.event_type == "political" or any(x in text for x in ("election", "poll", "assembly")):
        # Elections are scheduled and recurring
        rec = 12.0
    else:
        rec = 8.0

    opp = min(100.0, time_pts + conf_pts + market_access + rec)
    detail = {
        "time_proximity_points": time_pts,
        "confidence_points": conf_pts,
        "market_access_points": round(market_access, 2),
        "recurrence_points": rec,
        "days_to_event": days_out,
    }
    return opp, detail


def tier_from_lead_score(score: float) -> str:
    if score >= 80:
        return "A"
    if score >= 60:
        return "B"
    return "C"


def tier_label(tier: str) -> str:
    return {"A": "Hot", "B": "Warm", "C": "Watch"}.get(tier, "Watch")


def build_lead_package(
    event: EnrichedEvent,
    estimate: DemandEstimate,
    zones: List[ZoneIntelligence],
) -> Dict[str, Any]:
    zone = _find_zone_for_event(event.location_text, zones)
    fit, fit_d = compute_fit_score(event, estimate, zone)
    opp, opp_d = compute_opportunity_score(event, estimate, zone)
    lead_score = 0.6 * fit + 0.4 * opp
    tier = tier_from_lead_score(lead_score)
    return {
        "lead_score": round(lead_score, 2),
        "fit_score": round(fit, 2),
        "opportunity_score": round(opp, 2),
        "tier": tier,
        "tier_label": tier_label(tier),
        "fit_breakdown": fit_d,
        "opportunity_breakdown": opp_d,
        "matched_zone": zone.zone_name if zone else None,
    }
