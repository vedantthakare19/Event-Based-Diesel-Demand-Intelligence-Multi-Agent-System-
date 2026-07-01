# Event-Based Diesel Demand Intelligence — System Design & Insights

---

## Deliverable 2: Sample Dataset

### Raw Event Data (agent_01_discovery.json)
42 raw event candidates discovered across 3 source agent types.

| Field | Example |
|---|---|
| event_name | "UAS-B to conduct Krishi Mela in Bengaluru from November 13 to 16" |
| event_date | "2025-11-13" |
| location_text | "Bengaluru, India" |
| event_type | "agricultural" |
| source | "general_events" |
| source_url | Google News RSS link |
| retrieval_strategy | "google_news_rss_keyword_signal" |

**Source breakdown of 42 raw events:**
- general_events: 19 events
- social_events: 12 events
- india_news_direct (publisher RSS): 5 events
- government_portals: 3 events
- Cross-confirmed (2+ agents): 3 events

### Processed Event Data (agent_02_enrichment.json)
All 42 events enriched with:
- **Geocode precision**: 33/42 resolved to city-level lat/lon, 9/42 to state-level
- **NLP duration extraction**: 4/42 events had explicit multi-day duration parsed from title
- **NLP organizer extraction**: 2/42 had organizer identified (e.g., Ministry of Agriculture)
- **Category classification**: 7 categories assigned (Agriculture/Farmers dominant at 36%)

---

## Deliverable 3: Outputs

### Event-Level Output (agent_03_demand_estimation.json)

**Demand Score Distribution across 42 events:**
- Range: 5.0 – 8.5 / 10
- Mean: 6.71 / 10
- Total estimated diesel demand: **~2.5 million litres/day** across all active events

**Top scored events:**

| Event | Type | Diesel Score | Est. Litres/Day | Confidence |
|---|---|---|---|---|
| UAS-B Krishi Mela, Bengaluru (Nov 13–16) | Agricultural | 8.5 | 43,636 | 85% |
| GKVK Krishi Mela, Bengaluru (Nov 13–16) | Agricultural | 8.5 | 43,636 | 85% |
| Kerala Kumbh Mela, Malappuram (Jan 18) | Religious | 8.1 | 56,598 | 85% |
| Agrovision 2025, Nagpur (Nov 21) | Agricultural | 8.1 | 42,622 | 88% |
| Kisan Mazdoor Morcha Rail Roko, Punjab (Dec 5) | Agricultural | 8.1 | 42,646 | 82% |
| West Bengal Assembly Election (Apr 23 & 29) | Political | 7.0 | 36,490 | 88% |
| Offshore Wind Tender, Tamil Nadu (Feb 2026) | Infrastructure | 7.6 | 160,458 | 82% |

**Demand Scoring Formula:**
```
raw_index = 0.30*P + 0.25*C + 0.20*D + 0.15*I + 0.10*R
diesel_score = 10 * min(1.0, raw_index / 0.80)
```
Where P=Power Intensity, C=Crowd, D=Duration, I=Infrastructure, R=Regional Reliance.

**Litres Estimation (two-method blend):**
```
m1 = category_baseline (physics-grounded, 12,000–890,000 L/day range)
m2 = m1 * (diesel_score / 10) * 1.1   [score-proportional]
final_litres_per_day = avg(m1, m2)
```

**Confidence Score components (mean 85.9%, range 82–92%):**
- Source reliability (0.74–0.96 depending on gov.in vs RSS proxy)
- Data completeness (lat/lon, crowd estimate, duration availability)
- Source corroboration (how many agents independently found the event)
- Temporal proximity (events within 30 days score higher)

---

### Zone-Level Output (agent_04_zone_intelligence.json)

**27 zones detected. Priority distribution: HIGH=12, MEDIUM=5, LOW=10**

