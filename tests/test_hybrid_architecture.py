"""Step 3.1: public-only hybrid architecture contracts; no model performance claims."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from hci_dec.consensus.contracts import build_consensus_context
from hci_dec.consensus.runner import load_public_context
from hci_dec.hybrid import (
    HYBRID_CONTRACT_VERSION, MODEL_VERSION, STAGES, AnomalyAssessment, CheckStatus,
    DecisionStatus, EvidenceQuality, ExplanationCertificate, HybridDecision, HybridInput,
    IntegrityFinding, ReleasedTrainingLabel, ReportRiskEstimate, SufficiencyAssessment,
    SupportBound, build_hybrid_input, fingerprint, inspect_hybrid_snapshot,
    validate_hybrid_decision,
)
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import write_world

ROOT = Path(__file__).parents[1]


def public_report(report_id="R-01", votes=None, *, capture=5, submission=6):
    return {
        "report_id": report_id, "station_id": "ST-TEST", "contest_id": "CONTEST",
        "contributor_id": "C-" + report_id,
        "eligible_for_consensus": True, "claimed_candidate_votes": votes or {"A": 20, "B": 30, "C": 50},
        "claimed_valid_votes": 100, "claimed_invalid_ballots": 1,
        "claimed_ballots_cast": 101, "capture_minute": capture,
        "submission_minute": submission, "evidence_ids": [],
    }


def context(*reports, cutoff=30, origins=None, evidence=None, event_ids=None):
    return build_consensus_context(
        public_contest={"contest_id": "CONTEST", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
        public_station={
            "station_id": "ST-TEST", "contest_id": "CONTEST", "region_id": "REG",
            "department_id": "DEP", "constituency_id": "CON", "polling_center_id": "PC",
            "registered_voters": 130,
        },
        observable_snapshot={
            "station_id": "ST-TEST", "cutoff_minute": cutoff,
            "reports": list(reports), "evidence": evidence or [],
            "disclosed_provenance": origins or [], "event_prefix_ids": event_ids or [],
        },
    )


def state(**kwargs):
    return build_hybrid_input(context(public_report()), **kwargs)


def cert(h, *, checks=None, pairs=(), reports=(), evidence=(), alternatives=(), model=None):
    return ExplanationCertificate(
        explanation_version="1.0", snapshot_sha256=h.snapshot_sha256,
        inference_rule_version="consensus-0.1", model_version=model or h.model_version,
        constraint_checks=checks if checks is not None else (
            IntegrityFinding("ST-TEST", "WHOLE_VECTOR_FEASIBILITY", CheckStatus.PASS, "1.0"),
        ),
        report_ids=reports, evidence_ids=evidence, disclosed_origin_pairs=pairs,
        alternative_vectors=alternatives, caveats=("Independence not established",),
        event_prefix_ids=h.observable.event_prefix_ids,
    )


def decision(h, *, status=DecisionStatus.VALIDATED, votes=None, certificate=None, gate=None):
    if votes is None and status in {DecisionStatus.VALIDATED, DecisionStatus.PROVISIONAL}:
        votes = (("A", 20), ("B", 30), ("C", 50))
    return HybridDecision(
        contest_id=h.observable.contest_id, station_id=h.observable.station_id,
        cutoff_minute=h.observable.cutoff_minute,
        status=status, reason="CONTRACT_TEST_ONLY", candidate_votes=votes,
        sufficiency=gate or SufficiencyAssessment(CheckStatus.PASS, "g-1"),
        explanation=certificate or cert(h),
    )


@pytest.fixture(scope="module")
def public_world(tmp_path_factory):
    base = tmp_path_factory.mktemp("step31-world") / "world"
    cfg = ScenarioConfig.load(ROOT / "configs" / "step1_smoke.yaml")
    world = generate_world(cfg)
    write_world(world, cfg, base)
    return base


def test_version_and_stages_are_frozen():
    assert HYBRID_CONTRACT_VERSION == "0.1"
    assert MODEL_VERSION == "architecture-0.1"
    assert len(STAGES) == 8 and len({s.stage_id for s in STAGES}) == 8
    assert all(not s.implemented for s in STAGES)
    assert [s.stage_id for s in STAGES] == [
        "INTEGRITY", "PATTERNS", "EVIDENCE", "RISK", "UNCERTAINTY",
        "CONSENSUS", "EXPLANATION", "ADAPTATION",
    ]


def test_stage_registry_serializable_without_algorithms():
    assert all(s.thesis_section and s.input_types and s.output_types for s in STAGES)
    assert json.loads(json.dumps([s.to_dict() for s in STAGES]))[0]["stage_id"] == "INTEGRITY"


def test_hybrid_context_matches_baseline_context_and_is_frozen():
    base = context(public_report())
    h = build_hybrid_input(base)
    assert h.observable is base
    assert h.observable.reports == base.reports
    with pytest.raises(FrozenInstanceError):
        h.model_version = "mutated"
    with pytest.raises(FrozenInstanceError):
        h.observable.reports[0].report_id = "mutated"


def test_fingerprint_deterministic():
    c = context(public_report(), event_ids=["EV-1"])
    assert fingerprint(c) == fingerprint(deepcopy(c))
    assert len(fingerprint(c)) == 64


def test_fingerprint_tracks_cutoff_and_report_content():
    a = context(public_report(), cutoff=10)
    b = context(public_report(), cutoff=11)
    c = context(public_report(votes={"A": 21, "B": 29, "C": 50}), cutoff=10)
    assert len({fingerprint(x) for x in (a, b, c)}) == 3


def test_fingerprint_tracks_provenance_and_event_prefix():
    a = context(public_report(), public_report("R-02"))
    b = context(public_report(), public_report("R-02"), origins=[{
        "report_a": "R-01", "report_b": "R-02", "relation": "SHARED_DOCUMENTARY_ORIGIN",
    }])
    d = context(public_report(), public_report("R-02"), event_ids=["EV-3"])
    assert len({fingerprint(x) for x in (a, b, d)}) == 3


def test_hybrid_fingerprint_tamper_rejected():
    h = state()
    with pytest.raises(ValueError, match="fingerprint"):
        replace(h, snapshot_sha256="0" * 64)


def test_hybrid_input_rejects_raw_world_and_dict():
    with pytest.raises(TypeError):
        build_hybrid_input({"truth": [1, 2, 3]})
    with pytest.raises(TypeError):
        HybridInput({"public": {}}, "0" * 64)


@pytest.mark.parametrize("version", ["", "../../private", "uses space", "bad%version", "étiquette"])
def test_hybrid_versions_fail_closed(version):
    with pytest.raises(ValueError):
        build_hybrid_input(context(), model_version=version)


@pytest.mark.parametrize("value", [-0.1, 1.01, float("nan"), float("inf"), True, "0.2"])
def test_anomaly_scores_type_checked_and_not_probabilities(value):
    with pytest.raises(ValueError):
        AnomalyAssessment("R-01", value, "model-v1")


def test_anomaly_contract_has_no_probability_field():
    score = AnomalyAssessment("R-01", 0.75, "model-v1")
    assert score.bounded_score == 0.75
    assert not hasattr(score, "probability")


@pytest.mark.parametrize("quality", [-0.2, 1.5, float("nan"), True])
def test_evidence_quality_invalid_value(quality):
    with pytest.raises(ValueError):
        EvidenceQuality("E-1", quality, 0.8, "assess-v1")


def test_evidence_quality_can_be_unknown_not_zero():
    quality = EvidenceQuality("E-1", None, None, "assess-v1")
    assert quality.completeness is None and quality.legibility is None


@pytest.mark.parametrize("kind,calibration,ok", [
    ("UNCALIBRATED_SCORE", None, True),
    ("UNCALIBRATED_SCORE", "cal-v1", False),
    ("CALIBRATED_REPORT_MANIPULATION_PROBABILITY", None, False),
    ("CALIBRATED_REPORT_MANIPULATION_PROBABILITY", "cal-v1", True),
    ("STATION_AUTHENTICITY_PROBABILITY", "cal-v1", False),
])
def test_risk_semantics_no_silent_probability_conversion(kind, calibration, ok):
    if ok:
        assert ReportRiskEstimate("R-01", 0.3, kind, "model-v1", calibration).kind == kind
    else:
        with pytest.raises(ValueError):
            ReportRiskEstimate("R-01", 0.3, kind, "model-v1", calibration)


@pytest.mark.parametrize("lower,upper", [(-0.1, 0.5), (0.6, 0.5), (0.5, 1.1), (float("nan"), 0.9)])
def test_support_bounds_reject_ill_formed_intervals(lower, upper):
    with pytest.raises(ValueError):
        SupportBound("hypothesis-1", lower, upper, "uncertainty-v1")


def test_support_bound_separate_from_report_risk():
    bound = SupportBound("OUTSIDE_UNREPORTED_RESULT", 0.2, 0.9, "uncertainty-v1")
    assert not hasattr(bound, "report_id")
    assert bound.lower == 0.2


def test_sufficiency_gate_rejects_undocumented_pass():
    with pytest.raises(ValueError):
        SufficiencyAssessment(CheckStatus.PASS, "gate-v1", ("MISSING_DOCUMENT",))


def test_unknown_sufficiency_is_explicit():
    assert SufficiencyAssessment(CheckStatus.UNKNOWN, "gate-v1", ("MISSING_DOCUMENT",)).status is CheckStatus.UNKNOWN


def test_validated_decision_requires_gate():
    h = state()
    with pytest.raises(ValueError, match="sufficiency"):
        decision(h, gate=SufficiencyAssessment(CheckStatus.UNKNOWN, "gate-v1"))


@pytest.mark.parametrize("status", [DecisionStatus.ABSTAIN, DecisionStatus.REVIEW])
def test_nonselection_states_have_no_vote_vector(status):
    h = state()
    d = decision(h, status=status)
    assert d.candidate_votes is None
    validate_hybrid_decision(d, h)


@pytest.mark.parametrize("status", [DecisionStatus.VALIDATED, DecisionStatus.PROVISIONAL])
def test_selected_states_require_vote_vector(status):
    h = state()
    with pytest.raises(ValueError, match="full vector"):
        HybridDecision(h.observable.contest_id, h.observable.station_id, h.observable.cutoff_minute,
                       status, "NO_VECTOR", None, SufficiencyAssessment(CheckStatus.PASS, "gate-v1"), cert(h))


def test_selected_vector_is_complete_and_feasible():
    h = state()
    validate_hybrid_decision(decision(h), h)
    with pytest.raises(ValueError, match="registered-voter"):
        validate_hybrid_decision(decision(h, votes=(("A", 100), ("B", 90), ("C", 50))), h)
    with pytest.raises(ValueError, match="canonical order"):
        validate_hybrid_decision(decision(h, votes=(("B", 30), ("A", 20), ("C", 50))), h)
    with pytest.raises(ValueError, match="nonnegative"):
        validate_hybrid_decision(decision(h, votes=(("A", -1), ("B", 30), ("C", 50))), h)


def test_revision_scope_mismatch_and_snapshot_mismatch():
    h = state()
    d = decision(h)
    with pytest.raises(ValueError, match="scope"):
        validate_hybrid_decision(replace(d, cutoff_minute=31), h)
    with pytest.raises(ValueError, match="original input"):
        validate_hybrid_decision(replace(d, explanation=replace(d.explanation, snapshot_sha256="0" * 64)), h)


def test_provenance_certificate_cannot_reference_undisclosed_links():
    h = state()
    with pytest.raises(ValueError, match="undisclosed"):
        validate_hybrid_decision(decision(h, certificate=cert(h, pairs=(("R-01", "R-02"),))), h)


def test_certificate_cannot_reference_future_or_unknown_evidence():
    h = state()
    with pytest.raises(ValueError, match="unknown"):
        validate_hybrid_decision(decision(h, certificate=cert(h, reports=("R-FUTURE",))), h)
    with pytest.raises(ValueError, match="unknown"):
        validate_hybrid_decision(decision(h, certificate=cert(h, evidence=("E-FUTURE",))), h)


def test_certificate_can_reference_visible_report_and_origin():
    c = context(public_report(), public_report("R-02"), origins=[{
        "report_a": "R-01", "report_b": "R-02", "relation": "SHARED_DOCUMENTARY_ORIGIN",
    }])
    h = build_hybrid_input(c)
    d = decision(h, certificate=cert(h, pairs=(("R-01", "R-02"),), reports=("R-01",)))
    validate_hybrid_decision(d, h)


def test_validated_decision_requires_explicit_feasibility_check():
    h = state()
    with pytest.raises(ValueError, match="feasibility"):
        validate_hybrid_decision(decision(h, certificate=cert(h, checks=())), h)


def test_validated_decision_rejects_failed_hard_check():
    h = state()
    checks = (
        IntegrityFinding("ST-TEST", "WHOLE_VECTOR_FEASIBILITY", CheckStatus.PASS, "1.0"),
        IntegrityFinding("R-01", "MISSING_REQUIRED_EVIDENCE", CheckStatus.FAIL, "1.0"),
    )
    with pytest.raises(ValueError, match="failed"):
        validate_hybrid_decision(decision(h, certificate=cert(h, checks=checks)), h)


def test_decision_serialization_stable_and_json_compatible():
    h = state()
    d = decision(h)
    payload = d.to_dict()
    assert payload["status"] == "VALIDATED"
    assert payload["method_id"] == "HCI-DEC"
    assert payload["contract_version"] == HYBRID_CONTRACT_VERSION
    assert payload["candidate_votes"] == {"A": 20, "B": 30, "C": 50}
    assert json.loads(json.dumps(payload))["explanation"]["model_version"] == MODEL_VERSION


@pytest.mark.parametrize("release,cutoff,partition", [(10, 9, "TRAIN"), (10, -1, "TRAIN"), (10, 11, "EVALUATION")])
def test_training_release_denies_future_feedback_and_eval_labels(release, cutoff, partition):
    with pytest.raises(ValueError):
        ReleasedTrainingLabel("R-01", "MANIPULATED", release, cutoff, partition, "REL-1")


def test_training_release_allows_properly_timed_training_feedback():
    label = ReleasedTrainingLabel("R-01", "NOT_MANIPULATED", 10, 10, "TRAIN", "REL-1")
    assert label.training_cutoff_minute == 10
    assert not hasattr(state(), "training_labels")


def test_hybrid_summary_has_no_truth_labels_or_probabilities():
    h = state()
    payload = h.to_summary()
    assert set(payload) == {
        "contract_version", "method_id", "model_version", "contest_id", "station_id",
        "cutoff_minute", "snapshot_sha256", "observation_counts",
    }
    assert not any(k in json.dumps(payload).lower() for k in ("hidden_label", "authentic_votes", "risk_score"))


def test_missing_fields_and_hidden_injection_rejected_by_shared_boundary():
    base_contest = {"contest_id": "CONTEST", "rule_set": "single_choice", "candidates": ["A", "B", "C"]}
    base_station = {"station_id": "ST-TEST", "contest_id": "CONTEST", "region_id": "REG", "department_id": "DEP",
                    "constituency_id": "CON", "polling_center_id": "PC", "registered_voters": 130}
    snapshot = {"station_id": "ST-TEST", "cutoff_minute": 10, "reports": [public_report()],
                "evidence": [], "disclosed_provenance": [], "event_prefix_ids": []}
    for injected, obj in (("authentic_candidate_votes", base_station), ("hidden_manipulation_label", snapshot)):
        tampered = deepcopy(obj)
        tampered[injected] = {"A": 20, "B": 30, "C": 50}
        with pytest.raises(ValueError):
            build_consensus_context(public_contest=base_contest,
                public_station=tampered if obj is base_station else base_station,
                observable_snapshot=tampered if obj is snapshot else snapshot)


def test_future_provenance_cannot_enter_hybrid_directly():
    with pytest.raises(ValueError):
        context(public_report(), origins=[{
            "report_a": "R-01", "report_b": "R-FUTURE", "relation": "SHARED_DOCUMENTARY_ORIGIN",
        }])


def test_public_runner_reports_no_inference_and_deterministic(public_world):
    public = public_world / "public"
    a = inspect_hybrid_snapshot(public, "ST-0001", 1000)
    b = inspect_hybrid_snapshot(public, "ST-0001", 1000)
    assert a == b
    assert a["execution_status"] == "CONTRACTS_ONLY"
    assert a["assessment_status"] == a["decision_status"] == "NOT_EXECUTED"
    assert a["method_id"] == "HCI-DEC"
    assert all(not stage["implemented"] for stage in a["stages"])


def test_hybrid_is_bound_to_baseline_context(public_world):
    public = public_world / "public"
    baseline = load_public_context(public, "ST-0001", 1000)
    result = inspect_hybrid_snapshot(public, "ST-0001", 1000)
    assert result["snapshot_sha256"] == fingerprint(baseline)
    from hci_dec.consensus.integration import run_baselines
    assert result["snapshot_sha256"] == run_baselines(baseline)["snapshot_sha256"]
    assert result["observation_counts"]["reports"] == len(baseline.reports)
    assert result["observation_counts"]["event_prefix"] == len(baseline.event_prefix_ids)


def test_time_prefix_hash_changes(public_world):
    public = public_world / "public"
    early = inspect_hybrid_snapshot(public, "ST-0001", 0)
    later = inspect_hybrid_snapshot(public, "ST-0001", 1000)
    assert early["observation_counts"]["event_prefix"] == 0
    assert early["snapshot_sha256"] != later["snapshot_sha256"]


def test_public_only_copy_works_without_restricted_stores(public_world, tmp_path):
    public_only = tmp_path / "public"
    shutil.copytree(public_world / "public", public_only)
    result = inspect_hybrid_snapshot(public_only, "ST-0001", 1000)
    assert result["execution_status"] == "CONTRACTS_ONLY"
    assert not (tmp_path / "restricted").exists()


def test_cli_public_snapshot_json(public_world):
    completed = subprocess.run([
        sys.executable, "-m", "hci_dec.cli", "hybrid-inspect", "--public-dir", str(public_world / "public"),
        "--station", "ST-0001", "--cutoff", "1000",
    ], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["method_id"] == "HCI-DEC" and result["decision_status"] == "NOT_EXECUTED"
    assert "selected_candidate_votes" not in result


def test_cli_help_and_legacy_methods_unchanged():
    completed = subprocess.run([sys.executable, "-m", "hci_dec.cli", "--help"], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    assert all(f"consensus-b{i}" in completed.stdout for i in range(4))
    assert "hybrid-inspect" in completed.stdout
    assert "70%" in completed.stdout


def test_unknown_station_fails_closed(public_world):
    with pytest.raises(ValueError):
        inspect_hybrid_snapshot(public_world / "public", "ST-MISSING", 1000)


def test_negative_cutoff_fails_closed(public_world):
    with pytest.raises(ValueError):
        inspect_hybrid_snapshot(public_world / "public", "ST-0001", -1)


def test_portable_inspection_schema_agrees_with_cli_contract(public_world):
    schema = json.loads((ROOT / "docs/schemas/hybrid_inspection_v0_1.schema.json").read_text(encoding="utf-8"))
    output = inspect_hybrid_snapshot(public_world / "public", "ST-0001", 1000)
    assert schema["$schema"].endswith("2020-12/schema")
    assert set(schema["required"]) == set(output)
    assert schema["properties"]["execution_status"]["const"] == "CONTRACTS_ONLY"
    assert set(schema["properties"]["observation_counts"]["required"]) == set(output["observation_counts"])
    assert set(schema["properties"]["stages"]["items"]["required"]) == set(output["stages"][0])


def test_portable_decision_schema_agrees_with_serialized_contract():
    schema = json.loads((ROOT / "docs/schemas/hybrid_decision_v0_1.schema.json").read_text(encoding="utf-8"))
    output = decision(state()).to_dict()
    assert set(schema["required"]) == set(output)
    assert set(schema["properties"]["explanation"]["required"]) == set(output["explanation"])
    assert set(schema["properties"]["sufficiency"]["required"]) == set(output["sufficiency"])
    assert schema["properties"]["status"]["enum"] == ["VALIDATED", "PROVISIONAL", "ABSTAIN", "REVIEW"]


def test_explanation_rejects_event_not_in_prefix():
    h = state()
    bad_cert = replace(cert(h), event_prefix_ids=("EV-FUTURE",))
    with pytest.raises(ValueError, match="event-prefix"):
        validate_hybrid_decision(decision(h, certificate=bad_cert), h)
