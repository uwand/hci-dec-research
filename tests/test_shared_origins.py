"""Step 1.2.3: actual shared documentary content, delayed disclosure, leakage tests."""

import copy
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.diverse_errors import ERROR_FAMILIES
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import _jsonl_bytes, verify_run, write_world

ROOT = Path(__file__).parents[1]
SUMMARY = ("claimed_valid_votes", "claimed_invalid_ballots", "claimed_ballots_cast")


def configuration(**reporting):
    raw = copy.deepcopy(ScenarioConfig.load(ROOT / "configs" / "step1_shared_origins.yaml").raw)
    raw["reporting"].update(reporting)
    ScenarioConfig._validate(raw)
    return ScenarioConfig(raw)


def only_family(family):
    return {name: float(name == family) for name in ERROR_FAMILIES}


def reports_by_id(world):
    return {e["payload"]["report_id"]: e["payload"] for e in world.events if e["type"] == "REPORT_DELIVERED"}


def labels_by_id(world):
    return {label["report_id"]: label for label in world.hidden_labels}


def group_labels(world):
    groups = defaultdict(list)
    for label in world.hidden_labels:
        groups[label["true_origin_group"]].append(label)
    return groups


def test_schema_v04_and_previous_versions_are_recognized():
    assert configuration().raw["schema_version"] == "0.4"
    assert [ScenarioConfig.load(ROOT / "configs" / f).raw["schema_version"] for f in (
        "step1_smoke.yaml", "step1_partial.yaml", "step1_diverse_errors.yaml"
    )] == ["0.1", "0.2", "0.3"]


def test_v01_published_event_stream_is_still_byte_identical():
    world = generate_world(ScenarioConfig.load(ROOT / "configs" / "step1_smoke.yaml"))
    assert hashlib.sha256(_jsonl_bytes(world.events)).hexdigest() == (
        "bb7780d6176706c9f028e031107adf043579c5f7f3f5bef35b6d8be40653d07c"
    )


@pytest.mark.parametrize("invalid", [-0.1, 1.1, None, True, "1", float("nan"), float("inf")])
def test_bad_source_error_probability_rejected(invalid):
    raw = copy.deepcopy(configuration().raw)
    raw["reporting"]["document_source_error_probability"] = invalid
    with pytest.raises(ValueError, match="document_source_error_probability"):
        ScenarioConfig._validate(raw)


@pytest.mark.parametrize("invalid", [-1, 1.2, None, True, "0.2", float("nan"), float("inf")])
def test_invalid_source_error_weights_rejected(invalid):
    raw = copy.deepcopy(configuration().raw)
    raw["reporting"]["document_source_error_type_weights"]["BALANCED_TRANSFER"] = invalid
    with pytest.raises(ValueError, match="document_source_error_type_weights"):
        ScenarioConfig._validate(raw)


def test_source_weights_must_have_exact_family_names_and_sum_to_one():
    raw = copy.deepcopy(configuration().raw)
    del raw["reporting"]["document_source_error_type_weights"]["BALANCED_TRANSFER"]
    with pytest.raises(ValueError, match="exactly"):
        ScenarioConfig._validate(raw)
    raw = copy.deepcopy(configuration().raw)
    raw["reporting"]["document_source_error_type_weights"]["CANDIDATE_SWAP"] = 0.3
    with pytest.raises(ValueError, match="sum to 1"):
        ScenarioConfig._validate(raw)
    raw = copy.deepcopy(configuration().raw)
    del raw["reporting"]["document_source_error_probability"]
    with pytest.raises(ValueError, match="reporting"):
        ScenarioConfig._validate(raw)


def test_all_shared_reports_copy_one_actual_corrupted_document_per_station():
    world = generate_world(configuration())
    assert len(world.truth) == 12
    assert len(world.hidden_labels) == 53
    assert len(group_labels(world)) == 12
    reports = reports_by_id(world)
    for group in group_labels(world).values():
        assert len(group) >= 2
        first = reports[group[0]["report_id"]]
        first_label = group[0]
        assert first_label["document_source_has_error"] is True
        assert first_label["document_source_error_mechanism"] == "BALANCED_TRANSFER"
        assert first_label["document_source_matches_authentic_report"] is False
        for label in group:
            report = reports[label["report_id"]]
            assert label["is_manipulated"] is False
            assert label["is_ordinary_error"] is False
            assert label["generation_mechanism"] == "NONE"
            assert label["matches_authentic_report"] is False
            assert report["claimed_candidate_votes"] == first["claimed_candidate_votes"]
            assert [report[k] for k in SUMMARY] == [first[k] for k in SUMMARY]
            assert label["document_source_claimed_candidate_votes"] == first["claimed_candidate_votes"]
            assert [label["document_source_claimed_totals"][k] for k in SUMMARY] == [first[k] for k in SUMMARY]


