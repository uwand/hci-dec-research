"""Step 1.2.4: coordinated but independent-of-origin intentional interventions."""

import copy
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.coordinated_manipulations import _feasible_false_target, apply_coordinated_manipulations
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.models import TruthRecord
from hci_dec.simulation.stores import _jsonl_bytes, read_jsonl, verify_run, write_world

ROOT = Path(__file__).parents[1]
BASE = ROOT / "configs/step1_coordinated.yaml"
SUMMARY = ("claimed_valid_votes", "claimed_invalid_ballots", "claimed_ballots_cast")


def config(**updates):
    raw = copy.deepcopy(ScenarioConfig.load(BASE).raw)
    raw["reporting"].update(updates)
    ScenarioConfig._validate(raw)
    return ScenarioConfig(raw)


def reports(world):
    return {x["payload"]["report_id"]: x["payload"]
            for x in world.events if x["type"] == "REPORT_DELIVERED"}


def labels(world):
    return {x["report_id"]: x for x in world.hidden_labels}


def groups(world):
    result = defaultdict(list)
    for label in world.hidden_labels:
        if label["is_coordinated_manipulation"]:
            result[label["coordination_group_id"]].append(label)
    return result


def rewrite_hidden_and_rehash(root: Path, values: list[dict]):
    label_file = root / "restricted/hidden_labels.json"
    label_file.write_text(json.dumps(values), encoding="utf-8")
    manifest_file = root / "run_manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest["sha256"]["restricted/hidden_labels.json"] = hashlib.sha256(label_file.read_bytes()).hexdigest()
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")


def test_v05_schema_and_prior_versions():
    assert config().raw["schema_version"] == "0.5"
    for version, filename in (("0.1", "step1_smoke.yaml"),
                              ("0.2", "step1_partial.yaml"),
                              ("0.3", "step1_diverse_errors.yaml"),
                              ("0.4", "step1_shared_origins.yaml")):
        assert ScenarioConfig.load(ROOT / "configs" / filename).raw["schema_version"] == version


