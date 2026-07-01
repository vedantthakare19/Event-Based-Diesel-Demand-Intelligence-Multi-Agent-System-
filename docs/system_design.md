# System Design — Event-Based Diesel Demand Intelligence

## 1. Architecture Overview

The system is a **sequential multi-agent pipeline** where each agent produces
structured output consumed by the next. An Orchestrator coordinates execution,
handles dependency ordering, and resolves data gaps.

```
┌─────────────────────────────────────────────────────────────────┐
│                       OrchestratorAgent                         │
│  Coordinates workflow, passes state between agents, logs timing │
└───────────────────────────┬─────────────────────────────────────┘
                            │
          ┌─────────────────▼──────────────────┐
          │         DiscoveryAgent             │
          │  Sources: Social · Gov · General   │
          │  Output: List[EventCandidate]       │
          └─────────────────┬──────────────────┘
                            │
          ┌─────────────────▼──────────────────┐
          │         EnrichmentAgent            │
          │  Geocoding · Category · Scale      │
          │  Output: List[EnrichedEvent]        │
          └─────────────────┬──────────────────┘
                            │
          ┌─────────────────▼──────────────────┐
          │      DemandEstimationAgent         │
          │  5-factor scoring · Confidence     │
          │  Output: List[DemandEstimate]       │
          └──────────┬──────────────┬──────────┘
                     │              │
        ┌────────────▼────┐   ┌─────▼────────────────┐
        │ ZoneIntelligence│   │  LeadPrioritization  │
        │     Agent       │   │      Agent           │
        │ Zone clusters   │   │ Tier A/B/C leads     │
        │ Hotspot detect  │◄──┤ Fit + Opportunity    │
        └─────────────────┘   └──────────────────────┘
                     │              │
                     └──────┬───────┘
                            ▼
                  data/outputs/ (6 JSON files)
```

### Data Flow

| Step | Agent | Input | Output |
|------|-------|-------|--------|
| 1 | DiscoveryAgent | RSS feeds, Google News, PIB | `List[EventCandidate]` |
| 2 | EnrichmentAgent | `List[EventCandidate]` | `List[EnrichedEvent]` |
| 3 | DemandEstimationAgent | `List[EnrichedEvent]` | `List[DemandEstimate]` |
| 4 | ZoneIntelligenceAgent | `{enriched, estimates}` | `List[ZoneIntelligence]` |
| 5 | LeadPrioritizationAgent | `{events, estimates, zones}` | `List[Lead]` (ranked) |

---

## 2. Agent Descriptions

### 2.1 DiscoveryAgent
Coordinates three source sub-agents querying different data channels:

- **SocialEventsSourceAgent** — Google News RSS for political rallies, protests, weddings
- **GovernmentPortalsSourceAgent** — PIB official RSS + Google News tender queries
- **GeneralEventsSourceAgent** — Expos, fairs, festivals, agri summits

After collection the agent:
1. Deduplicates on `(title, date, location)` key; merges multi-source metadata
2. Scores relevance by keyword match and event type
3. Applies India-relevance filter (geo-terms, .gov.in domains)
4. Strips foreign-venue titles (67 countries / US states blocked)
5. Removes government press releases / admin notices (parliamentary questions, award
   ceremonies, policy notifications, Hindi PIB non-events)
6. Filters to upcoming window (0–12 months by default)

**Bot-detection strategies implemented:**
- Rotating User-Agent strings (Chrome/Safari/Linux variants)
- Polite per-query sleep with random jitter between requests
- Configurable timeouts and graceful timeout handling
- Parallel ThreadPoolExecutor for RSS queries (fast mode: 8 workers)
- Prefers public RSS/Atom feeds over raw HTML scraping
- Respects robots.txt via feed-first strategy (no JS-heavy page scraping)

### 2.2 EnrichmentAgent
Adds geographic and contextual structure to raw events.

- **Geocoding**: 67-city + 32-state static dictionary → `(lat, lon)` + precision level (`city | state | unknown`)
- **Categorization**: Keyword → 8 primary categories (political, agricultural, infrastructure, religious, trade, power, disaster, social) + subcategory tags
- **Scale estimation**: crowd band, point estimate, infrastructure scale (0–10), duration hours, composite scale (0–100)

