"""Paired, public-only execution and immutable engineering logs for B0--B3.

This module is an *integration runner*, not a truth-aware evaluator: methods
receive only ConsensusContext and outputs never include hidden labels, authentic
vote vectors, scenario-generation parameters, or inferred probabilities.

Worlds and station/cutoff snapshots are paired; neither reports nor successive
cutoffs constitute independent experimental replications.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import tempfile
from typing import Any, Callable, Iterator

from .b0 import B0_VERSION, decide_b0
from .b1 import B1_VERSION, decide_b1
from .b2 import B2_VERSION, decide_b2
from .b3 import B3_VERSION, decide_b3
from .contracts import ConsensusContext, ConsensusDecision
from .runner import load_public_context

BATCH_SCHEMA = "0.1"
METHODS: tuple[tuple[str, Callable[[ConsensusContext], ConsensusDecision]], ...] = (
    ("B0", decide_b0), ("B1", decide_b1), ("B2", decide_b2), ("B3", decide_b3),
)
PUBLIC_FILES = ("contest.json", "stations.json", "events.jsonl")
METHOD_VERSIONS = {"B0": B0_VERSION, "B1": B1_VERSION, "B2": B2_VERSION, "B3": B3_VERSION}
REASONABLE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
VALID_STATUSES = {"VALIDATED", "UNRESOLVED"}
COMPARISON_CLASSES = {
    "ALL_UNRESOLVED", "ALL_VALIDATED_SAME_VECTOR",
    "MIXED_VALIDATED_UNRESOLVED", "CONFLICTING_VALIDATIONS",
}


def _canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for piece in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(piece)
    return h.hexdigest()


def _validated_context(context: ConsensusContext) -> None:
    if not isinstance(context, ConsensusContext):
        raise ValueError("Methods require the immutable public ConsensusContext")


class InvalidBaselineVector(ValueError):
    """An attempted selection violates the encoded vector contract."""


def validate_baseline_decision(context: ConsensusContext, method_id: str, decision: ConsensusDecision) -> dict:
    """Shared native output checks for paired runners; no algorithm changes."""
    _validated_context(context)
    received_eligible = tuple(r for r in context.reports if r.eligible_for_consensus)
    eligible_ids = {r.report_id for r in received_eligible}
    expected_counts = {
        "eligible_received_reports": len(received_eligible),
        "complete_eligible_reports": sum(len(r.candidate_votes) == len(context.candidates) for r in received_eligible),
        "ineligible_received_reports": len(context.reports) - len(received_eligible),
    }
    expected_counts["partial_eligible_reports"] = (
        expected_counts["eligible_received_reports"] - expected_counts["complete_eligible_reports"]
    )
    if (not isinstance(decision, ConsensusDecision)
        or decision.method_id != method_id
        or decision.contract_version != context.contract_version
        or decision.contest_id != context.contest_id
        or decision.station_id != context.station_id
        or decision.cutoff_minute != context.cutoff_minute
        or decision.event_prefix_ids != context.event_prefix_ids
        or decision.method_version != METHOD_VERSIONS[method_id]
        or decision.status not in VALID_STATUSES
        or not decision.reason
        or any(getattr(decision, name) != expected for name, expected in expected_counts.items())
        or len(decision.supporting_report_ids) != len(set(decision.supporting_report_ids))
        or not set(decision.supporting_report_ids).issubset(eligible_ids)):
        raise ValueError(f"Invalid cross-method decision contract: {method_id}")
    vector = decision.selected_candidate_votes
    if ((vector is None) != (decision.status == "UNRESOLVED")
        or (vector is not None and (
            tuple(candidate for candidate, _ in vector) != context.candidates
            or any(type(v) is not int or v < 0 for _, v in vector)
            or sum(v for _, v in vector) > context.registered_voters
        ))):
        raise InvalidBaselineVector(f"Invalid cross-method decision contract: {method_id} (vector)")
    return decision.to_dict()


def run_baselines(context: ConsensusContext) -> dict[str, Any]:
    """Run four comparators on exactly one frozen public snapshot.

    Returns a self-contained decision group for a single station and cutoff.
    No model receives a world or a filesystem location.
    """
    _validated_context(context)
    fingerprint = _sha(_canonical_bytes(asdict(context)))
    decisions = [validate_baseline_decision(context, method_id, decide(context))
                 for method_id, decide in METHODS]

    validated = [d for d in decisions if d["status"] == "VALIDATED"]
    vectors = {_canonical_bytes(d["selected_candidate_votes"]) for d in validated}
    if len(vectors) > 1:
        result_class = "CONFLICTING_VALIDATIONS"
    elif not validated:
        result_class = "ALL_UNRESOLVED"
    elif len(validated) == len(METHODS):
        result_class = "ALL_VALIDATED_SAME_VECTOR"
    else:
        result_class = "MIXED_VALIDATED_UNRESOLVED"
    return {
        "schema_version": BATCH_SCHEMA,
        "contest_id": context.contest_id,
        "station_id": context.station_id,
        "cutoff_minute": context.cutoff_minute,
        "snapshot_sha256": fingerprint,
        "event_prefix_ids": list(context.event_prefix_ids),
        "comparison": {
            "class": result_class,
            "validated_method_ids": [d["method_id"] for d in validated],
            "unresolved_method_ids": [d["method_id"] for d in decisions if d["status"] == "UNRESOLVED"],
            "distinct_validated_vectors": len(vectors),
            "method_reasons": {d["method_id"]: d["reason"] for d in decisions},
        },
        "decisions": decisions,
    }


def _cutoffs(values: tuple[int, ...] | list[int]) -> tuple[int, ...]:
    if not isinstance(values, (tuple, list)) or not values:
        raise ValueError("At least one cutoff is required")
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("Cutoffs must be nonnegative integer minutes")
    if len(set(values)) != len(values):
        raise ValueError("Duplicate decision cutoffs are not allowed")
    return tuple(sorted(values))


def _safe_relative(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise ValueError("Invalid world relative_path")
    path = PurePosixPath(value)
    if (path.is_absolute() or any(x in {"", ".", ".."} for x in value.split("/"))
        or len(path.parts) not in (2, 3)
        or any(not REASONABLE_ID.fullmatch(x) for x in path.parts)
        or not path.parts[-1].startswith("replicate-")):
        raise ValueError("Unsafe or unexpected world relative_path")
    return value


def _plan_index(root: Path) -> tuple[dict, list[dict]]:
    index_path = root / "plan_manifest.json"
    if not index_path.is_file():
        raise ValueError("Missing plan_manifest.json")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(index, dict) or set(index) != {"plan_id", "plan_schema", "files_sha256", "worlds", "status"}:
        raise ValueError("Unexpected scenario plan index schema")
    if index["plan_schema"] != "0.1" or not isinstance(index["plan_id"], str) or not index["plan_id"]:
        raise ValueError("Unsupported scenario plan index")
    if not isinstance(index["worlds"], list) or not index["worlds"]:
        raise ValueError("Scenario plan contains no worlds")
    worlds: list[dict] = []
    seen: set[str] = set()
    for row in index["worlds"]:
        if not isinstance(row, dict) or set(row) != {
            "regime_id", "phase_id", "replicate", "seed", "relative_path", "run_manifest_sha256"
        }:
            raise ValueError("Unexpected world index fields")
        path = _safe_relative(row["relative_path"])
        if path in seen:
            raise ValueError("Duplicate world relative_path")
        seen.add(path)
        if (row["regime_id"] not in {f"S{x}" for x in range(8)}
            or path.split("/")[0] != row["regime_id"]
            or type(row["replicate"]) is not int or row["replicate"] <= 0
            or not (row["phase_id"] is None or (isinstance(row["phase_id"], str) and REASONABLE_ID.fullmatch(row["phase_id"])))
            or (row["phase_id"] is None and len(path.split("/")) != 2)
            or (row["phase_id"] is not None and (len(path.split("/")) != 3 or path.split("/")[1] != row["phase_id"]))):
            raise ValueError("World index inconsistent with its relative_path")
        worlds.append({"regime_id": row["regime_id"], "phase_id": row["phase_id"],
                       "replicate": row["replicate"], "relative_path": path})
    return index, worlds


def _public_world(root: Path, relative_path: str) -> Path:
    base = root.resolve()
    world = (root / relative_path).resolve()
    if not world.is_relative_to(base):
        raise ValueError("World path escapes scenario plan root")
    public = (world / "public").resolve()
    if not public.is_relative_to(world) or public.name != "public":
        raise ValueError("Public world directory escapes its expected location")
    for filename in PUBLIC_FILES:
        file = (public / filename).resolve()
        if not file.is_file() or not file.is_relative_to(public):
            raise ValueError(f"Missing or unsafe public file: {relative_path}/public/{filename}")
    return public


def _source_manifest(root: Path, index: dict, worlds: list[dict]) -> dict:
    source_rows = []
    for world in worlds:
        public = _public_world(root, world["relative_path"])
        source_rows.append({**world, "public_sha256": {name: _sha_file(public / name) for name in PUBLIC_FILES}})
    return {
        "plan_id": index["plan_id"],
        "plan_index_sha256": _sha_file(root / "plan_manifest.json"),
        "worlds": source_rows,
    }


def _station_ids(public_dir: Path) -> tuple[str, ...]:
    raw = json.loads((public_dir / "stations.json").read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Public station registry must be a nonempty list")
    identifiers = [x.get("station_id") if isinstance(x, dict) else None for x in raw]
    if any(not isinstance(x, str) or not x for x in identifiers) or len(set(identifiers)) != len(identifiers):
        raise ValueError("Invalid or duplicate public station IDs")
    return tuple(sorted(identifiers))


def _records(root: Path, source: dict, cutoffs: tuple[int, ...]) -> Iterator[tuple[dict, tuple[dict, ...]]]:
    """Yield one paired snapshot at a time; only public files reach the methods."""
    for world in source["worlds"]:
        public = _public_world(root, world["relative_path"])
        world_id = {k: world[k] for k in ("regime_id", "phase_id", "replicate", "relative_path")}
        for station_id in _station_ids(public):
            for minute in cutoffs:
                group = run_baselines(load_public_context(public, station_id, minute))
                common = {"world": world_id, "contest_id": group["contest_id"],
                          "station_id": station_id, "cutoff_minute": minute,
                          "snapshot_sha256": group["snapshot_sha256"],
                          "event_prefix_ids": group["event_prefix_ids"]}
                summary = {**common, "comparison": group["comparison"]}
                decisions = tuple({**common, "method_id": decision["method_id"],
                                   "decision": decision} for decision in group["decisions"])
                yield summary, decisions


def _render_report(summary: dict, metadata: dict) -> str:
    methods = summary["by_method"]
    lines = [
        "# Baseline Integration Verification — Engineering Report", "",
        "**Status:** PASS (structural integration and deterministic replay only)",
        f"**Source plan ID:** `{metadata['plan_id']}`", "",
        "## Scope", "",
        "B0–B3 were executed on matching station-contest and event-prefix snapshots. ",
        "This report does not access restricted ground truth, does not estimate electoral accuracy,",
        "and is not an H1–H5 experiment. Decisions at different cutoffs and stations in the",
        "same world are correlated; independent replication occurs at world level.", "",
        f"- Independent synthetic worlds (generation units): **{summary['worlds']}**",
        f"- Distinct station-world objects: **{summary['stations']}**",
        f"- Paired station/cutoff snapshots: **{summary['snapshots']}**",
        f"- Decisions: **{summary['decision_records']}**",
        f"- Cutoffs (synthetic minutes): **{', '.join(map(str, metadata['cutoffs']))}**", "",
        "## Decisions by method (descriptive counts only)", "",
        "| Method | VALIDATED | UNRESOLVED | Total |", "|---|---:|---:|---:|",
    ]
    for method, values in methods.items():
        lines.append(f"| {method} | {values['VALIDATED']} | {values['UNRESOLVED']} | {values['VALIDATED'] + values['UNRESOLVED']} |")
    lines += ["", "## Paired comparison classes (snapshot counts)", "",
              "| Classification | Snapshots |", "|---|---:|"]
    for name, count in summary["comparison_classes"].items():
        lines.append(f"| {name} | {count} |")
    lines += ["", "## Information-access boundary", "",
              "The runner opened only the plan index and each world's `public/contest.json`,",
              "`public/stations.json`, and `public/events.jsonl`. The algorithms received",
              "a strictly validated immutable `ConsensusContext`. No `restricted/` input was",
              "opened or referenced in decisions or summaries. This is an application-level",
              "boundary, not an OS-level process sandbox.", "",
              "## Next-stage limitations", "",
              "A separate post-decision evaluator is needed to compare validated vectors",
              "with authentic vectors, quantify wrong-validation and coverage, and assign",
              "experiment-level uncertainty using independent world replications.",
              "No accuracy or hypothesis conclusions follow from this integration report.", ""]
    return "\n".join(lines)


def _compute(root: Path, source: dict, cutoffs: tuple[int, ...], destination: Path) -> dict:
    """Materialize deterministic outputs and return their engineering summary."""
    comparison_classes = Counter({cls: 0 for cls in sorted(COMPARISON_CLASSES)})
    methods = {method: {"VALIDATED": 0, "UNRESOLVED": 0} for method, _ in METHODS}
    method_reasons: dict[str, Counter] = {method: Counter() for method, _ in METHODS}
    snapshots = decisions = stations = 0
    with (destination / "comparisons.jsonl").open("wb") as comparisons_file, (destination / "decisions.jsonl").open("wb") as decisions_file:
        for comparison, decision_set in _records(root, source, cutoffs):
            snapshots += 1
            comparison_classes[comparison["comparison"]["class"]] += 1
            comparisons_file.write(_canonical_bytes(comparison))
            for row in decision_set:
                decisions += 1
                method_id = row["method_id"]
                methods[method_id][row["decision"]["status"]] += 1
                method_reasons[method_id][row["decision"]["reason"]] += 1
                decisions_file.write(_canonical_bytes(row))
    for world in source["worlds"]:
        stations += len(_station_ids(_public_world(root, world["relative_path"])))
    return {
        "worlds": len(source["worlds"]), "stations": stations,
        "snapshots": snapshots, "decision_records": decisions,
        "by_method": methods,
        "method_reasons": {m: dict(sorted(reasons.items())) for m, reasons in method_reasons.items()},
        "comparison_classes": dict(sorted(comparison_classes.items())),
        "methodological_note": "Engineering snapshots are paired; world is the independent replication unit. No truth-based accuracy evaluation.",
    }


def run_baseline_batch(plan_dir: str | Path, out_dir: str | Path, cutoffs: list[int] | tuple[int, ...]) -> dict:
    """Write a reproducible paired engineering log from public-only world inputs.

    A fresh output directory is committed only after a successful full run.
    The restricted ground-truth and hidden-label stores are never opened.
    """
    root = Path(plan_dir)
    if not root.is_dir():
        raise ValueError("Scenario plan directory does not exist")
    times = _cutoffs(cutoffs)
    index, worlds = _plan_index(root)
    source = _source_manifest(root, index, worlds)
    target = Path(out_dir)
    if target.exists():
        raise FileExistsError(f"Output directory must not exist: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".baseline-batch-", dir=target.parent) as staging:
        temp = Path(staging)
        summary = _compute(root, source, times, temp)
        if source != _source_manifest(root, index, worlds):
            raise ValueError("Source public files changed while baseline batch was running")
        metadata = {
            "schema_version": BATCH_SCHEMA,
            "plan_id": index["plan_id"],
            "cutoffs": list(times),
            "method_versions": METHOD_VERSIONS,
        }
        (temp / "summary.json").write_bytes(_canonical_bytes(summary))
        (temp / "integration_report.md").write_text(_render_report(summary, metadata), encoding="utf-8", newline="\n")
        output_files = ["comparisons.jsonl", "decisions.jsonl", "summary.json", "integration_report.md"]
        manifest = {
            **metadata,
            "source": source,
            "output_sha256": {filename: _sha_file(temp / filename) for filename in output_files},
            "status": "ENGINEERING_VERIFICATION_ONLY_NOT_H1_H5",
        }
        (temp / "batch_manifest.json").write_bytes(_canonical_bytes(manifest))
        # Rename is atomic on the same volume for the normal fresh-output case.
        temp.rename(target)
    return {"result": "PASS", "plan_id": index["plan_id"], **{
        key: summary[key] for key in ("worlds", "stations", "snapshots", "decision_records")
    }, "files": sorted(["batch_manifest.json", *output_files])}


def verify_baseline_batch(plan_dir: str | Path, run_dir: str | Path) -> dict:
    """Recompute from the public inputs; verify byte-for-byte deterministic logs.

    This is NOT a post-decision accuracy evaluation; no sealed store is read.
    """
    root = Path(plan_dir)
    folder = Path(run_dir)
    manifest = json.loads((folder / "batch_manifest.json").read_text(encoding="utf-8"))
    expected_keys = {"schema_version", "plan_id", "cutoffs", "method_versions", "source", "output_sha256", "status"}
    if not isinstance(manifest, dict) or set(manifest) != expected_keys:
        raise ValueError("Unexpected batch manifest schema")
    if manifest["schema_version"] != BATCH_SCHEMA or manifest["status"] != "ENGINEERING_VERIFICATION_ONLY_NOT_H1_H5":
        raise ValueError("Unsupported batch manifest")
    if manifest["method_versions"] != METHOD_VERSIONS:
        raise ValueError("Baseline method version mismatch")
    times = _cutoffs(manifest["cutoffs"])
    if list(times) != manifest["cutoffs"]:
        raise ValueError("Stored cutoffs are not in deterministic order")
    index, worlds = _plan_index(root)
    source = _source_manifest(root, index, worlds)
    if manifest["source"] != source or manifest["plan_id"] != index["plan_id"]:
        raise ValueError("Input public sources differ from the frozen run")
    expected_outputs = {"comparisons.jsonl", "decisions.jsonl", "summary.json", "integration_report.md"}
    if set(manifest["output_sha256"]) != expected_outputs:
        raise ValueError("Incorrect batch output inventory")
    if any(_sha_file(folder / name) != digest for name, digest in manifest["output_sha256"].items()):
        raise ValueError("Batch output hash mismatch")
    with tempfile.TemporaryDirectory(prefix=".baseline-check-") as staging:
        temp = Path(staging)
        summary = _compute(root, source, times, temp)
        metadata = {"plan_id": index["plan_id"], "cutoffs": list(times)}
        (temp / "summary.json").write_bytes(_canonical_bytes(summary))
        (temp / "integration_report.md").write_text(_render_report(summary, metadata), encoding="utf-8", newline="\n")
        if any((temp / name).read_bytes() != (folder / name).read_bytes() for name in expected_outputs):
            raise ValueError("Committed baseline decisions differ from deterministic public replay")
    return {"result": "PASS", "plan_id": index["plan_id"], **{
        key: summary[key] for key in ("worlds", "stations", "snapshots", "decision_records")
    }, "verification_scope": "Public-input deterministic integration only; no electoral truth or hypothesis evaluation"}