def test_source_balanced_transfer_is_incorrect_but_arithmetically_plausible():
    world = generate_world(configuration())
    truth = {row["station_id"]: row for row in world.truth}
    for report in reports_by_id(world).values():
        authentic = truth[report["station_id"]]
        assert report["claimed_candidate_votes"] != authentic["candidate_votes"]
        assert sum(report["claimed_candidate_votes"].values()) == report["claimed_valid_votes"]
        assert report["claimed_valid_votes"] + report["claimed_invalid_ballots"] == report["claimed_ballots_cast"]


def test_zero_origin_sharing_creates_one_source_per_report():
    world = generate_world(configuration(shared_origin_probability=0.0, document_source_error_probability=0.0))
    assert len(group_labels(world)) == len(world.hidden_labels)
    assert all(not label["document_source_has_error"] for label in world.hidden_labels)
    assert all(label["matches_authentic_report"] is True for label in world.hidden_labels)


def test_shared_clean_document_does_not_create_report_errors():
    world = generate_world(configuration(document_source_error_probability=0.0))
    assert len(group_labels(world)) == 12
    assert all(label["matches_authentic_report"] is True for label in world.hidden_labels)
    assert all(label["document_source_matches_authentic_report"] is True for label in world.hidden_labels)
    assert not any(label["is_manipulated"] or label["is_ordinary_error"] for label in world.hidden_labels)


@pytest.mark.parametrize("family", ERROR_FAMILIES)
def test_all_source_error_families_produce_a_shared_distortion(family):
    world = generate_world(configuration(document_source_error_type_weights=only_family(family)))
    assert all(label["document_source_has_error"] for label in world.hidden_labels)
    assert all(not label["document_source_matches_authentic_report"] for label in world.hidden_labels)
    assert all(label["requested_document_source_error_mechanism"] == family for label in world.hidden_labels)
    assert all(label["document_source_error_mechanism"] in ERROR_FAMILIES for label in world.hidden_labels)
    assert all(not label["is_manipulated"] for label in world.hidden_labels)


def test_summary_only_source_error_preserves_candidate_votes_but_corrupts_total():
    world = generate_world(configuration(document_source_error_type_weights=only_family("SUMMARY_COUNT_OFFSET")))
    truth = {row["station_id"]: row for row in world.truth}
    for report in reports_by_id(world).values():
        assert report["claimed_candidate_votes"] == truth[report["station_id"]]["candidate_votes"]
    assert all(label["matches_authentic_vector"] is True for label in world.hidden_labels)
    assert all(label["matches_authentic_report"] is False for label in world.hidden_labels)


def test_personal_ordinary_errors_not_mislabeled_as_source_errors():
    world = generate_world(configuration(
        document_source_error_probability=0.0,
        ordinary_error_probability=1.0,
        ordinary_error_type_weights=only_family("BALANCED_TRANSFER"),
    ))
    assert all(label["is_ordinary_error"] and not label["is_manipulated"] for label in world.hidden_labels)
    assert all(not label["document_source_has_error"] for label in world.hidden_labels)
    assert all(label["matches_authentic_report"] is False for label in world.hidden_labels)


def test_intentional_manipulation_not_confused_with_corrupted_source():
    world = generate_world(configuration(
        document_source_error_probability=0.0,
        manipulated_report_probability=1.0,
        ordinary_error_probability=1.0,
    ))
    assert all(label["is_manipulated"] for label in world.hidden_labels)
    assert all(not label["is_ordinary_error"] for label in world.hidden_labels)
    assert all(not label["document_source_has_error"] for label in world.hidden_labels)
    assert all(label["generation_mechanism"] == "INTENTIONAL_VECTOR_REPLACEMENT" for label in world.hidden_labels)


