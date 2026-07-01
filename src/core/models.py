from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Tuple


LatLong = Tuple[float, float]


@dataclass
class EventCandidate:
    """Raw event discovered from one source."""

    event_name: str
    event_date: date
    location_text: str
    event_type: str
    source: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EnrichedEvent:
    """Event with additional context added by enrichment agent."""

    event_name: str
    event_date: date
    location_text: str
    location_lat_long: Optional[LatLong]
    event_type: str
    source: str
    estimated_scale: Optional[float]
    estimated_duration_hours: Optional[float]
    category: Optional[str]
    metadata: Dict[str, Any] = field(default_factory=dict)
    # Structured enrichment (defaults keep constructor compatible)
    subcategories: List[str] = field(default_factory=list)
    crowd_size_band: Optional[str] = None
    crowd_size_point_estimate: Optional[int] = None
    infrastructure_scale_0_10: Optional[float] = None
    geocode_precision: Optional[str] = None
    event_id: int = 0


@dataclass
class DemandEstimate:
    """Demand estimate: 0–10 diesel score, litres, factor breakdown, confidence block."""

    event_name: str
    diesel_demand_score: float
    confidence_score: float
    event_id: int = 0
    event_date: Optional[date] = None
    location_text: str = ""
    category: Optional[str] = None
    estimated_attendance: Optional[int] = None
    duration_days: float = 1.0
    source_agent: str = "demand_estimation_agent"
    refined_diesel_scoring: Dict[str, Any] = field(default_factory=dict)
    enhanced_litres_estimation: Dict[str, Any] = field(default_factory=dict)
    confidence_scoring: Dict[str, Any] = field(default_factory=dict)
    key_drivers: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)


@dataclass
class ZoneIntelligence:
    """Aggregated demand intelligence by zone."""

    zone_name: str
    event_count: int
    total_demand_score: float
    priority: str
    key_insight: str


@dataclass
class Lead:
    """Business lead output for sales/actioning teams."""

    event_name: str
    event_date: date
    location_text: str
    estimated_diesel_demand_score: float
    confidence_score: float
    priority_level: str
    reason_for_priority: str
    suggested_action: str
    event_id: int = 0
    lead_score: float = 0.0
    tier: str = "C"
    rank: int = 0
    estimated_diesel_liters_per_day: int = 0
    location_lat_long: Optional[LatLong] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineState:
    """Container passed between orchestrated agents."""

    raw_events: List[EventCandidate] = field(default_factory=list)
    enriched_events: List[EnrichedEvent] = field(default_factory=list)
    demand_estimates: List[DemandEstimate] = field(default_factory=list)
    zone_intelligence: List[ZoneIntelligence] = field(default_factory=list)
    ranked_leads: List[Lead] = field(default_factory=list)