### 2.3 DemandEstimationAgent
Computes diesel demand using a weighted 5-factor model:

```
raw_index = 0.30·P + 0.25·C + 0.20·D + 0.15·I + 0.10·R
diesel_score (0–10) = 10 × min(1, raw_index / 0.8)
```

| Factor | Symbol | Description |
|--------|--------|-------------|
| Power Intensity | P | Event-type baseline + generator keywords |
| Crowd | C | Attendance estimate mapped to 0–10 |
| Duration | D | Days (single-day=2.0, 14+ days=10.0) |
| Infrastructure | I | Highway/construction scale proxy |
| Regional Reliance | R | Metro=5.0; rural high-DG states (Bihar, UP, etc.)=8.5 |

Litres/day = average of category-baseline prior (e.g., religious=50,000 L/day) and score×1,000 multiplier.

Confidence = average of: source reliability, data completeness, source corroboration, temporal proximity.

### 2.4 ZoneIntelligenceAgent
Aggregates event-level demand into geographic zones (city/state level).

- Groups paired `(EnrichedEvent, DemandEstimate)` by `location_text`
- Sums actual diesel demand scores per zone (not a placeholder count)
- Priority classification:
  - **HIGH**: total demand ≥ 30 pts OR average ≥ 7.0/10
  - **LOW**: single-event zone with total < 10 pts
  - **MEDIUM**: all others
- Generates key_insight: dominant event category, top opportunity, avg confidence
- Sorts zones by total demand score descending

### 2.5 LeadPrioritizationAgent
Converts intelligence into ranked business leads.

```
LeadScore = 0.6 × FitScore + 0.4 × OpportunityScore
```

**FitScore (0–100):**

| Component | Max | Notes |
|-----------|-----|-------|
| Event demand | 40 | diesel_score × 4 |
| Zone priority | 30 | HIGH=25 + bonuses; capped at 30 |
| Zone cluster bonus | 8 | ≥10 events=8, ≥5=5, ≥3=3 pts |
| Strategic category | 18 | infra=18, religious=16, agri=15, political=14 |

**OpportunityScore (0–100):**

| Component | Max | Notes |
|-----------|-----|-------|
| Time proximity | 35 | ≤30 days=35, ≤90=25, ≤180=15 |
| Confidence | 25 | ≥95%=25, ≥90%=20, ≥80%=15 |
| Risk adjustment | 20 | −5 snow/avalanche, −4 lockdown, −3 regulatory |
| Recurrence | 18 | Annual festivals=18, agri/religious=14, political=12 |

**Tiers:**

| Tier | Score | Action |
|------|-------|--------|
| A — Hot | ≥ 80 | Immediate outreach within 48 h; assign account owner |
| B — Warm | 60–79 | Schedule qualification call; prepare tiered quote |
| C — Watch | < 60 | Monitor; re-score when inside 90 days |

### 2.6 OrchestratorAgent
- Instantiates all 5 agents at startup
- Supports two discovery modes: live RSS scraping or file-based cache
- Passes typed outputs as inputs to the next stage
- Instruments each stage with timing logs
- Exports 6 JSON files on completion

---

## 3. Agent Interaction Model

### Communication pattern
Agents communicate **synchronously via direct Python method calls** — each `agent.run(payload)` returns before the next agent starts. This is intentional: each stage requires the full prior stage output before it can begin.

```
Orchestrator
  │
  ├─► DiscoveryAgent.run({})         → raw_events
  ├─► EnrichmentAgent.run(raw_events) → enriched_events
  ├─► DemandAgent.run(enriched_events) → demand_estimates
  ├─► ZoneAgent.run({enriched, estimates}) → zone_intelligence
  └─► LeadAgent.run({events, estimates, zones}) → ranked_leads
```

### Sync vs async design

| Concern | Current (sync) | Future (async) |
|---------|---------------|----------------|
| Agent-to-agent | Direct method call | Async task queue (Celery/RabbitMQ) |
| Discovery source fetching | ThreadPoolExecutor (parallel RSS) | aiohttp event loop |
| Pipeline scheduling | CLI / manual trigger | Cron scheduler or event webhook |
| Output persistence | JSON files on disk | PostgreSQL + REST API |

