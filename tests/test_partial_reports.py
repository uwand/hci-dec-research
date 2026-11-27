"""Step 1.2.1: incomplete-report contracts, leak prevention, and v0.1 regression."""

import copy
import hashlib
from pathlib import Path

import pytest

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.report_schema import (
    candidate_vector_match,
    missing_observation_fields,
    validate_report_payload,
)
from hci_dec.simulation.stores import _jsonl_bytes, verify_run, write_world


ROOT = Path(__file__).parents[1]
SUMMARY = ("claimed_valid_votes", "claimed_invalid_ballots", "claimed_ballots_cast")


def partial_config():
    return ScenarioConfig.load(ROOT / "configs" / "step1_partial.yaml")


def v01_config():
    return ScenarioConfig.load(ROOT / "configs" / "step1_smoke.yaml")


def reports(world):
    return [e["payload"] for e in world.events if e["type"] == "REPORT_DELIVERED"]


def observed_missing(report, candidates):
    return missing_observation_fields(report["claimed_candidate_votes"], {k: report[k] for k in SUMMARY}, candidates)


def test_v01_event_stream_is_byte_identical():
    # Regression contract based on the known, published v0.1 seed and settings.
    world = generate_world(v01_config())
    assert hashlib.sha256(_jsonl_bytes(world.events)).hexdigest() == (
        "bb7780d6176706c9f028e031107adf043579c5f7f3f5bef35b6d8be40653d07c"
    )
    assert all(len(r["claimed_candidate_votes"]) == 3 for r in reports(world))
    assert all(all(r[k] is not None for k in SUMMARY) for r in reports(world))
    assert all("is_partial_observation" not in label for label in world.hidden_labels)