def test_independent_stream_source_probability_preserves_truth_and_contributors():
    a = generate_world(configuration(document_source_error_probability=0.0))
    b = generate_world(configuration(document_source_error_probability=1.0))
    assert a.truth == b.truth
    assert a.public_stations == b.public_stations
    assert [(x["report_id"], x["true_origin_group"]) for x in a.hidden_labels] == [
        (x["report_id"], x["true_origin_group"]) for x in b.hidden_labels]
    def fields(world):
        return [(r["report_id"], r["contributor_id"], r["capture_minute"], r["submission_minute"])
                for r in reports_by_id(world).values()]
    assert fields(a) == fields(b)
    assert any(reports_by_id(a)[rid]["claimed_candidate_votes"] != reports_by_id(b)[rid]["claimed_candidate_votes"]
               for rid in reports_by_id(a))


def test_source_error_rate_changes_do_not_change_group_membership_or_evidence_quality():
    a = generate_world(configuration(document_source_error_probability=0.0))
    b = generate_world(configuration(document_source_error_probability=1.0))
    assert [(x["true_origin_group"], x["is_manipulated"]) for x in a.hidden_labels] == [
        (x["true_origin_group"], x["is_manipulated"]) for x in b.hidden_labels]
    assert [e["payload"] for e in a.events if e["type"] == "EVIDENCE_DELIVERED"] == [
        e["payload"] for e in b.events if e["type"] == "EVIDENCE_DELIVERED"]


def test_disclosures_can_be_completely_withheld_despite_shared_sources():
    world = generate_world(configuration(provenance_disclosure_probability=0.0))
    assert not any(e["type"] == "ORIGIN_DISCLOSED" for e in world.events)
    visible = replay(world.events, "ST-0001", 1000)
    assert len(visible["reports"]) >= 2
    assert visible["disclosed_provenance"] == []
    assert len({label["true_origin_group"] for label in world.hidden_labels
                if label["station_id"] == "ST-0001"}) == 1


def test_all_shared_relations_can_be_disclosed_late():
    world = generate_world(configuration(provenance_disclosure_probability=1.0))
    expected_edges = len(world.hidden_labels) - len(world.truth)
    disclosed = [e for e in world.events if e["type"] == "ORIGIN_DISCLOSED"]
    assert len(disclosed) == expected_edges
    origins = labels_by_id(world)
    for event in disclosed:
        a, b = event["payload"]["report_a"], event["payload"]["report_b"]
        assert origins[a]["true_origin_group"] == origins[b]["true_origin_group"]
        assert event["visible_minute"] >= 35
    at_end = [edge for station in world.public_stations
              for edge in replay(world.events, station["station_id"], 1000)["disclosed_provenance"]]
    assert len(at_end) == expected_edges


def test_provenance_link_is_not_visible_before_its_disclosure():
    world = generate_world(configuration(provenance_disclosure_probability=1.0))
    event = next(e for e in world.events if e["type"] == "ORIGIN_DISCLOSED")
    station = event["station_id"]
    assert event["payload"] not in replay(world.events, station, event["visible_minute"] - 1)["disclosed_provenance"]
    assert event["payload"] in replay(world.events, station, event["visible_minute"])["disclosed_provenance"]


def test_changing_disclosure_rate_does_not_change_reports_or_hidden_origins():
    a = generate_world(configuration(provenance_disclosure_probability=0.0))
    b = generate_world(configuration(provenance_disclosure_probability=1.0))
    assert a.truth == b.truth
    assert a.hidden_labels == b.hidden_labels
    assert reports_by_id(a) == reports_by_id(b)


def test_redelivery_does_not_make_additional_contributors_or_origins():
    raw = copy.deepcopy(configuration().raw)
    raw["network"]["duplicate_delivery_probability"] = 1.0
    world = generate_world(ScenarioConfig(raw))
    assert sum(e["type"] == "REPORT_REDELIVERED" for e in world.events) == len(world.hidden_labels)
    for station in world.public_stations:
        snapshot = replay(world.events, station["station_id"], 1000)
        assert len(snapshot["reports"]) == len({e["payload"]["report_id"] for e in world.events
                                                  if e["type"] == "REPORT_DELIVERED" and e["station_id"] == station["station_id"]})


