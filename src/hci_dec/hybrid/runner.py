"""Contract-only bridge from exactly the same public data used by B0--B3."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hci_dec.consensus.runner import load_public_context
from .contracts import MODEL_VERSION, STAGES, build_hybrid_input


def inspect_hybrid_snapshot(public_dir: str | Path, station_id: str, cutoff_minute: int,
                            *, model_version: str = MODEL_VERSION) -> dict[str, Any]:
    context = load_public_context(public_dir, station_id, cutoff_minute)
    state = build_hybrid_input(context, model_version=model_version)
    return {
        **state.to_summary(),
        "execution_status": "CONTRACTS_ONLY",
        "assessment_status": "NOT_EXECUTED",
        "decision_status": "NOT_EXECUTED",
        "information_boundary": "PUBLIC_STATION_CONTEST_AND_TIME_VISIBLE_EVENTS_ONLY",
        "stages": [stage.to_dict() for stage in STAGES],
        "scientific_scope": "Architecture verification only; no H1-H5 performance or trained hybrid inference",
    }
