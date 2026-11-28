"""B1 fixed candidate-level 70% baseline: boundary, arithmetic and public API tests."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import subprocess
import sys

import pytest

from hci_dec.consensus import build_consensus_context, decide_b0, decide_b1
from hci_dec.consensus.runner import load_public_context
from hci_dec.simulation.scenario_plan import ScenarioPlan, generate_plan

ROOT = Path(__file__).parents[1]


def report(i, votes=None, eligible=True, valid=None, invalid=None, cast=None):
    return {
        "report_id": f"R-{i}", "station_id": "ST", "contest_id": "ELEC",
        "contributor_id": f"C-{i}", "eligible_for_consensus": eligible,
        "claimed_candidate_votes": dict(votes if votes is not None else {"A": 10, "B": 20, "C": 30}),
        "claimed_valid_votes": valid, "claimed_invalid_ballots": invalid,
        "claimed_ballots_cast": cast, "capture_minute": 1,
        "submission_minute": 2, "evidence_ids": [],
    }


def make_context(reports=(), candidates=("A", "B", "C"), registered=200,
                 origin=None, prefix=None, cutoff=20):
    return build_consensus_context(
        public_contest={"contest_id": "ELEC", "rule_set": "single_choice", "candidates": list(candidates)},
        public_station={
            "station_id": "ST", "contest_id": "ELEC", "region_id": "R",
            "department_id": "D", "constituency_id": "U",
            "polling_center_id": "P", "registered_voters": registered,
        },
        observable_snapshot={
            "station_id": "ST", "cutoff_minute": cutoff, "reports": list(reports),
            "evidence": [], "disclosed_provenance": origin if origin is not None else [],
            "event_prefix_ids": prefix if prefix is not None else [],
        },
    )


def accepted(decision):
    return {r.candidate_id: r.accepted_score for r in decision.candidate_threshold_results}


def candidate(decision, name):
    return next(r for r in decision.candidate_threshold_results if r.candidate_id == name)


def group(n, votes=None, start=1):
    return [report(i, votes=votes) for i in range(start, start+n)]


def test_exact_70_percent_validates_and_uses_all_eligible_received():
    rs = group(7) + group(3, {"A": 11, "B": 21, "C": 31}, start=8)
    d = decide_b1(make_context(rs))
    assert (d.status, d.reason) == ("VALIDATED", "ALL_CANDIDATES_AT_THRESHOLD")
    assert d.method_id == "B1" and d.method_version == "1.0"
    assert dict(d.selected_candidate_votes) == {"A": 10, "B": 20, "C": 30}
    assert (d.threshold_min_percent, d.threshold_required_support) == (70, 7)
    assert d.threshold_denominator_policy == "ELIGIBLE_RECEIVED"
    assert len(d.supporting_report_ids) == 7
    assert all(len(r.supporting_report_ids) == 7 for r in d.candidate_threshold_results)


def test_69_percent_cannot_reach_threshold():
    rs = group(69) + group(31, {"A": 11, "B": 21, "C": 31}, start=70)
    d = decide_b1(make_context(rs))
    assert d.status == "UNRESOLVED" and d.reason == "CANDIDATE_THRESHOLD_NOT_MET"
    assert d.threshold_required_support == 70
    assert d.selected_candidate_votes is None
    assert all(r.accepted_score is None for r in d.candidate_threshold_results)


@pytest.mark.parametrize("numerator,denominator,passing", [
    (6, 9, False), (7, 9, True), (2, 3, False), (3, 4, True),
    (1, 2, False), (2, 2, True), (7, 10, True), (6, 10, False),
    (70, 100, True), (69, 100, False),
])
def test_threshold_integer_boundary(numerator, denominator, passing):
    rs = group(numerator) + group(denominator-numerator, {"A": 12, "B": 22, "C": 32}, start=numerator+1)
    d = decide_b1(make_context(rs))
    assert (d.status == "VALIDATED") is passing
    assert d.threshold_required_support == (70 * denominator + 99) // 100


def test_no_reports_is_unresolved_without_divide_by_zero():
    d = decide_b1(make_context())
    assert (d.status, d.reason) == ("UNRESOLVED", "NO_ELIGIBLE_REPORTS")
    assert d.threshold_required_support == 0
    assert all(r.missing_reports == 0 and r.observed_reports == 0 for r in d.candidate_threshold_results)


def test_only_ineligible_reports_does_not_create_denominator():
    d = decide_b1(make_context([report(1, eligible=False), report(2, eligible=False)]))
    assert d.eligible_received_reports == 0 and d.ineligible_received_reports == 2
    assert d.reason == "NO_ELIGIBLE_REPORTS"


def test_ineligible_contributors_do_not_dilute_support():
    d = decide_b1(make_context(group(2) + [report(3, {"A": 8, "B": 8, "C": 8}, eligible=False)]))
    assert d.status == "VALIDATED"
    assert d.eligible_received_reports == 2 and d.threshold_required_support == 2
    assert d.ineligible_received_reports == 1


def test_single_report_is_100_percent_not_minimum_sample_size():
    d = decide_b1(make_context(group(1)))
    assert d.status == "VALIDATED" and d.threshold_required_support == 1


def test_partial_reports_still_in_denominator_missing_not_zero():
    rs = group(6) + [
        report(7, {"A": 10, "B": 20}),
        report(8, {"A": 10, "B": 20}),
        report(9, {"A": 10, "B": 20}),
        report(10, {"A": 10, "B": 20}),
    ]
    d = decide_b1(make_context(rs))
    assert d.eligible_received_reports == 10
    assert d.complete_eligible_reports == 6 and d.partial_eligible_reports == 4
    assert accepted(d) == {"A": 10, "B": 20, "C": None}
    assert candidate(d, "C").missing_reports == 4
    assert candidate(d, "C").score_frequencies == ((30, 6),)
    assert d.reason == "CANDIDATE_THRESHOLD_NOT_MET"


def test_explicit_zero_is_real_value_and_missing_is_not():
    rs = group(7, {"A": 0, "B": 20, "C": 30}) + [
        report(8, {"B": 20, "C": 30}),
        report(9, {"B": 20, "C": 30}),
        report(10, {"B": 20, "C": 30}),
    ]
    d = decide_b1(make_context(rs))
    assert accepted(d) == {"A": 0, "B": 20, "C": 30}
    assert d.status == "VALIDATED"
    assert candidate(d, "A").observed_reports == 7
    assert candidate(d, "A").missing_reports == 3


def test_below_threshold_tied_scores_do_not_arbitrarily_win():
    rs = group(5) + group(5, {"A": 12, "B": 22, "C": 32}, start=6)
    d = decide_b1(make_context(rs))
    assert d.status == "UNRESOLVED"
    assert candidate(d, "A").score_frequencies == ((10, 5), (12, 5))
    assert candidate(d, "A").accepted_score is None


def test_candidate_score_composition_without_one_complete_report_can_validate():
    # Four independent candidate majorities need not imply complete-vector support.
    candidates = ("A", "B", "C", "D")
    rs = []
    for i, missing in enumerate(["A", "A", "B", "B", "C", "C", "D", "D"], 1):
        rs.append(report(i, {c: 10 for c in candidates if c != missing}))
    rs += [report(9, {"A": 10, "B": 10}), report(10, {"C": 10, "D": 10})]
    d = decide_b1(make_context(rs, candidates=candidates, registered=50))
    assert d.status == "VALIDATED"
    assert accepted(d) == {c: 10 for c in candidates}
    assert d.supporting_report_ids == ()
    assert d.complete_eligible_reports == 0
    assert d.distinct_complete_vectors == 0
    assert all(len(r.supporting_report_ids) == 7 for r in d.candidate_threshold_results)


def test_composed_vector_infeasible_even_though_every_report_is_individually_feasible():
    # With four candidates, each of 10 reports can contain a feasible partial
    # vector while 7/10 support each of four scores whose sum exceeds turnout.
    candidates = ("A", "B", "C", "D")
    rs = []
    for i, missing in enumerate(["A", "A", "B", "B", "C", "C", "D", "D"], 1):
        rs.append(report(i, {c: 50 for c in candidates if c != missing}))
    rs += [report(9, {"A": 50, "B": 50}), report(10, {"C": 50, "D": 50})]
    assert all(sum(r["claimed_candidate_votes"].values()) <= 150 for r in rs)
    d = decide_b1(make_context(rs, candidates=candidates, registered=150))
    assert d.status == "UNRESOLVED"
    assert d.reason == "INFEASIBLE_COMPOSED_VECTOR"
    assert d.vector_feasible is False
    assert d.selected_candidate_votes is None  # never silently repair
    assert accepted(d) == {c: 50 for c in candidates}
    assert d.supporting_report_ids == ()


def test_accepted_infeasible_full_reports_remain_diagnostic_not_validated():
    rs = group(7, {"A": 80, "B": 80, "C": 60}) + group(3, {"A": 1, "B": 2, "C": 3}, start=8)
    d = decide_b1(make_context(rs, registered=150))
    assert d.reason == "INFEASIBLE_COMPOSED_VECTOR"
    assert d.vector_feasible is False
    assert d.inconsistent_summary_reports == 0  # no aggregate claims; vector infeasibility is tracked separately


def test_wrong_optional_aggregate_does_not_change_candidate_score_selection():
    rs = group(7)
    rs[0]["claimed_valid_votes"] = 999
    rs[1]["claimed_ballots_cast"] = 999
    rs += group(3, {"A": 11, "B": 21, "C": 31}, start=8)
    d = decide_b1(make_context(rs))
    assert d.status == "VALIDATED"
    assert d.inconsistent_summary_reports == 2


def test_missing_optional_aggregates_do_not_change_candidate_threshold():
    rs = group(3)
    d = decide_b1(make_context(rs))
    assert d.status == "VALIDATED"
    assert d.inconsistent_summary_reports == 0


def test_provenance_disclosure_does_not_change_b1():
    rs = group(3)
    ctx0 = make_context(rs)
    ctx1 = make_context(rs, origin=[{
        "report_a": "R-1", "report_b": "R-2", "relation": "SHARED_DOCUMENTARY_ORIGIN",
    }])
    assert decide_b1(ctx0).selected_candidate_votes == decide_b1(ctx1).selected_candidate_votes
    assert decide_b1(ctx0).candidate_threshold_results == decide_b1(ctx1).candidate_threshold_results


def test_prefix_is_preserved_and_serialization_has_no_hidden_data():
    d = decide_b1(make_context(group(3), prefix=["EV-1", "EV-2"]))
    json_obj = d.to_dict()
    assert json_obj["event_prefix_ids"] == ["EV-1", "EV-2"]
    assert json_obj["threshold"] == {
        "minimum_percent": 70,
        "required_support": 3,
        "denominator_policy": "ELIGIBLE_RECEIVED",
        "denominator": 3,
    }
    assert list(r["candidate_id"] for r in json_obj["candidate_consensus"]) == ["A", "B", "C"]
    assert "hidden" not in json.dumps(json_obj).lower()
    assert "authentic" not in json.dumps(json_obj).lower()


def test_results_are_independent_of_report_order():
    reports = group(7) + group(3, {"A": 11, "B": 21, "C": 31}, start=8)
    a = decide_b1(make_context(reports)).to_dict()
    b = decide_b1(make_context(list(reversed(reports)))).to_dict()
    assert a == b


def test_frozen_immutable_input_does_not_hold_mutable_references():
    rs = group(1)
    ctx = make_context(rs)
    rs[0]["claimed_candidate_votes"]["A"] = 999
    assert accepted(decide_b1(ctx))["A"] == 10
    with pytest.raises(FrozenInstanceError):
        ctx.registered_voters = 999
    with pytest.raises(FrozenInstanceError):
        decide_b1(ctx).candidate_threshold_results[0].accepted_score = 999


def test_unsupported_contract_rejected():
    with pytest.raises(ValueError, match="contract"):
        decide_b1(None)
    ctx = make_context(group(1))
    object.__setattr__(ctx, "contract_version", "999")
    with pytest.raises(ValueError, match="contract"):
        decide_b1(ctx)


def test_old_b0_decision_serialization_unchanged():
    ctx = make_context(group(3))
    result = decide_b0(ctx).to_dict()
    assert "threshold" not in result and "candidate_consensus" not in result
    assert result["contract_version"] == "1.0"
    assert result["method_id"] == "B0"


def test_never_accepts_unexpected_hidden_field_injected_in_public_report():
    r = report(1)
    r["coordination_group_id"] = "SECRET"
    with pytest.raises(ValueError):
        make_context([r])


def test_duplicate_deliveries_at_context_level_are_rejected():
    with pytest.raises(ValueError, match="report_id"):
        make_context([report(1), deepcopy(report(1))])


@pytest.fixture(scope="module")
def scenario_s3(tmp_path_factory):
    path = tmp_path_factory.mktemp("b1-scenario") / "plan"
    plan = ScenarioPlan.load(ROOT / "configs/step1_scenarios.yaml")
    generate_plan(plan, path)
    return path / "S3" / "replicate-0001" / "public"


def test_s3_received_denominator_exposes_different_result_from_b0(scenario_s3):
    ctx = load_public_context(scenario_s3, "ST-0001", 1000)
    b0 = decide_b0(ctx)
    b1 = decide_b1(ctx)
    assert b0.status == "VALIDATED"
    assert b0.selected_candidate_votes == (("A", 0), ("B", 150), ("C", 326))
    assert b1.eligible_received_reports == 8
    assert b1.threshold_required_support == 6
    assert b1.status == "UNRESOLVED" and b1.reason == "CANDIDATE_THRESHOLD_NOT_MET"
    assert accepted(b1) == {"A": 0, "B": None, "C": 326}
    assert candidate(b1, "B").score_frequencies == ((146, 1), (150, 5))
    assert candidate(b1, "B").missing_reports == 2


def test_s3_empty_prefix_has_no_reports(scenario_s3):
    d = decide_b1(load_public_context(scenario_s3, "ST-0001", 0))
    assert d.status == "UNRESOLVED" and d.reason == "NO_ELIGIBLE_REPORTS"


def test_cli_b1_evaluates_only_public_artifacts(scenario_s3, monkeypatch):
    orig_read = Path.read_text
    paths = []
    def watch_read(path, *args, **kwargs):
        paths.append(str(path))
        return orig_read(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", watch_read)
    d = decide_b1(load_public_context(scenario_s3, "ST-0001", 1000))
    assert d.method_id == "B1"
    assert {Path(s).name for s in paths} == {"contest.json", "stations.json"}
    assert not any("restricted" in str(path).lower() for path in paths)


def test_cli_b1_json(scenario_s3):
    result = subprocess.run([
        sys.executable, "-m", "hci_dec.cli", "consensus-b1",
        "--public-dir", str(scenario_s3), "--station", "ST-0001", "--cutoff", "1000",
    ], capture_output=True, text=True, check=True)
    obj = json.loads(result.stdout)
    assert obj["method_id"] == "B1"
    assert obj["reason"] == "CANDIDATE_THRESHOLD_NOT_MET"
    assert obj["threshold"]["denominator"] == 8
    assert len(obj["candidate_consensus"]) == 3


def test_cli_b1_bad_public_input_exit_nonzero(tmp_path):
    cmd = subprocess.run([
        sys.executable, "-m", "hci_dec.cli", "consensus-b1",
        "--public-dir", str(tmp_path), "--station", "ST-0001", "--cutoff", "1000",
    ], capture_output=True, text=True)
    assert cmd.returncode != 0


def test_candidate_consensus_may_be_revoked_by_later_report():
    early = make_context(group(2), cutoff=10)
    later = make_context(group(2) + [report(3, {"A": 11, "B": 21, "C": 31})], cutoff=11)
    before = decide_b1(early)
    after = decide_b1(later)
    assert before.status == "VALIDATED" and before.threshold_required_support == 2
    assert after.status == "UNRESOLVED" and after.threshold_required_support == 3
    assert before.to_dict()["status"] == "VALIDATED"


def test_report_correction_only_changes_effective_observation_at_cutoff():
    from hci_dec.simulation.config import ScenarioConfig
    from hci_dec.simulation.event_emulator import replay
    from hci_dec.simulation.generate import generate_world
    cfg = ScenarioConfig.load(ROOT / "configs/step1_corrections.yaml")
    w = generate_world(cfg)
    ctx_before = build_consensus_context(
        public_contest=w.public_contest, public_station=w.public_stations[0],
        observable_snapshot=replay(w.events, "ST-0001", 26),
    )
    ctx_after = build_consensus_context(
        public_contest=w.public_contest, public_station=w.public_stations[0],
        observable_snapshot=replay(w.events, "ST-0001", 27),
    )
    before = decide_b1(ctx_before)
    after = decide_b1(ctx_after)
    assert (before.eligible_received_reports, after.eligible_received_reports) == (2, 2)
    assert before.threshold_required_support == after.threshold_required_support == 2
    assert len(ctx_before.reports) == len(ctx_after.reports) == 2
    b_report = next(r for r in ctx_before.reports if r.report_id == "R-000001")
    a_report = next(r for r in ctx_after.reports if r.report_id == "R-000001")
    assert "C" not in dict(b_report.candidate_votes)
    assert dict(a_report.candidate_votes)["C"] == 170
    assert candidate(after, "C").observed_reports == candidate(before, "C").observed_reports + 1
    assert before.event_prefix_ids != after.event_prefix_ids


def test_mixed_candidate_scores_are_accepted_without_imputation():
    # Candidate-specific 70% majorities may be contributed by differing reports.
    rs = group(4, {"A": 10, "B": 20, "C": 30})
    rs += group(3, {"A": 10, "B": 20, "C": 31}, start=5)
    rs += group(3, {"A": 11, "B": 21, "C": 30}, start=8)
    d = decide_b1(make_context(rs))
    assert accepted(d) == {"A": 10, "B": 20, "C": 30}
    assert d.status == "VALIDATED"
    # Four reports agree on the entire selected vector, although this is not
    # a requirement of the candidate-level baseline.
    assert len(d.supporting_report_ids) == 4
    assert d.distinct_complete_vectors == 3
