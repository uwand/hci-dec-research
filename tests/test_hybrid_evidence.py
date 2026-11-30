"""Step 3.2 public-only evidence and provenance stage / regression tests."""

from dataclasses import FrozenInstanceError, replace
from copy import deepcopy
from pathlib import Path
import json
import shutil
import subprocess
import sys

import pytest

from hci_dec.consensus.b3 import _observed_components
from hci_dec.consensus.contracts import build_consensus_context
from hci_dec.consensus.runner import load_public_context
from hci_dec.hybrid import (
    FuzzyQualityRule, EvidenceProvenanceResult, ProvenanceAssessment,
    assess_evidence_and_provenance, build_hybrid_input, fingerprint,
    inspect_evidence_snapshot,
)
from hci_dec.hybrid.evidence import EVIDENCE_RULE_VERSION, PROVENANCE_SCOPE, QUALITY_SEMANTICS
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import write_world

ROOT = Path(__file__).parents[1]


def report(rid, claims=None, *, eligible=True, evidence_ids=(), minute=2):
    return {
        "report_id": rid, "station_id": "ST-X", "contest_id": "CON-X",
        "contributor_id": "CONTRIBUTOR-" + rid, "eligible_for_consensus": eligible,
        "claimed_candidate_votes": {"A": 10, "B": 20, "C": 30} if claims is None else claims,
        "claimed_valid_votes": None, "claimed_invalid_ballots": None,
        "claimed_ballots_cast": None, "capture_minute": 1,
        "submission_minute": minute, "evidence_ids": list(evidence_ids),
    }


def evidence(eid, rid, *, legibility=0.8, completeness=0.6):
    return {"evidence_id": eid, "report_id": rid, "document_type": "SYNTHETIC_RESULTS_SHEET_SURROGATE",
            "legibility": legibility, "completeness": completeness}


def origin(a, b):
    return {"report_a": a, "report_b": b, "relation": "SHARED_DOCUMENTARY_ORIGIN"}


