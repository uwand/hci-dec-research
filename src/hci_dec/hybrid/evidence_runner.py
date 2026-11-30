"""Public-only Step 3.2 inspection, without any restricted-store reads."""

from pathlib import Path
from typing import Any

from hci_dec.consensus.runner import load_public_context
from .contracts import build_hybrid_input
from .evidence import FuzzyQualityRule, assess_evidence_and_provenance


def inspect_evidence_snapshot(
    public_dir: str | Path, station_id: str, cutoff_minute: int,
    *, rule: FuzzyQualityRule | None = None,
) -> dict[str, Any]:
    context = load_public_context(public_dir, station_id, cutoff_minute)
    return assess_evidence_and_provenance(build_hybrid_input(context, model_version="evidence-0.1"), rule=rule).to_dict()
