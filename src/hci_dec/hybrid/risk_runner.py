"""Public-only Step 3.3 risk screening CLI interface."""
from __future__ import annotations
from pathlib import Path
from typing import Any
from hci_dec.consensus.runner import load_public_context
from .contracts import build_hybrid_input
from .risk import ScreeningRule, screen_report_risk


def inspect_risk_snapshot(
    public_dir: str | Path, station_id: str, cutoff_minute: int,
    *, rule: ScreeningRule | None = None,
) -> dict[str, Any]:
    context = load_public_context(public_dir, station_id, cutoff_minute)
    state = build_hybrid_input(context, model_version="risk-screen-0.1")
    return screen_report_risk(state, rule=rule).to_dict()
