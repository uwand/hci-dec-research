"""Step 2.1 B0 tests: input contracts, decision semantics and replay integration."""

from copy import deepcopy
from dataclasses import FrozenInstanceError
from pathlib import Path
import json
import subprocess
import sys

import pytest

from hci_dec.consensus import build_consensus_context, decide_b0
from hci_dec.consensus.runner import load_public_context
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import write_world

ROOT = Path(__file__).parents[1]


def example_report(rid: str, contributor: str, votes: dict[str, int], *,
                   eligible: bool = True, valid: int | None = 60,
                   invalid: int | None = 2, cast: int | None = 62):
    return {
        "report_id": rid, "station_id": "ST-TEST", "contest_id": "ELECTION",
        "contributor_id": contributor, "eligible_for_consensus": eligible,
        "claimed_candidate_votes": votes,
        "claimed_valid_votes": valid,
        "claimed_invalid_ballots": invalid,
        "claimed_ballots_cast": cast,
        "capture_minute": 1, "submission_minute": 2,
        "evidence_ids": [],
    }


def context_for(*reports, cutoff=20, registered=200, evidence=None, origin=None, prefix=None):
    return build_consensus_context(
        public_contest={"contest_id": "ELECTION", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
        public_station={
            "station_id": "ST-TEST", "contest_id": "ELECTION", "region_id": "REG-1",
            "department_id": "DEP-1", "constituency_id": "CON-1",
            "polling_center_id": "CEN-1", "registered_voters": registered,
        },
        observable_snapshot={
            "station_id": "ST-TEST", "cutoff_minute": cutoff,
            "reports": list(reports), "evidence": evidence if evidence is not None else [],
            "disclosed_provenance": origin if origin is not None else [],
            "event_prefix_ids": prefix if prefix is not None else [],
        },
    )


V1 = {"A": 10, "B": 20, "C": 30}
V2 = {"A": 11, "B": 19, "C": 30}


def rr(i, votes=V1, **kw):
    return example_report(f"R-{i}", f"C-{i}", dict(votes), **kw)


def test_unique_plurality_without_threshold():
    d = decide_b0(context_for(rr(1), rr(2), rr(3, V2)))
    assert (d.status, d.reason) == ("VALIDATED", "UNIQUE_FEASIBLE_PLURALITY")
    assert dict(d.selected_candidate_votes) == V1
    assert d.leading_support == 2
    assert d.eligible_received_reports == 3
    assert d.supporting_report_ids == ("R-1", "R-2")


def test_single_report_is_sufficient_for_b0():
    d = decide_b0(context_for(rr(1)))
    assert d.status == "VALIDATED" and d.leading_support == 1


def test_tied_plurality_is_unresolved():
    d = decide_b0(context_for(rr(1), rr(2, V2)))
    assert (d.status, d.reason) == ("UNRESOLVED", "TIED_PLURALITY")
    assert d.leading_tie_count == 2 and d.selected_candidate_votes is None
    assert d.leading_support == 1 and d.supporting_report_ids == ()


def test_empty_prefix_unresolved():
    d = decide_b0(context_for())
    assert (d.status, d.reason) == ("UNRESOLVED", "NO_COMPLETE_ELIGIBLE_VECTOR")
    assert d.eligible_received_reports == 0


def test_partial_report_does_not_appear_as_zero_vector():
    incomplete = rr(1, {"A": 10, "B": 20})
    complete = rr(2, {"A": 10, "B": 20, "C": 0}, valid=30, cast=32)
    d = decide_b0(context_for(incomplete, complete))
    assert d.status == "VALIDATED"
    assert dict(d.selected_candidate_votes) == {"A": 10, "B": 20, "C": 0}
    assert d.partial_eligible_reports == 1 and d.complete_eligible_reports == 1
    assert d.leading_support == 1


def test_no_complete_reports_is_unresolved():
    d = decide_b0(context_for(rr(1, {"A": 10}), rr(2, {"B": 20})))
    assert d.reason == "NO_COMPLETE_ELIGIBLE_VECTOR"
    assert d.partial_eligible_reports == 2


def test_ineligible_reports_never_vote():
    d = decide_b0(context_for(rr(1, V2, eligible=False), rr(2, V2, eligible=False), rr(3)))
    assert d.status == "VALIDATED" and dict(d.selected_candidate_votes) == V1
    assert d.ineligible_received_reports == 2 and d.eligible_received_reports == 1


def test_infeasible_leader_unresolved_without_fallback():
    invalid = {"A": 99, "B": 98, "C": 97}
    d = decide_b0(context_for(rr(1, invalid), rr(2, invalid), rr(3), registered=200))
    assert d.reason == "INFEASIBLE_LEADING_VECTOR"
    assert d.status == "UNRESOLVED" and d.selected_candidate_votes is None
    assert d.vector_feasible is False and d.supporting_report_ids == ("R-1", "R-2")


def test_diagnostics_do_not_change_plurality():
    bad = rr(1, V1, valid=999, invalid=2, cast=62)
    d = decide_b0(context_for(bad, rr(2), rr(3, V2)))
    assert d.status == "VALIDATED" and dict(d.selected_candidate_votes) == V1
    assert d.inconsistent_summary_reports == 1


def test_partial_unknown_aggregate_is_not_imputed():
    d = decide_b0(context_for(rr(1, V1, valid=None, invalid=None, cast=None)))
    assert d.status == "VALIDATED" and d.inconsistent_summary_reports == 0


@pytest.mark.parametrize("field,value", [
    ("eligible_for_consensus", 1),
    ("claimed_valid_votes", -1),
    ("claimed_candidate_votes", {"A": True, "B": 3}),
    ("claimed_candidate_votes", {"A": 10, "UNKNOWN": 30}),
    ("submission_minute", -1),
])
def test_bad_report_type_rejected(field, value):
    r = rr(1)
    r[field] = value
    with pytest.raises(ValueError):
        context_for(r)


@pytest.mark.parametrize("field", [
    "is_manipulated", "true_origin_group", "coordination_group_id",
    "authentic_vector", "generation_mechanism",
])
def test_hidden_report_field_injection_rejected(field):
    r = rr(1)
    r[field] = "forbidden"
    with pytest.raises(ValueError):
        context_for(r)


def test_hidden_snapshot_field_injection_rejected():
    snap = {
        "station_id": "ST-TEST", "cutoff_minute": 5, "reports": [],
        "evidence": [], "disclosed_provenance": [], "event_prefix_ids": [],
        "hidden_labels": [{"is_manipulated": True}],
    }
    with pytest.raises(ValueError, match="Observable snapshot"):
        build_consensus_context(
            public_contest={"contest_id": "ELECTION", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
            public_station={"station_id": "ST-TEST", "contest_id": "ELECTION", "region_id": "R", "department_id": "D", "constituency_id": "C", "polling_center_id": "P", "registered_voters": 20},
            observable_snapshot=snap,
        )


def test_duplicate_report_id_rejected():
    with pytest.raises(ValueError, match="report_id"):
        context_for(rr(1), rr(1))


def test_duplicate_contributor_rejected():
    r1 = rr(1)
    r2 = rr(2)
    r2["contributor_id"] = r1["contributor_id"]
    with pytest.raises(ValueError, match="contributor"):
        context_for(r1, r2)


def test_future_report_rejected():
    with pytest.raises(ValueError, match="cutoff"):
        context_for(rr(1), cutoff=1)


def test_evidence_unknown_report_rejected():
    with pytest.raises(ValueError, match="Evidence"):
        context_for(rr(1), evidence=[{
            "evidence_id": "E-1", "report_id": "R-X", "document_type": "SHEET",
            "legibility": .7, "completeness": .7,
        }])


def test_origins_must_only_refer_to_delivered_reports():
    with pytest.raises(ValueError, match="unknown report"):
        context_for(rr(1), origin=[{
            "report_a": "R-1", "report_b": "R-X", "relation": "SHARED_DOCUMENTARY_ORIGIN",
        }])


def test_disclosed_origin_is_readable_but_no_effect_on_b0():
    independent = context_for(rr(1), rr(2))
    disclosed = context_for(rr(1), rr(2), origin=[{
        "report_a": "R-1", "report_b": "R-2", "relation": "SHARED_DOCUMENTARY_ORIGIN",
    }])
    assert len(disclosed.disclosed_provenance) == 1
    assert decide_b0(independent).selected_candidate_votes == decide_b0(disclosed).selected_candidate_votes


def test_frozen_context_and_nested_input_defensive_copy():
    original = rr(1)
    ctx = context_for(original)
    original["claimed_candidate_votes"]["A"] = 999
    assert decide_b0(ctx).status == "VALIDATED"
    assert dict(decide_b0(ctx).selected_candidate_votes) == V1
    with pytest.raises(FrozenInstanceError):
        ctx.registered_voters = 4
    with pytest.raises(TypeError):
        ctx.reports[0].candidate_votes[0] = ("A", 5)


def test_deterministic_serialization():
    ctx = context_for(rr(1), rr(2))
    first = decide_b0(ctx).to_dict()
    second = decide_b0(ctx).to_dict()
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["method_id"] == "B0" and first["contract_version"] == "1.0"
    assert first["event_prefix_ids"] == []
    assert "true_origin_group" not in json.dumps(first)
    assert "is_manipulated" not in json.dumps(first)


def test_tie_independent_of_input_order():
    lhs = decide_b0(context_for(rr(1), rr(2, V2)))
    rhs = decide_b0(context_for(rr(2, V2), rr(1)))
    assert lhs.to_dict() == rhs.to_dict()


@pytest.fixture(scope="module")
def generated_world(tmp_path_factory):
    root = tmp_path_factory.mktemp("b0-generated") / "world"
    cfg = ScenarioConfig.load(ROOT / "configs/step1_corrections.yaml")
    world = generate_world(cfg)
    write_world(world, cfg, root)
    return world, root


def test_b0_uses_only_public_world_files(generated_world, monkeypatch):
    world, root = generated_world
    public = root / "public"
    orig_read = Path.read_text
    opened_paths = []
    def watch_read(path, *args, **kwargs):
        opened_paths.append(str(path))
        return orig_read(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", watch_read)
    ctx = load_public_context(public, "ST-0001", 1000)
    decision = decide_b0(ctx)
    assert decision.method_id == "B0"
    assert opened_paths
    assert not any("restricted" in p or "hidden_labels" in p or "ground_truth" in p for p in opened_paths)
    assert {Path(p).name for p in opened_paths}.issubset({"contest.json", "stations.json"})


def test_replay_effective_correction_without_double_count(generated_world):
    world, _ = generated_world
    before = replay(world.events, "ST-0001", 26)
    after = replay(world.events, "ST-0001", 27)
    ctx_before = build_consensus_context(
        public_contest=world.public_contest,
        public_station=world.public_stations[0], observable_snapshot=before
    )
    ctx_after = build_consensus_context(
        public_contest=world.public_contest,
        public_station=world.public_stations[0], observable_snapshot=after
    )
    assert len(ctx_before.reports) == len(ctx_after.reports) == 2
    r_before = next(r for r in ctx_before.reports if r.report_id == "R-000001")
    r_after = next(r for r in ctx_after.reports if r.report_id == "R-000001")
    assert "C" not in dict(r_before.candidate_votes)
    assert dict(r_after.candidate_votes)["C"] == 170
    assert decide_b0(ctx_before).eligible_received_reports == decide_b0(ctx_after).eligible_received_reports
    assert decide_b0(ctx_before).partial_eligible_reports >= decide_b0(ctx_after).partial_eligible_reports


def test_integration_on_coordinated_world(generated_world):
    _, root = generated_world
    d = decide_b0(load_public_context(root / "public", "ST-0001", 1000))
    assert d.cutoff_minute == 1000
    assert d.method_id == "B0"
    assert d.eligible_received_reports + d.ineligible_received_reports > 0


def test_cli_b0_outputs_public_decision(generated_world):
    _, root = generated_world
    completed = subprocess.run([
        sys.executable, "-m", "hci_dec.cli", "consensus-b0",
        "--public-dir", str(root / "public"), "--station", "ST-0001", "--cutoff", "1000",
    ], check=True, capture_output=True, text=True)
    data = json.loads(completed.stdout)
    assert data["method_id"] == "B0" and data["station_id"] == "ST-0001"
    assert data["cutoff_minute"] == 1000
    assert "restricted" not in completed.stdout


def test_invalid_station_metadata_rejected():
    bad = {
        "station_id": "ST-TEST", "contest_id": "ELECTION", "region_id": "R",
        "department_id": "D", "constituency_id": "C", "polling_center_id": "P",
        "registered_voters": 200, "hidden_truth": V1,
    }
    with pytest.raises(ValueError, match="Public station"):
        build_consensus_context(
            public_contest={"contest_id": "ELECTION", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
            public_station=bad,
            observable_snapshot={"station_id": "ST-TEST", "cutoff_minute": 10, "reports": [], "evidence": [], "disclosed_provenance": [], "event_prefix_ids": []},
        )


def test_wrong_contest_or_station_rejected():
    world = generate_world(ScenarioConfig.load(ROOT / "configs/step1_smoke.yaml"))
    snapshot = replay(world.events, world.public_stations[0]["station_id"], 1000)
    wrong = deepcopy(world.public_stations[0]); wrong["contest_id"] = "other"
    with pytest.raises(ValueError, match="mismatch"):
        build_consensus_context(public_contest=world.public_contest, public_station=wrong, observable_snapshot=snapshot)


def test_no_eligible_reports_yields_no_vector():
    d = decide_b0(context_for(rr(1, V1, eligible=False)))
    assert d.reason == "NO_COMPLETE_ELIGIBLE_VECTOR" and d.eligible_received_reports == 0


def test_malformed_event_prefix_ids_rejected():
    with pytest.raises(ValueError, match="event_prefix_ids"):
        context_for(rr(1), prefix=["EV-1", "EV-1"])


def test_report_order_has_no_effect_on_unique_plurality():
    one = decide_b0(context_for(rr(1), rr(2), rr(3, V2)))
    two = decide_b0(context_for(rr(3, V2), rr(2), rr(1)))
    assert one.to_dict() == two.to_dict()


def test_summary_cast_exceeding_registered_is_reported():
    d = decide_b0(context_for(rr(1, V1, cast=250), registered=200))
    assert d.status == "VALIDATED"
    assert d.inconsistent_summary_reports == 1


def test_summary_invalid_plus_candidate_votes_exceeding_registered_is_reported():
    d = decide_b0(context_for(rr(1, V1, invalid=160, cast=None), registered=200))
    assert d.status == "VALIDATED"
    assert d.inconsistent_summary_reports == 1


def test_malformed_evidence_quality_rejected():
    with pytest.raises(ValueError, match="legibility"):
        context_for(rr(1), evidence=[{
            "evidence_id": "E-1", "report_id": "R-1", "document_type": "SHEET",
            "legibility": True, "completeness": .7,
        }])


def test_future_report_cannot_be_smuggled_into_observable_prefix():
    r = rr(1)
    r["submission_minute"] = 99
    with pytest.raises(ValueError, match="cutoff"):
        context_for(r, cutoff=10)


def test_coordinated_fixture_is_accepted_without_hidden_labels():
    cfg = ScenarioConfig.load(ROOT / "configs/step1_coordinated.yaml")
    world = generate_world(cfg)
    ctx = build_consensus_context(
        public_contest=world.public_contest,
        public_station=world.public_stations[0],
        observable_snapshot=replay(world.events, "ST-0001", 1000),
    )
    d = decide_b0(ctx)
    assert d.status == "VALIDATED"
    assert d.method_id == "B0"
    assert d.complete_eligible_reports > 0
    assert d.leading_support <= d.complete_eligible_reports
    assert "hidden_labels" not in json.dumps(d.to_dict())
