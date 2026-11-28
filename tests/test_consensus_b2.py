"""B2 fixed whole-vector threshold: boundaries, temporal replay and public CLI."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import subprocess
import sys

import pytest

from hci_dec.consensus import build_consensus_context, decide_b0, decide_b1, decide_b2
from hci_dec.consensus.runner import load_public_context
from hci_dec.simulation.scenario_plan import ScenarioPlan, generate_plan

ROOT = Path(__file__).parents[1]
V = {"A": 10, "B": 20, "C": 30}
W = {"A": 11, "B": 21, "C": 31}


def report(i, votes=None, *, eligible=True, valid=None, invalid=None, cast=None):
    return {
        "report_id": f"R-{i}", "station_id": "ST", "contest_id": "ELEC",
        "contributor_id": f"C-{i}", "eligible_for_consensus": eligible,
        "claimed_candidate_votes": dict(V if votes is None else votes),
        "claimed_valid_votes": valid, "claimed_invalid_ballots": invalid,
        "claimed_ballots_cast": cast, "capture_minute": 1,
        "submission_minute": 2, "evidence_ids": [],
    }


def context(reports=(), *, candidates=("A", "B", "C"), registered=200,
            origin=None, prefix=None, cutoff=20):
    return build_consensus_context(
        public_contest={"contest_id": "ELEC", "rule_set": "single_choice", "candidates": list(candidates)},
        public_station={
            "station_id": "ST", "contest_id": "ELEC", "region_id": "R", "department_id": "D",
            "constituency_id": "U", "polling_center_id": "P", "registered_voters": registered,
        },
        observable_snapshot={
            "station_id": "ST", "cutoff_minute": cutoff, "reports": list(reports),
            "evidence": [], "disclosed_provenance": origin if origin is not None else [],
            "event_prefix_ids": prefix if prefix is not None else [],
        },
    )


def group(n, votes=None, start=1, **kw):
    return [report(i, votes, **kw) for i in range(start, start + n)]


def decide(rs, **kw):
    return decide_b2(context(rs, **kw))


def test_exact_70_percent_passes_whole_vector():
    d = decide(group(7) + group(3, W, start=8))
    assert (d.status, d.reason) == ("VALIDATED", "WHOLE_VECTOR_AT_THRESHOLD")
    assert (d.method_id, d.method_version, d.contract_version) == ("B2", "1.0", "1.0")
    assert dict(d.selected_candidate_votes) == V
    assert d.supporting_report_ids == tuple(f"R-{i}" for i in range(1, 8))
    assert (d.eligible_received_reports, d.complete_eligible_reports, d.partial_eligible_reports) == (10, 10, 0)
    assert (d.threshold_min_percent, d.threshold_required_support, d.threshold_denominator_policy) == (
        70, 7, "ELIGIBLE_RECEIVED")
    assert (d.leading_support, d.leading_tie_count, d.distinct_complete_vectors) == (7, 1, 2)
    assert d.vector_feasible is True


@pytest.mark.parametrize("agree,total,passes", [
    (1, 1, True), (1, 2, False), (2, 2, True), (2, 3, False),
    (3, 4, True), (4, 6, False), (5, 7, True), (6, 9, False),
    (7, 9, True), (6, 10, False), (7, 10, True),
    (69, 100, False), (70, 100, True), (71, 101, True),
])
def test_exact_integer_threshold_boundaries(agree, total, passes):
    rs = group(agree) + group(total - agree, W, start=agree + 1)
    d = decide(rs)
    assert (d.status == "VALIDATED") is passes
    assert d.threshold_required_support == (70 * total + 99) // 100


def test_six_matching_plus_four_partial_are_not_six_out_of_six():
    rs = group(6) + group(4, {"A": 10, "B": 20}, start=7)
    d = decide(rs)
    assert (d.status, d.reason) == ("UNRESOLVED", "WHOLE_VECTOR_THRESHOLD_NOT_MET")
    assert (d.eligible_received_reports, d.complete_eligible_reports, d.partial_eligible_reports) == (10, 6, 4)
    assert (d.leading_support, d.threshold_required_support) == (6, 7)
    assert len(d.supporting_report_ids) == 6  # leading support retained as diagnostic
    assert d.selected_candidate_votes is None


def test_seven_complete_plus_three_partial_pass():
    d = decide(group(7) + group(3, {"A": 10}, start=8))
    assert d.status == "VALIDATED"
    assert (d.complete_eligible_reports, d.partial_eligible_reports, d.threshold_required_support) == (7, 3, 7)


def test_partial_reports_cannot_artificially_raise_vector_support():
    d = decide(group(1, {"A": 10, "B": 20}) + group(1, {"B": 20, "C": 30}, start=2))
    assert (d.reason, d.complete_eligible_reports, d.distinct_complete_vectors) == (
        "NO_COMPLETE_ELIGIBLE_VECTOR", 0, 0)
    assert d.leading_support == 0 and d.supporting_report_ids == ()


def test_zero_observation_and_missing_candidate_are_different():
    zero = {"A": 0, "B": 20, "C": 30}
    d = decide(group(7, zero) + group(3, {"B": 20, "C": 30}, start=8))
    assert d.status == "VALIDATED"
    assert dict(d.selected_candidate_votes)["A"] == 0


def test_zero_eligible_reports():
    d = decide([])
    assert (d.status, d.reason) == ("UNRESOLVED", "NO_ELIGIBLE_REPORTS")
    assert d.threshold_required_support == 0 and d.leading_tie_count == 0
    assert d.to_dict()["threshold"]["denominator"] == 0


def test_ineligible_reports_do_not_count_or_dilute():
    d = decide([report(1), report(2, W, eligible=False), report(3, W, eligible=False)])
    assert d.status == "VALIDATED"
    assert d.eligible_received_reports == 1 and d.ineligible_received_reports == 2
    assert d.threshold_required_support == 1


def test_all_received_reports_ineligible():
    d = decide(group(3, eligible=False))
    assert d.reason == "NO_ELIGIBLE_REPORTS"
    assert d.ineligible_received_reports == 3


def test_tie_not_resolved_by_ids_or_order():
    a = group(2) + group(2, W, start=3)
    d = decide(a)
    assert (d.status, d.reason) == ("UNRESOLVED", "TIED_LEADING_VECTORS")
    assert d.leading_tie_count == 2 and d.leading_support == 2
    assert d.selected_candidate_votes is None and d.supporting_report_ids == ()
    assert decide(list(reversed(a))).to_dict() == d.to_dict()


def test_unique_plurality_is_not_enough_for_b2():
    rs = group(5) + group(3, W, start=6) + group(2, {"A": 9, "B": 19, "C": 29}, start=9)
    d = decide(rs)
    assert d.reason == "WHOLE_VECTOR_THRESHOLD_NOT_MET"
    assert d.leading_tie_count == 1 and d.leading_support == 5
    assert decide_b0(context(rs)).status == "VALIDATED"


def test_infeasible_threshold_vector_never_silently_repaired():
    bad = {"A": 80, "B": 80, "C": 60}
    d = decide(group(7, bad) + group(3, V, start=8), registered=150)
    assert (d.status, d.reason) == ("UNRESOLVED", "INFEASIBLE_THRESHOLD_VECTOR")
    assert d.vector_feasible is False and d.selected_candidate_votes is None
    assert d.supporting_report_ids == tuple(f"R-{i}" for i in range(1, 8))


def test_registered_voter_feasibility_boundary_is_inclusive():
    assert decide(group(1), registered=60).status == "VALIDATED"
    assert decide(group(1), registered=59).reason == "INFEASIBLE_THRESHOLD_VECTOR"


def test_optional_claims_are_only_diagnostics():
    rs = group(7) + group(3, W, start=8)
    rs[0]["claimed_valid_votes"] = 100
    rs[1]["claimed_ballots_cast"] = 1000
    d = decide(rs)
    assert d.status == "VALIDATED" and d.inconsistent_summary_reports == 2
    assert dict(d.selected_candidate_votes) == V


def test_missing_optional_aggregates_are_not_imputed():
    d = decide(group(2))
    assert d.status == "VALIDATED" and d.inconsistent_summary_reports == 0
    assert d.vector_feasible is True


def test_b1_can_validate_candidate_marginals_when_b2_cannot():
    rs = group(4, V) + group(3, {"A": 10, "B": 20, "C": 31}, start=5)
    rs += group(3, {"A": 11, "B": 21, "C": 30}, start=8)
    assert decide_b1(context(rs)).status == "VALIDATED"
    b2 = decide(rs)
    assert b2.reason == "WHOLE_VECTOR_THRESHOLD_NOT_MET"
    assert b2.leading_support == 4 and b2.threshold_required_support == 7


def test_b1_can_compose_a_vector_even_when_no_report_is_complete():
    candidates = ("A", "B", "C", "D")
    rs = [report(i, {c: 10 for c in candidates if c != missing})
          for i, missing in enumerate(["A", "A", "B", "B", "C", "C", "D", "D"], 1)]
    rs += [report(9, {"A": 10, "B": 10}), report(10, {"C": 10, "D": 10})]
    ctx = context(rs, candidates=candidates)
    assert decide_b1(ctx).status == "VALIDATED"
    assert decide_b2(ctx).reason == "NO_COMPLETE_ELIGIBLE_VECTOR"


def test_provenance_disclosure_does_not_reweight_b2():
    rs = group(2)
    origin = [{"report_a": "R-1", "report_b": "R-2", "relation": "SHARED_DOCUMENTARY_ORIGIN"}]
    a = decide_b2(context(rs))
    b = decide_b2(context(rs, origin=origin))
    assert a.to_dict() == b.to_dict()


def test_order_independence_with_multiple_vectors_and_partials():
    rs = group(7) + group(2, W, start=8) + group(1, {"A": 10}, start=10)
    assert decide(rs).to_dict() == decide(list(reversed(rs))).to_dict()


def test_input_snapshot_is_immutable_and_does_not_alias_reports():
    rs = group(1)
    ctx = context(rs)
    rs[0]["claimed_candidate_votes"]["A"] = 999
    assert dict(decide_b2(ctx).selected_candidate_votes) == V
    with pytest.raises(FrozenInstanceError):
        ctx.registered_voters = 999
    with pytest.raises(FrozenInstanceError):
        decide_b2(ctx).status = "NEW"


def test_rejects_unsupported_contract_or_wrong_type():
    with pytest.raises(ValueError, match="contract"):
        decide_b2(None)
    ctx = context(group(1))
    object.__setattr__(ctx, "contract_version", "wrong")
    with pytest.raises(ValueError, match="contract"):
        decide_b2(ctx)


def test_input_rejects_hidden_information_in_report():
    rs = group(1)
    rs[0]["hidden_manipulation_label"] = True
    with pytest.raises(ValueError):
        context(rs)


def test_input_rejects_duplicate_effective_reports():
    r = report(1)
    with pytest.raises(ValueError, match="report_id"):
        context([r, deepcopy(r)])


def test_decision_json_contract_is_additive_only():
    ctx = context(group(7) + group(3, W, start=8), prefix=["EV-1", "EV-2"])
    b0 = decide_b0(ctx).to_dict()
    b1 = decide_b1(ctx).to_dict()
    b2 = decide_b2(ctx).to_dict()
    assert "threshold" not in b0 and "candidate_consensus" not in b0
    assert b1["threshold"]["denominator"] == 10 and len(b1["candidate_consensus"]) == 3
    assert b2["threshold"] == {
        "minimum_percent": 70, "required_support": 7,
        "denominator_policy": "ELIGIBLE_RECEIVED", "denominator": 10,
    }
    assert "candidate_consensus" not in b2
    assert b2["event_prefix_ids"] == ["EV-1", "EV-2"]
    payload = json.dumps(b2)
    assert "hidden" not in payload.lower() and "authentic" not in payload.lower()


def test_arrival_of_late_disagreement_can_revoke_threshold():
    early = decide(group(2), cutoff=10)
    late = decide(group(2) + [report(3, W)], cutoff=11)
    assert early.status == "VALIDATED"
    assert late.status == "UNRESOLVED" and late.threshold_required_support == 3
    assert early.to_dict()["status"] == "VALIDATED"


def test_correction_event_updates_effective_vector_only_at_its_cutoff():
    from hci_dec.simulation.config import ScenarioConfig
    from hci_dec.simulation.event_emulator import replay
    from hci_dec.simulation.generate import generate_world
    config = ScenarioConfig.load(ROOT / "configs/step1_corrections.yaml")
    world = generate_world(config)
    before = build_consensus_context(
        public_contest=world.public_contest, public_station=world.public_stations[0],
        observable_snapshot=replay(world.events, "ST-0001", 26),
    )
    after = build_consensus_context(
        public_contest=world.public_contest, public_station=world.public_stations[0],
        observable_snapshot=replay(world.events, "ST-0001", 27),
    )
    assert len(before.reports) == len(after.reports)
    assert "C" not in dict(next(r for r in before.reports if r.report_id == "R-000001").candidate_votes)
    assert "C" in dict(next(r for r in after.reports if r.report_id == "R-000001").candidate_votes)
    assert decide_b2(before).eligible_received_reports == decide_b2(after).eligible_received_reports
    assert decide_b2(before).complete_eligible_reports + 1 == decide_b2(after).complete_eligible_reports
    assert before.event_prefix_ids != after.event_prefix_ids


@pytest.fixture(scope="module")
def s3_public(tmp_path_factory):
    folder = tmp_path_factory.mktemp("b2-plan") / "plan"
    generate_plan(ScenarioPlan.load(ROOT / "configs/step1_scenarios.yaml"), folder)
    return folder / "S3" / "replicate-0001" / "public"


def test_s3_b0_vs_b1_vs_b2(s3_public):
    ctx = load_public_context(s3_public, "ST-0001", 1000)
    b0, b1, b2 = decide_b0(ctx), decide_b1(ctx), decide_b2(ctx)
    assert b0.status == "VALIDATED"
    assert b1.reason == "CANDIDATE_THRESHOLD_NOT_MET"
    assert (b2.status, b2.reason) == ("UNRESOLVED", "WHOLE_VECTOR_THRESHOLD_NOT_MET")
    assert (b2.eligible_received_reports, b2.complete_eligible_reports, b2.partial_eligible_reports) == (8, 6, 2)
    assert (b2.leading_support, b2.threshold_required_support, b2.distinct_complete_vectors) == (5, 6, 2)


def test_s3_zero_cutoff(s3_public):
    d = decide_b2(load_public_context(s3_public, "ST-0001", 0))
    assert d.reason == "NO_ELIGIBLE_REPORTS" and d.event_prefix_ids == ()


def test_public_runner_does_not_read_restricted_files(s3_public, monkeypatch):
    read = Path.read_text
    paths = []
    def recording_read(path, *args, **kwargs):
        paths.append(str(path))
        return read(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", recording_read)
    d = decide_b2(load_public_context(s3_public, "ST-0001", 1000))
    assert d.method_id == "B2"
    assert {Path(x).name for x in paths} == {"contest.json", "stations.json"}
    assert not any("restricted" in x.lower() for x in paths)


def test_cli_help_does_not_crash_on_percent_signs_python_314_regression():
    completed = subprocess.run(
        [sys.executable, "-m", "hci_dec.cli", "--help"],
        capture_output=True, text=True, check=True,
    )
    assert "consensus-b0" in completed.stdout
    assert "consensus-b1" in completed.stdout
    assert "consensus-b2" in completed.stdout
    assert "70%" in completed.stdout
    assert "70%%" not in completed.stdout


def test_cli_b2_reports_public_decision(s3_public):
    completed = subprocess.run([
        sys.executable, "-m", "hci_dec.cli", "consensus-b2",
        "--public-dir", str(s3_public), "--station", "ST-0001", "--cutoff", "1000",
    ], capture_output=True, text=True, check=True)
    obj = json.loads(completed.stdout)
    assert obj["method_id"] == "B2"
    assert obj["reason"] == "WHOLE_VECTOR_THRESHOLD_NOT_MET"
    assert obj["threshold"]["required_support"] == 6
    assert obj["diagnostics"]["leading_support"] == 5


def test_cli_b2_zero_cutoff_returns_no_reports(s3_public):
    completed = subprocess.run([
        sys.executable, "-m", "hci_dec.cli", "consensus-b2",
        "--public-dir", str(s3_public), "--station", "ST-0001", "--cutoff", "0",
    ], capture_output=True, text=True, check=True)
    obj = json.loads(completed.stdout)
    assert (obj["status"], obj["reason"]) == ("UNRESOLVED", "NO_ELIGIBLE_REPORTS")


def test_cli_b2_missing_public_dir_fails(tmp_path):
    completed = subprocess.run([
        sys.executable, "-m", "hci_dec.cli", "consensus-b2",
        "--public-dir", str(tmp_path), "--station", "ST-0001", "--cutoff", "1000",
    ], capture_output=True, text=True)
    assert completed.returncode != 0
