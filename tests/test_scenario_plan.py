"""Engineering validation of the S0--S7 plan runner, not H1--H5 hypotheses."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest
import yaml

from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.scenario_plan import (
    REGIME_NAMES, ScenarioPlan, generate_plan, verify_plan, _seed,
)
from hci_dec.simulation.stores import read_jsonl

ROOT = Path(__file__).parents[1]
PLAN = ROOT / "configs" / "step1_scenarios.yaml"


def _write_plan(tmp_path: Path, raw: dict) -> Path:
    # Use an absolute override for loading the base from its canonical location.
    path = tmp_path / "plan.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return path


def _load_mutant(tmp_path: Path, mutate):
    raw = deepcopy(ScenarioPlan.load(PLAN).data)
    mutate(raw)
    return ScenarioPlan.load(_write_plan(tmp_path, raw), base_override=ROOT / "configs" / "scenarios" / "base.yaml")


@pytest.fixture(scope="module")
def loaded():
    return ScenarioPlan.load(PLAN)


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    root = tmp_path_factory.mktemp("scenario-matrix") / "output"
    manifest = generate_plan(ScenarioPlan.load(PLAN), root)
    return root, manifest


def test_plan_covers_thesis_regimes(loaded):
    assert list(REGIME_NAMES) == [f"S{i}" for i in range(8)]
    assert [r["id"] for r in loaded.data["regimes"]] == list(REGIME_NAMES)
    assert loaded.summary()["total_worlds"] == 18
    assert loaded.summary()["ordered_phases"] == {"S7": ["pre_shift", "post_shift"]}


def test_s0_has_no_intentional_attack(loaded):
    raw = next(w.config.raw for w in loaded.worlds() if w.regime_id == "S0")
    assert raw["reporting"]["manipulated_report_probability"] == 0.0
    assert raw["reporting"]["coordinated_station_probability"] == 0.0


def test_s1_is_sparse_and_s2_full_vectors(loaded):
    rows = {w.regime_id: w.config.raw for w in loaded.worlds() if w.replicate == 1 and not w.phase_id}
    assert 0 < rows["S1"]["reporting"]["manipulated_report_probability"] < .1
    assert rows["S2"]["reporting"]["partial_report_probability"] == 0


def test_s3_has_coordination_and_s4_late_disclosure(loaded):
    rows = {w.regime_id: w.config.raw for w in loaded.worlds() if w.replicate == 1 and not w.phase_id}
    assert rows["S3"]["reporting"]["coordinated_station_probability"] > .9
    assert rows["S4"]["reporting"]["shared_origin_probability"] > .9
    assert rows["S4"]["network"]["disclosure_delay_minutes"] > rows["S0"]["network"]["disclosure_delay_minutes"]


def test_s5_evidence_scarcity_and_s6_corrections(loaded):
    rows = {w.regime_id: w.config.raw for w in loaded.worlds() if w.replicate == 1 and not w.phase_id}
    assert rows["S5"]["reporting"]["partial_report_probability"] >= .8
    assert rows["S5"]["network"]["evidence_delay_minutes"] >= 90
    assert rows["S6"]["reporting"]["report_correction_probability"] > .8


def test_s7_has_real_parameter_shift_not_an_adaptation_claim(loaded):
    phases = {w.phase_id: w.config.raw for w in loaded.worlds() if w.regime_id == "S7" and w.replicate == 1}
    assert list(phases) == ["pre_shift", "post_shift"]
    assert phases["post_shift"]["reporting"]["manipulated_report_probability"] > phases["pre_shift"]["reporting"]["manipulated_report_probability"]
    assert phases["post_shift"]["network"]["outage_probability"] > phases["pre_shift"]["network"]["outage_probability"]


def test_all_seeds_distinct_and_all_scenario_configs_valid(loaded):
    worlds = loaded.worlds()
    assert len({w.seed for w in worlds}) == len(worlds)
    assert len({w.relative_path for w in worlds}) == len(worlds)
    assert all(w.config.raw["schema_version"] == "0.6" for w in worlds)
    for w in worlds:
        ScenarioConfig._validate(w.config.raw)


def test_seed_stable_under_reordering_and_unrelated_regime(loaded, tmp_path):
    original = {(w.regime_id, w.phase_id, w.replicate): w.seed for w in loaded.worlds()}
    reordered = _load_mutant(tmp_path, lambda x: x["regimes"].reverse())
    assert original == {(w.regime_id, w.phase_id, w.replicate): w.seed for w in reordered.worlds()}
    assert _seed(20261128, "S3", None, 1) == original[("S3", None, 1)]
    assert _seed(20261128, "S3", None, 1) != _seed(20261128, "S3", None, 2)


def test_repeated_world_resolution_identical(loaded):
    assert [(w.seed, w.config.raw) for w in loaded.worlds()] == [(w.seed, w.config.raw) for w in loaded.worlds()]


@pytest.mark.parametrize("field,bad", [
    ("plan_schema", "0.2"), ("plan_seed", -1), ("plan_seed", 1.2),
    ("plan_seed", True), ("replicates_per_regime", 0),
    ("replicates_per_regime", -3), ("replicates_per_regime", "2"),
    ("plan_id", "contains spaces"),
])
def test_malformed_plan_root_rejected(tmp_path,field,bad):
    with pytest.raises(ValueError):
        _load_mutant(tmp_path, lambda x: x.__setitem__(field, bad))


def test_duplicate_regime_rejected(tmp_path):
    with pytest.raises(ValueError, match="unique"):
        _load_mutant(tmp_path, lambda x: x["regimes"].append(deepcopy(x["regimes"][0])))


def test_unknown_regime_rejected(tmp_path):
    with pytest.raises(ValueError, match="S0--S7"):
        _load_mutant(tmp_path, lambda x: x["regimes"][0].__setitem__("id", "S8"))


def test_overriding_seed_not_allowed(tmp_path):
    with pytest.raises(ValueError, match="override"):
        _load_mutant(tmp_path, lambda x: x["regimes"][0]["overrides"].update({"master_seed": 1}))


def test_unknown_override_parameter_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown parameter"):
        _load_mutant(tmp_path, lambda x: x["regimes"][0]["overrides"]["reporting"].update({"never_seen": 1}))


def test_invalid_generator_probability_rejected(tmp_path):
    with pytest.raises(ValueError, match="probability"):
        _load_mutant(tmp_path, lambda x: x["regimes"][0]["overrides"]["reporting"].update({"ordinary_error_probability": 2}))


def test_no_s7_phase_rejected(tmp_path):
    with pytest.raises(ValueError, match="requires"):
        _load_mutant(tmp_path, lambda x: x["regimes"][-1].pop("phases"))


def test_repeated_s7_phase_rejected(tmp_path):
    with pytest.raises(ValueError, match="unique"):
        _load_mutant(tmp_path, lambda x: x["regimes"][-1]["phases"][1].__setitem__("id", "pre_shift"))


def test_s7_requires_parameter_shift(tmp_path):
    with pytest.raises(ValueError, match="change"):
        _load_mutant(tmp_path, lambda x: x["regimes"][-1]["phases"][1].__setitem__("overrides", deepcopy(x["regimes"][-1]["phases"][0]["overrides"])))


def test_no_other_regime_phases(tmp_path):
    with pytest.raises(ValueError, match="Only S7"):
        _load_mutant(tmp_path, lambda x: x["regimes"][0].update({"phases": deepcopy(x["regimes"][-1]["phases"])}))


def test_bad_relative_base_config_rejected(tmp_path):
    with pytest.raises(ValueError, match="located within"):
        _load_mutant(tmp_path, lambda x: x.__setitem__("base_config", "../base.yaml"))


def test_generate_all_worlds_and_validate(generated):
    root, manifest = generated
    assert len(manifest["worlds"]) == 18
    assert verify_plan(root) == {"result": "PASS", "plan_id": "STEP1-SCENARIO-DEMO", "worlds": 18,
                                 "stations": 216, "reports": 1102, "regimes": 8}


def test_plan_outputs_restricted_stores_separately(generated):
    root, manifest = generated
    for item in manifest["worlds"]:
        world = root / item["relative_path"]
        assert (world / "restricted" / "ground_truth.json").exists()
        assert (world / "restricted" / "hidden_labels.json").exists()
        assert not (world / "public" / "ground_truth.json").exists()
        assert not (world / "public" / "hidden_labels.json").exists()
        assert not any("coordination_group_id" in line or "true_origin_group" in line
                       for line in (world / "public" / "events.jsonl").read_text().splitlines())


def test_replay_never_exposes_truth(generated):
    root, manifest = generated
    world = root / manifest["worlds"][0]["relative_path"]
    events = read_jsonl(world / "public/events.jsonl")
    prefix = replay(events, "ST-0001", 1000)
    assert prefix["station_id"] == "ST-0001"
    assert "ground_truth" not in json.dumps(prefix)
    assert "is_manipulated" not in json.dumps(prefix)
    assert "true_origin_group" not in json.dumps(prefix)


def test_plan_has_frozen_self_contained_inputs(generated):
    root, manifest = generated
    assert (root / "plan.yaml").is_file()
    assert (root / "base_config.yaml").is_file()
    for name, digest in manifest["files_sha256"].items():
        assert sha256((root/name).read_bytes()).hexdigest() == digest


def test_reject_overwriting_nonempty_root(generated):
    root, _ = generated
    with pytest.raises(FileExistsError):
        generate_plan(ScenarioPlan.load(PLAN), root)


def test_changed_run_manifest_detected(tmp_path,generated):
    source, manifest = generated
    # Copy only a minimal already-generated world; checksum verification occurs first.
    target = tmp_path / "copy"
    import shutil
    shutil.copytree(source, target)
    target_run = target / manifest["worlds"][0]["relative_path"] / "run_manifest.json"
    target_run.write_bytes(target_run.read_bytes() + b" ")
    with pytest.raises(ValueError, match="checksum mismatch"):
        verify_plan(target)


def test_changed_world_public_data_detected(tmp_path, generated):
    source, manifest = generated
    target = tmp_path / "copy2"
    import shutil
    shutil.copytree(source, target)
    events = target / manifest["worlds"][0]["relative_path"] / "public" / "events.jsonl"
    events.write_bytes(events.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="checksum"):
        verify_plan(target)


def test_changed_plan_detected(tmp_path, generated):
    source, _ = generated
    target = tmp_path / "copy3"
    import shutil
    shutil.copytree(source, target)
    (target / "plan.yaml").write_bytes((target / "plan.yaml").read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Plan input checksum mismatch"):
        verify_plan(target)


def test_legacy_generator_schemas_load():
    for version, name in (
        ("0.1", "step1_smoke.yaml"), ("0.2", "step1_partial.yaml"),
        ("0.3", "step1_diverse_errors.yaml"), ("0.4", "step1_shared_origins.yaml"),
        ("0.5", "step1_coordinated.yaml"), ("0.6", "step1_corrections.yaml"),
    ):
        assert ScenarioConfig.load(ROOT / "configs" / name).raw["schema_version"] == version


def test_repeated_complete_plan_generation_is_byte_reproducible(tmp_path):
    plan = ScenarioPlan.load(PLAN)
    first = tmp_path / "first"
    second = tmp_path / "second"
    a = generate_plan(plan, first)
    b = generate_plan(plan, second)
    assert a == b
    for spec in plan.worlds():
        f1 = first / spec.relative_path
        f2 = second / spec.relative_path
        for filename in ("scenario.yaml", "run_manifest.json", "public/events.jsonl",
                         "restricted/ground_truth.json", "restricted/hidden_labels.json"):
            assert (f1 / filename).read_bytes() == (f2 / filename).read_bytes()


def test_plan_manifest_index_contains_no_sealed_report_labels(generated):
    root, manifest = generated
    assert "is_manipulated" not in json.dumps(manifest)
    assert "true_origin_group" not in json.dumps(manifest)
    assert "coordination_target_candidate_votes" not in json.dumps(manifest)
    assert all(set(row) == {"regime_id", "phase_id", "replicate", "seed", "relative_path",
                                 "run_manifest_sha256"} for row in manifest["worlds"])