def test_partial_reporting_is_independent_from_document_source_error():
    world = generate_world(configuration(
        partial_report_probability=1.0,
        candidate_omission_probability=0.7,
        summary_omission_probability=0.7,
    ))
    assert all(label["is_partial_observation"] for label in world.hidden_labels)
    assert all(label["document_source_has_error"] for label in world.hidden_labels)
    assert any(label["matches_authentic_report"] is None for label in world.hidden_labels) or all(
        label["matches_authentic_report"] is False for label in world.hidden_labels
    )
    for report in reports_by_id(world).values():
        assert report["claimed_candidate_votes"]
        assert all(type(v) is int and v >= 0 for v in report["claimed_candidate_votes"].values())
        assert all(report[k] is None or type(report[k]) is int for k in SUMMARY)


def test_reproducible_public_events_and_hidden_labels(tmp_path):
    cfg = configuration()
    a, b = generate_world(cfg), generate_world(cfg)
    assert a == b
    write_world(a, cfg, tmp_path / "a")
    write_world(b, cfg, tmp_path / "b")
    assert (tmp_path / "a/public/events.jsonl").read_bytes() == (tmp_path / "b/public/events.jsonl").read_bytes()
    assert (tmp_path / "a/restricted/hidden_labels.json").read_bytes() == (tmp_path / "b/restricted/hidden_labels.json").read_bytes()
    assert verify_run(tmp_path / "a") == {
        "result": "PASS", "stations": 12, "reports": 53, "verified_files": 6,
    }


def test_public_events_and_replay_never_contain_privileged_source_metadata():
    world = generate_world(configuration(provenance_disclosure_probability=1.0))
    serialized = json.dumps(world.events) + json.dumps(replay(world.events, "ST-0001", 1000))
    for forbidden in (
        "true_origin_group", "document_source_has_error", "document_source_claimed_candidate_votes",
        "document_source_claimed_totals", "document_source_error_mechanism", "is_manipulated",
        "requested_document_source_error_mechanism", "matches_authentic_report",
    ):
        assert forbidden not in serialized
    assert "ORIGIN_DISCLOSED" in serialized


def test_replay_rejects_unapproved_hidden_origin_field():
    world = generate_world(configuration())
    events = copy.deepcopy(world.events)
    e = next(e for e in events if e["type"] == "REPORT_DELIVERED")
    e["payload"]["true_origin_group"] = "DELIBERATELY_LEAKED"
    with pytest.raises(ValueError, match="Unexpected payload fields"):
        replay(events, e["station_id"], 1000)


def test_evaluator_rejects_tampered_shared_origin_metadata_even_with_rehashed_manifest(tmp_path):
    cfg = configuration()
    write_world(generate_world(cfg), cfg, tmp_path / "run")
    file = tmp_path / "run/restricted/hidden_labels.json"
    records = json.loads(file.read_text(encoding="utf-8"))
    records[1]["document_source_claimed_candidate_votes"]["A"] += 1
    file.write_text(json.dumps(records), encoding="utf-8")
    manifest_file = tmp_path / "run/run_manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest["sha256"]["restricted/hidden_labels.json"] = hashlib.sha256(file.read_bytes()).hexdigest()
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(AssertionError):
        verify_run(tmp_path / "run")


def test_evaluator_checks_disclosed_relations_against_true_origins(tmp_path):
    cfg = configuration(shared_origin_probability=0.5, provenance_disclosure_probability=1.0)
    world = generate_world(cfg)
    write_world(world, cfg, tmp_path / "run")
    labels = labels_by_id(world)
    disclosures = [e for e in world.events if e["type"] == "ORIGIN_DISCLOSED"]
    all_by_station = defaultdict(list)
    for label in world.hidden_labels:
        all_by_station[label["station_id"]].append(label)
    target = next((e, new_label) for e in disclosures
                  for new_label in all_by_station[e["station_id"]]
                  if new_label["true_origin_group"] != labels[e["payload"]["report_a"]]["true_origin_group"])
    target_event, other = target
    events_file = tmp_path / "run/public/events.jsonl"
    events = [json.loads(line) for line in events_file.read_text(encoding="utf-8").splitlines()]
    altered = next(e for e in events if e["event_id"] == target_event["event_id"])
    altered["payload"]["report_b"] = other["report_id"]
    events_file.write_bytes(_jsonl_bytes(events))
    manifest_file = tmp_path / "run/run_manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    manifest["sha256"]["public/events.jsonl"] = hashlib.sha256(events_file.read_bytes()).hexdigest()
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(AssertionError):
        verify_run(tmp_path / "run")