Within DiscoveryAgent, RSS fetches already run in parallel via `ThreadPoolExecutor` (configurable `parallel_rss_workers`). The outer pipeline is sequential because downstream agents depend on complete prior stage data.

---

## 4. Scalability Plan

### Handling 10× data volume

| Bottleneck | Current limit | 10× fix |
|-----------|---------------|---------|
| RSS fetching | ~120 queries | Increase `parallel_rss_workers`; add more query templates |
| Geocoding | Static 67-city dict | Replace with Nominatim / Google Maps API |
| Demand scoring | Pure Python O(n) | Already linear; vectorise with pandas for speed |
| Zone aggregation | In-memory dict O(n) | Already linear; move to DB GROUP BY for persistence |
| JSON I/O | Disk files | Write to PostgreSQL / DynamoDB |
| Deduplication | In-memory dict | Add Redis cache with event fingerprint hash |

### Real-time vs batch

- **Current mode**: Batch — run once, export JSON
- **Near-real-time path**: Webhook trigger on new RSS item → score incrementally → push to live dashboard
- **Incremental re-scoring**: Events in DB re-scored as dates approach (confidence and time-proximity components change automatically)
- **Horizontal scaling**: Split discovery by source type across separate workers; merge results in Orchestrator

---

## 5. Failure Handling

| Failure type | Strategy |
|-------------|----------|
| RSS feed unreachable | `try/except` in `retrieval_utils`; source skipped; fallback seed data returned if all sources fail |
| Missing geolocation | `geocode_precision = "unknown"`; lat/lon = None; confidence completeness component penalised |
| Missing crowd data | Event-type default applied in `score_crowd_0_10` (e.g., religious → 7.0) |
| Missing event date | Publication date used as proxy; marked `event_date_source = "publication_proxy"` |
| Conflicting signals | Multi-source events: source-weighted reliability in confidence; .gov.in sources win |
| Incomplete enrichment | Demand agent applies per-factor fallback defaults; confidence lowered accordingly |
| Zone with no estimates | ZoneIntelligenceAgent falls back to 5.0 default score per event |
| Partial discovery run | Pipeline continues with events from available sources; gaps noted in metadata |

---

## 6. India-Specific Constraints

| Constraint | Implementation |
|-----------|----------------|
| Rural vs urban diesel dependency | Regional Reliance factor R: rural states (Bihar, UP, Odisha) = 8.5; metros = 5.0 |
| State-level infrastructure variation | Infrastructure factor I uses state-level event-type mapping |
| Logistics feasibility | Tier C leads flagged as "monitor" — not immediate commit — allowing depot-distance review |
| Informal / unstructured events | Low-data events get reduced confidence; still scored with type-based fallback defaults |
| Tender-based demand | Government portal source targets tender queries; tagged `infrastructure` with high I score |
| Organic / seasonal demand | Agricultural events get seasonal recurrence bonus (rabi/kharif cycles); MSP procurement detected |

---

## 7. Data Sources, Assumptions & Gaps

### Sources
| Source | Type | Channel |
|--------|------|---------|
| PIB (pib.gov.in) | Official RSS | Government announcements, infrastructure |
| Google News RSS | Aggregated news | Tenders, rallies, festivals, expos |
| Social/General Google News queries | RSS | Farmer protests, weddings, agri summits |

### Key assumptions
- Diesel price and depot logistics are not modelled (business layer, out of scope)
- Crowd size where unstated is inferred from event type (religious → 7.0/10)
- Duration where unstated defaults to 8 h (single-day event)
- Historical analogs are simulated: Kumbh/Rath Yatra events get ×1.04 raw_index boost
- Litres/day figures are estimates for prioritisation, not metered actuals

### Gaps
- No real-time social media scraping (Twitter/X API requires paid access)
- No historical metered diesel consumption data for scoring calibration
- Proxy/IP rotation not implemented (relies on polite sleep + UA rotation)
- Headless browser not used (relies on RSS; direct HTML not scraped)
- Geolocation relies on static dictionary; uncommon district names may resolve to state-level only
