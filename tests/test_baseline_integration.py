"""Step 2.5: common-context, paired baseline logs, deterministic replay.

Engineering tests only: authentic counts and hidden generation labels are NOT
available to these functions and are not used to infer efficacy.
"""

from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from hci_dec.consensus.integration import (
    BATCH_SCHEMA, METHODS, _cutoffs, _plan_index, _safe_relative,
    run_baselines, run_baseline_batch, verify_baseline_batch,
)
from hci_dec.consensus.runner import load_public_context
from hci_dec.simulation.scenario_plan import ScenarioPlan, generate_plan

ROOT = Path(__file__).parents[1]
PLAN = ROOT / "configs" / "step1_scenarios.yaml"
METHOD_IDS = ["B0", "B1", "B2", "B3"]


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    folder = tmp_path_factory.mktemp("integrated-baselines")
    source = ScenarioPlan.load(PLAN)
    # Four independent worlds: S3, S4 and the two ordered S7 distribution batches.
    plan_raw = deepcopy(source.data)
    plan_raw["regimes"] = [r for r in plan_raw["regimes"] if r["id"] in {"S3", "S4", "S7"}]
    plan_raw["replicates_per_regime"] = 1
    plan_raw["base_config"] = "base_config.yaml"
    (folder / "plan.yaml").write_text(yaml.safe_dump(plan_raw), encoding="utf-8")
    (folder / "base_config.yaml").write_text(
        source.base_file.read_text(encoding="utf-8"), encoding="utf-8"
    )
    plan = ScenarioPlan.load(folder / "plan.yaml")
    run = folder / "scenario_worlds"
    manifest = generate_plan(plan, run)
    assert len(manifest["worlds"]) == 4
    return run


@pytest.fixture(scope="module")
def batch(generated, tmp_path_factory):
    out = tmp_path_factory.mktemp("integrated-output") / "run"
    result = run_baseline_batch(generated, out, [1000, 0, 20])
    return out, result


def _first_world(generated):
    return generated / "S3" / "replicate-0001" / "public"


def _load_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_method_order_is_stable():
    assert [name for name, _ in METHODS] == METHOD_IDS
    assert len({name for name, _ in METHODS}) == 4


def test_single_snapshot_uses_exact_same_public_context(generated):
    context = load_public_context(_first_world(generated), "ST-0001", 1000)
    group = run_baselines(context)
    assert group["schema_version"] == BATCH_SCHEMA
    assert [d["method_id"] for d in group["decisions"]] == METHOD_IDS
    assert all(d["event_prefix_ids"] == group["event_prefix_ids"] for d in group["decisions"])
    assert all(d["cutoff_minute"] == 1000 for d in group["decisions"])
    assert all(d["station_id"] == context.station_id for d in group["decisions"])
    assert len(group["snapshot_sha256"]) == 64


def test_s3_integration_expected_behavior(generated):
    group = run_baselines(load_public_context(_first_world(generated), "ST-0001", 1000))
    assert group["comparison"]["class"] == "MIXED_VALIDATED_UNRESOLVED"
    assert group["comparison"]["validated_method_ids"] == ["B0"]
    assert group["comparison"]["unresolved_method_ids"] == ["B1", "B2", "B3"]
    assert group["decisions"][0]["selected_candidate_votes"] == {"A": 0, "B": 150, "C": 326}


def test_empty_event_prefix_has_four_unresolved_decisions(generated):
    group = run_baselines(load_public_context(_first_world(generated), "ST-0001", 0))
    assert group["comparison"]["class"] == "ALL_UNRESOLVED"
    assert [d["reason"] for d in group["decisions"]] == [
        "NO_COMPLETE_ELIGIBLE_VECTOR", "NO_ELIGIBLE_REPORTS",
        "NO_ELIGIBLE_REPORTS", "NO_ELIGIBLE_REPORTS",
    ]
    assert group["event_prefix_ids"] == []


def test_same_context_deterministic_and_cannot_be_mutated(generated):
    context = load_public_context(_first_world(generated), "ST-0001", 1000)
    assert run_baselines(context) == run_baselines(context)
    with pytest.raises(FrozenInstanceError):
        context.cutoff_minute = 1001
    with pytest.raises(FrozenInstanceError):
        context.reports[0].report_id = "MUTATED"


