"""Versioned multi-regime synthetic scenario plans (operator/evaluator only).

A plan generates independent worlds under named S0--S7 regimes. No plan
parameters, restricted outputs, or hidden generation labels are supplied to
methods through the public event-prefix replay API.

The S7 phases are consecutive *world batches* with changing generating
parameters, not a within-world temporal drift engine or a label-release API.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

import yaml

from .config import ScenarioConfig
from .generate import generate_world
from .stores import verify_run, write_world

REGIME_IDS = frozenset(f"S{i}" for i in range(8))
PLAN_SCHEMA = "0.1"
REGIME_NAMES = {
    "S0": "Ordinary reporting",
    "S1": "Sparse manipulation",
    "S2": "Plausible incorrect vectors",
    "S3": "Coordinated false agreement",
    "S4": "Concealed or delayed provenance",
    "S5": "Evidence scarcity",
    "S6": "Explanation stress",
    "S7": "Distributional change",
}
IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
OVERRIDABLE_SECTIONS = frozenset({"stations", "contributors", "reporting", "network"})


def _strict_keys(value: Any, keys: set[str], name: str) -> None:
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"{name} must have exactly these keys: {sorted(keys)}")


def _identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"{name} must be an ASCII identifier beginning with a letter")
    return value


def _overrides(value: Any, base: dict, name: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a mapping")
    if not set(value).issubset(OVERRIDABLE_SECTIONS):
        raise ValueError(f"{name} may override only {sorted(OVERRIDABLE_SECTIONS)}")
    for section, fields in value.items():
        if not isinstance(fields, dict) or not fields:
            raise ValueError(f"{name}.{section} must be a nonempty mapping")
        if not set(fields).issubset(base[section]):
            raise ValueError(f"{name}.{section} has unknown parameter(s)")
    return value


def _merge(base: dict, *overrides: dict) -> dict:
    result = deepcopy(base)
    for update in overrides:
        for section, fields in update.items():
            result[section].update(deepcopy(fields))
    return result


def _seed(master_seed: int, regime: str, phase: str | None, index: int) -> int:
    """Deterministic, stable identifier-derived pseudorandom seed.

    This is not Python's process-randomized hash(). Disjoint allocations
    should not change when new regimes are appended to a plan.
    """
    material = f"hci-dec-plan-v1|{master_seed}|{regime}|{phase or 'single'}|{index}".encode("ascii")
    return int.from_bytes(sha256(material).digest()[:8], "big")


@dataclass(frozen=True)
class PlannedWorld:
    regime_id: str
    phase_id: str | None
    replicate: int
    seed: int
    relative_path: str
    config: ScenarioConfig


@dataclass(frozen=True)
class ScenarioPlan:
    data: dict[str, Any]
    base: dict[str, Any]
    plan_file: Path
    base_file: Path

    @classmethod
    def load(cls, filename: str | Path, *, base_override: str | Path | None = None) -> "ScenarioPlan":
        path = Path(filename).resolve()
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        _strict_keys(raw, {"plan_schema", "plan_id", "plan_seed", "replicates_per_regime", "base_config", "regimes"}, "plan")
        if raw["plan_schema"] != PLAN_SCHEMA:
            raise ValueError(f"Unsupported plan_schema {raw['plan_schema']!r}")
        _identifier(raw["plan_id"], "plan_id")
        if type(raw["plan_seed"]) is not int or not 0 <= raw["plan_seed"] < 2**64:
            raise ValueError("plan_seed must be an integer in [0, 2**64)")
        if type(raw["replicates_per_regime"]) is not int or not 1 <= raw["replicates_per_regime"] <= 100000:
            raise ValueError("replicates_per_regime must be an integer from 1 to 100000")
        if (not isinstance(raw["base_config"], str) or not raw["base_config"].endswith(".yaml")
                or not raw["base_config"].strip()):
            raise ValueError("base_config must be a relative YAML filename")
        rel = Path(raw["base_config"])
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("base_config must be located within the plan directory")
        base_path = (Path(base_override).resolve() if base_override is not None else path.parent / rel)
        base = ScenarioConfig.load(base_path).raw
        if base["schema_version"] != "0.6":
            raise ValueError("Plan schema 0.1 requires generator scenario schema 0.6")
        regimes = raw["regimes"]
        if not isinstance(regimes, list) or not regimes:
            raise ValueError("regimes must be a nonempty list")
        seen: set[str] = set()
        for regime in regimes:
            if not isinstance(regime, dict) or not {"id", "overrides"}.issubset(regime):
                raise ValueError("Each regime needs id and overrides")
            if set(regime) not in ({"id", "overrides"}, {"id", "overrides", "phases"}):
                raise ValueError("Unknown regime keys")
            rid = regime["id"]
            if rid not in REGIME_IDS or rid in seen:
                raise ValueError(f"Regime ID must be a unique S0--S7 identifier: {rid!r}")
            seen.add(rid)
            common = _overrides(regime["overrides"], base, f"{rid}.overrides")
            if rid == "S7":
                if "phases" not in regime:
                    raise ValueError("S7 requires an ordered list of at least two phases")
                phases = regime["phases"]
                if not isinstance(phases, list) or len(phases) < 2:
                    raise ValueError("S7 requires at least two phases")
                phase_ids: set[str] = set()
                effective: list[dict] = []
                for phase in phases:
                    _strict_keys(phase, {"id", "overrides"}, "S7 phase")
                    pid = _identifier(phase["id"], "phase.id")
                    if pid in phase_ids:
                        raise ValueError("S7 phase IDs must be unique")
                    phase_ids.add(pid)
                    changes = _overrides(phase["overrides"], base, f"S7.{pid}.overrides")
                    cfg = _merge(base, common, changes)
                    ScenarioConfig._validate(cfg)
                    effective.append(cfg)
                if all(effective[0] == cfg for cfg in effective[1:]):
                    raise ValueError("S7 phases must change at least one generator parameter")
            else:
                if "phases" in regime:
                    raise ValueError("Only S7 supports ordered phases in plan schema 0.1")
                ScenarioConfig._validate(_merge(base, common))
        return cls(raw, base, path, base_path.resolve())

    def worlds(self) -> list[PlannedWorld]:
        result: list[PlannedWorld] = []
        used_seeds: set[int] = set()
        for regime in self.data["regimes"]:
            rid = regime["id"]
            phases = regime.get("phases", [{"id": None, "overrides": {}}])
            for phase in phases:
                pid = phase["id"]
                for index in range(1, self.data["replicates_per_regime"] + 1):
                    seed = _seed(self.data["plan_seed"], rid, pid, index)
                    if seed in used_seeds:
                        raise ValueError("Derived seed collision")
                    used_seeds.add(seed)
                    raw = _merge(self.base, regime["overrides"], phase["overrides"])
                    raw["master_seed"] = seed
                    raw["scenario_id"] = f"{self.data['plan_id']}-{rid}" + (f"-{pid}" if pid else "") + f"-r{index:04d}"
                    ScenarioConfig._validate(raw)
                    relative = f"{rid}/" + (f"{pid}/" if pid else "") + f"replicate-{index:04d}"
                    result.append(PlannedWorld(rid, pid, index, seed, relative, ScenarioConfig(raw)))
        return result

    def summary(self) -> dict:
        worlds = self.worlds()
        return {
            "plan_id": self.data["plan_id"],
            "regimes": [r["id"] for r in self.data["regimes"]],
            "replicates_per_regime_phase": self.data["replicates_per_regime"],
            "total_worlds": len(worlds),
            "ordered_phases": {r["id"]: [p["id"] for p in r.get("phases", [])]
                               for r in self.data["regimes"] if "phases" in r},
            "station_count_per_world": self.base["stations"]["count"],
            "status": "Generator verification plan; not an executed H1-H5 experiment",
        }


def _sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def generate_plan(plan: ScenarioPlan, root: str | Path) -> dict:
    """Generate all worlds from a fully validated manifest, without overwrites."""
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise FileExistsError(f"Output directory must be empty: {root}")
    # Resolve and validate *every* world before creating any output files.
    worlds = plan.worlds()
    root.mkdir(parents=True, exist_ok=True)
    plan_bytes = plan.plan_file.read_bytes()
    base_bytes = plan.base_file.read_bytes()
    (root / "plan.yaml").write_bytes(plan_bytes)
    (root / "base_config.yaml").write_bytes(base_bytes)
    index = []
    for spec in worlds:
        world = generate_world(spec.config)
        write_world(world, spec.config, root / spec.relative_path)
        run_manifest_bytes = (root / spec.relative_path / "run_manifest.json").read_bytes()
        index.append({
            "regime_id": spec.regime_id,
            "phase_id": spec.phase_id,
            "replicate": spec.replicate,
            "seed": spec.seed,
            "relative_path": spec.relative_path,
            "run_manifest_sha256": _sha(run_manifest_bytes),
        })
    manifest = {
        "plan_id": plan.data["plan_id"],
        "plan_schema": PLAN_SCHEMA,
        "files_sha256": {"plan.yaml": _sha(plan_bytes), "base_config.yaml": _sha(base_bytes)},
        "worlds": index,
        "status": "Generation/integrity checks only; no method comparisons or hypothesis tests",
    }
    (root / "plan_manifest.json").write_bytes(_canonical_bytes(manifest))
    return manifest


def verify_plan(root: str | Path) -> dict:
    """Restricted evaluator/operator command; validates all world artifacts."""
    root = Path(root)
    manifest = json.loads((root / "plan_manifest.json").read_text(encoding="utf-8"))
    if set(manifest) != {"plan_id", "plan_schema", "files_sha256", "worlds", "status"}:
        raise ValueError("Unexpected plan manifest fields")
    if manifest["plan_schema"] != PLAN_SCHEMA:
        raise ValueError("Incorrect plan schema")
    for filename, expected in manifest["files_sha256"].items():
        if filename not in ("plan.yaml", "base_config.yaml"):
            raise ValueError("Unexpected plan input file")
        if _sha((root / filename).read_bytes()) != expected:
            raise ValueError(f"Plan input checksum mismatch: {filename}")
    if set(manifest["files_sha256"]) != {"plan.yaml", "base_config.yaml"}:
        raise ValueError("Missing plan input checksum")
    plan = ScenarioPlan.load(root / "plan.yaml", base_override=root / "base_config.yaml")
    if manifest["plan_id"] != plan.data["plan_id"]:
        raise ValueError("Plan ID mismatch")
    expected = plan.worlds()
    if len(manifest["worlds"]) != len(expected):
        raise ValueError("Incorrect number of worlds")
    stations = reports = 0
    for row, spec in zip(manifest["worlds"], expected):
        expected_row = {
            "regime_id": spec.regime_id, "phase_id": spec.phase_id,
            "replicate": spec.replicate, "seed": spec.seed,
            "relative_path": spec.relative_path,
        }
        if {k: row.get(k) for k in expected_row} != expected_row or set(row) != set(expected_row) | {"run_manifest_sha256"}:
            raise ValueError("World index does not match the frozen plan")
        world_path = root / spec.relative_path
        if _sha((world_path / "run_manifest.json").read_bytes()) != row["run_manifest_sha256"]:
            raise ValueError(f"Run-manifest checksum mismatch: {spec.relative_path}")
        scenario = ScenarioConfig.load(world_path / "scenario.yaml")
        if scenario.raw != spec.config.raw:
            raise ValueError(f"Resolved world configuration mismatch: {spec.relative_path}")
        checked = verify_run(world_path)
        if checked["result"] != "PASS":
            raise ValueError(f"Failed world verification: {spec.relative_path}")
        stations += checked["stations"]
        reports += checked["reports"]
    return {
        "result": "PASS", "plan_id": plan.data["plan_id"],
        "worlds": len(expected), "stations": stations, "reports": reports,
        "regimes": len(plan.data["regimes"]),
    }
