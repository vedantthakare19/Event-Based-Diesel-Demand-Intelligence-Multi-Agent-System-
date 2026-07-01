"""Load raw event candidates from JSON (e.g. saved discovery export)."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import List

from src.core.models import EventCandidate


def load_event_candidates_from_json(path: Path) -> List[EventCandidate]:
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"Expected JSON array in {path}, got {type(data).__name__}")

    out: List[EventCandidate] = []
    for i, row in enumerate(data):
        if not isinstance(row, dict):
            raise ValueError(f"Item {i} in {path} is not an object")
        raw_date = row.get("event_date")
        if isinstance(raw_date, str):
            event_date = date.fromisoformat(raw_date[:10])
        else:
            raise ValueError(f"Item {i} missing string event_date")
        meta = row.get("metadata")
        if meta is not None and not isinstance(meta, dict):
            raise ValueError(f"Item {i} metadata must be an object")
        out.append(
            EventCandidate(
                event_name=str(row.get("event_name") or "").strip() or f"event_{i}",
                event_date=event_date,
                location_text=str(row.get("location_text") or "").strip(),
                event_type=str(row.get("event_type") or "general").strip(),
                source=str(row.get("source") or "discovery_json_file").strip(),
                metadata=dict(meta or {}),
            )
        )
    return out
