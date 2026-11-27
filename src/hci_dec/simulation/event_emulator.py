"""Delivery-time event history and leakage-safe replay of an observable prefix."""

from typing import Any

import numpy as np

from .config import ScenarioConfig
from .report_schema import validate_report_payload

EVENT_SCHEMAS: dict[str, frozenset[str]] = {
    "REPORT_DELIVERED": frozenset({
        "report_id", "station_id", "contest_id", "contributor_id",
        "eligible_for_consensus", "claimed_candidate_votes", "claimed_valid_votes",
        "claimed_invalid_ballots", "claimed_ballots_cast", "capture_minute",
        "submission_minute", "evidence_ids",
    }),
    "REPORT_REDELIVERED": frozenset({"report_id"}),
    "EVIDENCE_DELIVERED": frozenset({"evidence_id", "report_id", "document_type", "legibility", "completeness"}),
    "ORIGIN_DISCLOSED": frozenset({"report_a", "report_b", "relation"}),
}
EVENT_KEYS = frozenset({"seq", "event_id", "visible_minute", "station_id", "type", "payload"})


def make_events(config: ScenarioConfig, reports: list[dict], evidence: list[dict], groups: dict[str, list[list[str]]], rng: np.random.Generator) -> list[dict]:
    cfg = config.raw["network"]
    evidence_map = {item["report_id"]: item for item in evidence}
    delivered: dict[str, int] = {}
    raw_events: list[dict] = []

    def append(minute: int, station_id: str, event_type: str, payload: dict) -> None:
        raw_events.append({"visible_minute": int(minute), "station_id": station_id, "type": event_type, "payload": payload})

    for report in reports:
        delay = int(rng.integers(0, 9))
        if rng.random() < cfg["outage_probability"]:
            delay += int(rng.integers(1, cfg["max_extra_delay_minutes"] + 1)) if cfg["max_extra_delay_minutes"] else 0
        t = report["submission_minute"] + delay
        delivered[report["report_id"]] = t
        append(t, report["station_id"], "REPORT_DELIVERED", report)
        if rng.random() < cfg["duplicate_delivery_probability"]:
            append(t + int(rng.integers(1, 8)), report["station_id"], "REPORT_REDELIVERED", {"report_id": report["report_id"]})
        append(t + cfg["evidence_delay_minutes"], report["station_id"], "EVIDENCE_DELIVERED", evidence_map[report["report_id"]])

    for station_id, station_groups in groups.items():
        for group in station_groups:
            if len(group) < 2:
                continue
            # Only actual shared origin can be disclosed in this simple v0.1 generator.
            for other in group[1:]:
                if rng.random() < config.raw["reporting"]["provenance_disclosure_probability"]:
                    t = max(delivered[group[0]], delivered[other]) + cfg["disclosure_delay_minutes"]
                    append(t, station_id, "ORIGIN_DISCLOSED", {
                        "report_a": group[0], "report_b": other,
                        "relation": "SHARED_DOCUMENTARY_ORIGIN",
                    })
    priority = {"REPORT_DELIVERED": 0, "REPORT_REDELIVERED": 1, "EVIDENCE_DELIVERED": 2, "ORIGIN_DISCLOSED": 3}
    raw_events.sort(key=lambda e: (e["visible_minute"], priority[e["type"]], e["station_id"], str(e["payload"])))
    for i, event in enumerate(raw_events, 1):
        event["seq"] = i
        event["event_id"] = f"EV-{i:07d}"
    return raw_events


def replay(events: list[dict], station_id: str, cutoff_minute: int) -> dict[str, Any]:
    """Return ONLY observable information at cutoff. Never takes a sealed store.

    Reject unknown data fields instead of silently accepting hidden labels.
    """
    if cutoff_minute < 0:
        raise ValueError("cutoff_minute must be nonnegative")
    reports: dict[str, dict] = {}
    evidence: dict[str, dict] = {}
    provenance: list[dict] = []
    prefix: list[str] = []
    prior_key = (-1, -1)
    for event in events:
        if set(event) != EVENT_KEYS:
            raise ValueError("Event has unexpected or missing fields")
        if event["type"] not in EVENT_SCHEMAS:
            raise ValueError("Unknown event type")
        if set(event["payload"]) != EVENT_SCHEMAS[event["type"]]:
            raise ValueError(f"Unexpected payload fields in {event['type']}")
        key = (event["visible_minute"], event["seq"])
        if key <= prior_key:
            raise ValueError("Event stream must be strictly time/sequence ordered")
        prior_key = key
        if event["visible_minute"] > cutoff_minute:
            break
        if event["station_id"] != station_id:
            continue
        prefix.append(event["event_id"])
        payload = event["payload"]
        etype = event["type"]
        if etype == "REPORT_DELIVERED":
            validate_report_payload(payload)
            if payload["station_id"] != station_id:
                raise ValueError("Report-station mismatch")
            rid = payload["report_id"]
            if rid in reports and reports[rid] != payload:
                raise ValueError("Conflicting redelivery of report identifier")
            reports.setdefault(rid, payload)
        elif etype == "REPORT_REDELIVERED":
            if payload["report_id"] not in reports:
                raise ValueError("Redelivery precedes original report")
        elif etype == "EVIDENCE_DELIVERED":
            if payload["report_id"] not in reports:
                raise ValueError("Evidence precedes observed report")
            evidence.setdefault(payload["evidence_id"], payload)
        elif etype == "ORIGIN_DISCLOSED":
            if payload["report_a"] not in reports or payload["report_b"] not in reports:
                raise ValueError("Disclosed relation refers to a future or absent report")
            provenance.append(payload)
    return {
        "station_id": station_id,
        "cutoff_minute": cutoff_minute,
        "reports": list(reports.values()),
        "evidence": list(evidence.values()),
        "disclosed_provenance": provenance,
        "event_prefix_ids": prefix,
    }
