"""Step 1.2.5 acceptance and adversarial tests for temporal revisions."""

import copy
import hashlib
import json
from pathlib import Path

import pytest

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.report_corrections import correctable_fields
from hci_dec.simulation.stores import verify_run, write_world

ROOT = Path(__file__).parents[1]
CONFIG_PATH = ROOT / "configs/step1_corrections.yaml"
FIELDS = ("claimed_candidate_votes", "claimed_valid_votes", "claimed_invalid_ballots", "claimed_ballots_cast")


@pytest.fixture(scope="module")
def cfg():
    return ScenarioConfig.load(CONFIG_PATH)


@pytest.fixture(scope="module")
def world(cfg):
    return generate_world(cfg)


def with_updates(cfg, *, reporting=None, network=None):
    raw = copy.deepcopy(cfg.raw)
    if reporting:
        raw["reporting"].update(reporting)
    if network:
        raw["network"].update(network)
    ScenarioConfig._validate(raw)
    return ScenarioConfig(raw)


def correction_events(world):
    return [e for e in world.events if e["type"] == "REPORT_CORRECTED"]


def original_reports(world):
    return {e["payload"]["report_id"]: e["payload"]
            for e in world.events if e["type"] == "REPORT_DELIVERED"}


def selected_revision(world):
    return correction_events(world)[0]


def snapshot_report(state, rid):
    return next(r for r in state["reports"] if r["report_id"] == rid)


def recompute_hash(root, filename):
    path = root / filename
    manifest_file = root / "run_manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest["sha256"][filename] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")


def test_new_schema_valid(cfg):
    assert cfg.raw["schema_version"] == "0.6"
    assert cfg.raw["network"]["correction_delay_minutes_range"] == [2, 12]
    assert cfg.raw["reporting"]["report_correction_probability"] == 1.0


@pytest.mark.parametrize("version,name", [
    ("0.1", "step1_smoke.yaml"), ("0.2", "step1_partial.yaml"),
    ("0.3", "step1_diverse_errors.yaml"),
    ("0.4", "step1_shared_origins.yaml"),
    ("0.5", "step1_coordinated.yaml"),
])
def test_preexisting_schema_remains_loadable(version, name):
    assert ScenarioConfig.load(ROOT / "configs" / name).raw["schema_version"] == version


