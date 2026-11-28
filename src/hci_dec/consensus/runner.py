"""Load public artifacts, replay a cutoff and call an observable-only method.

No path to restricted/ is constructed or opened by this module.
"""

import json
from pathlib import Path

from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.stores import read_jsonl
from .contracts import build_consensus_context, ConsensusContext


def load_public_context(public_dir: str | Path, station_id: str, cutoff_minute: int) -> ConsensusContext:
    root = Path(public_dir)
    contest = json.loads((root / "contest.json").read_text(encoding="utf-8"))
    stations = json.loads((root / "stations.json").read_text(encoding="utf-8"))
    if not isinstance(stations, list):
        raise ValueError("Public stations file must contain a list")
    matches = [station for station in stations if isinstance(station, dict) and station.get("station_id") == station_id]
    if len(matches) != 1:
        raise ValueError("Requested station not uniquely present in public station metadata")
    events = read_jsonl(root / "events.jsonl")
    snapshot = replay(events, station_id, cutoff_minute)
    return build_consensus_context(public_contest=contest, public_station=matches[0], observable_snapshot=snapshot)
