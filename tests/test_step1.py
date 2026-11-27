"""Executable acceptance tests for Step 1 v0.1. No fabricated hypothesis results."""

import copy
import json
from pathlib import Path

import pytest

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import read_jsonl, verify_run, write_world


@pytest.fixture
def config():
    return ScenarioConfig.load(Path(__file__).parents[1] / "configs" / "step1_smoke.yaml")


@pytest.fixture
def world(config):
    return generate_world(config)


def test_station_count_hierarchy_and_unique_ids(config, world):
    assert len(world.truth) == config.raw["stations"]["count"]
    ids = [rec["station_id"] for rec in world.truth]
    assert len(ids) == len(set(ids))
    assert len({rec["region_id"] for rec in world.truth}) == config.raw["stations"]["regions"]
    assert all(rec["polling_center_id"] for rec in world.truth)


def test_all_truth_records_satisfy_electoral_constraints(world):
    for r in world.truth:
        assert 0 <= r["ballots_cast"] <= r["registered_voters"]
        assert r["ballots_cast"] == r["valid_votes"] + r["invalid_ballots"]
        assert sum(r["candidate_votes"].values()) == r["valid_votes"]
        assert all(x >= 0 for x in r["candidate_votes"].values())


def test_reproducibility(config, world):
    assert generate_world(config) == world


def test_changing_error_rate_does_not_change_authentic_results(config, world):
    raw = copy.deepcopy(config.raw)
    raw["reporting"]["ordinary_error_probability"] = 0.95
    changed = generate_world(ScenarioConfig(raw))
    assert changed.truth == world.truth


def test_report_label_integrity(world):
    truth_lookup = {r["station_id"]: r["candidate_votes"] for r in world.truth}
    delivered = {e["payload"]["report_id"]: e["payload"] for e in world.events if e["type"] == "REPORT_DELIVERED"}
    assert len(delivered) == len(world.hidden_labels)
    for label in world.hidden_labels:
        report = delivered[label["report_id"]]
        correct = report["claimed_candidate_votes"] == truth_lookup[label["station_id"]]
        assert label["matches_authentic_vector"] == correct
        if label["is_manipulated"]:
            assert not correct
            assert label["generation_mechanism"] == "INTENTIONAL_VECTOR_REPLACEMENT"


def test_manipulated_vectors_are_arithmetically_plausible_when_votes_positive(world):
    true_by_id = {r["station_id"]: r for r in world.truth}
    events = {e["payload"]["report_id"]: e["payload"] for e in world.events if e["type"] == "REPORT_DELIVERED"}
    for label in world.hidden_labels:
        if label["is_manipulated"] and true_by_id[label["station_id"]]["valid_votes"] > 0:
            rep = events[label["report_id"]]
            assert sum(rep["claimed_candidate_votes"].values()) == rep["claimed_valid_votes"]


def test_observable_events_never_include_privileged_labels(world):
    text = json.dumps(world.events)
    for forbidden in ["is_manipulated", "true_origin_group", "matches_authentic_vector", "generation_mechanism", "authentic_vector"]:
        assert forbidden not in text


def test_replay_no_future_reports_or_evidence(world):
    for station in world.public_stations:
        state = replay(world.events, station["station_id"], cutoff_minute=0)
        assert state["reports"] == []
        assert state["evidence"] == []
        assert state["disclosed_provenance"] == []


def test_replay_idempotent_redelivery(config):
    raw = copy.deepcopy(config.raw)
    raw["network"]["duplicate_delivery_probability"] = 1.0
    cfg = ScenarioConfig(raw)
    generated = generate_world(cfg)
    for station in generated.public_stations:
        state = replay(generated.events, station["station_id"], cutoff_minute=10000)
        reports_delivered = [e for e in generated.events if e["station_id"] == station["station_id"] and e["type"] == "REPORT_DELIVERED"]
        assert len(state["reports"]) == len(reports_delivered)
    assert any(e["type"] == "REPORT_REDELIVERED" for e in generated.events)


def test_evidence_and_disclosure_only_after_visibility_time(world):
    for e in world.events:
        if e["type"] not in {"EVIDENCE_DELIVERED", "ORIGIN_DISCLOSED"}:
            continue
        before = replay(world.events, e["station_id"], cutoff_minute=e["visible_minute"] - 1)
        after = replay(world.events, e["station_id"], cutoff_minute=e["visible_minute"])
        if e["type"] == "EVIDENCE_DELIVERED":
            assert e["payload"] not in before["evidence"]
            assert e["payload"] in after["evidence"]
        else:
            assert e["payload"] not in before["disclosed_provenance"]
            assert e["payload"] in after["disclosed_provenance"]


def test_future_label_injection_rejected(world):
    events = copy.deepcopy(world.events)
    index = next(i for i, e in enumerate(events) if e["type"] == "REPORT_DELIVERED")
    events[index]["payload"]["is_manipulated"] = True
    with pytest.raises(ValueError, match="Unexpected payload"):
        replay(events, events[index]["station_id"], cutoff_minute=10000)


def test_unsorted_event_stream_rejected(world):
    events = copy.deepcopy(world.events)
    events[0], events[1] = events[1], events[0]
    with pytest.raises(ValueError, match="strictly time"):
        replay(events, world.public_stations[0]["station_id"], cutoff_minute=10000)


def test_file_export_integrity_and_manifest(config, world, tmp_path):
    run = tmp_path / "run1"
    manifest = write_world(world, config, run)
    assert manifest["counts"]["stations"] == config.raw["stations"]["count"]
    assert verify_run(run)["result"] == "PASS"
    events = read_jsonl(run / "public" / "events.jsonl")
    assert events == world.events
    assert (run / "restricted" / "hidden_labels.json").exists()
    assert (run / "restricted" / "ground_truth.json").exists()
    assert "is_manipulated" not in (run / "public" / "events.jsonl").read_text(encoding="utf-8")


def test_export_repeat_has_identical_hashes(config, world, tmp_path):
    run1 = write_world(world, config, tmp_path / "run1")
    run2 = write_world(generate_world(config), config, tmp_path / "run2")
    assert run1 == run2


def test_modified_export_checksum_fails(config, world, tmp_path):
    output = tmp_path / "run"
    write_world(world, config, output)
    (output / "public" / "contest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        verify_run(output)


def test_refuses_to_overwrite_existing_run(config, world, tmp_path):
    output = tmp_path / "run"
    write_world(world, config, output)
    with pytest.raises(FileExistsError):
        write_world(world, config, output)


def test_invalid_manifest_rejected(config):
    raw = copy.deepcopy(config.raw)
    raw["stations"]["count"] = -1
    with pytest.raises(ValueError):
        ScenarioConfig._validate(raw)
