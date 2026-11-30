"""Public-only consensus snapshot interface; no default probabilistic model."""
from pathlib import Path
from typing import Any
from hci_dec.consensus.runner import load_public_context
from .contracts import build_hybrid_input
from .consensus import VERSION, decide_hybrid_consensus


def inspect_consensus_snapshot(public_dir: str | Path, station_id: str, cutoff_minute: int) -> dict[str, Any]:
    context = load_public_context(public_dir, station_id, cutoff_minute)
    return decide_hybrid_consensus(build_hybrid_input(context, model_version=VERSION))
