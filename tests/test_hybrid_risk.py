"""Step 3.3: observable-only integrity, pattern and uncalibrated risk tests."""
from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from copy import deepcopy
from pathlib import Path
import json
import shutil
import subprocess
import sys

import pytest

from hci_dec.consensus.contracts import build_consensus_context
from hci_dec.consensus.runner import load_public_context
from hci_dec.hybrid.contracts import CheckStatus, build_hybrid_input, fingerprint
from hci_dec.hybrid.evidence import assess_evidence_and_provenance
from hci_dec.hybrid.risk import (
    ScreeningRule, INTEGRITY_VERSION, PATTERN_VERSION, RISK_VERSION,
    check_report_integrity, screen_report_risk,
)
from hci_dec.hybrid.risk_runner import inspect_risk_snapshot
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import write_world

ROOT = Path(__file__).parents[1]


def report(rid, votes=None, *, valid=60, invalid=2, cast=62, evidence=(), eligible=True, minute=3):
    return {
        "report_id": rid, "station_id": "ST-X", "contest_id": "CON-X",
        "contributor_id": "C-" + rid, "eligible_for_consensus": eligible,
        "claimed_candidate_votes": {"A": 10, "B": 20, "C": 30} if votes is None else votes,
        "claimed_valid_votes": valid, "claimed_invalid_ballots": invalid,
        "claimed_ballots_cast": cast, "capture_minute": minute-1,
        "submission_minute": minute, "evidence_ids": list(evidence),
    }


def ev(eid, rid, *, q=.7):
    return {"evidence_id": eid, "report_id": rid, "document_type": "SURROGATE",
            "legibility": q, "completeness": q}


def origin(a, b):
    return {"report_a": a, "report_b": b, "relation": "SHARED_DOCUMENTARY_ORIGIN"}


