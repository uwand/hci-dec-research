"""Step 1 functional audit checks (engineering tests, not hypothesis tests)."""

from copy import deepcopy
from pathlib import Path
import json

import pytest

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.functional_audit import (
    AUDIT_SCHEMA, FORBIDDEN_METHOD_KEYS, _check_negative_injection,
    _check_replay, _nested_keys, audit_plan, render_audit_markdown, write_audit,
)
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.scenario_plan import ScenarioPlan, generate_plan
from hci_dec.simulation.stores import read_jsonl

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def fixture(tmp_path_factory):
    root = tmp_path_factory.mktemp("functional-audit") / "plan"
    generate_plan(ScenarioPlan.load(ROOT / "configs/step1_scenarios.yaml"), root)
    result = audit_plan(root)
    return root, result


def test_audit_schema_and_counts(fixture):
    _, result = fixture
    assert result["audit_schema"] == AUDIT_SCHEMA
    assert result["validated_plan"]["result"] == "PASS"
    assert result["validated_plan"]["worlds"] == 18
    assert result["validated_plan"]["stations"] == 216
    assert result["validated_plan"]["reports"] == 1102


def test_statuses_do_not_overclaim_hypothesis_readiness(fixture):
    _, result = fixture
    axes = {x["axis"]: x["status"] for x in result["axes"]}
    assert axes == {"A1": "PASS", "A2": "PASS", "A3": "PARTIAL", "A4": "PASS", "A5": "PARTIAL", "A6": "PENDING"}
    assert "CONDITIONAL" in result["result"]


def test_report_prefixes_exercised(fixture):
    _, result = fixture
    assert result["tested_station_time_prefixes"] >= result["validated_plan"]["stations"]


def test_regime_classification_covers_every_phase(fixture):
    _, result = fixture
    assert set(result["observed_mechanisms_by_regime"]) == {f"S{i}" for i in range(7)} | {"S7/pre_shift", "S7/post_shift"}


@pytest.mark.parametrize("metric", ["reports", "stations", "worlds"])
def test_regime_aggregation_matches_plan_total(fixture, metric):
    _, result = fixture
    assert sum(row[metric] for row in result["observed_mechanisms_by_regime"].values()) == result["validated_plan"][metric]


def test_s0_no_generated_manipulations(fixture):
    _, result = fixture
    assert result["observed_mechanisms_by_regime"]["S0"]["manipulated_reports"] == 0


def test_s3_expected_coordinated_cases_appear(fixture):
    _, result = fixture
    assert result["observed_mechanisms_by_regime"]["S3"]["coordinated_reports"] > 0


def test_s5_partial_reports_appear(fixture):
    _, result = fixture
    assert result["observed_mechanisms_by_regime"]["S5"]["partial_reports"] > 0


def test_s6_corrections_and_disclosures_appear(fixture):
    _, result = fixture
    assert result["observed_mechanisms_by_regime"]["S6"]["corrected_reports"] > 0
    assert result["observed_mechanisms_by_regime"]["S6"]["provenance_disclosures"] > 0


def test_replay_returns_independent_deeply_nested_records():
    events = generate_world(ScenarioConfig.load(ROOT / "configs/step1_smoke.yaml")).events
    station = events[0]["station_id"]
    snapshot = replay(events, station, 10_000)
    assert snapshot["reports"]
    original = deepcopy(events)
    snapshot["reports"][0]["claimed_candidate_votes"]["INJECTED"] = 333
    snapshot["reports"][0]["claimed_ballots_cast"] = 12345
    assert events == original
    assert replay(events, station, 10_000) != snapshot


def test_replay_evidence_and_disclosed_origin_are_independent():
    events = generate_world(ScenarioConfig.load(ROOT / "configs/step1_shared_origins.yaml")).events
    source = next(e for e in events if e["type"] == "REPORT_DELIVERED")
    station = source["station_id"]
    snap = replay(events, station, 10_000)
    original = deepcopy(events)
    assert snap["evidence"]
    snap["evidence"][0]["legibility"] = 1_000
    if snap["disclosed_provenance"]:
        snap["disclosed_provenance"][0]["relation"] = "CORRUPTED"
    assert events == original


def test_temporal_probe_checks_each_distinct_visible_minute():
    events = generate_world(ScenarioConfig.load(ROOT / "configs/step1_corrections.yaml")).events
    station = next(e["station_id"] for e in events if e["type"] == "REPORT_CORRECTED")
    result = _check_replay(events, station)
    assert result["events_at_station"] > 1
    assert result["cutoffs_tested"] > 1


def test_negative_hidden_field_injection_rejected():
    events = generate_world(ScenarioConfig.load(ROOT / "configs/step1_smoke.yaml")).events
    _check_negative_injection(events)


def test_hidden_keys_not_present_in_public_events():
    events = generate_world(ScenarioConfig.load(ROOT / "configs/step1_coordinated.yaml")).events
    assert not (_nested_keys(events) & FORBIDDEN_METHOD_KEYS)


def test_audit_markdown_contains_qualifications_but_not_truth(fixture):
    _, result = fixture
    report = render_audit_markdown(result)
    assert "## Compliance axes" in report
    assert "**PARTIAL**" in report
    assert "**PENDING**" in report
    assert "No H1–H5" in report
    assert "true_origin_group" not in report


def test_audit_json_does_not_include_individual_hidden_labels(fixture):
    _, result = fixture
    assert not (_nested_keys(result) & FORBIDDEN_METHOD_KEYS)
    assert not any("candidate_votes" in str(w) for w in result["worlds"])


def test_audit_write_requires_fresh_target(tmp_path, fixture):
    _, result = fixture
    report_paths = write_audit(result, tmp_path / "audit")
    assert Path(report_paths["json"]).exists()
    assert Path(report_paths["markdown"]).exists()
    assert json.loads(Path(report_paths["json"]).read_text(encoding="utf-8")) == result
    with pytest.raises(FileExistsError):
        write_audit(result, tmp_path / "audit")


def test_checksum_tamper_prevents_audit(tmp_path, fixture):
    root, _ = fixture
    # Localized corruption test: point to a deliberately malformed copy of a
    # checked input without editing the shared module-level fixture.
    from shutil import copytree
    altered = tmp_path / "corrupted"
    copytree(root, altered)
    plan = altered / "plan.yaml"
    plan.write_text(plan.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        audit_plan(altered, verify_regeneration=False)


def test_audit_without_regeneration_is_marked_as_less_complete(fixture):
    root, _ = fixture
    result = audit_plan(root, verify_regeneration=False)
    a4 = next(x for x in result["axes"] if x["axis"] == "A4")
    assert "not checked" in a4["basis"]


def test_new_world_manifest_identifies_audited_software_version(tmp_path):
    from hci_dec.simulation.stores import write_world, verify_run
    config = ScenarioConfig.load(ROOT / "configs/step1_smoke.yaml")
    world = generate_world(config)
    manifest = write_world(world, config, tmp_path / "run")
    assert manifest["runtime"]["simulator"] == "0.2.7"
    assert verify_run(tmp_path / "run")["result"] == "PASS"