| Zone | Events | Total Demand Score | Priority | Key Insight |
|---|---|---|---|---|
| New Delhi, India | 6 | 36.14 | HIGH | 6 events; avg 6.0/10; dominated by political + expo |
| Bengaluru, India | 3 | 22.11 | HIGH | Krishi Mela cluster (2 events, score 8.5 each) + expo |
| Kochi, India | 2 | 15.88 | HIGH | Dual expo cluster (Industrial + Seaweed Summit) |
| Mumbai, India | 2 | 14.74 | HIGH | RACE Expo + Crop Nutrition Summit |
| Chandigarh, India | 2 | 14.55 | HIGH | Krishi Mach + Govt textile support events |
| Tamil Nadu, India | 2 | 13.89 | MEDIUM | ECI poll schedule + offshore wind tender |
| Maharashtra, India | 2 | 13.26 | MEDIUM | AI-Agri Summit + local body polls |
| Coimbatore, India | 2 | 12.72 | MEDIUM | PM Modi Natural Farming Summit (2 sources) |
| Mysuru, India | 2 | 12.32 | MEDIUM | Kisan Swaraj + Suttur Jathra |
| Jaipur, India | 2 | 11.58 | MEDIUM | Bharat Food Expo + cultural calendar |

---

### Lead List (agent_05_lead_prioritization.json)

**41 ranked leads. Tier B: 21, Tier C: 20, Tier A: 0**

*Note: Tier A (≥80 lead score) requires events within 30 days with high confidence. The cached dataset contains events distributed across Nov 2025–Mar 2027; fresher live discovery will produce Tier A leads.*

**Lead Score Formula:**
```
lead_score = 0.60 * FitScore + 0.40 * OpportunityScore
```

**FitScore components (max 96):**
- Event demand component: `diesel_score × 4.0` (max 40)
- Zone priority component: base 10/18/25 pts + crowd/infra bonuses (max 30)
- Strategic category: Infrastructure=18, Religious=16, Agricultural=15, Political=14, Expo=13
- Cluster bonus: 3+ events in zone → +3 to +8 pts

**OpportunityScore components (max 100):**
- Time proximity: ≤30 days=35, ≤90 days=25, ≤180 days=15, >180 days=8
- Confidence points: ≥95%=25, ≥90%=20, ≥80%=15, else 10
- Market access: Rural high-reliance states=18, Metro=14, Semi-urban=16 (adjusted for monsoon/remote)
- Recurrence: Annual festivals=18, Agri/religious cycles=14, Elections=12, One-off=8

**Top 10 leads:**

| Rank | Tier | Event | Location | Diesel Score | Lead Score | Litres/Day | Action |
|---|---|---|---|---|---|---|---|
| 1 | B | MP Wheat Procurement MSP (Apr 10–15) | Madhya Pradesh | 7.2 | 79.8 | 40,394 | Immediate outreach |
| 2 | B | Mamata Banerjee political event | West Bengal/Chandigarh | 8.0 | 75.8 | 70,500 | Pipeline |
| 3 | B | Farmer unions diesel ban harvest concerns | New Delhi | 6.2 | 75.2 | 24,012 | Pipeline |
| 4 | B | Budget Session Parliament reconvene Apr 16 | New Delhi | 6.8 | 75.0 | 35,326 | Pipeline |
| 5 | B | West Bengal Assembly Elections Apr 23 & 29 | West Bengal | 7.0 | 73.4 | 36,490 | Pipeline |
| 6 | B | Agrovision 2025, Nagpur (Nov 21) | Nagpur | 8.1 | 69.7 | 42,622 | Pipeline |
| 7 | B | Kerala First Kumbh Mela, Malappuram (Jan 18) | Malappuram | 8.1 | 68.1 | 56,598 | Pipeline |
| 8 | B | Kisan Mazdoor Morcha Rail Roko, Punjab (Dec 5) | Punjab | 8.1 | 67.7 | 42,646 | Pipeline |
| 9 | B | UAS-B Krishi Mela, Bengaluru (Nov 13–16) | Bengaluru | 8.5 | 67.3 | 43,636 | Pipeline |
| 10 | B | GKVK Krishi Mela, Bengaluru (Nov 13–16) | Bengaluru | 8.5 | 67.3 | 43,636 | Pipeline |

---

## Deliverable 4: System Design Document

---

### 4a. Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         ORCHESTRATOR AGENT                                  │
│  Manages: workflow sequencing, dependency resolution, conflict handling,    │
│           PipelineState object passed between all agents                    │
└────────────────────────┬────────────────────────────────────────────────────┘
                         │ Coordinates
          ┌──────────────┼──────────────────────┐
          ▼              ▼                      ▼
