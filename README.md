# Event-Based Diesel Demand Intelligence (Multi-Agent System)

This project is a starter skeleton for an event-driven diesel demand intelligence platform.

## Objective

Detect upcoming diesel-intensive events, estimate demand potential, aggregate zone-level intelligence, and generate prioritized business leads through a modular multi-agent architecture.

## Current Status

This is a **basic scaffold** with:
- Agent interfaces and placeholders
- Orchestrator workflow skeleton
- Shared data models
- Input/output directory structure
- Minimal synthetic sample data

## Project Structure

```text
src/
  agents/
    base_agent.py
    discovery_agent.py
    enrichment_agent.py
    demand_estimation_agent.py
    zone_intelligence_agent.py
    lead_prioritization_agent.py
    orchestrator_agent.py
  core/
    models.py
  pipelines/
    run_pipeline.py
data/
  raw/
  processed/
  outputs/
main.py
```

## Run

```bash
python main.py
```

## Next Steps

1. Build `DiscoveryAgent` source connectors (news/tenders/events).
2. Implement enrichment heuristics and geo-tagging.
3. Add diesel demand scoring framework and confidence logic.
4. Implement zone aggregation and hotspot rules.
5. Build lead ranking strategy with reasoned recommendations.