@pytest.mark.parametrize("value", [-0.01, 1.001, "0.8", None, True, float("nan"), float("inf")])
def test_invalid_coordinated_station_probability_rejected(value):
    raw = copy.deepcopy(config().raw)
    raw["reporting"]["coordinated_station_probability"] = value
    with pytest.raises(ValueError, match="coordinated_station_probability"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("value", [-0.01, 1.001, "0.8", None, True, float("nan"), float("inf")])
def test_invalid_participant_fraction_rejected(value):
    raw = copy.deepcopy(config().raw)
    raw["reporting"]["coordinated_participant_fraction"] = value
    with pytest.raises(ValueError, match="coordinated_participant_fraction"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("value", [None, 1, 1.2, True, "2", -1])
def test_invalid_min_participants_rejected(value):
    raw = copy.deepcopy(config().raw)
    raw["reporting"]["coordinated_min_participants"] = value
    with pytest.raises(ValueError, match="coordinated_min_participants"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("value", [[0, 3], [1, 0], [5, 4], [1, 2.1], [True, 2], [1], None, "1-3"])
def test_invalid_transfer_range_rejected(value):
    raw = copy.deepcopy(config().raw)
    raw["reporting"]["coordinated_vote_transfer_range"] = value
    with pytest.raises(ValueError, match="coordinated_vote_transfer_range"):
        ScenarioConfig._validate(raw)


def test_new_fields_must_be_explicit():
    raw = copy.deepcopy(config().raw)
    del raw["reporting"]["coordinated_min_participants"]
    with pytest.raises(ValueError, match="reporting"):
        ScenarioConfig._validate(raw)


def test_nonzero_attack_probability_requires_positive_fraction():
    with pytest.raises(ValueError, match="coordinated_participant_fraction"):
        config(coordinated_participant_fraction=0.0)
    assert config(coordinated_station_probability=0, coordinated_participant_fraction=0.0)


def test_all_attacks_are_intentionally_labeled_and_wrong():
    w = generate_world(config())
    assert len(w.hidden_labels) == 53
    assert len(groups(w)) == 12
    rs = reports(w)
    true_by_station = {row["station_id"]: row for row in w.truth}
    for label in w.hidden_labels:
        if label["is_coordinated_manipulation"]:
            claim = rs[label["report_id"]]
            target = label["coordination_target_candidate_votes"]
            truth = true_by_station[label["station_id"]]
            assert label["is_manipulated"] is True
            assert label["is_ordinary_error"] is False
            assert label["generation_mechanism"] == "COORDINATED_VECTOR_REPLACEMENT"
            assert claim["eligible_for_consensus"] is True
            assert claim["claimed_candidate_votes"] == target
            assert target != truth["candidate_votes"]
            assert sum(target.values()) == truth["valid_votes"]
            assert sum(claim["claimed_candidate_votes"].values()) == claim["claimed_valid_votes"]
            assert claim["claimed_valid_votes"] + claim["claimed_invalid_ballots"] == claim["claimed_ballots_cast"]
            assert label["matches_authentic_vector"] is False
            assert label["matches_authentic_report"] is False


def test_every_coordinator_in_station_uses_one_false_full_vector():
    w = generate_world(config())
    for station_group in groups(w).values():
        assert len(station_group) >= 2
        assert len({tuple(x["coordination_target_candidate_votes"].items()) for x in station_group}) == 1
        assert len({x["coordination_group_id"] for x in station_group}) == 1
        assert len({x["station_id"] for x in station_group}) == 1
    assert len(groups(w)) == 12


def test_coordinated_group_differs_from_documentary_source_group():
    w = generate_world(config())
    assert all(len({x["true_origin_group"] for x in members}) >= 2
               for members in groups(w).values())
    assert not any(e["type"] == "ORIGIN_DISCLOSED" for e in w.events)


def test_attacker_fraction_selects_ceiling_or_minimum():
    w = generate_world(config(coordinated_participant_fraction=0.50))
    eligible = Counter(r["station_id"] for r in reports(w).values() if r["eligible_for_consensus"])
    for grp in groups(w).values():
        n = eligible[grp[0]["station_id"]]
        assert len(grp) == max(2, (n + 1) // 2)


def test_minimum_participants_can_make_attacks_impossible():
    w = generate_world(config(coordinated_min_participants=100))
    assert not groups(w)
    assert all(not label["is_coordinated_manipulation"] for label in w.hidden_labels)


def test_station_selection_probability_zero_disables_coordination():
    w = generate_world(config(coordinated_station_probability=0))
    assert not groups(w)
    assert all(label["coordination_group_id"] is None for label in w.hidden_labels)
    assert all(label["coordination_target_candidate_votes"] is None for label in w.hidden_labels)
    assert all(not label["is_manipulated"] for label in w.hidden_labels)


def test_coordination_is_independent_of_existing_source_errors():
    w = generate_world(config(document_source_error_probability=1.0))
    assert groups(w)
    assert all(label["document_source_has_error"] for label in w.hidden_labels)
    assert any(label["is_coordinated_manipulation"] for label in w.hidden_labels)
    assert all(label["document_source_error_mechanism"] != "NONE" for label in w.hidden_labels)


def test_no_attack_preserves_legacy_v04_events_and_labels_except_new_fields():
    a = generate_world(config(coordinated_station_probability=0.0))
    b = generate_world(ScenarioConfig.load(ROOT / "configs/step1_shared_origins.yaml"))
    # Make all 0.4 generator settings identical to schema 0.5 except new keys.
    raw = copy.deepcopy(config(coordinated_station_probability=0.0).raw)
    raw["schema_version"] = "0.4"
    for key in ("coordinated_station_probability", "coordinated_participant_fraction",
                "coordinated_min_participants", "coordinated_vote_transfer_range"):
        del raw["reporting"][key]
    c = generate_world(ScenarioConfig(raw))
    assert a.truth == c.truth
    assert a.events == c.events
    for newer, previous in zip(a.hidden_labels, c.hidden_labels):
        assert {k: v for k, v in newer.items() if not k.startswith("coordination_")
                and k != "is_coordinated_manipulation"} == previous
    assert b.public_stations == a.public_stations


def test_legacy_v01_event_sha_unchanged():
    w = generate_world(ScenarioConfig.load(ROOT / "configs/step1_smoke.yaml"))
    assert hashlib.sha256(_jsonl_bytes(w.events)).hexdigest() == (
        "bb7780d6176706c9f028e031107adf043579c5f7f3f5bef35b6d8be40653d07c"
    )


def test_changing_attacker_fraction_does_not_change_truth_or_station_inputs():
    a = generate_world(config(coordinated_participant_fraction=0.20))
    b = generate_world(config(coordinated_participant_fraction=0.95))
    assert a.truth == b.truth
    assert a.public_stations == b.public_stations
    assert [(r["report_id"], r["contributor_id"], r["capture_minute"])
            for r in reports(a).values()] == [(r["report_id"], r["contributor_id"], r["capture_minute"])
            for r in reports(b).values()]
    assert [(e["type"], e["visible_minute"], e["station_id"])
            for e in a.events] == [(e["type"], e["visible_minute"], e["station_id"])
            for e in b.events]


def test_seed_reproduces_events_and_hidden_labels(tmp_path):
    cfg = config()
    a, b = generate_world(cfg), generate_world(cfg)
    assert a == b
    write_world(a, cfg, tmp_path / "a")
    write_world(b, cfg, tmp_path / "b")
    for filename in ("public/events.jsonl", "restricted/hidden_labels.json"):
        assert (tmp_path / "a" / filename).read_bytes() == (tmp_path / "b" / filename).read_bytes()
    assert verify_run(tmp_path / "a") == {
        "result": "PASS", "stations": 12, "reports": 53, "verified_files": 6
    }
    manifest = json.loads((tmp_path / "a/run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"]["coordination_groups"] == 12
    assert manifest["counts"]["coordinated_reports"] == 49
    assert manifest["counts"]["coordinated_stations"] == 12


def test_partial_reports_preserve_mask_and_no_zero_imputation():
    w = generate_world(config(partial_report_probability=1.0,
                              candidate_omission_probability=0.85,
                              summary_omission_probability=0.85))
    rs = reports(w)
    assert all(label["is_partial_observation"] for label in w.hidden_labels)
    assert groups(w)
    for label in w.hidden_labels:
        r = rs[label["report_id"]]
        assert set(r["claimed_candidate_votes"]).issubset({"A", "B", "C"})
        assert r["claimed_candidate_votes"]
        if label["is_coordinated_manipulation"]:
            assert all(val == label["coordination_target_candidate_votes"][name]
                       for name, val in r["claimed_candidate_votes"].items())
        assert all(r[key] is None or type(r[key]) is int for key in SUMMARY)


def test_noncoordinated_solo_manipulation_remains_distinguishable():
    w = generate_world(config(
        coordinated_station_probability=0.0, manipulated_report_probability=1.0,
    ))
    assert all(label["is_manipulated"] for label in w.hidden_labels)
    assert all(not label["is_coordinated_manipulation"] for label in w.hidden_labels)
    assert all(label["generation_mechanism"] == "INTENTIONAL_VECTOR_REPLACEMENT"
               for label in w.hidden_labels)


def test_coordinated_override_supersedes_original_solo_or_ordinary_error():
    w = generate_world(config(manipulated_report_probability=1.0,
                              ordinary_error_probability=1.0))
    for label in w.hidden_labels:
        assert label["is_manipulated"]
        assert not label["is_ordinary_error"]
        if label["is_coordinated_manipulation"]:
            assert label["generation_mechanism"] == "COORDINATED_VECTOR_REPLACEMENT"
        else:
            assert label["generation_mechanism"] == "INTENTIONAL_VECTOR_REPLACEMENT"


def test_report_event_schema_and_replay_do_not_expose_coordination():
    w = generate_world(config())
    serialized = json.dumps(w.events) + json.dumps(replay(w.events, "ST-0001", 1000))
    for forbidden in ("coordination_group_id", "coordination_target_candidate_votes",
                      "COORD-ST-", "is_coordinated_manipulation", "generation_mechanism",
                      "document_source_has_error", "true_origin_group", "is_manipulated"):
        assert forbidden not in serialized
    assert len(replay(w.events, "ST-0001", 1000)["reports"]) == 3


def test_replay_rejects_hidden_coordination_metadata():
    w = generate_world(config())
    events = copy.deepcopy(w.events)
    event = next(e for e in events if e["type"] == "REPORT_DELIVERED")
    event["payload"]["coordination_group_id"] = "COORD-ST-0001-001"
    with pytest.raises(ValueError, match="Unexpected payload fields"):
        replay(events, event["station_id"], 1000)


def test_visible_prefix_stays_consistent_for_early_decisions():
    w = generate_world(config())
    early = replay(w.events, "ST-0001", 20)
    later = replay(w.events, "ST-0001", 1000)
    assert len(early["reports"]) <= len(later["reports"])
    assert set(early["event_prefix_ids"]).issubset(set(later["event_prefix_ids"]))
    assert "coordination_group_id" not in json.dumps(later)


def test_evaluator_rejects_forged_group_target_even_after_rehash(tmp_path):
    cfg = config()
    write_world(generate_world(cfg), cfg, tmp_path / "run")
    labelfile = tmp_path / "run/restricted/hidden_labels.json"
    records = json.loads(labelfile.read_text(encoding="utf-8"))
    first = next(x for x in records if x["is_coordinated_manipulation"])
    first["coordination_target_candidate_votes"]["A"] += 1
    rewrite_hidden_and_rehash(tmp_path / "run", records)
    with pytest.raises(AssertionError):
        verify_run(tmp_path / "run")


def test_evaluator_rejects_forged_group_id_even_after_rehash(tmp_path):
    cfg = config()
    write_world(generate_world(cfg), cfg, tmp_path / "run")
    labelfile = tmp_path / "run/restricted/hidden_labels.json"
    records = json.loads(labelfile.read_text(encoding="utf-8"))
    first = next(x for x in records if x["is_coordinated_manipulation"])
    first["coordination_group_id"] = "COORD-ST-9999-001"
    rewrite_hidden_and_rehash(tmp_path / "run", records)
    with pytest.raises(AssertionError):
        verify_run(tmp_path / "run")


def test_no_transfer_possible_for_zero_or_small_truth_vector():
    rng = __import__("numpy").random.default_rng(11)
    assert _feasible_false_target((0, 0, 0), [1, 5], rng) is None
    assert _feasible_false_target((1, 0, 0), [2, 5], rng) is None
    target = _feasible_false_target((2, 0, 0), [2, 5], rng)
    assert target is not None and target != (2, 0, 0) and sum(target) == 2


def test_tiny_station_with_one_eligible_contributor_is_left_uncoordinated():
    raw = copy.deepcopy(config().raw)
    raw["contributors"]["per_station_range"] = [1, 1]
    cfg = ScenarioConfig(raw)
    world = generate_world(cfg)
    assert not groups(world)
    assert all(not lab["is_manipulated"] for lab in world.hidden_labels)


def test_partial_control_does_not_corrupt_source_metadata(tmp_path):
    cfg = config(partial_report_probability=1.0,
                 candidate_omission_probability=0.8,
                 summary_omission_probability=0.7,
                 document_source_error_probability=1.0)
    world = generate_world(cfg)
    write_world(world, cfg, tmp_path / "run")
    assert verify_run(tmp_path / "run")["result"] == "PASS"


def test_evaluator_rejects_noneligible_coordinator_even_after_rehash(tmp_path):
    cfg = config()
    write_world(generate_world(cfg), cfg, tmp_path / "run")
    evfile = tmp_path / "run/public/events.jsonl"
    events = read_jsonl(evfile)
    target = next(e for e in events if e["type"] == "REPORT_DELIVERED")
    target["payload"]["eligible_for_consensus"] = False
    evfile.write_bytes(_jsonl_bytes(events))
    manifest_file = tmp_path / "run/run_manifest.json"
    m = json.loads(manifest_file.read_text(encoding="utf-8"))
    m["sha256"]["public/events.jsonl"] = hashlib.sha256(evfile.read_bytes()).hexdigest()
    manifest_file.write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(AssertionError):
        verify_run(tmp_path / "run")