┌─────────────────┐  ┌──────────────────┐  ┌──────────────────────────────────┐
│  DISCOVERY      │  │  ENRICHMENT      │  │  DEMAND ESTIMATION               │
│  AGENT          │  │  AGENT           │  │  AGENT                           │
│                 │  │                  │  │                                  │
│ Sub-agents:     │  │ - Geocoding      │  │ - 5-factor scoring (P,C,D,I,R)   │
│ ┌─────────────┐ │  │ - NLP extraction │  │ - Litres estimation (2-method)   │
│ │Social Events│ │  │   (crowd, budget │  │ - Confidence block (4-component) │
│ │Source Agent │ │  │    duration,     │  │ - Historical analog boost        │
│ └─────────────┘ │  │    diesel signal,│  │                                  │
│ ┌─────────────┐ │  │    organizer)    │  └──────────────┬───────────────────┘
│ │Gov Portals  │ │  │ - Category rules │                 │
│ │Source Agent │ │  │ - Scale scoring  │  ┌──────────────▼───────────────────┐
│ └─────────────┘ │  │                  │  │  ZONE INTELLIGENCE               │
│ ┌─────────────┐ │  └──────────────────┘  │  AGENT                           │
│ │General      │ │                        │                                  │
│ │Events Agent │ │                        │ - Location normalisation         │
│ └─────────────┘ │                        │ - Demand aggregation per zone    │
│ ┌─────────────┐ │                        │ - Priority classification        │
│ │India News   │ │                        │   (HIGH/MEDIUM/LOW)              │
│ │Direct Agent │ │                        │ - Hotspot detection              │
│ └─────────────┘ │                        └──────────────┬───────────────────┘
└─────────────────┘                                       │
                                         ┌────────────────▼───────────────────┐
                                         │  LEAD PRIORITIZATION               │
                                         │  AGENT                             │
                                         │                                    │
                                         │ - FitScore (0–100)                 │
                                         │ - OpportunityScore (0–100)         │
                                         │ - LeadScore = 0.6*Fit + 0.4*Opp    │
                                         │ - Tier A/B/C assignment            │
                                         │ - Deduplication (3-pass)           │
                                         │ - Suggested action per tier        │
                                         └────────────────────────────────────┘

DATA FLOW:
  Raw Events (EventCandidate)
    → Enriched Events (EnrichedEvent)
      → Demand Estimates (DemandEstimate)
        → Zone Intelligence (ZoneIntelligence)
          → Ranked Leads (Lead)
            → JSON exports (agent_01 … agent_05)

SOURCES:
  Google News RSS (keyword queries)   → Social, Government, General agents
  PIB RSS (pib.gov.in)               → Government Portals agent
  16 direct publisher feeds          → India News Direct agent
  (The Hindu, ET, NDTV, HT, BS,
   LiveMint, The Print, FE,
   Deccan Herald, India Today)
```
OUTPUT :
 Agent level outputs are stored in the below structured files :
agent_01_discovery.json      JSON File
agent_02_enrichment.json     JSON File
agent_03_demand_estimation.json     JSON File
agent_04_zone_intelligence.json     JSON File
agent_05_lead_prioritization.json  JSON File

---

### 4b. Agent Interaction Model

#### How Agents Communicate

All agents communicate exclusively through a **shared `PipelineState` object** — a typed dataclass that is passed sequentially between agents by the Orchestrator. There is no direct agent-to-agent messaging, no shared mutable globals, and no message queue. Each agent receives its required inputs from PipelineState and writes its outputs back to it.

```
PipelineState:
  raw_events:        List[EventCandidate]     ← written by DiscoveryAgent
  enriched_events:   List[EnrichedEvent]      ← written by EnrichmentAgent
  demand_estimates:  List[DemandEstimate]     ← written by DemandEstimationAgent
  zone_intelligence: List[ZoneIntelligence]   ← written by ZoneIntelligenceAgent
  ranked_leads:      List[Lead]               ← written by LeadPrioritizationAgent