def test_new_cutoff_has_a_different_snapshot_fingerprint(generated):
    public = _first_world(generated)
    a = run_baselines(load_public_context(public, "ST-0001", 0))
    b = run_baselines(load_public_context(public, "ST-0001", 1000))
    assert a["snapshot_sha256"] != b["snapshot_sha256"]
    assert a["event_prefix_ids"] != b["event_prefix_ids"]


def test_run_baselines_rejects_non_contract():
    with pytest.raises(ValueError, match="immutable public"):
        run_baselines({"restricted_truth": [1, 2, 3]})


def test_run_baselines_rejects_unexpected_method_output(generated, monkeypatch):
    import hci_dec.consensus.integration as integration
    actual = integration.METHODS
    def altered(context):
        return replace(actual[0][1](context), method_id="WRONG")
    monkeypatch.setattr(integration, "METHODS", (("B0", altered), *actual[1:]))
    with pytest.raises(ValueError, match="cross-method"):
        run_baselines(load_public_context(_first_world(generated), "ST-0001", 1000))


def test_run_baselines_rejects_mismatched_event_prefix(generated, monkeypatch):
    import hci_dec.consensus.integration as integration
    actual = integration.METHODS
    def altered(context):
        return replace(actual[0][1](context), event_prefix_ids=("FUTURE-EVENT",))
    monkeypatch.setattr(integration, "METHODS", (("B0", altered), *actual[1:]))
    with pytest.raises(ValueError, match="cross-method"):
        run_baselines(load_public_context(_first_world(generated), "ST-0001", 1000))


def test_run_baselines_rejects_wrong_eligible_counts(generated, monkeypatch):
    import hci_dec.consensus.integration as integration
    actual = integration.METHODS
    def altered(context):
        first = actual[0][1](context)
        return replace(first, eligible_received_reports=first.eligible_received_reports + 1)
    monkeypatch.setattr(integration, "METHODS", (("B0", altered), *actual[1:]))
    with pytest.raises(ValueError, match="cross-method"):
        run_baselines(load_public_context(_first_world(generated), "ST-0001", 1000))


def test_batch_counts_and_frozen_inventory(batch):
    folder, result = batch
    assert result["result"] == "PASS"
    assert result["worlds"] == 4
    assert result["stations"] == 48
    assert result["snapshots"] == 144
    assert result["decision_records"] == 576
    assert set(result["files"]) == {"decisions.jsonl", "comparisons.jsonl", "summary.json",
                                    "batch_manifest.json", "integration_report.md"}
    assert all((folder / name).is_file() for name in result["files"])


