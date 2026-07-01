"""
Diesel demand factor scores (0–10), weighted raw index, litres estimation, and confidence blocks.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from src.core.models import EnrichedEvent

# ---------------------------------------------------------------------------
# Category baseline litres/day  (method 1 in the two-method blend)
# ---------------------------------------------------------------------------
# Grounded in DG-set physics (Cummins spec: ~0.28 L/kWh at rated load) and
# Indian operational data:
#   • 125 kVA genset running 12 h ≈ 420 L/day
#   • Statewide election: ~90 k polling-booth gensets + security/EVM transport
#     → ~180,000 L/day across the state
#   • MSP wheat procurement (MP, ~7.77M t over 45 days, 25 t/truck, 50 km avg)
#     → ~175,000 L/day transport alone + mandi DG ops
#   • Kumbh Mela peak day: 500 k pilgrims × 0.10 L + 2,000 DG sets × 420 L
#     → ~890,000 L/day
#   • Active highway/metro construction: 30+ heavy machines × 200 L/machine/day
#     → 6,000–25,000 L/day per active corridor
#   • Large agri expo (Krishi Mela, 50 k visitors over 4 days):
#     machinery demos + rural visitor transport → ~45,000 L/day
# ---------------------------------------------------------------------------
_CATEGORY_BASELINE_LITRES: List[Tuple[str, float]] = [
    # Mega-event anchors (checked first — most specific wins)
    ("kumbh",          890_000),   # Kumbh Mela peak day: pilgrim transport + 2 000 DG sets
    ("election",       180_000),   # Statewide election: booth gensets + EVM convoys + security
    ("procurement",    175_000),   # Statewide MSP grain procurement: truck fleets + mandi DG ops
    ("rally",           80_000),   # Major political rally: PA/lighting rigs + 2 000+ charter buses
    ("political",       75_000),   # General political events (rallies, roadshows)
    # Infrastructure & construction
    ("construction",    55_000),   # Active site: excavators + concrete mixers + haul trucks
    ("infrastructure",  45_000),   # Infra project (highway, metro, RRTS): heavy machinery
    ("highway",         55_000),
    ("metro",           50_000),
    # Agriculture & rural
    ("agricultural",    45_000),   # Agri mela / expo: machinery demos + rural visitor transport
    ("agri",            45_000),
    ("krishi",          45_000),
    ("mandi",           60_000),   # Mandi / commodity market during season
    ("kisan",           40_000),   # Farmer protest / march: tractor convoy + support vehicles
    # Trade, industry, expo
    ("expo",            40_000),   # Industrial/trade expo: large hall generators + exhibitor vehicles
    ("trade fair",      38_000),
    ("fair",            35_000),
    # Religious & social
    ("religious",       60_000),   # Large religious gathering: camp generators + pilgrim buses
    ("festival",        45_000),   # Cultural festival: stage/lighting + visitor transport
    ("mela",            50_000),   # Mela (fair): stall generators + crowd transport
    ("disaster",        40_000),   # Disaster response: relief trucks + camp generators
    # Government & general
    ("government",      20_000),   # Government event/summit: venue DG + official vehicles
    ("social",          15_000),   # Wedding / social function: tent generators + guest vehicles
    ("general",         12_000),   # Default fallback
]

_EVENT_TYPE_BASELINE = {
    "religious":        60_000,
    "infrastructure":   45_000,
    "political":        75_000,
    "agricultural":     45_000,
    "government_event": 20_000,
    "general":          12_000,
    "social":           15_000,
    "industrial":       40_000,
    "power_intensive":  80_000,
    "disaster_response": 40_000,
}

# States / regions with higher typical DG reliance (grid quality proxy) → higher R score.
_RURAL_RELIANCE_STATES = {
    "bihar",
    "jharkhand",
    "odisha",
    "orissa",
    "chhattisgarh",
    "madhya pradesh",
    "uttar pradesh",
    "assam",
    "west bengal",
    "rajasthan",
}

_METRO_HINTS = (
    "mumbai",
    "delhi",
    "bengaluru",
    "bangalore",
    "chennai",
    "hyderabad",
    "pune",
    "kolkata",
    "ahmedabad",
    "gurugram",
    "gurgaon",
    "noida",
)

_HIGH_DEMAND_REF = 0.8
_W_P, _W_C, _W_D, _W_I, _W_R = 0.30, 0.25, 0.20, 0.15, 0.10


def _duration_days(event: EnrichedEvent) -> float:
    h = event.estimated_duration_hours or 8.0
    return max(1.0, round(h / 24.0, 2))


def score_crowd_0_10(event: EnrichedEvent) -> float:
    mid = event.crowd_size_point_estimate
    if mid is None:
        if event.event_type == "religious":
            return 7.0
        if event.event_type in {"political", "infrastructure"}:
            return 6.0
        return 4.5
    if mid >= 500_000:
        return 10.0
    if mid >= 100_000:
        return 9.0
    if mid >= 50_000:
        return 8.0
    if mid >= 10_000:
        return 6.5
    if mid >= 2_000:
        return 5.0
    return 3.5


def score_duration_0_10(event: EnrichedEvent) -> float:
    days = _duration_days(event)
    if days >= 14:
        return 10.0
    if days >= 7:
        return 8.5
    if days >= 3:
        return 6.0
    if days >= 2:
        return 4.5
    base = 2.0
    # Type-aware floor: a single-day statewide election or disaster response
    # deploys as many DG sets as a 3-day festival. Duration score of 2.0 would
    # under-represent actual diesel burn; floor at 4.0 for these event types.
    text = f"{event.event_name} {event.event_type}".lower()
    if event.event_type in {"political", "disaster_response"} or any(
        k in text for k in ("election", "poll", "rally", "disaster", "flood", "relief")
    ):
        base = max(base, 4.0)
    return base


def score_power_intensity_0_10(event: EnrichedEvent) -> float:
    text = f"{event.event_name} {event.category or ''} {event.event_type}".lower()
    base = 5.0
    if event.event_type in {"power_intensive", "disaster_response"}:
        base = 8.5
    elif event.event_type == "infrastructure":
        base = 7.5
    elif event.event_type == "religious":
        base = 7.0
    elif event.event_type == "political":
        base = 6.5
    elif event.event_type == "agricultural":
        base = 5.5
    if any(k in text for k in ("generator", "genset", "dg ", "diesel", "lighting", "sound", "stage")):
        base = min(10.0, base + 1.5)
    if "expo" in text or "fair" in text:
        base = min(10.0, base + 0.8)
    if event.infrastructure_scale_0_10 and event.infrastructure_scale_0_10 >= 8:
        base = min(10.0, base + 0.7)
    # NLP diesel-signal boost: enrichment explicitly found DG/generator mentions in article text
    # strength 1 (weak) → +0.5, strength 2 (medium) → +1.2, strength 3 (strong) → +2.0
    nlp_sig = event.metadata.get("nlp_diesel_signal") or {}
    sig_strength = nlp_sig.get("strength", 0)
    if sig_strength >= 3:
        base = min(10.0, base + 2.0)
    elif sig_strength == 2:
        base = min(10.0, base + 1.2)
    elif sig_strength == 1:
        base = min(10.0, base + 0.5)
    return min(10.0, base)


def score_infrastructure_0_10(event: EnrichedEvent) -> float:
    if event.infrastructure_scale_0_10 is not None:
        score = min(10.0, max(0.0, float(event.infrastructure_scale_0_10)))
        # Even with infra_scale set, a large NLP-detected budget can push it higher
        budget_cr = event.metadata.get("nlp_project_budget_crore") or 0.0
        if budget_cr >= 10_000:
            score = min(10.0, score + 1.5)
        elif budget_cr >= 1_000:
            score = min(10.0, score + 1.0)
        elif budget_cr >= 100:
            score = min(10.0, score + 0.5)
        return score
    text = f"{event.event_name} {event.category or ''}".lower()
    if any(k in text for k in ("highway", "metro", "rail", "construction", "crane", "epc", "tender")):
        base = 8.0
    elif event.event_type == "infrastructure":
        base = 7.0
    else:
        base = 4.0
    # NLP budget boost for infra events where scale was not set by enrichment
    budget_cr = event.metadata.get("nlp_project_budget_crore") or 0.0
    if budget_cr >= 10_000:
        base = min(10.0, base + 2.0)   # e.g. ₹50,000 cr highway project → max score
    elif budget_cr >= 1_000:
        base = min(10.0, base + 1.5)   # ₹1,000–10,000 cr major project
    elif budget_cr >= 100:
        base = min(10.0, base + 1.0)   # ₹100–1,000 cr mid-scale project
    elif budget_cr > 0:
        base = min(10.0, base + 0.5)   # any budget mention is a signal
    return base


def score_regional_reliance_0_10(event: EnrichedEvent) -> float:
    """Urban metros → lower reliance; rural-heavy states → higher."""
    loc = (event.location_text or "").lower()
    if any(m in loc for m in _METRO_HINTS):
        return 5.0
    for st in _RURAL_RELIANCE_STATES:
        if st in loc:
            return 8.5
    if event.geocode_precision == "state":
        return 7.5
    return 6.5


def baseline_litres_per_day(event: EnrichedEvent) -> float:
    cat = (event.category or "").lower()
    et = event.event_type
    for key, litres in _CATEGORY_BASELINE_LITRES:
        if key in cat:
            return litres
    return float(_EVENT_TYPE_BASELINE.get(et, 12000))


def apply_historical_analog_boost(
    event: EnrichedEvent,
    raw_index: float,
) -> Tuple[float, Optional[str]]:
    """Simulated seasonal / recurring analog — light touch on raw_index."""
    text = f"{event.event_name} {event.category or ''}".lower()
    if any(k in text for k in ("kumbh", "rath yatra", "ganesh", "durga puja", "diwali mela")):
        return min(1.0, raw_index * 1.04), "seasonal_major_festival_analog"
    return raw_index, None


def build_confidence_block(event: EnrichedEvent) -> Dict[str, Any]:
    md = event.metadata
    url = str(md.get("source_url", "")).lower()
    sources = md.get("all_detected_sources") or [event.source]

    source_reliability = 0.82
    if ".gov.in" in url:
        source_reliability = 0.96
    elif "news.google" in url:
        source_reliability = 0.88

    completeness = 0.55
    if event.location_lat_long:
        completeness += 0.15
    if event.geocode_precision == "city":
        completeness += 0.12
    if event.crowd_size_point_estimate:
        completeness += 0.08
    if event.estimated_duration_hours:
        completeness += 0.08
    # NLP-extracted fields boost completeness (structured data from article body)
    if md.get("nlp_crowd_extracted"):
        completeness += 0.04
    if md.get("nlp_duration_days_extracted"):
        completeness += 0.03
    if md.get("nlp_project_budget_crore"):
        completeness += 0.03
    if (md.get("nlp_diesel_signal") or {}).get("strength", 0) >= 2:
        completeness += 0.03
    completeness = min(0.99, completeness)

    # source_diversity_score = number of distinct discovery agents (1–3) that
    # independently found this event. 2+ agents → stronger corroboration.
    diversity = int(md.get("source_diversity_score", 1))
    if diversity >= 3:
        corroboration = 0.96   # all 3 agents confirmed it
    elif diversity == 2:
        corroboration = 0.91   # 2 agents independently found it
    elif len(sources) >= 2:
        corroboration = 0.88   # same agent, multiple RSS feeds
    else:
        corroboration = 0.80   # single source

    today = date.today()
    days_out = (event.event_date - today).days
    if days_out <= 30:
        temporal = 0.98
    elif days_out <= 90:
        temporal = 0.92
    elif days_out <= 180:
        temporal = 0.85
    else:
        temporal = 0.75

    avg = (source_reliability + completeness + corroboration + temporal) / 4.0
    pct = int(round(avg * 100))
    level = "HIGH" if pct >= 90 else "MEDIUM" if pct >= 75 else "LOW"

    return {
        "source_reliability": round(source_reliability, 4),
        "data_completeness": round(completeness, 4),
        "source_corroboration": round(corroboration, 4),
        "temporal_proximity": round(temporal, 4),
        "confidence_percentage": pct,
        "confidence_level": level,
    }


def compute_demand_package(event: EnrichedEvent, event_id: int) -> Dict[str, Any]:
    c = score_crowd_0_10(event)
    d = score_duration_0_10(event)
    p = score_power_intensity_0_10(event)
    i = score_infrastructure_0_10(event)
    r = score_regional_reliance_0_10(event)

    nc, nd, np, ni, nr = c / 10.0, d / 10.0, p / 10.0, i / 10.0, r / 10.0
    raw_index = _W_P * np + _W_C * nc + _W_D * nd + _W_I * ni + _W_R * nr
    raw_index_adj, analog_note = apply_historical_analog_boost(event, raw_index)

    final_diesel = 10.0 * min(1.0, raw_index_adj / _HIGH_DEMAND_REF)
    final_diesel = round(final_diesel, 2)

    m1 = baseline_litres_per_day(event)
    # m2 is proportional to the category baseline scaled by the demand score,
    # so it stays in the same order of magnitude as m1 regardless of event size.
    # At score 10 → m2 ≈ 1.1 × m1; at score 5 → m2 ≈ 0.55 × m1.
    # This prevents the old flat 5 000 L/pt multiplier from dragging mega-event
    # estimates (Kumbh m1 = 890 000 L/day) down to ~470 000 L/day.
    m2 = m1 * (final_diesel / 10.0) * 1.1
    final_litres = round((m1 + m2) / 2.0, 0)

    formula = "0.30*p + 0.25*c + 0.20*d + 0.15*i + 0.10*r"

    refined = {
        "crowd_score": round(c, 2),
        "duration_score": round(d, 2),
        "power_intensity_score": round(p, 2),
        "infrastructure_score": round(i, 2),
        "regional_reliance_score": round(r, 2),
        "normalized_values": {
            "c": round(nc, 4),
            "d": round(nd, 4),
            "p": round(np, 4),
            "i": round(ni, 4),
            "r": round(nr, 4),
        },
        "raw_index": round(raw_index, 6),
        "raw_index_after_analog": round(raw_index_adj, 6),
        "high_demand_ref": _HIGH_DEMAND_REF,
        "final_diesel_score": final_diesel,
        "calculation_formula": formula,
    }
    if analog_note:
        refined["historical_analog_note"] = analog_note
    # Surface NLP signals that influenced P and I scores
    nlp_sig = event.metadata.get("nlp_diesel_signal") or {}
    if nlp_sig.get("strength", 0) > 0:
        refined["nlp_diesel_signal_boost"] = {
            "strength": nlp_sig["strength"],
            "signals": nlp_sig.get("signals", []),
        }
    budget_cr = event.metadata.get("nlp_project_budget_crore")
    if budget_cr:
        refined["nlp_project_budget_crore"] = budget_cr

    litres_block = {
        "method_1_category_based": int(m1),
        "method_2_score_multiplier": int(m2),
        "final_estimate_litres_per_day": int(final_litres),
        "estimation_method": "average(method_1_category_baseline, method_2_final_score_x_1000)",
    }

    confidence = build_confidence_block(event)

    return {
        "event_id": event_id,
        "refined_diesel_scoring": refined,
        "enhanced_litres_estimation": litres_block,
        "confidence_scoring": confidence,
        "final_diesel_score": final_diesel,
        "confidence_percentage": confidence["confidence_percentage"],
    }