def context(*reports, cutoff=30, evidence=(), origins=(), registered=130, event_ids=()):
    return build_consensus_context(
        public_contest={"contest_id": "CON-X", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
        public_station={"station_id": "ST-X", "contest_id": "CON-X", "region_id": "R",
                        "department_id": "D", "constituency_id": "C", "polling_center_id": "P",
                        "registered_voters": registered},
        observable_snapshot={"station_id": "ST-X", "cutoff_minute": cutoff,
                             "reports": list(reports), "evidence": list(evidence),
                             "disclosed_provenance": list(origins), "event_prefix_ids": list(event_ids)},
    )


def assess(*reports, **kwargs):
    c = context(*reports, **kwargs)
    return screen_report_risk(build_hybrid_input(c, model_version="risk-screen-0.1"))


def find(result, rid):
    return next(r for r in result.reports if r.report_id == rid)


def feature(result, rid, name):
    return next(f for f in find(result, rid).features if f.feature_id == name)


def checks(result, rid):
    return {c.check_id: c.status for c in find(result, rid).integrity_findings}


def test_empty_cutoff():
    r = assess()
    j = r.to_dict()
    assert j["reports"] == []
    assert j["report_manipulation_probabilities"] is None
    assert j["decision_status"] == "NOT_EXECUTED"
    assert j["calibration_status"] == "NOT_PERFORMED"


def test_full_consistent_report_has_no_violation():
    x = assess(report("R1"))
    assert set(checks(x, "R1").values()) == {CheckStatus.PASS}
    assert feature(x, "R1", "integrity_violation_fraction").value == 0
    assert find(x,"R1").risk_estimate.kind == "UNCALIBRATED_SCORE"


def test_valid_totals_missing_are_unknown_not_fail():
    x = assess(report("R1", valid=None, invalid=None, cast=None))
    c = checks(x, "R1")
    assert c["CANDIDATE_VALID_VOTES_CONSISTENCY"] is CheckStatus.UNKNOWN
    assert c["VALID_INVALID_BALLOT_SUM"] is CheckStatus.UNKNOWN
    assert c["CLAIMED_TOTAL_REGISTERED_BOUND"] is CheckStatus.UNKNOWN
    assert c["CLAIMED_VALID_INVALID_REGISTERED_BOUND"] is CheckStatus.UNKNOWN
    assert feature(x, "R1", "integrity_violation_fraction").value == 0


def test_partial_counts_do_not_require_equality():
    x = assess(report("R1", {"A": 10, "B": 20}))
    assert checks(x,"R1")["CANDIDATE_VALID_VOTES_CONSISTENCY"] is CheckStatus.PASS
    assert feature(x,"R1","candidate_missing_fraction").value == pytest.approx(1/3)


def test_partial_missing_valid_is_unknown():
    x = assess(report("R1", {"A": 10}, valid=None, invalid=None, cast=None))
    assert checks(x,"R1")["CANDIDATE_VALID_VOTES_CONSISTENCY"] is CheckStatus.UNKNOWN


@pytest.mark.parametrize("kw,check_id", [
    ({"valid":61}, "CANDIDATE_VALID_VOTES_CONSISTENCY"),
    ({"cast":63}, "VALID_INVALID_BALLOT_SUM"),
    ({"cast":200}, "CLAIMED_TOTAL_REGISTERED_BOUND"),
    ({"valid":125, "invalid":10}, "CLAIMED_VALID_INVALID_REGISTERED_BOUND"),
])
def test_arithmetic_contradictions_are_fail_not_fraud(kw,check_id):
    x = assess(report("R1", **kw))
    assert checks(x,"R1")[check_id] is CheckStatus.FAIL
    assert find(x,"R1").risk_estimate.kind == "UNCALIBRATED_SCORE"


def test_candidate_sum_exceeds_registered():
    x = assess(report("R1", {"A": 100,"B": 100,"C": 100}))
    assert checks(x,"R1")["REPORTED_CANDIDATE_SUM_BOUND"] is CheckStatus.FAIL


def test_partial_claim_exceeds_valid():
    x = assess(report("R1", {"A": 65}, valid=60))
    assert checks(x,"R1")["CANDIDATE_VALID_VOTES_CONSISTENCY"] is CheckStatus.FAIL


def test_all_checks_retain_rule_and_report_trace():
    r = find(assess(report("R1")), "R1")
    assert len(r.integrity_findings) == 5
    assert all(x.subject_id=="R1" and x.rule_version==INTEGRITY_VERSION for x in r.integrity_findings)


@pytest.mark.parametrize("params", [
    {"integrity_weight":-1}, {"pattern_weight":float("nan")},
    {"documentary_weight":float("inf")}, {"integrity_weight":True},
    {"integrity_weight":0,"pattern_weight":0,"documentary_weight":0},
    {"candidate_disagreement_scale":0}, {"candidate_disagreement_scale":float("nan")},
    {"candidate_disagreement_scale":True}, {"version":"wrong"},
])
def test_invalid_screening_rule(params):
    with pytest.raises(ValueError):
        ScreeningRule(**params)


def test_documentary_absence_is_unknown_not_zero():
    x = assess(report("R1", evidence=("E-1",)))
    assert feature(x,"R1","documentary_quality_deficit").value is None
    assert "DOCUMENTARY" in find(x,"R1").unavailable_detector_families
    assert "DOCUMENTARY" not in find(x,"R1").active_detector_families


def test_no_evidence_declared_is_unknown():
    x = assess(report("R1"))
    assert feature(x,"R1","documentary_quality_deficit").value is None


def test_visible_documentary_deficit():
    x = assess(report("R1", evidence=("E-1",)), evidence=(ev("E-1","R1",q=.5),))
    assert feature(x,"R1","documentary_quality_deficit").value == pytest.approx(.5)
    assert "DOCUMENTARY" in find(x,"R1").active_detector_families
    assert feature(x,"R1","documentary_quality_deficit").source_evidence_ids == ("E-1",)


def test_feature_trace_to_report():
    x = assess(report("R1"))
    f = feature(x,"R1","integrity_violation_fraction")
    assert f.source_report_ids == ("R1",)
    assert f.interpretation


def test_ineligible_report_still_screened_but_not_used_as_consensus_reference():
    x = assess(report("R1"), report("R2",eligible=False), report("R3"), report("R4"))
    assert len(x.reports)==4
    assert find(x,"R2").risk_estimate.kind == "UNCALIBRATED_SCORE"
    assert feature(x,"R1","cross_component_disagreement").value is not None


def test_unknown_reference_if_fewer_than_two_other_components():
    x = assess(report("R1"), report("R2"))
    assert feature(x,"R1","cross_component_disagreement").value is None


def test_disagreement_does_not_use_own_report_as_reference():
    x = assess(report("R1", {"A": 12,"B": 18,"C": 30}),
               report("R2"), report("R3"))
    f = feature(x,"R1","cross_component_disagreement")
    assert f.value is not None and f.value > 0
    assert "R1" in f.source_report_ids
    assert {"R2","R3"} <= set(f.source_report_ids)


def test_unknown_origin_is_not_independence_certificate():
    j = assess(report("R1"), report("R2"), report("R3")).to_dict()
    assert "INDEPENDENT" not in json.dumps(j)


def test_copying_known_shared_origin_does_not_change_other_report_disagreement():
    r1, r2, r3 = report("R1"), report("R2"), report("R3", {"A": 11,"B": 19,"C": 30})
    base = assess(r1,r2,r3)
    new = assess(r1,r2,r3,report("R4"), origins=(origin("R2","R4"),))
    assert feature(base,"R3","cross_component_disagreement").value == feature(new,"R3","cross_component_disagreement").value


def test_transitive_copies_count_once():
    x = assess(report("R1"),report("R2"),report("R3"),report("R4"),
               origins=(origin("R1","R2"), origin("R2","R3")))
    assert find(x,"R1").observed_component_id == find(x,"R3").observed_component_id
    assert feature(x,"R4","cross_component_disagreement").value is None


def test_conflicting_component_not_reference():
    x = assess(report("R1"),report("R2", {"A": 9,"B": 21,"C":30}),report("R3"),report("R4"),
               origins=(origin("R1","R2"),))
    assert feature(x,"R3","cross_component_disagreement").value is None


def test_numeric_disagreement_is_not_authenticated_truth_distance():
    j = assess(report("R1"), report("R2"), report("R3")).to_dict()
    assert j["vector_authenticity_probabilities"] is None
    assert "truth" not in j


def test_order_invariance_of_reports_and_relations():
    a,b,c = report("R1"),report("R2"),report("R3")
    x = assess(a,b,c,origins=(origin("R1","R2"),)).to_dict()["reports"]
    y = assess(c,b,a,origins=(origin("R2","R1"),)).to_dict()["reports"]
    assert x == y


def test_score_not_calibration_and_between_zero_one():
    x = assess(report("R1"), report("R2"), report("R3"))
    for r in x.reports:
        assert 0 <= r.risk_estimate.value <= 1
        assert r.risk_estimate.calibration_id is None
        assert r.anomaly_assessment.detector_version == PATTERN_VERSION
        assert r.risk_estimate.model_version == RISK_VERSION
        assert r.to_dict()["risk_estimate"]["calibration_id"] is None


def test_weights_reweighted_over_available_families():
    x = assess(report("R1"))
    d = dict(find(x,"R1").normalized_active_weights)
    assert sum(d.values()) == pytest.approx(1)
    assert set(d) == {"INTEGRITY", "PATTERNS"}
    assert d["INTEGRITY"] == pytest.approx(.4/.75)


def test_nondefault_weight_ablation_is_traceable():
    s=build_hybrid_input(context(report("R1")), model_version="risk-screen-0.1")
    x=screen_report_risk(s,rule=ScreeningRule(integrity_weight=0,pattern_weight=1,documentary_weight=0))
    assert dict(x.reports[0].normalized_active_weights) == {"PATTERNS":1.0}


def test_no_available_weighted_detector_fails_closed():
    s=build_hybrid_input(context(report("R1")),model_version="risk-screen-0.1")
    with pytest.raises(ValueError, match="No available"):
        screen_report_risk(s,rule=ScreeningRule(integrity_weight=0,pattern_weight=0,documentary_weight=1))


def test_immutability_of_result_and_rule():
    result=assess(report("R1"))
    with pytest.raises(FrozenInstanceError):
        result.reports[0].risk_estimate.value=.5
    with pytest.raises(FrozenInstanceError):
        result.rule.pattern_weight=.5


def test_wrong_evidence_state_rejected():
    s=build_hybrid_input(context(report("R1")),model_version="risk-screen-0.1")
    other=build_hybrid_input(context(report("R2")),model_version="risk-screen-0.1")
    with pytest.raises(ValueError):
        screen_report_risk(s,evidence=assess_evidence_and_provenance(other))


def test_wrong_input_type_and_rule_type_rejected():
    with pytest.raises(TypeError):
        screen_report_risk({"restricted":{}})
    s=build_hybrid_input(context(report("R1")),model_version="risk-screen-0.1")
    with pytest.raises(TypeError):
        screen_report_risk(s,rule={})


def test_hidden_payload_rejected_at_public_contract():
    c=report("R1")
    c["manipulation_label"]="MANIPULATED"
    with pytest.raises((ValueError,TypeError)):
        context(c)


def test_schema_exists_and_describes_uncalibrated_output():
    s=json.loads((ROOT/"docs"/"schemas"/"hybrid_risk_v0_1.schema.json").read_text(encoding="utf-8"))
    assert s["$schema"].endswith("2020-12/schema")
    assert s["properties"]["calibration_status"]["const"] == "NOT_PERFORMED"
    assert s["properties"]["report_manipulation_probabilities"]["type"] == "null"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base=tmp_path_factory.mktemp("risk-world")/"world"
    cfg=ScenarioConfig.load(ROOT/"configs"/"step1_corrections.yaml")
    write_world(generate_world(cfg),cfg,base)
    return base


def test_real_simulated_public_events(world):
    result=inspect_risk_snapshot(world/"public","ST-0001",1000)
    assert result["observation_counts"]["reports"] == len(result["reports"])
    assert result["report_manipulation_probabilities"] is None
    assert result["snapshot_sha256"] == fingerprint(load_public_context(world/"public","ST-0001",1000))


def test_cutoff_zero(world):
    result=inspect_risk_snapshot(world/"public","ST-0001",0)
    assert result["observation_counts"]["reports"] == 0
    assert result["reports"] == []


def test_temporal_corrections_recompute_features(world):
    early=inspect_risk_snapshot(world/"public","ST-0001",26)
    later=inspect_risk_snapshot(world/"public","ST-0001",27)
    assert early["snapshot_sha256"] != later["snapshot_sha256"]
    # The corrected effective report remains the same identity with revised visible fields.
    before={r["report_id"]:r for r in early["reports"]}
    after={r["report_id"]:r for r in later["reports"]}
    assert "R-000001" in before and "R-000001" in after
    assert next(f["value"] for f in before["R-000001"]["features"] if f["feature_id"]=="candidate_missing_fraction") != next(f["value"] for f in after["R-000001"]["features"] if f["feature_id"]=="candidate_missing_fraction")


def test_cli_help_and_direct_subprocess(world):
    help_result=subprocess.run([sys.executable,"-m","hci_dec.cli","--help"], capture_output=True,text=True,check=True)
    assert "hybrid-risk" in help_result.stdout
    run=subprocess.run([sys.executable,"-m","hci_dec.cli","hybrid-risk","--public-dir",str(world/"public"),"--station","ST-0001","--cutoff","1000"],capture_output=True,text=True,check=True)
    j=json.loads(run.stdout)
    assert j["method_id"]=="HCI-DEC"
    assert j["execution_status"]=="DESCRIPTIVE_UNCALIBRATED_SCREENING_ONLY"


def test_cli_without_restricted_directory(world,tmp_path):
    root=tmp_path/"public"
    shutil.copytree(world/"public",root)
    j=inspect_risk_snapshot(root,"ST-0001",1000)
    assert j["reports"]
    assert j["calibration_status"]=="NOT_PERFORMED"


def test_json_roundtrip_and_rule_metadata():
    j=assess(report("R1")).to_dict()
    z=json.loads(json.dumps(j,allow_nan=False))
    assert z["screening_rule"]["weights_semantics"] == "ILLUSTRATIVE_NOT_TRAINED_OR_CALIBRATED"
    assert z["assessment_status"] == "EXECUTED"
    assert "risk_estimate" in z["reports"][0]


def test_no_unknown_future_references():
    j=assess(report("R1"), report("R2"), report("R3"), origins=(origin("R1","R2"),)).to_dict()
    ids={r["report_id"] for r in j["reports"]}
    for rec in j["reports"]:
        for f in rec["features"]:
            assert set(f["source_report_ids"]) <= ids
            assert set(tuple(p) for p in f["source_disclosed_pairs"]) <= {("R1","R2")}