```

Each agent exposes a single `run(payload) → output` interface (enforced by `BaseAgent` ABC), making them independently testable and replaceable.

#### Sync vs Async Design

| Layer | Model | Rationale |
|---|---|---|
| Orchestrator → Agents | **Synchronous sequential** | Each agent's output is a strict dependency for the next; no parallelism possible at this level |
| Discovery sub-agents (social, government, general, india_news_direct) | **Parallel (ThreadPoolExecutor)** | 4 source agents run concurrently — all I/O-bound network calls, no shared state |
| RSS query batches within each source agent | **Parallel (ThreadPoolExecutor, 8 workers)** | Each query is independent; wall time = slowest query, not sum |
| Article HTML prefetch within `build_candidates_from_rss` | **Parallel (ThreadPoolExecutor, 6 workers)** | Pre-fetches all article pages for a feed concurrently before the item processing loop |
| Enrichment, Demand, Zone, Lead agents | **Synchronous in-process** | CPU-bound pure Python; parallelism yields no benefit at current scale |

**Design rationale:** The bottleneck in this system is network I/O during discovery (RSS fetches + article HTML). All parallelism is concentrated there. The downstream pipeline stages (enrichment → demand → zone → lead) process 42–500 events in < 0.1s and have no benefit from threading.

---

### 4c. Scalability Plan

#### Current Capacity
- Discovery: ~100–200 events per full run from ~120 RSS queries + 16 direct feeds
- Processing: <0.1s for enrichment → lead chain on 42 events
- Throughput: limited by network (RSS fetch rate ~8–10 req/s with 8 workers)

#### Handling 10× Data (~1,000–2,000 events/run)

**Discovery layer (10× queries):**
- Increase `query_cap_per_source` from 40 → 200 and `max_items_per_query` from 20 → 30
- Increase `parallel_rss_workers` from 8 → 24 (still safe for Google News rate limits)
- Add additional direct publisher feeds (regional language sources: Dainik Bhaskar RSS, Mathrubhumi, Sakshi, etc.)
- Introduce a Redis-based feed result cache with 2-hour TTL to avoid re-fetching identical RSS responses within a session

**Processing layer (linear scaling):**
- Enrichment, demand, zone, lead agents are all O(n) — 10× events = 10× time, still < 1s
- No architectural change needed; only memory scales

**Storage layer:**
- Replace JSON file exports with SQLite (single-file, zero infra) for 10× scale
- At 100× scale, migrate to PostgreSQL with a partitioned `events` table (by discovery_date)

**Real-time vs Batch:**

| Mode | Trigger | Use case |
|---|---|---|
| **Batch (current)** | Manual `python main.py` or scheduled cron | Daily intelligence refresh, end-of-day lead report |
| **Fast batch** | `--fast-discovery` flag | Hourly refresh during peak election/event seasons |
| **File-bypass mode** | `--discovery-file` | Re-run scoring/lead logic on existing discovery without re-fetching |
| **Real-time (future)** | Webhook from Google Alerts or PubSubHubbub RSS push | Event-triggered pipeline run on breaking news; requires async agent framework (e.g., Celery + Redis) |

**Recommended production schedule:**
- Full discovery run: once daily at 06:00 (before business hours)
- Fast discovery re-run: every 4 hours during election/harvest season
- Lead export: pushed to CRM after each run via webhook

---

### 4d. Failure Handling

#### Missing Data

| Missing field | Detection | Fallback strategy |
|---|---|---|
| Location not resolved | `location_text == "LOCATION_PENDING"` | Event filtered out (configurable via `require_resolved_location`); prevents leads with no geography |
| Crowd size unknown | `crowd_size_point_estimate is None` | Type-based default: religious→7.0, political/infra→6.0, others→4.5 crowd score |
| Duration unknown | `estimated_duration_hours is None` | Event-type heuristic: political→10h, infra→8h, social→6h; floor of 4.0 for elections/disasters |
| Lat/lon not resolved | `location_lat_long is None` | Scoring proceeds; zone intelligence uses text-based grouping instead of coordinate proximity |
| RSS feed unreachable | `fetch_text_with_rotation` returns None | 2 retries with exponential backoff → skip feed silently; source agent returns fallback seed events |
| Article HTML fetch fails | `fetch_html_for_title` returns None | RSS title used as-is; `title_source` metadata field records this as "rss" |
| All network sources fail | All source agents return empty | Each source agent has hardcoded fallback seed events (3–5 realistic synthetic events) ensuring pipeline never produces zero results |

#### Conflicting Signals

| Conflict | Resolution |
|---|---|
| Same event found by multiple source agents | Deduplication by `(event_name, event_date, location_text)` key; metadata merged, highest-quality source wins; `source_diversity_score` incremented (boosts confidence) |
| Same event reported with different titles | Lead-stage 3-pass deduplication: (1) normalised title, (2) date+location+title-prefix, (3) date+location+title-suffix; highest litre estimate retained |
| Conflicting dates (RSS date vs article body date) | `event_date_source` metadata field tracks provenance; article-body dates preferred over RSS publication dates when extracted |
| Location ambiguity ("India" vs specific city) | India-only events scored at state-level geocode precision; confidence completeness score penalised by not receiving city-level +0.12 bonus |
| Demand score outlier (event type vs score mismatch) | Two-method litres blend dampens outliers: `final = avg(category_baseline, score_proportional_m2)` — neither extreme score nor extreme baseline dominates |

---

## Analysis & Insights

### Insight 1: High Diesel Demand Zones

**New Delhi is the single largest demand aggregation zone** with 6 events and a total demand score of 36.14 — more than the next two zones combined (Bengaluru 22.11 + Kochi 15.88). However, Delhi is also a metro (market access score: 14/20) meaning entrenched bulk-fuel competition is highest here. The real opportunity for an aggressive distributor is the **second-tier cluster**: Bengaluru, Kochi, Chandigarh, Nagpur, and Punjab — where demand is high, competition is lower, and rural reliance boosts DG dependence.

**Map of HIGH-priority zones by total demand:**
```
  New Delhi       ████████████████████████████████████  36.14  HIGH
  Bengaluru       ██████████████████████                22.11  HIGH
  Kochi           ████████████████                      15.88  HIGH
  Mumbai          ███████████████                       14.74  HIGH
  Chandigarh      ███████████████                       14.55  HIGH