@pytest.mark.parametrize("value", ["0.1", None, True, -1, 1.0001, float("inf"), float("nan")])
def test_bad_probability_rejected(cfg, value):
    raw = copy.deepcopy(cfg.raw)
    raw["reporting"]["report_correction_probability"] = value
    with pytest.raises(ValueError, match="report_correction_probability"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("bounds", [[0, 5], [2, 1], [2.0, 4], [-1, 4], [1], None, [True, 4]])
def test_bad_delay_range_rejected(cfg, bounds):
    raw = copy.deepcopy(cfg.raw)
    raw["network"]["correction_delay_minutes_range"] = bounds
    with pytest.raises(ValueError, match="correction_delay_minutes_range"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("section,key", [("reporting", "report_correction_probability"), ("network", "correction_delay_minutes_range")])
def test_explicit_parameters_are_required(cfg, section, key):
    raw = copy.deepcopy(cfg.raw)
    del raw[section][key]
    with pytest.raises(ValueError, match=section):
        ScenarioConfig._validate(raw)


def test_corrections_are_generated_and_sealed(world):
    corrections = correction_events(world)
    assert len(corrections) >= 10
    assert len(corrections) == 50
    assert len(corrections) == len({e["payload"]["report_id"] for e in corrections})
    assert len(world.hidden_labels) == 53
    assert len(original_reports(world)) == 53
    assert all(e["payload"]["correction_reason"] == "CONTRIBUTOR_RECHECK" for e in corrections)


def test_zero_correction_probability_disables_every_correction(cfg):
    world = generate_world(with_updates(cfg, reporting={"report_correction_probability": 0.0}))
    assert correction_events(world) == []
    assert all(label["correction_labels"] == [] for label in world.hidden_labels)


def test_corr_not_drawn_for_initially_correct_complete_report(cfg):
    unbroken = generate_world(with_updates(cfg, reporting={
        "ordinary_error_probability": 0, "partial_report_probability": 0,
        "document_source_error_probability": 0, "manipulated_report_probability": 0,
    }))
    assert correction_events(unbroken) == []


def test_corr_not_drawn_for_manipulated_reports(cfg):
    wc = generate_world(with_updates(cfg, reporting={
        "manipulated_report_probability": 1.0,
        "ordinary_error_probability": 0,
        "partial_report_probability": 0,
        "document_source_error_probability": 0,
    }))
    assert all(x["is_manipulated"] for x in wc.hidden_labels)
    assert correction_events(wc) == []


def test_truth_and_initial_reports_unmodified_by_correction_rng(cfg):
    with_correction = generate_world(cfg)
    without = generate_world(with_updates(cfg, reporting={"report_correction_probability": 0.0}))
    assert with_correction.truth == without.truth
    assert original_reports(with_correction) == original_reports(without)
    left = [e for e in with_correction.events if e["type"] != "REPORT_CORRECTED"]
    right = [e for e in without.events if e["type"] != "REPORT_CORRECTED"]
    assert [{k: v for k, v in e.items() if k not in ("seq", "event_id")} for e in left] == [
        {k: v for k, v in e.items() if k not in ("seq", "event_id")} for e in right
    ]


def test_repeated_generation_is_identical(world, cfg):
    assert world == generate_world(cfg)


def test_correction_event_carries_full_revised_payload_without_hidden_labels(world):
    for event in correction_events(world):
        payload = event["payload"]
        assert set(payload) == {"report_id", "revision_id", "supersedes_revision_id", "correction_reason", "corrected_report"}
        assert payload["revision_id"] == f"REV-{payload['report_id']}-001"
        assert payload["supersedes_revision_id"] == "ORIGINAL"
        assert "correction_labels" not in json.dumps(event)
    serialized = json.dumps(world.events)
    for forbidden in ("true_origin_group", "is_manipulated", "matches_authentic_vector",
                      "corrected_field", "coordination_group_id", "document_source_error_mechanism"):
        assert forbidden not in serialized


def test_only_one_observed_field_changes(world):
    initials = original_reports(world)
    for event in correction_events(world):
        old = initials[event["payload"]["report_id"]]
        new = event["payload"]["corrected_report"]
        changed = sum(old.get(f) != new.get(f) for f in FIELDS[1:]) + sum(
            old["claimed_candidate_votes"].get(c) != new["claimed_candidate_votes"].get(c)
            for c in ("A", "B", "C")
        )
        assert changed == 1
        for key in ("report_id", "contributor_id", "station_id", "contest_id",
                    "eligible_for_consensus", "evidence_ids"):
            assert old[key] == new[key]


def test_corrected_reports_repair_not_create_an_observation_error(world):
    truth = {t["station_id"]: t for t in world.truth}
    labels = {l["report_id"]: l for l in world.hidden_labels}
    initials = original_reports(world)
    for event in correction_events(world):
        rid = event["payload"]["report_id"]
        label = labels[rid]
        field = label["correction_labels"][0]["corrected_field"]
        before = initials[rid]
        after = event["payload"]["corrected_report"]
        assert field in correctable_fields(before, truth[label["station_id"]], ("A", "B", "C"))
        if field.startswith("candidate:"):
            candidate = field.split(":", 1)[1]
            assert after["claimed_candidate_votes"][candidate] == truth[label["station_id"]]["candidate_votes"][candidate]
        else:
            assert after[field] == truth[label["station_id"]][field.replace("claimed_", "")]


def test_correction_can_fill_missing_fields(world):
    initial = original_reports(world)
    assert any(
        len(e["payload"]["corrected_report"]["claimed_candidate_votes"])
        > len(initial[e["payload"]["report_id"]]["claimed_candidate_votes"])
        for e in correction_events(world)
    )


def test_report_count_and_original_ids_not_inflated(world):
    assert len(original_reports(world)) == len(world.hidden_labels) == 53
    assert len({l["report_id"] for l in world.hidden_labels}) == 53


def test_all_correlated_event_times_after_original_delivery(world):
    original_delivery = {e["payload"]["report_id"]: e["visible_minute"]
                         for e in world.events if e["type"] == "REPORT_DELIVERED"}
    for e in correction_events(world):
        assert e["visible_minute"] > original_delivery[e["payload"]["report_id"]]
        new = e["payload"]["corrected_report"]
        assert new["capture_minute"] == new["submission_minute"] == e["visible_minute"]


def test_replay_at_cutoff_before_and_after_correction(world):
    event = selected_revision(world)
    sid, minute, rid = event["station_id"], event["visible_minute"], event["payload"]["report_id"]
    before = replay(world.events, sid, cutoff_minute=minute - 1)
    after = replay(world.events, sid, cutoff_minute=minute)
    assert snapshot_report(before, rid) == original_reports(world)[rid]
    assert snapshot_report(after, rid) == event["payload"]["corrected_report"]
    assert len(before["reports"]) == len(after["reports"]) or len(after["reports"]) > len(before["reports"])
    assert event["event_id"] not in before["event_prefix_ids"]
    assert event["event_id"] in after["event_prefix_ids"]


def test_future_correction_never_changes_prior_snapshot(world):
    event = selected_revision(world)
    time = event["visible_minute"] - 1
    with_future = replay(world.events, event["station_id"], cutoff_minute=time)
    without_future_events = replay([e for e in world.events if e["type"] != "REPORT_CORRECTED"],
                                   event["station_id"], cutoff_minute=time)
    assert with_future == without_future_events


def test_duplicate_delivery_does_not_add_a_new_report(world):
    assert any(e["type"] == "REPORT_REDELIVERED" for e in world.events)
    for station in world.public_stations:
        visible = replay(world.events, station["station_id"], cutoff_minute=10000)
        n = sum(e["type"] == "REPORT_DELIVERED" and e["station_id"] == station["station_id"]
                for e in world.events)
        assert len(visible["reports"]) == n


def test_new_version_visible_at_late_cutoff(world):
    original = original_reports(world)
    state = replay(world.events, "ST-0001", 10000)
    corrections = {e["payload"]["report_id"]: e["payload"]["corrected_report"]
                   for e in correction_events(world)}
    for report in state["reports"]:
        assert report == corrections.get(report["report_id"], original[report["report_id"]])


def test_event_ids_unique_ordered_and_immutable_payloads(world):
    assert len({e["event_id"] for e in world.events}) == len(world.events)
    assert [e["seq"] for e in world.events] == list(range(1, len(world.events) + 1))
    original = copy.deepcopy(original_reports(world))
    replay(world.events, "ST-0001", 10000)
    assert original_reports(world) == original


def test_export_validation_and_counts(tmp_path, cfg, world):
    root = tmp_path / "run"
    manifest = write_world(world, cfg, root)
    assert manifest["counts"]["corrected_reports"] == 50
    assert manifest["counts"]["correction_events"] == 50
    assert manifest["counts"]["reports"] == 53
    assert verify_run(root) == {"result": "PASS", "stations": 12, "reports": 53, "verified_files": 6}


def test_validator_rejects_forged_hidden_correction_label(tmp_path, cfg, world):
    root = tmp_path / "run"
    write_world(world, cfg, root)
    path = root / "restricted/hidden_labels.json"
    labels = json.loads(path.read_text())
    row = next(l for l in labels if l["correction_labels"])
    row["correction_labels"][0]["corrected_field"] = "claimed_ballots_cast" if row["correction_labels"][0]["corrected_field"] != "claimed_ballots_cast" else "candidate:A"
    path.write_text(json.dumps(labels))
    recompute_hash(root, "restricted/hidden_labels.json")
    with pytest.raises(AssertionError):
        verify_run(root)


def test_validator_rejects_tampered_public_corrected_claim(tmp_path, cfg, world):
    root = tmp_path / "run"
    write_world(world, cfg, root)
    path = root / "public/events.jsonl"
    events = [json.loads(line) for line in path.read_text().splitlines()]
    e = next(e for e in events if e["type"] == "REPORT_CORRECTED")
    votes = e["payload"]["corrected_report"]["claimed_candidate_votes"]
    candidate = next(iter(votes))
    votes[candidate] += 7
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n")
    recompute_hash(root, "public/events.jsonl")
    with pytest.raises((AssertionError, ValueError)):
        verify_run(root)


def tamper_correction(world, change):
    events = copy.deepcopy(world.events)
    event = next(e for e in events if e["type"] == "REPORT_CORRECTED")
    change(event)
    return events, event


@pytest.mark.parametrize("field,value", [
    ("supersedes_revision_id", "NOT-ORIGINAL"),
    ("revision_id", "ORIGINAL"),
    ("revision_id", ""),
    ("correction_reason", "HIDDEN_TRUTH_REVEALED"),
])
def test_replay_rejects_invalid_revision_metadata(world, field, value):
    events, e = tamper_correction(world, lambda x: x["payload"].__setitem__(field, value))
    with pytest.raises(ValueError):
        replay(events, e["station_id"], 10000)


@pytest.mark.parametrize("field,value", [
    ("station_id", "ST-9999"),
    ("contributor_id", "DIFFERENT"),
    ("eligible_for_consensus", False),
    ("contest_id", "OTHER-CONTEST"),
    ("evidence_ids", []),
])
def test_replay_rejects_immutable_identity_changes(world, field, value):
    def mutate(e):
        e["payload"]["corrected_report"][field] = value
    events, e = tamper_correction(world, mutate)
    with pytest.raises(ValueError):
        replay(events, e["station_id"], 10000)


def test_replay_rejects_nested_hidden_field(world):
    events, e = tamper_correction(world, lambda x: x["payload"]["corrected_report"].update({"is_manipulated": False}))
    with pytest.raises(ValueError, match="unexpected or missing fields"):
        replay(events, e["station_id"], 10000)


def test_replay_rejects_extra_top_level_field(world):
    events, e = tamper_correction(world, lambda x: x["payload"].update({"true_origin_group": "SECRET"}))
    with pytest.raises(ValueError, match="Unexpected payload fields"):
        replay(events, e["station_id"], 10000)


def test_replay_rejects_correction_of_unknown_report(world):
    events, e = tamper_correction(world, lambda x: x["payload"].update({"report_id": "R-NONEXISTENT"}))
    with pytest.raises(ValueError, match="precedes original"):
        replay(events, e["station_id"], 10000)


def test_replay_rejects_correction_timestamp_before_initial(world):
    events, e = tamper_correction(world, lambda x: x["payload"]["corrected_report"].update({"submission_minute": 0}))
    with pytest.raises(ValueError):
        replay(events, e["station_id"], 10000)


def test_replay_rejects_correction_submitted_after_delivery(world):
    def mutate(e):
        e["payload"]["corrected_report"]["capture_minute"] = e["visible_minute"] + 1
        e["payload"]["corrected_report"]["submission_minute"] = e["visible_minute"] + 1
    events, e = tamper_correction(world, mutate)
    with pytest.raises(ValueError, match="time ordering"):
        replay(events, e["station_id"], 10000)


def test_replay_rejects_no_op_correction(world):
    originals = original_reports(world)
    events, e = tamper_correction(world, lambda x: x["payload"].update({
        "corrected_report": copy.deepcopy(originals[x["payload"]["report_id"]])
    }))
    with pytest.raises(ValueError, match="does not change"):
        replay(events, e["station_id"], 10000)


def test_public_history_contains_original_and_corrected_events(world):
    event = selected_revision(world)
    rid = event["payload"]["report_id"]
    history = [e for e in world.events if (
        e["type"] == "REPORT_DELIVERED" and e["payload"]["report_id"] == rid
    ) or (e["type"] == "REPORT_CORRECTED" and e["payload"]["report_id"] == rid)]
    assert [e["type"] for e in history] == ["REPORT_DELIVERED", "REPORT_CORRECTED"]
    assert history[0]["payload"] is not history[1]["payload"]["corrected_report"]