def context(*reports, evidence_items=(), origins=(), cutoff=20):
    return build_consensus_context(
        public_contest={"contest_id": "CON-X", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
        public_station={"station_id": "ST-X", "contest_id": "CON-X", "region_id": "REG",
                        "department_id": "DEP", "constituency_id": "DIST", "polling_center_id": "PC",
                        "registered_voters": 100},
        observable_snapshot={"station_id": "ST-X", "cutoff_minute": cutoff,
                             "reports": list(reports), "evidence": list(evidence_items),
                             "disclosed_provenance": list(origins), "event_prefix_ids": []},
    )


def assessment(*reports, evidence_items=(), origins=(), cutoff=20, rule=None):
    state = build_hybrid_input(context(*reports, evidence_items=evidence_items, origins=origins, cutoff=cutoff))
    return assess_evidence_and_provenance(state, rule=rule)


@pytest.fixture(scope="module")
def public_world(tmp_path_factory):
    base = tmp_path_factory.mktemp("step32-origin-world") / "world"
    cfg = ScenarioConfig.load(ROOT / "configs" / "step1_shared_origins.yaml")
    write_world(generate_world(cfg), cfg, base)
    return base


@pytest.fixture(scope="module")
def corrected_world(tmp_path_factory):
    base = tmp_path_factory.mktemp("step32-corrected-world") / "world"
    cfg = ScenarioConfig.load(ROOT / "configs" / "step1_corrections.yaml")
    write_world(generate_world(cfg), cfg, base)
    return base


def test_empty_prefix_has_no_fake_evidence():
    x = assessment()
    assert x.to_dict()["observation_counts"]["evidence"] == 0
    assert x.provenance.components == ()
    assert x.report_assessments == ()
    assert x.to_dict()["decision_status"] == "NOT_EXECUTED"


def test_evidence_contract_and_type():
    x = assessment(report("R-1", evidence_ids=["E-1"]), evidence_items=[evidence("E-1", "R-1")])
    assert type(x) is EvidenceProvenanceResult
    assert x.evidence_assessments[0].quality.assessor_version == EVIDENCE_RULE_VERSION
    assert x.evidence_assessments[0].quality.legibility == .8
    assert x.evidence_assessments[0].quality.completeness == .6


@pytest.mark.parametrize("feature, expected", [(0.0,0.0), (.25,0.0), (.5,.5),(.75,1.0),(1.0,1.0)])
def test_fuzzy_membership_bounded_knots(feature, expected):
    assert FuzzyQualityRule().grade(feature) == expected


@pytest.mark.parametrize("low, high", [(-.1,.5),(.5,1.1),(.5,.5),(.9,.1), (float('nan'),.5),(.1,float('inf')), (True,.7),(.1,False)])
def test_invalid_quality_rule_rejected(low,high):
    with pytest.raises(ValueError):
        FuzzyQualityRule(low=low, high=high)


@pytest.mark.parametrize("bad", [-.1,1.01,float('nan'),float('inf'),True,"0.5"])
def test_invalid_quality_grade_rejected(bad):
    with pytest.raises(ValueError):
        FuzzyQualityRule().grade(bad)


def test_nondefault_membership_rule_is_traceable():
    r = FuzzyQualityRule(.2, .8)
    x = assessment(report("R-1", evidence_ids=["E-1"]),
                   evidence_items=[evidence("E-1", "R-1",legibility=.5,completeness=.2)], rule=r)
    assert x.quality_rule.to_dict()["low"] == .2
    assert x.evidence_assessments[0].conjunctive_membership == 0


def test_fuzzy_minimum_is_not_truth_probability():
    x = assessment(report("R-1", evidence_ids=["E-1"]),
                   evidence_items=[evidence("E-1", "R-1",legibility=.75,completeness=.5)])
    assert x.evidence_assessments[0].conjunctive_membership == .5
    assert x.quality_rule.to_dict()["semantics"] == QUALITY_SEMANTICS
    data = x.to_dict()
    assert "authenticity_probability" not in json.dumps(data)
    assert "manipulation_probability" not in json.dumps(data)


@pytest.mark.parametrize("declared, actual, status, pending, score", [
    ((),(),"NO_EVIDENCE_DECLARED",(),None),
    (("E-1",),(),"AWAITING_EVIDENCE",("E-1",),None),
    (("E-1", "E-2"),("E-1",),"PARTIALLY_AVAILABLE",("E-2",),None),
    (("E-1",),("E-1",),"ALL_DECLARED_AVAILABLE",(),.5),
])
def test_report_evidence_availability(declared, actual, status, pending, score):
    x = assessment(report("R-1", evidence_ids=declared),
                   evidence_items=[evidence(eid,"R-1",legibility=.5,completeness=.9) for eid in actual])
    r = x.report_assessments[0]
    assert r.linkage_status == status
    assert r.pending_evidence_ids == pending
    assert r.complete_evidence_fuzzy_minimum == score


def test_no_imputed_evidence_when_report_lists_missing_document():
    x = assessment(report("R-1", evidence_ids=["E-1", "E-2"]),
                   evidence_items=[evidence("E-1", "R-1", legibility=1, completeness=1)])
    assert x.report_assessments[0].complete_evidence_fuzzy_minimum is None


def test_two_available_documents_conservative_minimum():
    x = assessment(report("R-1", evidence_ids=["E-1", "E-2"]), evidence_items=[
        evidence("E-1", "R-1", legibility=.9, completeness=.9),
        evidence("E-2", "R-1", legibility=.5, completeness=.9),
    ])
    assert x.report_assessments[0].complete_evidence_fuzzy_minimum == .5


def test_wrong_report_evidence_association_rejected():
    with pytest.raises(ValueError, match="different report"):
        assessment(report("R-1", evidence_ids=["E-2"]), report("R-2"),
                   evidence_items=[evidence("E-2", "R-2")])


def test_unclaimed_delivered_evidence_not_silently_attached():
    x = assessment(report("R-1"), evidence_items=[evidence("E-1", "R-1")])
    assert len(x.evidence_assessments) == 1
    assert x.report_assessments[0].linkage_status == "NO_EVIDENCE_DECLARED"


def test_missing_candidate_not_zero_and_candidate_coverage():
    x = assessment(report("R-1",{"A":0, "C":12}))
    r = x.report_assessments[0]
    assert r.omitted_candidates == ("B",)
    assert r.candidate_field_completeness == 2/3


def test_full_candidate_coverage_without_document():
    x = assessment(report("R-1"))
    r = x.report_assessments[0]
    assert r.candidate_field_completeness == 1
    assert r.complete_evidence_fuzzy_minimum is None


def test_separate_contributors_same_vector_do_not_form_observed_origin():
    x = assessment(report("R-1"), report("R-2"))
    assert len(x.provenance.components) == 2
    assert not x.provenance.disclosed_pairs
    assert x.provenance.to_dict()["scope"] == PROVENANCE_SCOPE


def test_one_disclosed_link_merges_two_reports():
    x = assessment(report("R-1"),report("R-2"),origins=[origin("R-1","R-2")])
    assert len(x.provenance.components) == 1
    c = x.provenance.components[0]
    assert c.report_ids == ("R-1","R-2")
    assert c.classification == "CONSISTENT_COMPLETE_VECTOR"
    assert c.compatible_complete_vector == (("A",10),("B",20),("C",30))


def test_transitive_disclosure_connects_three_reports():
    x = assessment(report("R-1"),report("R-2"),report("R-3"),
                   origins=[origin("R-3","R-2"),origin("R-1","R-2")])
    assert len(x.provenance.components) == 1
    assert x.provenance.components[0].disclosed_pairs == (("R-1","R-2"),("R-2","R-3"))


def test_partial_compatible_claim_does_not_fabricate_complete_vector():
    x = assessment(report("R-1",{"A":10}), report("R-2",{"B":20,"C":30}),
                   origins=[origin("R-1","R-2")])
    assert x.provenance.components[0].classification == "PARTIAL_ONLY"
    assert x.provenance.components[0].compatible_complete_vector is None


def test_partial_claim_compatible_with_complete_vector():
    x = assessment(report("R-1"),report("R-2",{"C":30}),origins=[origin("R-1","R-2")])
    assert x.provenance.components[0].classification == "CONSISTENT_COMPLETE_VECTOR"


def test_known_conflicting_claims_marked_conflicting():
    x = assessment(report("R-1"),report("R-2",{"A":11, "B":20,"C":30}),origins=[origin("R-1","R-2")])
    assert x.provenance.components[0].classification == "CONFLICTING_ELIGIBLE_CLAIMS"
    assert x.provenance.components[0].compatible_complete_vector is None


def test_ineligible_report_is_transitive_bridge_only():
    x = assessment(report("R-1"),report("R-2",{"A":98},eligible=False),report("R-3"),
                   origins=[origin("R-1","R-2"),origin("R-2","R-3")])
    c=x.provenance.components[0]
    assert c.report_ids == ("R-1","R-2","R-3")
    assert c.eligible_report_ids == ("R-1","R-3")
    assert c.classification == "CONSISTENT_COMPLETE_VECTOR"


def test_component_without_eligible_claims():
    x=assessment(report("R-1",eligible=False),report("R-2",eligible=False),
                 origins=[origin("R-1","R-2")])
    assert x.provenance.components[0].classification == "NO_ELIGIBLE_REPORTS"


def test_provenance_does_not_merge_on_same_evidence_quality():
    x=assessment(report("R-1",evidence_ids=["E-1"]),report("R-2",evidence_ids=["E-2"]),
                 evidence_items=[evidence("E-1","R-1"),evidence("E-2","R-2")])
    assert len(x.provenance.components) == 2


def test_provenance_graph_agrees_with_b3_partition():
    ctx = context(report("R-1"),report("R-2",eligible=False),report("R-3"),
                  origins=[origin("R-1","R-2"),origin("R-2","R-3")])
    hybrid = assess_evidence_and_provenance(build_hybrid_input(ctx)).provenance
    b3 = _observed_components(ctx)
    assert [(c.component_id,c.report_ids,c.eligible_report_ids) for c in hybrid.components] == [
        (c.component_id,c.report_ids,c.eligible_report_ids) for c in b3]


def test_graph_order_invariance():
    a=assessment(report("R-1"),report("R-2"),report("R-3"),origins=[origin("R-1","R-2"),origin("R-2","R-3")])
    b=assessment(report("R-3"),report("R-1"),report("R-2"),origins=[origin("R-3","R-2"),origin("R-2","R-1")])
    assert a.provenance.to_dict()==b.provenance.to_dict()


def test_evidence_order_invariance():
    ev=[evidence("E-1","R-1",legibility=.8), evidence("E-2","R-2",legibility=.7)]
    a=assessment(report("R-1",evidence_ids=["E-1"]),report("R-2",evidence_ids=["E-2"]),evidence_items=ev)
    b=assessment(report("R-2",evidence_ids=["E-2"]),report("R-1",evidence_ids=["E-1"]),evidence_items=list(reversed(ev)))
    assert a.report_assessments == b.report_assessments
    assert a.evidence_assessments == b.evidence_assessments


def test_no_external_mutation_of_results():
    x=assessment(report("R-1"))
    with pytest.raises(FrozenInstanceError):
        x.provenance=ProvenanceAssessment("other",(),())
    with pytest.raises(FrozenInstanceError):
        x.report_assessments[0].linkage_status="fake"


def test_runtime_type_checks():
    with pytest.raises(TypeError):
        assess_evidence_and_provenance(context(report("R-1")))
    with pytest.raises(TypeError):
        assess_evidence_and_provenance(build_hybrid_input(context(report("R-1"))),rule={})


def test_json_serialization_has_no_hidden_labels():
    x=assessment(report("R-1", evidence_ids=["E-1"]),evidence_items=[evidence("E-1","R-1")])
    payload=json.dumps(x.to_dict(),sort_keys=True)
    assert all(key not in payload for key in ("ground_truth","manipulation_label","authentic_result","restricted/"))


def test_output_contains_snapshot_parity():
    ctx=context(report("R-1"))
    x=assess_evidence_and_provenance(build_hybrid_input(ctx))
    assert x.to_dict()["snapshot_sha256"] == fingerprint(ctx)


def test_quality_policy_version_stable():
    x=assessment(report("R-1"))
    assert x.to_dict()["quality_rule"]["rule_version"]=="evidence-0.1"
    assert x.to_dict()["provenance_assessment"]["rule_version"]=="disclosed-origin-0.1"


def test_public_generated_world_temporal_disclosure(public_world):
    pub=public_world/"public"
    early=inspect_evidence_snapshot(pub,"ST-0006",52)
    late=inspect_evidence_snapshot(pub,"ST-0006",53)
    assert early["observation_counts"]["disclosed_origin_links"]==0
    assert late["observation_counts"]["disclosed_origin_links"]==2
    assert early["snapshot_sha256"] != late["snapshot_sha256"]
    assert not early["provenance_assessment"]["disclosed_pairs"]
    assert len(late["provenance_assessment"]["disclosed_pairs"])==2


def test_public_generated_world_matches_b3_grouping(public_world):
    pub=public_world/"public"
    ctx=load_public_context(pub,"ST-0006",1000)
    hybrid=assess_evidence_and_provenance(build_hybrid_input(ctx)).provenance
    b3=_observed_components(ctx)
    assert [c.report_ids for c in hybrid.components]==[c.report_ids for c in b3]


def test_replay_corrected_world_is_time_bounded(corrected_world):
    pub=corrected_world/"public"
    early=inspect_evidence_snapshot(pub,"ST-0001",26)
    late=inspect_evidence_snapshot(pub,"ST-0001",27)
    assert early["snapshot_sha256"] != late["snapshot_sha256"]
    original={r["report_id"]:r for r in early["report_assessments"]}
    amended={r["report_id"]:r for r in late["report_assessments"]}
    assert original["R-000001"]["omitted_candidates"] != amended["R-000001"]["omitted_candidates"]


def test_no_restricted_folder_needed_to_run(public_world,tmp_path):
    pub=tmp_path/"public"
    shutil.copytree(public_world/"public",pub)
    result=inspect_evidence_snapshot(pub,"ST-0006",53)
    assert result["observation_counts"]["disclosed_origin_links"]==2
    assert not (tmp_path/"restricted").exists()


def test_hybrid_evidence_command_returns_json(public_world):
    completed=subprocess.run([
        sys.executable,"-m","hci_dec.cli","hybrid-evidence",
        "--public-dir",str(public_world/"public"),"--station","ST-0006","--cutoff","53"
    ],capture_output=True,text=True,check=True)
    payload=json.loads(completed.stdout)
    assert payload["stage_id"]=="EVIDENCE"
    assert payload["decision_status"]=="NOT_EXECUTED"
    assert payload["observation_counts"]["disclosed_origin_links"]==2


def test_hybrid_evidence_cli_help_smoke():
    completed=subprocess.run([sys.executable,"-m","hci_dec.cli","--help"],
                             capture_output=True,text=True,check=True)
    assert "hybrid-evidence" in completed.stdout


def test_empty_prefix_cli_no_prediction(public_world):
    x=inspect_evidence_snapshot(public_world/"public","ST-0001",0)
    assert x["observation_counts"]["reports"]==0
    assert x["decision_status"]=="NOT_EXECUTED"
    assert x["provenance_assessment"]["observed_component_count"]==0


def test_output_deterministic_repeated_execution(public_world):
    pub=public_world/"public"
    assert inspect_evidence_snapshot(pub,"ST-0006",53)==inspect_evidence_snapshot(pub,"ST-0006",53)


def test_public_context_rejects_hidden_report_field():
    r=report("R-1")
    r["hidden_manipulation_label"]="MANIPULATED"
    with pytest.raises(ValueError):
        context(r)


def test_provenance_cannot_reference_future_report():
    with pytest.raises(ValueError):
        context(report("R-1"),origins=[origin("R-1","R-FUTURE")])


def test_evidence_cannot_reference_future_report():
    with pytest.raises(ValueError):
        context(report("R-1"),evidence_items=[evidence("E-1","R-FUTURE")])


def test_changed_input_changes_snapshot_fingerprint():
    a=assessment(report("R-1"))
    b=assessment(report("R-1",{"A":11,"B":20,"C":30}))
    assert a.to_dict()["snapshot_sha256"] != b.to_dict()["snapshot_sha256"]


def test_does_not_modify_input_context():
    ctx=context(report("R-1",evidence_ids=["E-1"]),evidence_items=[evidence("E-1","R-1")])
    before=deepcopy(ctx)
    assess_evidence_and_provenance(build_hybrid_input(ctx))
    assert ctx==before


def test_schema_public_contract_available():
    schema=json.loads((ROOT/"docs"/"schemas"/"hybrid_evidence_v0_1.schema.json").read_text())
    assert schema["title"]=="HCI-DEC Descriptive Evidence and Provenance Assessment"
    assert {"stage_id","snapshot_sha256","report_assessments","provenance_assessment"} <= set(schema["required"])