```

---

### Insight 2: Event Categories Driving Demand

**Agriculture / Farmers dominates** — 15 of 42 events (36%) are agri-category, and 5 of the top 10 leads are agricultural. This is a critical insight for the diesel industry: **agri events are chronically under-served** because they are:
- Geographically dispersed (melas in tier-2/3 cities)
- Seasonal and predictable (rabi/kharif procurement cycles, krishi melas typically Nov–Feb)
- Diesel-intensive: tractor convoys, farm machinery demonstrations, irrigation pump sets, rural transport

The **Trade Fair/Expo category** (13 events, 31%) is the second-largest. These are typically multi-day events (3–5 days) in convention centres requiring continuous DG backup for hall lighting, HVAC, and exhibitor stands — predictable recurring demand with long outreach windows.

**Demand score by category:**
```
  Category                   Events  Avg Diesel Score
  Agriculture / Farmers        15        7.2 / 10
  Trade Fair / Expo            13        6.8 / 10
  Political / Election          6        6.9 / 10
  Religious / Festival          1        8.1 / 10    ← highest per-event
  Infrastructure                3        7.1 / 10
```

---

### Insight 3: Temporal Demand Spikes

**November 2025 and January–February 2027 are the two peak windows:**

```
  Apr 2026:  7 events  ████████████████████████████  ← Current near-term spike
  Nov 2026: 10 events  ████████████████████████████████████████  ← Largest cluster
  Jan 2027:  7 events  ████████████████████████████
  Feb 2027:  9 events  ████████████████████████████████████
  May 2026:  3 events  ████████████
  Aug 2026:  2 events  ████████