def test_partial_config_is_explicit_and_strict():
    raw = copy.deepcopy(partial_config().raw)
    assert raw["schema_version"] == "0.2"
    del raw["reporting"]["candidate_omission_probability"]
    with pytest.raises(ValueError, match="reporting"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("bad", [-0.1, 1.1, True, "0.3", None])
def test_partial_probabilities_reject_invalid_values(bad):
    raw = copy.deepcopy(partial_config().raw)
    raw["reporting"]["partial_report_probability"] = bad
    with pytest.raises(ValueError, match="probability"):
        ScenarioConfig._validate(raw)


def test_positive_partial_selection_requires_omission_mechanism():
    raw = copy.deepcopy(partial_config().raw)
    raw["reporting"]["candidate_omission_probability"] = 0.0
    raw["reporting"]["summary_omission_probability"] = 0.0
    with pytest.raises(ValueError, match="positive omission"):
        ScenarioConfig._validate(raw)


def test_partial_reports_have_sparse_vectors_and_nullable_aggregates():
    config = partial_config()
    world = generate_world(config)
    observed = reports(world)
    assert len(observed) == 53
    assert all(observed_missing(r, config.candidates) for r in observed)
    assert any(len(r["claimed_candidate_votes"]) < 3 for r in observed)
    assert any(r[k] is None for r in observed for k in SUMMARY)
    for r in observed:
        validate_report_payload(r, config.candidates)
        assert 1 <= len(r["claimed_candidate_votes"]) <= len(config.candidates)
        assert all(v is not None and type(v) is int for v in r["claimed_candidate_votes"].values())
        assert all(r[k] is None or type(r[k]) is int for k in SUMMARY)


def test_partial_observation_has_independent_label_and_tristate_matching():
    config = partial_config()
    world = generate_world(config)
    observed = {r["report_id"]: r for r in reports(world)}
    for label in world.hidden_labels:
        report = observed[label["report_id"]]
        missing = observed_missing(report, config.candidates)
        assert label["is_partial_observation"] is True
        assert label["omitted_observation_fields"] == missing
        if len(report["claimed_candidate_votes"]) < len(config.candidates):
            assert label["matches_authentic_vector"] is not True
    # Missing values never turn into a false positive label for intentional manipulation.
    assert any(not x["is_manipulated"] and x["is_partial_observation"] for x in world.hidden_labels)
    assert any(x["matches_authentic_vector"] is None for x in world.hidden_labels)


def test_match_is_trivalent_and_zero_is_an_observed_value():
    names = ("A", "B", "C")
    truth = (0, 20, 30)
    assert candidate_vector_match({"A": 0, "C": 30}, truth, names) is None
    assert candidate_vector_match({"A": 1}, truth, names) is False
    assert candidate_vector_match({"A": 0, "B": 20, "C": 30}, truth, names) is True
    assert candidate_vector_match({"A": 0, "B": 19, "C": 30}, truth, names) is False
    assert "candidate:B" in missing_observation_fields(
        {"A": 0, "C": 30}, {k: 0 for k in SUMMARY}, names
    )
    assert "candidate:A" not in missing_observation_fields(
        {"A": 0, "C": 30}, {k: 0 for k in SUMMARY}, names
    )


def test_missing_aggregate_does_not_masquerade_as_zero():
    world = generate_world(partial_config())
    item = next(r for r in reports(world) if any(r[k] is None for k in SUMMARY))
    assert any(item[k] is None for k in SUMMARY)
    assert any(v is None for v in item.values())
    assert any(k not in item["claimed_candidate_votes"] for k in partial_config().candidates) or (
        any(item[k] is None for k in SUMMARY)
    )


@pytest.mark.parametrize("bad", [None, -1, 1.5, True, "0"])
def test_replay_rejects_invalid_candidate_values(bad):
    world = generate_world(partial_config())
    events = copy.deepcopy(world.events)
    event = next(e for e in events if e["type"] == "REPORT_DELIVERED")
    candidate = next(iter(event["payload"]["claimed_candidate_votes"]))
    event["payload"]["claimed_candidate_votes"][candidate] = bad
    with pytest.raises(ValueError, match="Observed candidate counts"):
        replay(events, station_id=event["station_id"], cutoff_minute=1000)


def test_replay_rejects_invalid_missing_aggregate_encoding():
    world = generate_world(partial_config())
    events = copy.deepcopy(world.events)
    event = next(e for e in events if e["type"] == "REPORT_DELIVERED")
    event["payload"]["claimed_valid_votes"] = "UNKNOWN"
    with pytest.raises(ValueError, match="claimed_valid_votes"):
        replay(events, station_id=event["station_id"], cutoff_minute=1000)


def test_unknown_candidate_rejected_with_public_contest_schema():
    report = copy.deepcopy(reports(generate_world(partial_config()))[0])
    report["claimed_candidate_votes"]["NOT_A_CANDIDATE"] = 10
    with pytest.raises(ValueError, match="unknown candidate"):
        validate_report_payload(report, partial_config().candidates)


def test_replay_preserves_unreported_fields_without_backfill():
    world = generate_world(partial_config())
    first = next(e for e in world.events if e["type"] == "REPORT_DELIVERED")
    before = replay(world.events, first["station_id"], first["visible_minute"] - 1)
    after = replay(world.events, first["station_id"], first["visible_minute"])
    rid = first["payload"]["report_id"]
    assert rid not in {r["report_id"] for r in before["reports"]}
    report = next(r for r in after["reports"] if r["report_id"] == rid)
    assert report == first["payload"]
    assert observed_missing(report, partial_config().candidates)


def test_generator_has_independent_missingness_random_stream():
    config = partial_config()
    world = generate_world(config)
    raw = copy.deepcopy(config.raw)
    raw["reporting"]["partial_report_probability"] = 0
    full = generate_world(ScenarioConfig(raw))
    assert world.truth == full.truth
    assert [r["report_id"] for r in reports(world)] == [r["report_id"] for r in reports(full)]
    for partial, original in zip(reports(world), reports(full)):
        assert all(original["claimed_candidate_votes"][c] == n for c, n in partial["claimed_candidate_votes"].items())
    assert [x["is_manipulated"] for x in world.hidden_labels] == [x["is_manipulated"] for x in full.hidden_labels]


def test_always_omit_candidate_but_retain_at_least_one():
    raw = copy.deepcopy(partial_config().raw)
    raw["reporting"].update({
        "partial_report_probability": 1.0,
        "candidate_omission_probability": 1.0,
        "summary_omission_probability": 0.0,
    })
    world = generate_world(ScenarioConfig(raw))
    assert all(len(r["claimed_candidate_votes"]) == 1 for r in reports(world))


def test_summary_only_omission_can_preserve_candidate_vector():
    raw = copy.deepcopy(partial_config().raw)
    raw["reporting"].update({
        "partial_report_probability": 1.0,
        "candidate_omission_probability": 0.0,
        "summary_omission_probability": 1.0,
    })
    world = generate_world(ScenarioConfig(raw))
    assert all(len(r["claimed_candidate_votes"]) == 3 for r in reports(world))
    assert all(all(r[k] is None for k in SUMMARY) for r in reports(world))
    assert all(label["is_partial_observation"] for label in world.hidden_labels)
    assert all(label["matches_authentic_vector"] is not None for label in world.hidden_labels)


def test_partial_run_can_be_validated_without_leaking_truth(tmp_path):
    cfg = partial_config()
    world = generate_world(cfg)
    run_dir = tmp_path / "partial-run"
    write_world(world, cfg, run_dir)
    assert verify_run(run_dir) == {
        "result": "PASS", "stations": 12, "reports": 53, "verified_files": 6
    }
    public_text = (run_dir / "public" / "events.jsonl").read_text(encoding="utf-8")
    for private_key in ("is_manipulated", "matches_authentic_vector", "is_partial_observation",
                        "omitted_observation_fields", "true_origin_group"):
        assert private_key not in public_text
    second = tmp_path / "partial-run-2"
    write_world(generate_world(cfg), cfg, second)
    assert (run_dir / "public" / "events.jsonl").read_bytes() == (second / "public" / "events.jsonl").read_bytes()
