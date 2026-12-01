"""Append-only, hash-linked decision records for one public station history.

The directory is a single-writer research artifact. Exclusive record creation
prevents accidental replacement, not malicious filesystem editing. Replay and
an independently retained head can detect corruption; no signature is implied.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from hci_dec.consensus.runner import load_public_context
from .contracts import build_hybrid_input
from .consensus import VERSION
from .explanation import canonical_bytes, digest, explain_hybrid_snapshot, verify_explanation

HISTORY_VERSION = "decision-history-0.1"


def inspect_explanation_snapshot(public_dir: str | Path, station_id: str, cutoff_minute: int) -> dict[str, Any]:
    context = load_public_context(public_dir, station_id, cutoff_minute)
    return explain_hybrid_snapshot(build_hybrid_input(context, model_version=VERSION))


def verify_explanation_file(public_dir: str | Path, station_id: str, cutoff_minute: int,
                            certificate_path: str | Path) -> dict[str, Any]:
    """Check a saved default-CLI certificate against an explicitly supplied scope."""
    def unique_fields(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError("Duplicate JSON field in explanation certificate")
        return values
    certificate = json.loads(Path(certificate_path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    context = load_public_context(public_dir, station_id, cutoff_minute)
    verify_explanation(build_hybrid_input(context, model_version=VERSION), certificate)
    return {"verification_status": "PUBLIC_REPLAY_MATCH", "station_id": station_id,
            "contest_id": certificate["contest_id"], "cutoff_minute": cutoff_minute,
            "snapshot_sha256": certificate["snapshot_sha256"],
            "certificate_sha256": certificate["certificate_sha256"],
            "decision_status": certificate["decision_trace"]["status"]}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _map_delta(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    return {"added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
            "changed": sorted(k for k in before.keys() & after.keys() if before[k] != after[k])}


def _hypothesis_delta(before: dict | None, after: dict) -> list[dict]:
    # Hypothesis IDs are local to a snapshot. Match by the whole numerical vector.
    def index(c):
        return {} if c is None else {tuple(sorted(h["candidate_votes"].items())): h for h in c["consensus"]["hypotheses"]}
    old, new = index(before), index(after)
    fields = ("hypothesis_id", "descriptive_support_lower", "descriptive_support_upper", "gates",
              "posterior_bound", "robust_margin", "accepted")
    changes = []
    for v in sorted(old.keys() | new.keys()):
        a = {k: old[v][k] for k in fields} if v in old else None
        b = {k: new[v][k] for k in fields} if v in new else None
        if a != b:
            changes.append({"candidate_votes": dict(v), "previous": a, "current": b})
    return changes


def _transition(previous: dict | None, current: dict) -> dict[str, Any]:
    d = current["decision_trace"]
    if previous is None:
        old_manifest = {"event_prefix_ids": [], "report_sha256": {}, "evidence_sha256": {}, "disclosed_origin_pairs": []}
        old_d = None
        scope = "INITIAL_DECISION"
    else:
        prior = previous["certificate"]
        old_manifest = prior["observation_manifest"]
        old_d = prior["decision_trace"]
        _require((prior["contest_id"], prior["station_id"]) == (current["contest_id"], current["station_id"]),
                 "History scope changed")
        _require(prior["cutoff_minute"] < current["cutoff_minute"], "Cutoffs must strictly increase")
        _require(prior["versions"] == current["versions"] and
                 prior["consensus"]["decision_rule"] == current["consensus"]["decision_rule"] and
                 prior["consensus"]["screening"]["screening_rule"] == current["consensus"]["screening"]["screening_rule"] and
                 prior["consensus"]["documentary_assessment"]["quality_rule"] == current["consensus"]["documentary_assessment"]["quality_rule"],
                 "Fixed-policy history cannot change model or policy versions/settings")
        _require(prior["context"]["candidate_ids"] == current["context"]["candidate_ids"] and
                 prior["context"]["registered_voters"] == current["context"]["registered_voters"], "Contest context changed")
        scope = "NEW_VISIBLE_EVENTS" if old_manifest["event_prefix_ids"] != current["observation_manifest"]["event_prefix_ids"] else "NO_NEW_VISIBLE_EVENTS"
    manifest = current["observation_manifest"]
    prefix = old_manifest["event_prefix_ids"]
    _require(manifest["event_prefix_ids"][:len(prefix)] == prefix, "Event history is not an extension of the previous prefix")
    report_delta = _map_delta(old_manifest["report_sha256"], manifest["report_sha256"])
    evidence_delta = _map_delta(old_manifest["evidence_sha256"], manifest["evidence_sha256"])
    before_pairs = {tuple(p) for p in old_manifest["disclosed_origin_pairs"]}
    after_pairs = {tuple(p) for p in manifest["disclosed_origin_pairs"]}
    _require(not report_delta["removed"] and not evidence_delta["removed"] and not evidence_delta["changed"] and before_pairs <= after_pairs,
             "Observable append-only information contract violated")
    status_changed = None if old_d is None else old_d["status"] != d["status"]
    vector_changed = None if old_d is None else old_d["candidate_votes"] != d["candidate_votes"]
    reason_changed = None if old_d is None else old_d["reason"] != d["reason"]
    if scope == "NO_NEW_VISIBLE_EVENTS":
        _require(not any(report_delta.values()) and not any(evidence_delta.values()) and before_pairs == after_pairs
                 and not status_changed and not vector_changed and not reason_changed,
                 "Decision or observable content changed without a new event")
    changes = _hypothesis_delta(None if previous is None else previous["certificate"], current)
    human = (f"Initial decision: {d['status']} ({d['reason']})." if old_d is None else
             f"{old_d['status']} ({old_d['reason']}) -> {d['status']} ({d['reason']}); "
             f"{len(manifest['event_prefix_ids']) - len(prefix)} new visible events; "
             f"{len(report_delta['changed'])} changed reports; {len(after_pairs - before_pairs)} new disclosed origin links.")
    return {"trigger": scope, "previous_status": None if old_d is None else old_d["status"],
            "current_status": d["status"], "previous_reason": None if old_d is None else old_d["reason"],
            "current_reason": d["reason"], "previous_candidate_votes": None if old_d is None else old_d["candidate_votes"],
            "current_candidate_votes": d["candidate_votes"], "status_changed": status_changed,
            "vector_changed": vector_changed, "reason_changed": reason_changed,
            "decision_revised": None if old_d is None else status_changed or vector_changed,
            "validation_withdrawn": None if old_d is None else old_d["status"] == "VALIDATED" and (status_changed or vector_changed),
            "new_event_ids": manifest["event_prefix_ids"][len(prefix):], "reports": report_delta,
            "evidence": evidence_delta, "new_disclosed_origin_pairs": [list(p) for p in sorted(after_pairs - before_pairs)],
            "hypothesis_changes": changes, "human_readable_summary": human,
            "interpretation": "Observed changes and decision reasons, not causal attribution or correctness assessment"}


def _record(previous: dict | None, certificate: dict) -> dict:
    payload = {"history_version": HISTORY_VERSION, "sequence": 1 if previous is None else previous["sequence"] + 1,
               "previous_record_sha256": None if previous is None else previous["record_sha256"],
               "certificate": certificate, "transition": _transition(previous, certificate)}
    return {**payload, "record_sha256": digest(payload)}


def _summary(records: list[dict]) -> dict[str, Any]:
    count = len(records) - 1
    revisions = sum(r["transition"]["decision_revised"] is True for r in records)
    status_revisions = sum(r["transition"]["status_changed"] is True for r in records)
    return {"history_version": HISTORY_VERSION, "record_count": len(records),
            "head_sha256": records[-1]["record_sha256"], "contest_id": records[0]["certificate"]["contest_id"],
            "station_id": records[0]["certificate"]["station_id"],
            "cutoffs": [r["certificate"]["cutoff_minute"] for r in records],
            "statuses": [r["certificate"]["decision_trace"]["status"] for r in records],
            "revision_count": revisions, "transition_count": count, "revision_rate": revisions / count if count else None,
            "status_revision_count": status_revisions, "status_revision_rate": status_revisions / count if count else None,
            "validation_withdrawal_count": sum(r["transition"]["validation_withdrawn"] is True for r in records),
            "scope": "FIXED_POLICY_PUBLIC_ONLY_REPLAY_NOT_H4_OR_H5_EVALUATION"}


def _cutoffs(values):
    values = list(values)
    _require(bool(values) and all(type(v) is int and v >= 0 for v in values) and
             all(a < b for a, b in zip(values, values[1:])), "Require strictly increasing nonnegative integer cutoffs")
    return values


def _path(root: Path, sequence: int) -> Path:
    return root / f"{sequence:08d}.json"


def _write(root: Path, record: dict) -> None:
    # Exclusive creation: a previous entry is never overwritten by the service.
    # A crash may leave an incomplete record; verification then fails closed.
    with _path(root, record["sequence"]).open("xb") as f:
        f.write(canonical_bytes(record))
        f.flush()
        os.fsync(f.fileno())


def _build(public_dir, station_id, cutoffs, previous=None):
    records = []
    for cutoff in _cutoffs(cutoffs):
        record = _record(previous, inspect_explanation_snapshot(public_dir, station_id, cutoff))
        records.append(record)
        previous = record
    return records


def create_history(public_dir: str | Path, station_id: str, cutoffs, out: str | Path) -> dict:
    """Create a fresh history; compute all entries before writing any."""
    root = Path(out)
    _require(not root.exists(), "History directory already exists")
    records = _build(public_dir, station_id, cutoffs)
    root.mkdir(parents=True, exist_ok=False)
    for record in records:
        _write(root, record)
    return _summary(records)


def _read_records(public_dir: str | Path, root: Path, expected_head: str | None = None) -> list[dict]:
    """Verify canonical bytes, complete chain and fresh public replay, not merely hashes."""
    paths = sorted(root.iterdir())
    _require(bool(paths), "Empty decision history")
    records = []
    previous = None
    for i, path in enumerate(paths, 1):
        _require(path == _path(root, i) and path.is_file() and not path.is_symlink(), "Unexpected history entry or missing sequence")
        raw = path.read_bytes()
        item = json.loads(raw)
        _require(raw == canonical_bytes(item), "Noncanonical or damaged history record")
        # Replay independently of the recorded certificate/transition content.
        c = item["certificate"]
        expected = _record(previous, inspect_explanation_snapshot(public_dir, c["station_id"], c["cutoff_minute"]))
        _require(canonical_bytes(item) == canonical_bytes(expected), "History record or public replay mismatch")
        records.append(item)
        previous = item
    if expected_head is not None:
        _require(records[-1]["record_sha256"] == expected_head, "History head differs from independently retained head")
    return records


def verify_history(public_dir: str | Path, run: str | Path, *, expected_head: str | None = None) -> dict:
    records = _read_records(public_dir, Path(run), expected_head)
    return {**_summary(records), "verification_status": "PUBLIC_REPLAY_MATCH", "external_head_checked": expected_head is not None}


def append_history(public_dir: str | Path, run: str | Path, cutoffs, *, expected_head: str | None = None) -> dict:
    root = Path(run)
    records = _read_records(public_dir, root, expected_head)
    extra = _build(public_dir, records[0]["certificate"]["station_id"], cutoffs, records[-1])
    for record in extra:
        _write(root, record)
    return _summary(records + extra)