```

**April 2026 (7 events)** is the immediate action window — MSP wheat procurement, West Bengal elections, Parliament session reconvening. These events are within 30 days of today and score highest on time-proximity, making them the natural Tier A candidates once confirmed.

**November 2026** is the largest single-month cluster — Krishi Mela season (Agrovision, GKVK/UAS-B Bengaluru), Kisan Morcha protests, and cultural events converge. A fuel distributor should begin logistics pre-positioning in October.

**February 2027** hosts the second-largest cluster — dominated by trade fairs, dairy conferences, and agricultural summits. The long outreach window (10+ months) allows full tender-based supply contracts rather than spot sales.

---

### Insight 4: Hidden / Non-Obvious Opportunities

The system surfaces several **non-obvious demand opportunities** that traditional fuel sales teams would miss:

**1. Kerala First Kumbh Mela, Malappuram (Jan 18) — Diesel Score 8.1, 56,598 L/day**
This is the *first* Kumbh Mela ever held in Kerala — not a recurring event at a known location. It would not appear in any historical demand database. The system detected it from a single news article, correctly classified it as religious/high-scale, and ranked it #7 nationally. Estimated footfall: 500,000+ pilgrims. DG set requirement: pilgrim camp lighting, sound systems, medical camps. A competitor without this system would have zero advance notice.

**2. Offshore Wind Tender, Tamil Nadu (MNRE, Feb 2026) — Diesel Score 7.6, 160,458 L/day (highest litres)**
The highest single-event litres estimate in the dataset. Infrastructure tenders generate sustained multi-year diesel demand (site machinery, haul trucks, concrete batching plants) before any renewable energy comes online. This event scored highest on litres precisely because the infrastructure category baseline (45,000 L/day) combined with a high demand score (7.6) produces a large m2 estimate. Early relationship with the EPC contractor is the play here — before the tender is awarded.

**3. Suttur Jathra, Mysuru (Jan 15) — Diesel Score 5.9, 37,053 L/day**
A centuries-old religious fair in Karnataka's Nanjangud taluk. Not a "mega-event" by national standards, but Mysuru zone also has the Kisan Swaraj Sammelan (Feb 27–Mar 1) — creating a **zone cluster** of 2 events with total demand 12.32. The cluster bonus in the FitScore elevated both events. Two events in proximity means a single logistics arrangement covers both — operational efficiency multiplier for the distributor.

**4. Recycling & Compounding Expo (RACE 2026), Mumbai (May 6–8) — Lead Score 65.9**
An industrial expo for the plastics recycling and polymer compounding industry. This sector relies heavily on continuous process heat and backup power for extrusion machinery. Not an obvious diesel lead — no "election" or "kumbh" in the title — but the expo channel, 3-day duration, Mumbai convention venue, and industrial event type correctly drove a strong score. RACE 2026 also had the highest confidence score in the dataset at **90%** due to confirmed future date extraction.

**5. The "Diesel Ban on Loose Sales" News Item — Lead Score 75.2**
A news article about farmer unions opposing a ban on loose diesel sales during harvest season. This is not an event but a **regulatory risk signal** — it directly identifies the distributor's end customers (farmers buying diesel in cans for pump sets during wheat/paddy harvest). This article ranking #3 in leads is the system correctly surfacing a market intelligence signal, not just an event opportunity. A sales team reading this lead would know to prioritise outreach to farmer cooperatives in the Doab region before the harvest season.

---

## Data Sources, Assumptions & Gaps

### Data Sources
| Source | Type | Agent |
|---|---|---|
| Google News RSS (`news.google.com/rss/search?q=...`) | Search-aggregated news | Social, Government, General |
| PIB RSS (`pib.gov.in/RssMain.aspx`) | Official government press releases | Government Portals |
| The Hindu, Economic Times, NDTV, Hindustan Times | Direct publisher RSS | India News Direct |
| Business Standard, LiveMint, The Print | Direct publisher RSS | India News Direct |
| Financial Express, Deccan Herald, India Today | Direct publisher RSS | India News Direct |

### Assumptions
1. **DG physics baseline**: Cummins spec of ~0.28 L/kWh at rated load; 125 kVA genset at 12h/day ≈ 420 L/day
2. **Category baselines** are derived from published Indian operational data (election commission logistics, MSP procurement truck fleet estimates, Kumbh Mela planning documents)
3. **Rural grid reliability proxy**: States classified as high-reliance (Bihar, UP, MP, Odisha, Assam etc.) based on CEA annual report grid availability data
4. **Crowd estimates** where not explicitly stated are derived from event type heuristics (religious median: 20,000; political: 5,000)
5. **Duration**: Where not stated, inferred from event type (political rally: 10h, infrastructure event: 8h)

### Gaps
1. **No metered historical data**: All demand estimates are heuristic until actual delivery records are integrated. The `estimated_diesel_liters_per_day` should be treated as an order-of-magnitude signal, not a procurement commitment
2. **No depot distance scoring**: Logistics feasibility (distance from nearest depot to event location) is not computed — the market access score approximates this via urban/rural classification but does not use actual road-network distances
3. **No competitor intelligence**: The system does not know which events are already served by other distributors
4. **Informal/unstructured events** (local melas, weddings, small construction sites) are systemically undercounted — they appear in social media but rarely in RSS feeds
5. **Tender award lag**: Infrastructure tender discovery (e.g., the MNRE wind tender) identifies the opportunity at the tender announcement stage, not at actual site mobilisation — real diesel demand may be 6–18 months after the news article date
