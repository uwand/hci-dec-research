"""Orchestrate independent pseudorandom streams and generation phases."""

import numpy as np

from .config import ScenarioConfig
from .event_emulator import make_events
from .models import GeneratedWorld
from .observer_generator import make_observations
from .world_generator import make_truth, serialize_truth

# Stable stream IDs: adding a new stream does not alter existing ones.
STREAM_TAGS = {
    "truth": 101,
    "contributors": 202,
    "ordinary_errors": 303,
    "manipulation": 404,
    "origins": 505,
    "evidence": 606,
    "network": 707,
    "partial_reporting": 808,
    "diverse_errors": 909,
    "document_sources": 1010,
    "coordination": 1111,
    "corrections": 1212,
}


def generate_world(config: ScenarioConfig) -> GeneratedWorld:
    streams = {
        name: np.random.Generator(np.random.PCG64(np.random.SeedSequence([config.seed, tag])))
        for name, tag in STREAM_TAGS.items()
    }
    truth, public_stations = make_truth(config, streams["truth"])
    reports, evidence, hidden_labels, groups = make_observations(config, truth, streams)
    if config.raw["schema_version"] in ("0.5", "0.6"):
        from .coordinated_manipulations import apply_coordinated_manipulations
        # Group-level intentional interventions occur before events are delivered.
        # Both generation mechanisms and their target vectors stay in sealed labels.
        reports, hidden_labels = apply_coordinated_manipulations(
            config, truth, reports, hidden_labels, streams["coordination"]
        )
    events = make_events(config, reports, evidence, groups, streams["network"])
    if config.raw["schema_version"] == "0.6":
        from .report_corrections import apply_report_corrections
        events, hidden_labels = apply_report_corrections(
            config, truth, reports, hidden_labels, events, streams["corrections"]
        )
    return GeneratedWorld(
        scenario_id=config.raw["scenario_id"], seed=config.seed,
        public_contest=config.raw["contest"], public_stations=public_stations,
        events=events, truth=serialize_truth(truth, config.candidates),
        hidden_labels=hidden_labels,
    )
