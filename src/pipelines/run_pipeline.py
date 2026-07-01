import logging
import os
from pathlib import Path

from src.agents.orchestrator_agent import OrchestratorAgent
from src.core.models import PipelineState
from src.pipelines.json_export import write_pipeline_json_outputs

_log = logging.getLogger(__name__)


def run_pipeline(
    *,
    export_outputs: bool = True,
    output_dir: str | None = None,
    discovery_events_file: str | None = None,
    fast_discovery: bool | None = None,
    parallel_rss_workers: int | None = None,
) -> PipelineState:
    orchestrator = OrchestratorAgent()
    pl: dict = {}
    if discovery_events_file:
        pl["discovery_events_file"] = discovery_events_file
    else:
        if fast_discovery is None:
            fast_discovery = os.environ.get("PIPELINE_FAST_DISCOVERY", "").strip().lower() in (
                "1",
                "true",
                "yes",
            )
        if fast_discovery:
            pl["fast_discovery"] = True
        if parallel_rss_workers is not None:
            pl["parallel_rss_workers"] = int(parallel_rss_workers)
    state = orchestrator.run(pl)

    if export_outputs:
        out = Path(output_dir) if output_dir else Path("data/outputs")
        _log.info("Writing JSON exports to %s", out.resolve())
        paths = write_pipeline_json_outputs(state, out)
        _log.info("Wrote %d output files", len(paths))

    return state
