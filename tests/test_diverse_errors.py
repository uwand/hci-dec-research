"""Step 1.2.2: ordinary-error diversity, sealed labels, and legacy regression."""

import copy
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.diverse_errors import ERROR_FAMILIES, apply_ordinary_error
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.report_schema import complete_report_match
from hci_dec.simulation.stores import _jsonl_bytes, verify_run, write_world

ROOT = Path(__file__).parents[1]


def config():
    return ScenarioConfig.load(ROOT / "configs" / "step1_diverse_errors.yaml")


def changed(**updates):
    raw = copy.deepcopy(config().raw)
    raw["reporting"].update(updates)
    ScenarioConfig._validate(raw)
    return ScenarioConfig(raw)


def only_mode(mode, *, partial_probability=0):
    return changed(
        ordinary_error_type_weights={m: float(m == mode) for m in ERROR_FAMILIES},
        partial_report_probability=partial_probability,
    )


def delivered(world):
    return [x["payload"] for x in world.events if x["type"] == "REPORT_DELIVERED"]


def test_v03_configuration_and_legacy_schemas_accepted():
    assert config().raw["schema_version"] == "0.3"
    assert ScenarioConfig.load(ROOT / "configs" / "step1_smoke.yaml").raw["schema_version"] == "0.1"
    assert ScenarioConfig.load(ROOT / "configs" / "step1_partial.yaml").raw["schema_version"] == "0.2"


def test_v01_stream_remains_published_byte_identical():
    world = generate_world(ScenarioConfig.load(ROOT / "configs" / "step1_smoke.yaml"))
    assert hashlib.sha256(_jsonl_bytes(world.events)).hexdigest() == (
        "bb7780d6176706c9f028e031107adf043579c5f7f3f5bef35b6d8be40653d07c"
    )


@pytest.mark.parametrize("bad", [-1.0, 1.1, None, True, "0.2", float("nan"), float("inf")])
def test_reject_invalid_family_weights(bad):
    raw = copy.deepcopy(config().raw)
    raw["reporting"]["ordinary_error_type_weights"]["CANDIDATE_SWAP"] = bad
    with pytest.raises(ValueError, match="ordinary_error_type_weights"):
        ScenarioConfig._validate(raw)


