"""Step 3.4: hand-computable Chapter 7 invariants and public CLI checks."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from hci_dec.hybrid import build_hybrid_input, decide_hybrid_consensus, inspect_consensus_snapshot
from hci_dec.hybrid.consensus import (VERSION, OUTSIDE, ConsensusPolicy, ConditionalModel,
                                     ConditionalModelFamily, robust_assessments, grounded_extension)
from hci_dec.hybrid.risk_runner import inspect_risk_snapshot
from hci_dec.consensus.integration import run_baselines
from hci_dec.consensus.runner import load_public_context
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import write_world
from test_hybrid_risk import context, report, origin, ev

ROOT = Path(__file__).parents[1]
A = {"A": 10, "B": 20, "C": 30}
B = {"A": 11, "B": 19, "C": 30}


def state(*reports, **kwargs):
    return build_hybrid_input(context(*reports, **kwargs), model_version=VERSION)


def documented(rid, votes=A):
    return report(rid, votes, evidence=("E-" + rid,)), ev("E-" + rid, rid, q=.9)


def doc_state(*pairs, origins=()):
    rows, evidence = zip(*(documented(rid, votes) for rid, votes in pairs))
    return state(*rows, evidence=evidence, origins=origins)


def family(h, *vectors, groups=None):
    # Uniform likelihood of the observed information, specified prior. These
    # are illustrative contract fixtures, not fitted electoral models.
    ids = tuple(f"H-{i+1:04d}" for i in range(len(vectors[0])-1)) + (OUTSIDE,)
    if groups is None:
        groups = tuple((r.report_id,) for r in h.observable.reports if r.eligible_for_consensus)
    return ConditionalModelFamily("fixture-0.1", h.snapshot_sha256, tuple(
        ConditionalModel(f"M-{i}", groups, tuple(zip(ids, values)), tuple((k, .5) for k in ids),
                         "Constructed mathematical example; not empirical.", "Outside is a distinct aggregate event with stipulated joint likelihood.")
        for i, values in enumerate(vectors)))


def test_no_reports_abstains_with_undefined_probabilities():
    x = decide_hybrid_consensus(state())
    assert x["decision_status"] == "ABSTAIN"
    assert x["decision"]["reason"] == "NO_ELIGIBLE_REPORTS"
    assert x["decision"]["candidate_votes"] is None
    assert x["hypotheses"] == [] and x["acceptance_set"] is None
    assert x["vector_authenticity_probabilities"] is None
    assert not x["outside_hypothesis"]["probability_defined"]


def test_ineligible_reports_not_candidates():
    x = decide_hybrid_consensus(state(report("R1", eligible=False)))
    assert x["hypotheses"] == [] and x["argumentation"]["arguments"] == []
    assert x["decision"]["reason"] == "NO_ELIGIBLE_REPORTS"


def test_partial_only_does_not_synthesize():
    x = decide_hybrid_consensus(state(report("R1", {"A": 10}), report("R2", {"B": 20, "C": 30})))
    assert x["decision"]["reason"] == "NO_COMPLETE_ELIGIBLE_VECTOR"
    assert x["hypotheses"] == []


def test_infeasible_excluded_even_if_unanimous():
    v = {"A": 100, "B": 100, "C": 100}
    x = decide_hybrid_consensus(state(report("R1", v), report("R2", v)))
    assert x["decision"]["reason"] == "NO_FEASIBLE_COMPLETE_VECTOR"
    assert x["rejected_infeasible_vectors"] == [v]


def test_explicit_zero_remains_complete():
    x = decide_hybrid_consensus(state(report("R1", {"A": 0, "B": 20, "C": 40})))
    assert x["decision"]["candidate_votes"] == {"A": 0, "B": 20, "C": 40}
    assert x["decision_status"] == "PROVISIONAL"


def test_unanimous_is_provisional_not_validated():
    h = doc_state(("R1", A), ("R2", A))
    x = decide_hybrid_consensus(h)
    assert x["decision_status"] == "PROVISIONAL"
    assert x["decision"]["candidate_votes"] == A
    assert x["hypotheses"][0]["descriptive_support_lower"] == 1
    assert x["hypotheses"][0]["posterior_bound"] is None
    assert x["hypotheses"][0]["accepted"] is None
    assert x["report_manipulation_probabilities"] is None
    assert x["calibration_status"] == "NOT_PERFORMED"


def test_partial_support_is_fraction_not_perfect():
    x = decide_hybrid_consensus(state(report("R1", A), report("R2", {"A": 10})))
    h = x["hypotheses"][0]
    scenario = next(s for s in h["support_scenarios"] if s["scenario_id"] == "DISCLOSED_COMPONENTS")
    assert scenario["descriptive_support"] == pytest.approx((1 + 1/3)/2)
    assert h["descriptive_support_lower"] == pytest.approx(2/3)
    assert h["descriptive_support_upper"] == 1


def test_partial_conflict_does_not_support():
    x = decide_hybrid_consensus(state(report("R1", A), report("R2", {"A": 11})))
    assert x["decision_status"] == "ABSTAIN"
    assert x["hypotheses"][0]["descriptive_support_lower"] == 0
    assert x["hypotheses"][0]["descriptive_support_upper"] == .5


def test_inconsistent_report_not_positive_support():
    x = decide_hybrid_consensus(state(report("R1", A, valid=61)))
    assert x["decision_status"] == "ABSTAIN"
    assert x["hypotheses"][0]["descriptive_support_upper"] == 0


def test_bad_metadata_does_not_remove_candidate_corroborated_elsewhere():
    x = decide_hybrid_consensus(state(report("R1", A, valid=61), report("R2", A)))
    assert x["decision_status"] == "PROVISIONAL"
    assert x["decision"]["candidate_votes"] == A


def test_known_redundant_copy_does_not_amplify_group_support():
    x = decide_hybrid_consensus(state(report("R1", A), report("R2", B)))
    y = decide_hybrid_consensus(state(report("R1", A), report("R2", B), report("R3", A), origins=(origin("R1", "R3"),)))
    assert [(h["descriptive_support_lower"], h["descriptive_support_upper"]) for h in x["hypotheses"]] == [
        (h["descriptive_support_lower"], h["descriptive_support_upper"]) for h in y["hypotheses"]]
    assert x["decision_status"] == y["decision_status"] == "ABSTAIN"


def test_conflicting_same_origin_has_zero_support():
    x = decide_hybrid_consensus(state(report("R1", A), report("R2", B), origins=(origin("R1", "R2"),)))
    assert all(h["descriptive_support_upper"] == 0 for h in x["hypotheses"])
    assert x["decision_status"] == "ABSTAIN"  # no documentary review evidence
    assert x["argumentation"]["grounded_extension"] == ()


def test_review_precedence_with_documented_shared_origin_conflict():
    h = doc_state(("R1", A), ("R2", B), ("R3", A), ("R4", A), origins=(origin("R1", "R2"),))
    f = family(h, (.90, .05, .05), groups=(("R1", "R2"), ("R3",), ("R4",)))
    x = decide_hybrid_consensus(h, family=f)
    assert x["decision_status"] == "REVIEW"
    assert x["decision"]["candidate_votes"] is None
    assert x["mandatory_review"] is True and x["acceptance_set"] == []
    assert any(c["mandatory_review"] for c in x["conflicts"])


def test_documentary_pending_does_not_trigger_review_or_count_as_adequate():
    r1, e1 = documented("R1", A)
    r2, _ = documented("R2", B)
    x = decide_hybrid_consensus(state(r1, r2, evidence=(e1,), origins=(origin("R1", "R2"),)))
    assert not x["mandatory_review"]
    assert x["decision_status"] == "ABSTAIN"


def test_grounded_extension_defense_chain():
    assert grounded_extension(("a", "b", "c", "d"), (("a", "b"), ("b", "c"), ("c", "d"))) == ("a", "c")
    assert grounded_extension(("a", "b"), (("a", "b"), ("b", "a"))) == ()
    with pytest.raises(ValueError):
        grounded_extension(("a",), (("a", "unknown"),))


def test_chapter_7_worked_example_common_model_margin():
    ids = ("H-0001", "H-0002", OUTSIDE)
    result = robust_assessments([dict(zip(ids, (.74, .16, .10))), dict(zip(ids, (.56, .35, .09)))], ids, "fixture")
    b, margin = result["H-0001"]
    assert b.lower == .56 and b.upper == .74
    assert margin == pytest.approx(.21)
    # Not lower(candidate) - upper(any alternative) in general.
    other = robust_assessments([dict(zip(ids, (.50,.49,.01))), dict(zip(ids, (.45,.15,.40)))], ids, "fixture")
    assert other["H-0001"][1] == pytest.approx(.01)


def test_outside_competes_in_margin():
    ids = ("H-0001", OUTSIDE)
    b, margin = robust_assessments([dict(zip(ids, (.4,.6)))], ids, "fixture")["H-0001"]
    assert b.lower == .4 and margin == pytest.approx(-.2)


def test_conditional_model_validation_requires_probability_and_gates():
    h = doc_state(("R1", A), ("R2", A), ("R3", B))
    f = family(h, (.80,.10,.10), (.75,.15,.10))
    x = decide_hybrid_consensus(h, family=f)
    assert x["decision_status"] == "VALIDATED"
    assert x["decision"]["candidate_votes"] == A
    assert x["decision"]["sufficiency"]["status"] == "PASS"
    assert x["acceptance_set"] == ["H-0001"]
    assert x["hypotheses"][0]["posterior_bound"]["lower"] == pytest.approx(.75)
    assert x["hypotheses"][0]["robust_margin"] == pytest.approx(.60)
    assert x["report_manipulation_probabilities"] is None
    assert x["probabilistic_hypothesis_inference_status"] == "CONDITIONAL_MODEL_ONLY"


def test_worked_example_withholds_even_when_margin_passes():
    h = doc_state(("R1", A), ("R2", A), ("R3", B))
    x = decide_hybrid_consensus(h, family=family(h, (.74,.16,.10), (.56,.35,.09)))
    assert x["decision_status"] == "PROVISIONAL"
    assert x["hypotheses"][0]["posterior_bound"]["lower"] == pytest.approx(.56)
    assert x["hypotheses"][0]["robust_margin"] == pytest.approx(.21)
    assert x["acceptance_set"] == []


def test_actual_bayes_likelihood_and_prior():
    h = doc_state(("R1", A), ("R2", A))
    f = family(h, (.5,.5))
    m = replace(f.models[0], likelihood=(("H-0001", .9), (OUTSIDE, .1)))
    x = decide_hybrid_consensus(h, family=replace(f, models=(m,)))
    assert x["conditional_models"][0]["posterior"]["H-0001"] == pytest.approx(.9)
    assert x["decision_status"] == "VALIDATED"


def test_logspace_avoids_all_underflow():
    h = doc_state(("R1", A), ("R2", A))
    f = family(h, (.5,.5))
    m = replace(f.models[0], likelihood=(("H-0001", 1e-320), (OUTSIDE, 1e-321)))
    x = decide_hybrid_consensus(h, family=replace(f, models=(m,)))
    assert x["conditional_models"][0]["posterior"]["H-0001"] > .9


@pytest.mark.parametrize("probs,policy,status", [
    ((.70,.20,.10), ConsensusPolicy(), "VALIDATED"),
    ((.699,.20,.101), ConsensusPolicy(), "PROVISIONAL"),
    ((.55,.45,0), ConsensusPolicy(minimum_lower_probability=.5), "VALIDATED"),
    ((.549,.451,0), ConsensusPolicy(minimum_lower_probability=.5), "PROVISIONAL"),
    ((.50,.50,0), ConsensusPolicy(minimum_lower_probability=0, minimum_robust_margin=1e-13), "PROVISIONAL"),
    ((.35,.25,.40), ConsensusPolicy(minimum_lower_probability=.3), "PROVISIONAL"),
])
def test_probability_margin_threshold_boundaries(probs, policy, status):
    h = doc_state(("R1", A), ("R2", A), ("R3", B))
    x = decide_hybrid_consensus(h, family=family(h, probs), policy=policy)
    assert x["decision_status"] == status
    assert len(x["acceptance_set"]) <= 1


def test_sufficiency_blocks_high_probability_without_evidence():
    h = state(report("R1", A), report("R2", A))
    x = decide_hybrid_consensus(h, family=family(h, (.99,.01)))
    assert x["decision_status"] == "PROVISIONAL"
    assert x["hypotheses"][0]["gates"]["evidence"] == "FAIL"


def test_all_models_must_meet_documented_group_gate():
    h = doc_state(("R1", A), ("R2", A))
    f = family(h, (.9,.1), (.95,.05))
    f = replace(f, models=(f.models[0], replace(f.models[1], origin_groups=(("R1","R2"),))))
    x = decide_hybrid_consensus(h, family=f)
    assert x["decision_status"] == "PROVISIONAL"
    assert x["hypotheses"][0]["gates"]["evidence"] == "FAIL"


def test_stale_family_and_empty_family_rejected():
    h = doc_state(("R1", A), ("R2", A))
    f = family(h, (.9,.1))
    with pytest.raises(ValueError, match="snapshot"):
        decide_hybrid_consensus(h, family=replace(f, snapshot_sha256="0"*64))
    with pytest.raises(ValueError, match="nonempty"):
        decide_hybrid_consensus(h, family=replace(f, models=()))


@pytest.mark.parametrize("changes", [
    {"prior": (("H-0001", 1.),)},
    {"prior": (("H-0001", .5),(OUTSIDE,.6))},
    {"prior": (("H-0001", float('nan')),(OUTSIDE,.5))},
    {"prior": (("H-0001", True),(OUTSIDE,0))},
    {"likelihood": (("H-0001", 0),(OUTSIDE,0))},
    {"likelihood": (("H-0001", 1.1),(OUTSIDE,.5))},
    {"likelihood": (("H-0001", .5),("UNKNOWN",.5))},
    {"outside_definition": ""}, {"justification": " "},
    {"origin_groups": (("R1",),)},
    {"origin_groups": (("R1",),("R2","R1"))},
    {"origin_groups": (("R1",),("R2",),("R-FUTURE",))},
])
def test_invalid_model_specs_fail_closed(changes):
    h = doc_state(("R1", A), ("R2", A))
    f = family(h, (.9,.1))
    with pytest.raises(ValueError):
        decide_hybrid_consensus(h, family=replace(f, models=(replace(f.models[0], **changes),)))


def test_supplied_model_cannot_split_disclosed_links():
    h = doc_state(("R1", A), ("R2", A), origins=(origin("R1","R2"),))
    with pytest.raises(ValueError, match="split"):
        decide_hybrid_consensus(h, family=family(h, (.9,.1)))


def test_ineligible_bridge_cannot_be_split():
    h = state(report("R1", A), report("R2", A), report("R3", eligible=False), origins=(origin("R1","R3"), origin("R2","R3")))
    with pytest.raises(ValueError, match="split"):
        decide_hybrid_consensus(h, family=family(h, (.9,.1)))


def test_duplicate_model_ids_rejected():
    h = doc_state(("R1", A), ("R2", A))
    f = family(h, (.9,.1))
    with pytest.raises(ValueError, match="Duplicate"):
        decide_hybrid_consensus(h, family=replace(f, models=f.models*2))


@pytest.mark.parametrize("kwargs", [
    {"minimum_robust_margin": 0}, {"minimum_lower_probability": -1},
    {"minimum_documentary_grade": 2}, {"minimum_documented_groups": 0},
    {"minimum_documented_groups": True}, {"version": "bad"},
])
def test_invalid_policy_rejected(kwargs):
    with pytest.raises(ValueError):
        ConsensusPolicy(**kwargs)


def test_order_does_not_choose_tie_or_change_support():
    r1, r2 = report("R1", A), report("R2", B)
    a = decide_hybrid_consensus(state(r1,r2))
    b = decide_hybrid_consensus(state(r2,r1))
    assert a["decision_status"] == b["decision_status"] == "ABSTAIN"
    assert a["hypotheses"] == b["hypotheses"]
    assert a["argumentation"] == b["argumentation"]


def test_raw_dictionary_not_valid_input():
    with pytest.raises(TypeError):
        decide_hybrid_consensus({"truth": A})


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    cfg = ScenarioConfig.load(ROOT / "configs" / "step1_shared_origins.yaml")
    base = tmp_path_factory.mktemp("step34") / "world"
    write_world(generate_world(cfg), cfg, base)
    return base


def test_public_only_cli_matches_snapshot_and_screening(world, tmp_path):
    public = tmp_path / "public"
    shutil.copytree(world / "public", public)
    x = inspect_consensus_snapshot(public, "ST-0001", 1000)
    again = inspect_consensus_snapshot(public, "ST-0001", 1000)
    assert x == again
    assert not (tmp_path / "restricted").exists()
    baseline = run_baselines(load_public_context(public,"ST-0001",1000))
    risk = inspect_risk_snapshot(public,"ST-0001",1000)
    assert x["snapshot_sha256"] == baseline["snapshot_sha256"] == risk["snapshot_sha256"]
    assert x["screening"] == risk
    assert x["decision_status"] != "VALIDATED"
    proc = subprocess.run([sys.executable, "-m", "hci_dec.cli", "hybrid-consensus", "--public-dir", str(public), "--station", "ST-0001", "--cutoff", "1000"], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout) == json.loads(json.dumps(x))


def test_zero_cutoff_and_late_disclosed_edges(world):
    public = world / "public"
    empty = inspect_consensus_snapshot(public,"ST-0001",0)
    assert empty["decision_status"] == "ABSTAIN"
    assert empty["observation_counts"]["reports"] == 0
    a = inspect_consensus_snapshot(public,"ST-0006",52)
    b = inspect_consensus_snapshot(public,"ST-0006",53)
    assert a["observation_counts"]["disclosed_origin_links"] == 0
    assert b["observation_counts"]["disclosed_origin_links"] == 2
    assert a["snapshot_sha256"] != b["snapshot_sha256"]
    assert not a["decision"]["explanation"]["disclosed_origin_pairs"]


def test_default_evidence_gate_uncertain_when_origin_scenarios_disagree():
    x = decide_hybrid_consensus(doc_state(("R1", A), ("R2", A)))
    assert x["hypotheses"][0]["gates"]["evidence"] == "UNKNOWN"
    assert x["hypotheses"][0]["gates"]["provenance"] == "UNKNOWN"
    assert x["decision"]["sufficiency"]["status"] == "UNKNOWN"


def test_conditional_family_order_is_deterministic():
    h = doc_state(("R1", A), ("R2", A), ("R3", B))
    f = family(h, (.80,.10,.10), (.75,.15,.10))
    a = decide_hybrid_consensus(h, family=f)
    b = decide_hybrid_consensus(h, family=replace(f, models=tuple(reversed(f.models))))
    assert a == b


def test_explicit_model_version_required():
    with pytest.raises(ValueError, match="version"):
        decide_hybrid_consensus(build_hybrid_input(context(report("R1"))))


def test_family_cannot_bypass_no_numeric_hypotheses():
    h = state(report("R1", {"A": 10}))
    with pytest.raises(ValueError, match="feasible"):
        decide_hybrid_consensus(h, family=family(h, (1.0,)))


def test_inconsistent_posterior_space_and_normalization_rejected():
    ids = ("H-0001", OUTSIDE)
    for p in ([], [{"H-0001": .9}], [{"H-0001": .9, OUTSIDE: .2}], [{"H-0001": float('inf'), OUTSIDE: .0}]):
        with pytest.raises(ValueError):
            robust_assessments(p, ids, "fixture")


def test_probability_model_does_not_override_infeasible_vector():
    h = doc_state(("R1", A), ("R2", A), ("R3", {"A": 100, "B": 100, "C": 100}))
    f = family(h, (.1,.8,.1))  # attempts to include a nonexistent second candidate
    with pytest.raises(ValueError, match="augmented hypothesis space"):
        decide_hybrid_consensus(h, family=f)


def test_robust_margin_rejects_model_disagreement():
    h = doc_state(("R1", A), ("R2", A), ("R3", B), ("R4", B))
    x = decide_hybrid_consensus(h, family=family(h, (.85,.10,.05), (.10,.85,.05)),
                               policy=ConsensusPolicy(minimum_lower_probability=.05))
    assert x["acceptance_set"] == []
    assert x["decision_status"] == "ABSTAIN"
    assert all(c["robust_margin"] < 0 for c in x["hypotheses"])