def test_batch_index_is_operator_metadata_not_in_method_inputs(batch):
    folder, _ = batch
    manifest = json.loads((folder / "batch_manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "0.1"
    assert manifest["method_versions"] == {m: "1.0" for m in METHOD_IDS}
    assert manifest["cutoffs"] == [0, 20, 1000]
    assert manifest["source"]["worlds"][0]["relative_path"] == "S3/replicate-0001"
    assert [row["phase_id"] for row in manifest["source"]["worlds"]] == [None, None, "pre_shift", "post_shift"]
    assert all(set(row["public_sha256"]) == {"contest.json", "stations.json", "events.jsonl"}
               for row in manifest["source"]["worlds"])


def test_batch_decision_and_comparison_rows_aligned(batch):
    folder, _ = batch
    decisions = _load_lines(folder / "decisions.jsonl")
    comparisons = _load_lines(folder / "comparisons.jsonl")
    assert len(decisions) == 4 * len(comparisons) == 576
    for index, group in enumerate(comparisons):
        rows = decisions[index * 4:(index + 1) * 4]
        assert [r["method_id"] for r in rows] == METHOD_IDS
        assert all(r["world"] == group["world"] for r in rows)
        assert all(r["station_id"] == group["station_id"] for r in rows)
        assert all(r["cutoff_minute"] == group["cutoff_minute"] for r in rows)
        assert all(r["snapshot_sha256"] == group["snapshot_sha256"] for r in rows)
        assert all(r["event_prefix_ids"] == group["event_prefix_ids"] for r in rows)
        assert all(r["decision"]["event_prefix_ids"] == group["event_prefix_ids"] for r in rows)


def test_sorted_world_station_and_cutoff_trajectories(batch):
    comparisons = _load_lines(batch[0] / "comparisons.jsonl")
    unique_paths = list(dict.fromkeys(r["world"]["relative_path"] for r in comparisons))
    assert unique_paths == ["S3/replicate-0001", "S4/replicate-0001", "S7/pre_shift/replicate-0001", "S7/post_shift/replicate-0001"]
    for world in unique_paths:
        ids = [r["station_id"] for r in comparisons if r["world"]["relative_path"] == world]
        assert ids == sorted(ids)
        for station in sorted(set(ids)):
            assert [r["cutoff_minute"] for r in comparisons if r["world"]["relative_path"] == world and r["station_id"] == station] == [0, 20, 1000]


def test_summary_counts_consistent_with_raw_records(batch):
    folder = batch[0]
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    rows = _load_lines(folder / "decisions.jsonl")
    comps = _load_lines(folder / "comparisons.jsonl")
    for method in METHOD_IDS:
        assert summary["by_method"][method]["VALIDATED"] == sum(r["method_id"] == method and r["decision"]["status"] == "VALIDATED" for r in rows)
        assert summary["by_method"][method]["UNRESOLVED"] == sum(r["method_id"] == method and r["decision"]["status"] == "UNRESOLVED" for r in rows)
        assert sum(summary["method_reasons"][method].values()) == len(comps)
    for key, count in summary["comparison_classes"].items():
        assert count == sum(r["comparison"]["class"] == key for r in comps)
    assert sum(summary["comparison_classes"].values()) == len(comps)


def test_engineering_report_does_not_claim_accuracy(batch):
    report = (batch[0] / "integration_report.md").read_text(encoding="utf-8")
    assert "not an H1–H5 experiment" in report
    assert "post-decision evaluator" in report
    assert "independent replication occurs at world level" in report
    assert "restricted/" in report  # a methodological statement, not file contents


def test_output_records_have_no_hidden_labels_or_truth(batch):
    for name in ("decisions.jsonl", "comparisons.jsonl", "summary.json"):
        raw = (batch[0] / name).read_text(encoding="utf-8")
        assert '"is_manipulated"' not in raw
        assert '"ground_truth"' not in raw
        assert '"hidden_labels"' not in raw
        assert '"true_origin_group"' not in raw
        assert '"coordination_group_id"' not in raw
        assert '"master_seed"' not in raw


def test_batch_verify_regenerates_identical_results(generated, batch):
    result = verify_baseline_batch(generated, batch[0])
    assert result["result"] == "PASS"
    assert result["worlds"] == 4
    assert result["decision_records"] == 576
    assert "no electoral truth" in result["verification_scope"]


def test_second_batch_byte_identical_on_same_worlds(generated, batch, tmp_path):
    new_output = tmp_path / "second"
    run_baseline_batch(generated, new_output, [20, 1000, 0])
    for name in batch[1]["files"]:
        assert (batch[0] / name).read_bytes() == (new_output / name).read_bytes()


def test_existing_output_directory_is_not_overwritten(generated, batch):
    with pytest.raises(FileExistsError, match="must not exist"):
        run_baseline_batch(generated, batch[0], [0, 20, 1000])


def test_unsupported_negative_cutoff_rejected(generated, tmp_path):
    with pytest.raises(ValueError, match="nonnegative"):
        run_baseline_batch(generated, tmp_path / "output", [0, -1])


def test_duplicate_cutoff_rejected(generated, tmp_path):
    with pytest.raises(ValueError, match="Duplicate"):
        run_baseline_batch(generated, tmp_path / "output", [0, 0])


@pytest.mark.parametrize("bad", [[], [True], [0.1], [-20], ["0"], [0, 0]])
def test_invalid_cutoff_list_rejected(bad):
    with pytest.raises(ValueError):
        _cutoffs(bad)


@pytest.mark.parametrize("bad", ["../restricted", "S1/../restricted", "/tmp/x", "C:/tmp/x", "S3\\replicate-0001", "S1/./replicate-0001", "S8/replicate-0001/other/deep"])
def test_unsafe_world_path_rejected(bad):
    with pytest.raises(ValueError):
        _safe_relative(bad)


def test_batch_only_requires_public_data_and_plan_index(generated, batch, tmp_path):
    # Public-only copy: *no restricted/, no generator yaml, no world manifests*.
    copy = tmp_path / "public-only"
    copy.mkdir()
    shutil.copyfile(generated / "plan_manifest.json", copy / "plan_manifest.json")
    index, worlds = _plan_index(copy)
    assert len(worlds) == 4
    for w in worlds:
        target = copy / w["relative_path"] / "public"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(generated / w["relative_path"] / "public", target)
    result = run_baseline_batch(copy, tmp_path / "public-output", [0, 20, 1000])
    assert result["decision_records"] == batch[1]["decision_records"]
    assert verify_baseline_batch(copy, tmp_path / "public-output")["result"] == "PASS"
    assert (copy / "S3" / "replicate-0001" / "restricted").exists() is False


def test_verify_rejects_changed_decision_log(generated, batch, tmp_path):
    changed = tmp_path / "altered"
    shutil.copytree(batch[0], changed)
    with (changed / "decisions.jsonl").open("ab") as file:
        file.write(b"{}\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_baseline_batch(generated, changed)


def test_verify_rejects_changed_comparison_log(generated, batch, tmp_path):
    changed = tmp_path / "altered"
    shutil.copytree(batch[0], changed)
    with (changed / "comparisons.jsonl").open("ab") as file:
        file.write(b"{}\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_baseline_batch(generated, changed)


def test_verify_rejects_modified_report(generated, batch, tmp_path):
    altered = tmp_path / "altered"
    shutil.copytree(generated, altered)
    path = altered / "S3" / "replicate-0001" / "public" / "events.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Input public sources differ"):
        verify_baseline_batch(altered, batch[0])


def test_verify_rejects_modified_plan_index(generated, batch, tmp_path):
    altered = tmp_path / "altered"
    shutil.copytree(generated, altered)
    path = altered / "plan_manifest.json"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Input public sources differ"):
        verify_baseline_batch(altered, batch[0])


def test_plan_index_cannot_traverse_to_restricted(generated, tmp_path):
    changed = tmp_path / "altered"
    shutil.copytree(generated, changed)
    path = changed / "plan_manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["worlds"][0]["relative_path"] = "S3/../../restricted"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="relative_path"):
        run_baseline_batch(changed, tmp_path / "out", [1000])


def test_malformed_public_event_rejected_before_commit(generated, tmp_path):
    changed = tmp_path / "altered"
    shutil.copytree(generated, changed)
    path = changed / "S3" / "replicate-0001" / "public" / "events.jsonl"
    events = path.read_text(encoding="utf-8").splitlines()
    item = json.loads(events[0])
    item["payload"]["is_manipulated"] = True
    events[0] = json.dumps(item)
    path.write_text("\n".join(events) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        run_baseline_batch(changed, tmp_path / "out", [1000])
    assert not (tmp_path / "out").exists()


def test_cli_help_has_three_integration_commands():
    result = subprocess.run([sys.executable, "-m", "hci_dec.cli", "--help"],
                            capture_output=True, text=True, check=True)
    assert "consensus-all" in result.stdout
    assert "baseline-batch" in result.stdout
    assert "baseline-verify" in result.stdout
    assert "70%" in result.stdout


def test_cli_consensus_all_json(generated):
    result = subprocess.run([sys.executable, "-m", "hci_dec.cli", "consensus-all",
                            "--public-dir", str(_first_world(generated)),
                            "--station", "ST-0001", "--cutoff", "1000"],
                            capture_output=True, text=True, check=True)
    output = json.loads(result.stdout)
    assert [x["method_id"] for x in output["decisions"]] == METHOD_IDS
    assert output["comparison"]["validated_method_ids"] == ["B0"]


def test_cli_batch_and_verify(generated, tmp_path):
    out = tmp_path / "batch"
    result = subprocess.run([sys.executable, "-m", "hci_dec.cli", "baseline-batch",
                            "--plan-dir", str(generated), "--out", str(out),
                            "--cutoffs", "0", "1000"], capture_output=True, text=True, check=True)
    assert json.loads(result.stdout)["decision_records"] == 4 * 12 * 2 * 4
    verified = subprocess.run([sys.executable, "-m", "hci_dec.cli", "baseline-verify",
                               "--plan-dir", str(generated), "--run", str(out)],
                              capture_output=True, text=True, check=True)
    assert json.loads(verified.stdout)["result"] == "PASS"


def test_s4_late_disclosure_only_affects_after_visibility(generated):
    public = generated / "S4" / "replicate-0001" / "public"
    events = _load_lines(public / "events.jsonl")
    disclosure = next(e for e in events if e["type"] == "ORIGIN_DISCLOSED")
    station = disclosure["station_id"]
    minute = disclosure["visible_minute"]
    before = run_baselines(load_public_context(public, station, minute - 1))
    after = run_baselines(load_public_context(public, station, minute))
    b3_before, b3_after = before["decisions"][3], after["decisions"][3]
    assert before["snapshot_sha256"] != after["snapshot_sha256"]
    assert b3_after["provenance_consensus"]["disclosed_relation_count"] > b3_before["provenance_consensus"]["disclosed_relation_count"]
    assert disclosure["event_id"] not in before["event_prefix_ids"]
    assert disclosure["event_id"] in after["event_prefix_ids"]


def test_all_four_methods_can_validate_same_vector():
    from hci_dec.consensus.contracts import build_consensus_context
    reports = [{
        "report_id": f"R-{i:03d}", "station_id": "ST", "contest_id": "ELEC",
        "contributor_id": f"C-{i:03d}", "eligible_for_consensus": True,
        "claimed_candidate_votes": {"A": 10, "B": 20, "C": 30},
        "claimed_valid_votes": None, "claimed_invalid_ballots": None,
        "claimed_ballots_cast": None, "capture_minute": 1,
        "submission_minute": 2, "evidence_ids": [],
    } for i in range(1, 11)]
    ctx = build_consensus_context(
        public_contest={"contest_id": "ELEC", "rule_set": "single_choice", "candidates": ["A", "B", "C"]},
        public_station={"station_id": "ST", "contest_id": "ELEC", "region_id": "R", "department_id": "D",
                        "constituency_id": "U", "polling_center_id": "P", "registered_voters": 200},
        observable_snapshot={"station_id": "ST", "cutoff_minute": 10, "reports": reports,
                             "evidence": [], "disclosed_provenance": [], "event_prefix_ids": []},
    )
    batch = run_baselines(ctx)
    assert batch["comparison"]["class"] == "ALL_VALIDATED_SAME_VECTOR"
    assert batch["comparison"]["validated_method_ids"] == METHOD_IDS
    assert batch["comparison"]["distinct_validated_vectors"] == 1


def test_integration_rejects_fabricated_infeasible_validation(generated, monkeypatch):
    import hci_dec.consensus.integration as integration
    actual = integration.METHODS
    def invalid(context):
        return replace(actual[0][1](context), status="VALIDATED", reason="FAKE",
                       selected_candidate_votes=(("A", 1000000), ("B", 0), ("C", 0)))
    monkeypatch.setattr(integration, "METHODS", (("B0", invalid), *actual[1:]))
    with pytest.raises(ValueError, match="cross-method"):
        run_baselines(load_public_context(_first_world(generated), "ST-0001", 1000))


def test_conflicting_validations_are_detected_not_silently_reconciled(generated, monkeypatch):
    import hci_dec.consensus.integration as integration
    actual = integration.METHODS
    def deliberately_conflicting_b1(context):
        return replace(actual[1][1](context), status="VALIDATED", reason="CONSTRUCTED_TEST_ONLY",
                       selected_candidate_votes=(("A", 1), ("B", 150), ("C", 326)))
    monkeypatch.setattr(integration, "METHODS", (actual[0], ("B1", deliberately_conflicting_b1), *actual[2:]))
    group = run_baselines(load_public_context(_first_world(generated), "ST-0001", 1000))
    assert group["comparison"]["class"] == "CONFLICTING_VALIDATIONS"
    assert group["comparison"]["distinct_validated_vectors"] == 2
    assert group["comparison"]["validated_method_ids"] == ["B0", "B1"]


def test_forging_output_digest_cannot_bypass_deterministic_recompute(generated, batch, tmp_path):
    from hashlib import sha256
    changed = tmp_path / "altered"
    shutil.copytree(batch[0], changed)
    decision_path = changed / "decisions.jsonl"
    raw = decision_path.read_bytes() + b"{}\n"
    decision_path.write_bytes(raw)
    manifest_path = changed / "batch_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["output_sha256"]["decisions.jsonl"] = sha256(raw).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="differ from deterministic public replay"):
        verify_baseline_batch(generated, changed)
