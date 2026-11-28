"""Read-only Step 1 functional audit of a generated scenario plan.

The auditor runs in an operator/evaluator context. It does NOT expose restricted
truth or hidden labels to method inputs. Its descriptive counts are engineering
checks, not estimates of hypothesis-test performance.
"""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from .event_emulator import replay
from .generate import generate_world
from .scenario_plan import ScenarioPlan, verify_plan
from .stores import read_jsonl

AUDIT_SCHEMA = "0.1"
FORBIDDEN_METHOD_KEYS = frozenset({
    "is_manipulated", "is_ordinary_error", "is_coordinated_manipulation",
    "coordination_group_id", "coordination_target_candidate_votes",
    "true_origin_group", "document_source_has_error", "document_source_claimed_candidate_votes",
    "matches_authentic_vector", "matches_authentic_report", "correction_labels",
})


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _jsonl_bytes(value: list[dict]) -> bytes:
    return b"".join((json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8") for x in value)


def _nested_keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | set().union(*(_nested_keys(x) for x in value.values()))
    if isinstance(value, list):
        return set().union(*(_nested_keys(x) for x in value))
    return set()


def _check_replay(events: list[dict], station_id: str) -> dict:
    """Probe time visibility, idempotent report counts and snapshot immutability."""
    station_events = [e for e in events if e["station_id"] == station_id]
    if not station_events:
        raise ValueError(f"No events for station {station_id}")
    timestamps = sorted({0, *[e["visible_minute"] for e in station_events]})
    previous_prefix: list[str] = []
    last_snapshot = None
    for t in timestamps:
        snapshot = replay(events, station_id, t)
        expected_ids = [e["event_id"] for e in station_events if e["visible_minute"] <= t]
        if snapshot["event_prefix_ids"] != expected_ids:
            raise ValueError(f"Replay prefix differs from observable history at {t}")
        if snapshot["event_prefix_ids"][:len(previous_prefix)] != previous_prefix:
            raise ValueError("Time prefix is not monotonic")
        if len({r["report_id"] for r in snapshot["reports"]}) != len(snapshot["reports"]):
            raise ValueError("Repeated transport delivery created a duplicate report")
        if _nested_keys(snapshot) & FORBIDDEN_METHOD_KEYS:
            raise ValueError("Replay contains a hidden generation field")
        if replay(events, station_id, t) != snapshot:
            raise ValueError("Same event prefix returned different snapshots")
        previous_prefix = snapshot["event_prefix_ids"]
        last_snapshot = snapshot
    assert last_snapshot is not None
    before_events = _json_bytes(events)
    if last_snapshot["reports"]:
        last_snapshot["reports"][0]["claimed_candidate_votes"]["INJECTED_PROBE"] = 999
        last_snapshot["reports"][0]["claimed_ballots_cast"] = 999999
    if last_snapshot["evidence"]:
        last_snapshot["evidence"][0]["legibility"] = -123
    if last_snapshot["disclosed_provenance"]:
        last_snapshot["disclosed_provenance"][0]["relation"] = "INJECTED_PROBE"
    if _json_bytes(events) != before_events:
        raise ValueError("Replay snapshot aliases mutable event-history objects")
    return {"cutoffs_tested": len(timestamps), "events_at_station": len(station_events)}


def _check_negative_injection(events: list[dict]) -> None:
    report = next((e for e in events if e["type"] == "REPORT_DELIVERED"), None)
    if report is None:
        raise ValueError("No report events")
    mutant = deepcopy(report)
    mutant["payload"]["is_manipulated"] = True
    try:
        replay([mutant], mutant["station_id"], mutant["visible_minute"])
    except ValueError:
        pass
    else:
        raise ValueError("An injected hidden-label field was accepted")


def audit_plan(root: str | Path, *, verify_regeneration: bool = True) -> dict[str, Any]:
    """Evaluate a frozen engineering plan with explicit readiness qualifications.

    Integrity failure raises an exception rather than generating a misleading
    PASS report. Run this in an operator/evaluator environment, not a model API.
    """
    root = Path(root)
    verified = verify_plan(root)
    plan = ScenarioPlan.load(root / "plan.yaml", base_override=root / "base_config.yaml")
    observed: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    by_world: list[dict] = []
    tested_cutoffs = 0
    for spec in plan.worlds():
        folder = root / spec.relative_path
        events = read_jsonl(folder / "public/events.jsonl")
        truth = json.loads((folder / "restricted/ground_truth.json").read_text(encoding="utf-8"))
        labels = json.loads((folder / "restricted/hidden_labels.json").read_text(encoding="utf-8"))
        public_stations = json.loads((folder / "public/stations.json").read_text(encoding="utf-8"))
        public_contest = json.loads((folder / "public/contest.json").read_text(encoding="utf-8"))
        if _nested_keys(events) & FORBIDDEN_METHOD_KEYS:
            raise ValueError(f"Hidden field in public events: {spec.relative_path}")
        if len(truth) != len(public_stations) or len(labels) != sum(e["type"] == "REPORT_DELIVERED" for e in events):
            raise ValueError("Inconsistent stations/reports in the generated world")
        _check_negative_injection(events)
        for station in public_stations:
            check = _check_replay(events, station["station_id"])
            tested_cutoffs += check["cutoffs_tested"]
        if verify_regeneration:
            regenerated = generate_world(spec.config)
            equivalent = (
                _jsonl_bytes(regenerated.events) == (folder / "public/events.jsonl").read_bytes()
                and _json_bytes(regenerated.truth) == (folder / "restricted/ground_truth.json").read_bytes()
                and _json_bytes(regenerated.hidden_labels) == (folder / "restricted/hidden_labels.json").read_bytes()
                and _json_bytes(regenerated.public_stations) == (folder / "public/stations.json").read_bytes()
                and _json_bytes(regenerated.public_contest) == (folder / "public/contest.json").read_bytes()
            )
            if not equivalent:
                raise ValueError(f"Regeneration did not reproduce stored data: {spec.relative_path}")
        category = spec.regime_id + (f"/{spec.phase_id}" if spec.phase_id else "")
        counters = observed[category]
        counters["worlds"] += 1
        counters["stations"] += len(truth)
        counters["reports"] += len(labels)
        counters["manipulated_reports"] += sum(x["is_manipulated"] for x in labels)
        counters["coordinated_reports"] += sum(x.get("is_coordinated_manipulation", False) for x in labels)
        counters["partial_reports"] += sum(x.get("is_partial_observation", False) for x in labels)
        counters["ordinary_errors"] += sum(x["is_ordinary_error"] for x in labels)
        counters["document_source_errors"] += sum(x.get("document_source_has_error", False) for x in labels)
        counters["corrected_reports"] += sum(bool(x.get("correction_labels", [])) for x in labels)
        counters["provenance_disclosures"] += sum(e["type"] == "ORIGIN_DISCLOSED" for e in events)
        counters["evidence_deliveries"] += sum(e["type"] == "EVIDENCE_DELIVERED" for e in events)
        counters["complete_authentic_vectors_reported"] += sum(x["matches_authentic_vector"] is True for x in labels)
        station_authentic = {x["station_id"] for x in labels if x["matches_authentic_vector"] is True}
        counters["stations_without_complete_authentic_claim"] += len(truth) - len(station_authentic)
        by_world.append({
            "regime": spec.regime_id, "phase": spec.phase_id,
            "replicate": spec.replicate, "seed": spec.seed,
            "relative_path": spec.relative_path,
            "stations": len(truth), "reports": len(labels),
            "public_events_sha256": sha256((folder / "public/events.jsonl").read_bytes()).hexdigest(),
        })

    if observed.get("S0", {}).get("manipulated_reports", -1) != 0:
        raise ValueError("S0 has intentional manipulation despite zero-malice configuration")
    for name in (f"S{i}" for i in range(7)):
        if name not in observed:
            raise ValueError(f"Missing scenario {name} in audit")
    if not {"S7/pre_shift", "S7/post_shift"}.issubset(observed):
        raise ValueError("Missing S7 change phases")

    checks = [
        {
            "axis": "A1", "status": "PASS", "name": "Electoral integrity",
            "basis": "All stored worlds pass ground-truth feasibility and report/label validation.",
        },
        {
            "axis": "A2", "status": "PASS", "name": "Temporal integrity",
            "basis": f"{tested_cutoffs} station-time prefixes probed, including replay determinism and mutable-output isolation.",
        },
        {
            "axis": "A3", "status": "PARTIAL", "name": "Information-access boundaries",
            "basis": "Forbidden hidden fields rejected; observable streams have strict schemas.",
            "limitation": "Restricted files remain readable in the operator's local process; no sandboxed method runner or controlled training-label release is implemented.",
        },
        {
            "axis": "A4", "status": "PASS", "name": "Reproducibility",
            "basis": "Plan/run checksums verified" + ("; every world regenerated byte-for-byte for its data artifacts." if verify_regeneration else "; deterministic regeneration not checked."),
            "limitation": "Byte-identical cross-platform reproduction requires compatible Python, NumPy, and PyYAML versions.",
        },
        {
            "axis": "A5", "status": "PARTIAL", "name": "Scenario compliance",
            "basis": "S0–S7 configuration regimes and realized mechanism counts inspected; S7 phase settings differ.",
            "limitation": "Two worlds per regime phase form a smoke fixture, not a prespecified powered experiment; rare events are not guaranteed. S7 is between-world phase shift only.",
        },
        {
            "axis": "A6", "status": "PENDING", "name": "Experimental integration readiness",
            "basis": "Public replay and contest metadata provide a candidate input surface for future methods.",
            "limitation": "No B0–B3 implementations, HCI-DEC method adapter, locked decision log, development/test split, controlled feedback-release, or hypothesis evaluator exists yet.",
        },
    ]
    return {
        "audit_schema": AUDIT_SCHEMA,
        "plan_id": verified["plan_id"],
        "scope": "Generator engineering and functional audit; no H1-H5 method evaluation",
        "result": "CONDITIONAL: generator functional core verified; experimental evaluation not ready",
        "validated_plan": verified,
        "axes": checks,
        "tested_station_time_prefixes": tested_cutoffs,
        "worlds": by_world,
        "observed_mechanisms_by_regime": {k: dict(v) for k,v in sorted(observed.items())},
    }


def render_audit_markdown(audit: dict) -> str:
    """Descriptive report without restricted per-report labels or authentic vectors."""
    lines = [
        "# HCI-DEC — Step 1 Functional Audit", "",
        f"**Audit schema:** {audit['audit_schema']}",
        f"**Scenario plan:** `{audit['plan_id']}`", "",
        "**Scope:** Engineering generator verification only. No H1–H5 hypothesis results are reported.", "",
        f"**Assessment:** {audit['result']}", "",
        "## Compliance axes", "",
        "| Axis | Status | Verification |", "|---|---|---|",
    ]
    for item in audit["axes"]:
        lines.append(f"| {item['axis']} — {item['name']} | **{item['status']}** | {item['basis']} |")
    lines.extend(["", "## Qualifications and outstanding work", ""])
    for item in audit["axes"]:
        if item.get("limitation"):
            lines.append(f"- **{item['axis']}:** {item['limitation']}")
    lines.extend(["", "## Realized generator mechanisms (descriptive counts only)", "",
                  "| Regime/phase | Worlds | Stations | Reports | Manipulated | Coordinated | Partial | Corrections | Provenance disclosures |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for name, values in audit["observed_mechanisms_by_regime"].items():
        lines.append("| " + name + " | " + " | ".join(str(values.get(key, 0)) for key in (
            "worlds", "stations", "reports", "manipulated_reports", "coordinated_reports",
            "partial_reports", "corrected_reports", "provenance_disclosures")) + " |")
    lines.extend(["", "These counts verify what this synthetic fixture generated. They are not accuracy, sensitivity, reliability, hypothesis significance, or real-election prevalence estimates.", "",
                  "## Next implementation gate", "",
                  "Before H1–H5 evaluation, implement method-facing input contracts, frozen decision records, controlled training-label release, and a strictly separated post-decision evaluator. A new prespecified experimental plan with sufficient independent replications is required.", ""])
    return "\n".join(lines)


def write_audit(audit: dict, out: str | Path) -> dict[str, str]:
    """Persist operator-side audit artifacts; refuse to overwrite a prior audit."""
    root = Path(out)
    if root.exists() and any(root.iterdir()):
        raise FileExistsError(f"Audit output folder must be empty: {root}")
    root.mkdir(parents=True, exist_ok=True)
    js = root / "audit.json"
    md = root / "audit_report.md"
    js.write_bytes(_json_bytes(audit))
    md.write_text(render_audit_markdown(audit), encoding="utf-8")
    return {"json": str(js), "markdown": str(md)}