def test_reject_non_normalized_weights_or_wrong_names():
    raw = copy.deepcopy(config().raw)
    raw["reporting"]["ordinary_error_type_weights"]["CANDIDATE_SWAP"] = 0.9
    with pytest.raises(ValueError, match="sum to 1"):
        ScenarioConfig._validate(raw)
    raw = copy.deepcopy(config().raw)
    del raw["reporting"]["ordinary_error_type_weights"]["CANDIDATE_SWAP"]
    with pytest.raises(ValueError, match="exactly"):
        ScenarioConfig._validate(raw)
    raw = copy.deepcopy(config().raw)
    del raw["reporting"]["ordinary_error_type_weights"]
    with pytest.raises(ValueError, match="reporting"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("mode", ERROR_FAMILIES)
def test_all_ordinary_error_families_change_some_claim(mode):
    votes = (120, 40, 30)
    totals = {"claimed_valid_votes": 190, "claimed_invalid_ballots": 10, "claimed_ballots_cast": 200}
    weights = {name: float(mode == name) for name in ERROR_FAMILIES}
    new_votes, new_totals, applied, requested = apply_ordinary_error(
        votes, totals, weights, np.random.default_rng(55)
    )
    assert applied == requested == mode
    assert new_votes != votes or new_totals != totals
    assert all(isinstance(n, int) and n >= 0 for n in new_votes)
    assert all(isinstance(n, int) and n >= 0 for n in new_totals.values())
    assert totals["claimed_valid_votes"] == 190  # Input not mutated.
    if mode in {"CANDIDATE_SWAP", "BALANCED_TRANSFER"}:
        assert sum(new_votes) == sum(votes)
        assert new_totals == totals
    if mode == "SUMMARY_COUNT_OFFSET":
        assert new_votes == votes
        assert sum(a != b for a, b in zip(new_totals.values(), totals.values())) == 1


@pytest.mark.parametrize("mode,votes", [
    ("CANDIDATE_SWAP", (0, 0, 0)),
    ("BALANCED_TRANSFER", (0, 0, 0)),
])
def test_degenerate_vector_falls_back_and_records_actual_mechanism(mode, votes):
    weights = {name: float(mode == name) for name in ERROR_FAMILIES}
    totals = {"claimed_valid_votes": 0, "claimed_invalid_ballots": 0, "claimed_ballots_cast": 0}
    changed_votes, changed_totals, actual, requested = apply_ordinary_error(
        votes, totals, weights, np.random.default_rng(76)
    )
    assert actual == "SINGLE_COUNT_OFFSET"
    assert requested == mode
    assert changed_votes != votes
    assert changed_totals == totals


def test_summary_only_error_does_not_alter_candidate_truth():
    world = generate_world(only_mode("SUMMARY_COUNT_OFFSET"))
    assert world.hidden_labels
    assert all(not x["is_manipulated"] and x["is_ordinary_error"] for x in world.hidden_labels)
    assert all(x["generation_mechanism"] == "SUMMARY_COUNT_OFFSET" for x in world.hidden_labels)
    assert all(x["matches_authentic_vector"] is True for x in world.hidden_labels)
    assert all(x["matches_authentic_report"] is False for x in world.hidden_labels)
    assert all(not x["is_partial_observation"] for x in world.hidden_labels)


def test_balanced_transfer_is_plausible_and_not_an_intentional_label():
    world = generate_world(only_mode("BALANCED_TRANSFER"))
    truth = {t["station_id"]: t for t in world.truth}
    for item in delivered(world):
        authentic = truth[item["station_id"]]
        assert sum(item["claimed_candidate_votes"].values()) == authentic["valid_votes"]
        assert item["claimed_valid_votes"] == authentic["valid_votes"]
    assert all(not x["is_manipulated"] for x in world.hidden_labels)
    assert all(x["is_ordinary_error"] for x in world.hidden_labels)
    assert all(x["generation_mechanism"] == "BALANCED_TRANSFER" for x in world.hidden_labels)
    assert all(x["matches_authentic_report"] is False for x in world.hidden_labels)


def test_manipulation_preempts_ordinary_error_label():
    world = generate_world(changed(
        manipulated_report_probability=1.0, ordinary_error_probability=1.0,
        partial_report_probability=0.0,
    ))
    assert all(x["is_manipulated"] for x in world.hidden_labels)
    assert all(not x["is_ordinary_error"] for x in world.hidden_labels)
    assert all(x["generation_mechanism"] == "INTENTIONAL_VECTOR_REPLACEMENT" for x in world.hidden_labels)
    assert all(x["requested_error_mechanism"] == "NONE" for x in world.hidden_labels)


def test_error_mechanisms_leave_truth_and_observation_timing_unchanged():
    a = generate_world(only_mode("SUMMARY_COUNT_OFFSET"))
    b = generate_world(only_mode("DIGIT_SUBSTITUTION"))
    assert a.truth == b.truth
    assert a.public_stations == b.public_stations
    assert [(r["report_id"], r["contributor_id"], r["capture_minute"], r["submission_minute"])
            for r in delivered(a)] == [
            (r["report_id"], r["contributor_id"], r["capture_minute"], r["submission_minute"])
            for r in delivered(b)]
    assert [x["true_origin_group"] for x in a.hidden_labels] == [
        x["true_origin_group"] for x in b.hidden_labels]
    assert [x["is_manipulated"] for x in a.hidden_labels] == [
        x["is_manipulated"] for x in b.hidden_labels]


def test_partial_observations_and_error_labels_remain_distinct():
    world = generate_world(only_mode("SUMMARY_COUNT_OFFSET", partial_probability=1.0))
    assert all(x["is_ordinary_error"] and x["is_partial_observation"] for x in world.hidden_labels)
    assert any(x["matches_authentic_report"] is None for x in world.hidden_labels)
    assert any(x["matches_authentic_report"] is False for x in world.hidden_labels)


def test_report_match_is_three_valued_across_votes_and_aggregates():
    votes = (3, 4)
    totals = {"claimed_valid_votes": 7, "claimed_invalid_ballots": 1, "claimed_ballots_cast": 8}
    assert complete_report_match({"A": 3, "B": 4}, totals, votes, totals, ("A", "B")) is True
    assert complete_report_match({"A": 3}, totals, votes, totals, ("A", "B")) is None
    mismatched = dict(totals, claimed_ballots_cast=9)
    assert complete_report_match({"A": 3, "B": 4}, mismatched, votes, totals, ("A", "B")) is False
    assert complete_report_match({"A": 3}, mismatched, votes, totals, ("A", "B")) is False
    null_totals = dict(totals, claimed_invalid_ballots=None)
    assert complete_report_match({"A": 3, "B": 4}, null_totals, votes, totals, ("A", "B")) is None


def test_new_run_reproducible_and_sealed(tmp_path):
    cfg = config()
    world = generate_world(cfg)
    a, b = tmp_path / "a", tmp_path / "b"
    write_world(world, cfg, a)
    write_world(generate_world(cfg), cfg, b)
    assert (a / "public/events.jsonl").read_bytes() == (b / "public/events.jsonl").read_bytes()
    assert verify_run(a) == {"result": "PASS", "stations": 12, "reports": 53, "verified_files": 6}
    events_content = (a / "public/events.jsonl").read_text(encoding="utf-8")
    for field in ("is_manipulated", "is_ordinary_error", "generation_mechanism",
                  "requested_error_mechanism", "matches_authentic_vector", "matches_authentic_report",
                  "true_origin_group", "omitted_observation_fields"):
        assert field not in events_content
    assert len(json.loads((a / "restricted/hidden_labels.json").read_text())) == 53
    first_event = next(e for e in world.events if e["type"] == "REPORT_DELIVERED")
    snapshot = replay(world.events, first_event["station_id"], cutoff_minute=first_event["visible_minute"])
    assert snapshot["reports"]
    assert all("is_ordinary_error" not in r for r in snapshot["reports"])
