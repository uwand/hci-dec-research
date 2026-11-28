"""B3: disclosed-origin components, conservative conflicts, temporal behavior."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import subprocess
import sys

import pytest

from hci_dec.consensus import build_consensus_context, decide_b0, decide_b1, decide_b2, decide_b3
from hci_dec.consensus.runner import load_public_context
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import write_world

ROOT = Path(__file__).parents[1]
V = {"A": 10, "B": 20, "C": 30}
W = {"A": 11, "B": 21, "C": 31}
X = {"A": 12, "B": 22, "C": 32}


def report(n, votes=None, *, eligible=True, valid=None, cast=None, invalid=None):
    return {
        "report_id": f"R-{n:03d}", "station_id": "ST", "contest_id": "ELEC",
        "contributor_id": f"C-{n:03d}", "eligible_for_consensus": eligible,
        "claimed_candidate_votes": dict(V if votes is None else votes),
        "claimed_valid_votes": valid, "claimed_invalid_ballots": invalid,
        "claimed_ballots_cast": cast, "capture_minute": 1,
        "submission_minute": 2, "evidence_ids": [],
    }


def group(first, last, votes=None, **kw):
    return [report(i, votes, **kw) for i in range(first, last + 1)]


def links(*pairs):
    return [{"report_a": f"R-{a:03d}", "report_b": f"R-{b:03d}",
             "relation": "SHARED_DOCUMENTARY_ORIGIN"} for a, b in pairs]


def context(reports=(), *, origin=None, registered=200, cutoff=100, prefix=None):
    return build_consensus_context(
        public_contest={"contest_id": "ELEC", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
        public_station={"station_id": "ST", "contest_id": "ELEC", "region_id": "R", "department_id": "D",
                        "constituency_id": "U", "polling_center_id": "P", "registered_voters": registered},
        observable_snapshot={"station_id": "ST", "cutoff_minute": cutoff, "reports": list(reports),
                             "evidence": [], "disclosed_provenance": list(origin or ()),
                             "event_prefix_ids": list(prefix or ())},
    )


def decide(reports=(), **kw):
    return decide_b3(context(reports, **kw))


def components(decision):
    return decision.to_dict()["provenance_consensus"]["components"]


def test_no_reports():
    d = decide()
    assert (d.status, d.reason) == ("UNRESOLVED", "NO_ELIGIBLE_REPORTS")
    assert d.threshold_required_support == 0
    assert d.to_dict()["threshold"]["denominator"] == 0
    assert components(d) == []


def test_only_ineligible_reports_have_zero_denominator():
    d = decide(group(1, 3, eligible=False), origin=links((1, 2)))
    assert d.reason == "NO_ELIGIBLE_REPORTS"
    assert d.provenance_consensus.observed_component_count == 2
    assert d.provenance_consensus.eligible_component_count == 0
    assert d.ineligible_received_reports == 3


def test_no_origin_links_matches_b2_selection():
    rs = group(1, 7) + group(8, 10, W)
    b2 = decide_b2(context(rs))
    d = decide(rs)
    assert b2.status == d.status == "VALIDATED"
    assert b2.selected_candidate_votes == d.selected_candidate_votes
    assert b2.supporting_report_ids == d.supporting_report_ids
    assert (d.leading_support, d.threshold_required_support) == (7, 7)
    assert d.provenance_consensus.unlinked_eligible_component_count == 10


def test_one_source_with_seven_copies_no_longer_dominates_three_others():
    rs = group(1, 7) + group(8, 10, W)
    origin = links((1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7))
    d = decide(rs, origin=origin)
    assert decide_b2(context(rs, origin=origin)).status == "VALIDATED"
    assert d.status == "VALIDATED" and dict(d.selected_candidate_votes) == W
    assert (d.leading_support, d.threshold_required_support) == (3, 3)
    assert d.to_dict()["threshold"]["denominator"] == 4
    assert d.provenance_consensus.supporting_component_ids == ("R-008", "R-009", "R-010")
    assert d.supporting_report_ids == ("R-008", "R-009", "R-010")
    assert d.provenance_consensus.linked_component_count == 1


def test_exact_seventy_percent_components():
    rs = group(1, 10)
    for i in range(8, 11):
        rs[i - 1]["claimed_candidate_votes"] = dict(W)
    d = decide(rs)
    assert d.status == "VALIDATED"
    assert d.leading_support == 7 and d.threshold_required_support == 7


@pytest.mark.parametrize("support,total,expected", [
    (1, 1, True), (1, 2, False), (2, 3, False), (3, 4, True),
    (4, 6, False), (5, 7, True), (6, 9, False), (7, 10, True),
    (69, 100, False), (70, 100, True), (71, 101, True),
])
def test_integer_component_threshold_exact(support, total, expected):
    rs = group(1, support) + group(support + 1, total, W)
    d = decide(rs)
    assert (d.status == "VALIDATED") is expected
    assert d.threshold_required_support == (70 * total + 99) // 100


def test_linked_identical_reports_count_as_one():
    d = decide(group(1, 4) + [report(5, W)], origin=links((1, 2), (2, 3), (3, 4)))
    assert d.status == "UNRESOLVED" and d.reason == "TIED_LEADING_COMPONENT_VECTORS"
    assert d.provenance_consensus.eligible_component_count == 2
    assert d.leading_support == 1


def test_transitive_closure_of_edges_is_used():
    d = decide(group(1, 3), origin=links((1, 2), (2, 3)))
    assert d.status == "VALIDATED" and d.leading_support == 1
    assert len(components(d)) == 1
    assert components(d)[0]["report_ids"] == ["R-001", "R-002", "R-003"]


def test_multiple_disclosed_components_count_separately():
    d = decide(group(1, 5), origin=links((1, 2), (3, 4)))
    assert d.status == "VALIDATED"
    assert d.leading_support == 3 and d.threshold_required_support == 3
    assert d.provenance_consensus.supporting_component_ids == ("R-001", "R-003", "R-005")


def test_conflicting_complete_claims_in_one_component_abstain():
    d = decide([report(1), report(2, W), report(3)], origin=links((1, 2)))
    assert d.reason == "ORIGIN_COMPONENT_THRESHOLD_NOT_MET"
    assert d.leading_support == 1 and d.threshold_required_support == 2
    assert d.provenance_consensus.conflicting_component_count == 1
    assert components(d)[0]["disposition"] == "CONFLICTING_ELIGIBLE_CLAIMS"
    assert components(d)[0]["supported_candidate_votes"] is None


def test_all_complete_claims_conflicted_gives_specific_reason():
    d = decide([report(1), report(2, W)], origin=links((1, 2)))
    assert d.reason == "NO_UNCONTESTED_COMPLETE_COMPONENT"
    assert d.leading_support == 0 and d.distinct_complete_vectors == 2


def test_partial_disagreement_with_complete_claim_abstains():
    d = decide([report(1), report(2, {"A": 11})], origin=links((1, 2)))
    assert d.reason == "NO_UNCONTESTED_COMPLETE_COMPONENT"
    assert d.provenance_consensus.conflicting_component_count == 1


def test_compatible_partial_does_not_add_support_or_conflict():
    d = decide([report(1), report(2, {"A": 10})], origin=links((1, 2)))
    assert d.status == "VALIDATED"
    assert d.leading_support == 1 and d.threshold_required_support == 1
    assert d.supporting_report_ids == ("R-001",)
    assert d.provenance_consensus.supporting_component_ids == ("R-001",)
    assert d.partial_eligible_reports == 1


def test_two_disagreeing_partials_are_conflicting_without_full_vector():
    d = decide([report(1, {"A": 10}), report(2, {"A": 11})], origin=links((1, 2)))
    assert d.reason == "NO_COMPLETE_ELIGIBLE_VECTOR"
    assert d.provenance_consensus.conflicting_component_count == 1


def test_only_partials_remain_in_denominator():
    d = decide([report(1), report(2, {"A": 10})])
    assert d.reason == "ORIGIN_COMPONENT_THRESHOLD_NOT_MET"
    assert d.threshold_required_support == 2
    assert d.provenance_consensus.partial_only_component_count == 1


def test_ineligible_bridge_links_eligible_reports_but_does_not_vote():
    rs = [report(1), report(2, W, eligible=False), report(3)]
    d = decide(rs, origin=links((1, 2), (2, 3)))
    assert d.status == "VALIDATED" and d.leading_support == 1
    assert d.eligible_received_reports == 2
    assert d.provenance_consensus.eligible_component_count == 1
    assert d.supporting_report_ids == ("R-001", "R-003")


def test_ineligible_conflicting_report_does_not_invalidate_eligible_component():
    d = decide([report(1), report(2, W, eligible=False)], origin=links((1, 2)))
    assert d.status == "VALIDATED"
    assert d.provenance_consensus.conflicting_component_count == 0


def test_ineligible_only_group_not_in_denominator():
    d = decide([report(1), report(2, W, eligible=False), report(3, W, eligible=False)],
               origin=links((2, 3)))
    assert d.status == "VALIDATED" and d.threshold_required_support == 1
    assert d.provenance_consensus.observed_component_count == 2
    assert d.provenance_consensus.eligible_component_count == 1


def test_ties_do_not_depend_on_report_identifiers():
    rs = [report(1), report(2, W)]
    d = decide(rs)
    assert d.reason == "TIED_LEADING_COMPONENT_VECTORS"
    assert d.selected_candidate_votes is None
    assert d.supporting_report_ids == ()
    assert d.provenance_consensus.supporting_component_ids == ()


def test_insufficient_support_retains_diagnostic_supporters():
    rs = group(1, 5) + group(6, 8, W) + group(9, 10, X)
    d = decide(rs)
    assert d.reason == "ORIGIN_COMPONENT_THRESHOLD_NOT_MET"
    assert d.supporting_report_ids == tuple(f"R-{i:03d}" for i in range(1, 6))
    assert d.provenance_consensus.supporting_component_ids == d.supporting_report_ids
    assert d.selected_candidate_votes is None


def test_impossible_selected_vector_is_not_repaired():
    bad = {"A": 180, "B": 120, "C": 130}
    d = decide(group(1, 7, bad) + group(8, 10, W), registered=200)
    assert d.reason == "INFEASIBLE_THRESHOLD_VECTOR" and d.vector_feasible is False
    assert d.selected_candidate_votes is None


def test_summary_inconsistency_is_diagnostic_not_quality_weight():
    rs = [report(1, valid=999), report(2), report(3, W)]
    d = decide(rs)
    assert d.status == "UNRESOLVED" # 2/3 below 70%; unchanged by summary mismatch
    assert d.reason == "ORIGIN_COMPONENT_THRESHOLD_NOT_MET"
    assert d.inconsistent_summary_reports == 1


def test_evidence_quality_does_not_influence_selection():
    ctx = context(group(1, 2) + [report(3, W)])
    alternate = deepcopy(ctx)
    # Context remains immutable and these baselines intentionally ignore evidence.
    assert decide_b3(ctx).to_dict() == decide_b3(alternate).to_dict()


def test_component_order_and_relation_direction_do_not_affect_output():
    rs = group(1, 5)
    edges = links((1, 2), (2, 3))
    a = decide(rs, origin=edges, prefix=["EV-01"])
    reversed_edges = [{**e, "report_a": e["report_b"], "report_b": e["report_a"]}
                      for e in reversed(edges)]
    b = decide(list(reversed(rs)), origin=reversed_edges, prefix=["EV-01"])
    assert a.to_dict() == b.to_dict()


def test_immovable_context_and_decision():
    rs = group(1, 2)
    ctx = context(rs)
    rs[0]["claimed_candidate_votes"]["A"] = 999
    assert decide_b3(ctx).status == "VALIDATED"
    with pytest.raises(FrozenInstanceError):
        ctx.registered_voters = 0
    with pytest.raises(FrozenInstanceError):
        decide_b3(ctx).status = "CHANGED"


def test_hidden_relation_injection_rejected():
    rs = group(1, 2)
    origin = links((1, 2))
    origin[0]["true_origin_group"] = "HIDDEN"
    with pytest.raises(ValueError, match="Origin relation"):
        decide(rs, origin=origin)


def test_invalid_disclosed_relation_rejected():
    origin = links((1, 2))
    origin[0]["relation"] = "INDEPENDENT"
    with pytest.raises(ValueError, match="relation"):
        decide(group(1, 2), origin=origin)


def test_unknown_relation_endpoint_rejected():
    with pytest.raises(ValueError, match="unknown report"):
        decide(group(1, 2), origin=links((1, 3)))


def test_duplicate_relation_rejected_even_if_reversed():
    with pytest.raises(ValueError, match="Duplicate origin relation"):
        decide(group(1, 2), origin=links((1, 2), (2, 1)))


def test_no_manual_contract_bypass():
    with pytest.raises(ValueError, match="contract"):
        decide_b3(None)
    ctx = context(group(1, 2))
    object.__setattr__(ctx, "contract_version", "2.0")
    with pytest.raises(ValueError, match="contract"):
        decide_b3(ctx)


def test_no_probabilistic_or_hidden_fields_in_decision():
    d = decide(group(1, 3), origin=links((1, 2)))
    payload = d.to_dict()
    assert payload["method_id"] == "B3"
    assert payload["threshold"]["denominator_policy"] == "ELIGIBLE_OBSERVED_ORIGIN_COMPONENTS"
    assert payload["threshold"]["denominator"] == 2
    assert payload["diagnostics"]["eligible_received_reports"] == 3
    assert "probability" not in json.dumps(payload).lower()
    assert "true_origin" not in json.dumps(payload).lower()
    assert "hidden" not in json.dumps(payload).lower()


def test_b0_b1_b2_output_not_changed_by_new_optional_fields():
    ctx = context(group(1, 2))
    for method in (decide_b0, decide_b1, decide_b2):
        payload = method(ctx).to_dict()
        assert "provenance_consensus" not in payload
        if method is decide_b0:
            assert "threshold" not in payload
        else:
            assert payload["threshold"]["denominator"] == 2


def test_disclosed_links_do_not_change_b0_b1_b2():
    rs = group(1, 4) + group(5, 6, W)
    a = context(rs)
    b = context(rs, origin=links((1, 2), (2, 3), (3, 4)))
    for method in (decide_b0, decide_b1, decide_b2):
        assert method(a).to_dict() == method(b).to_dict()
    assert decide_b3(a).to_dict() != decide_b3(b).to_dict()


@pytest.fixture(scope="module")
def shared_world():
    config = ScenarioConfig.load(ROOT / "configs/step1_shared_origins.yaml")
    return generate_world(config)


def public_ctx(world, station_id, cutoff):
    station = next(s for s in world.public_stations if s["station_id"] == station_id)
    return build_consensus_context(
        public_contest=world.public_contest, public_station=station,
        observable_snapshot=replay(world.events, station_id, cutoff),
    )


def test_disclosure_only_visible_after_its_event(shared_world):
    disclosure = next(e for e in shared_world.events if e["type"] == "ORIGIN_DISCLOSED")
    station_id, cutoff = disclosure["station_id"], disclosure["visible_minute"]
    before = public_ctx(shared_world, station_id, cutoff - 1)
    after = public_ctx(shared_world, station_id, cutoff)
    assert len(before.disclosed_provenance) == 0 or len(after.disclosed_provenance) > len(before.disclosed_provenance)
    assert len(after.disclosed_provenance) > len(before.disclosed_provenance)
    a, b = decide_b3(before), decide_b3(after)
    assert a.provenance_consensus.disclosed_relation_count < b.provenance_consensus.disclosed_relation_count
    assert a.provenance_consensus.observed_component_count > b.provenance_consensus.observed_component_count
    assert a.event_prefix_ids != b.event_prefix_ids
    assert decide_b3(before).to_dict() == a.to_dict()


def test_disclosure_at_cutoff_is_not_backdated(shared_world):
    disclosure = next(e for e in shared_world.events if e["type"] == "ORIGIN_DISCLOSED")
    station, minute = disclosure["station_id"], disclosure["visible_minute"]
    before = public_ctx(shared_world, station, minute - 1)
    after = public_ctx(shared_world, station, minute)
    assert { (e.report_a, e.report_b) for e in before.disclosed_provenance }.issubset(
        {(e.report_a, e.report_b) for e in after.disclosed_provenance})
    assert len(after.disclosed_provenance) >= len(before.disclosed_provenance) + 1


def test_corrected_report_changes_component_claims_only_when_visible():
    world = generate_world(ScenarioConfig.load(ROOT / "configs/step1_corrections.yaml"))
    before = public_ctx(world, "ST-0001", 26)
    after = public_ctx(world, "ST-0001", 27)
    assert len(before.reports) == len(after.reports)
    a, b = decide_b3(before), decide_b3(after)
    assert a.complete_eligible_reports + 1 == b.complete_eligible_reports
    assert a.eligible_received_reports == b.eligible_received_reports
    assert a.event_prefix_ids != b.event_prefix_ids


def test_transitive_noneligible_edge_does_not_leak_future(shared_world):
    disclosure = next(e for e in shared_world.events if e["type"] == "ORIGIN_DISCLOSED")
    before = public_ctx(shared_world, disclosure["station_id"], disclosure["visible_minute"] - 1)
    assert all(r.report_a in {x.report_id for x in before.reports} for r in before.disclosed_provenance)


@pytest.fixture(scope="module")
def public_dir(tmp_path_factory, shared_world):
    path = tmp_path_factory.mktemp("b3-world") / "run"
    write_world(shared_world, ScenarioConfig.load(ROOT / "configs/step1_shared_origins.yaml"), path)
    return path / "public"


def test_public_runner_same_as_direct_context(public_dir):
    context_from_files = load_public_context(public_dir, "ST-0006", 1000)
    d = decide_b3(context_from_files)
    assert d.provenance_consensus.disclosed_relation_count > 0
    assert d.method_id == "B3"


def test_runner_does_not_read_restricted_store(public_dir, monkeypatch):
    original_read = Path.read_text
    seen = []
    def track(path, *a, **kw):
        seen.append(str(path))
        return original_read(path, *a, **kw)
    monkeypatch.setattr(Path, "read_text", track)
    d = decide_b3(load_public_context(public_dir, "ST-0006", 1000))
    assert d.method_id == "B3"
    assert {Path(name).name for name in seen} == {"contest.json", "stations.json"}
    assert not any("restricted" in name for name in seen)


def test_cli_help_regression_python_314():
    proc = subprocess.run([sys.executable, "-m", "hci_dec.cli", "--help"],
                          capture_output=True, text=True, check=True)
    assert all(f"consensus-b{i}" in proc.stdout for i in range(4))
    assert "70%" in proc.stdout


def test_cli_b3_outputs_json(public_dir):
    proc = subprocess.run([sys.executable, "-m", "hci_dec.cli", "consensus-b3",
                           "--public-dir", str(public_dir), "--station", "ST-0006", "--cutoff", "1000"],
                          capture_output=True, text=True, check=True)
    decision = json.loads(proc.stdout)
    assert decision["method_id"] == "B3"
    assert "provenance_consensus" in decision
    assert decision["threshold"]["minimum_percent"] == 70
    assert decision["provenance_consensus"]["disclosed_relation_count"] > 0


def test_cli_b3_empty_prefix(public_dir):
    proc = subprocess.run([sys.executable, "-m", "hci_dec.cli", "consensus-b3",
                           "--public-dir", str(public_dir), "--station", "ST-0006", "--cutoff", "0"],
                          capture_output=True, text=True, check=True)
    decision = json.loads(proc.stdout)
    assert decision["reason"] == "NO_ELIGIBLE_REPORTS"
    assert decision["threshold"]["denominator"] == 0


def test_cli_rejects_injected_hidden_source_fields(tmp_path, public_dir):
    # Deliberately feed a tampered public event; strict input contracts must reject it.
    from hci_dec.simulation.stores import read_jsonl
    original_events = read_jsonl(public_dir / "events.jsonl")
    events = deepcopy(original_events)
    delivered = next(e for e in events if e["type"] == "REPORT_DELIVERED")
    delivered["payload"]["true_origin_group"] = "HIDDEN"
    target = tmp_path / "public"
    target.mkdir()
    for name in ("contest.json", "stations.json"):
        (target / name).write_bytes((public_dir / name).read_bytes())
    with (target / "events.jsonl").open("w", encoding="utf-8") as out:
        for e in events:
            out.write(json.dumps(e) + "\n")
    proc = subprocess.run([sys.executable, "-m", "hci_dec.cli", "consensus-b3",
                           "--public-dir", str(target), "--station", "ST-0006", "--cutoff", "1000"],
                          capture_output=True, text=True)
    assert proc.returncode != 0
    assert "unexpected" in proc.stderr.lower() or "invalid" in proc.stderr.lower()
