"""Scenario 0.6: event-sourced, delayed contributor rechecks.

Corrections are generated using restricted truth but publish only the contributor's
revised claims. Neither truth nor latent mechanism labels enter the event stream.
A report's original delivered payload is never modified. The event log contains
one new REPORT_CORRECTED event for each corrected report; replay selects the latest
version visible at the requested cutoff.

Scope of v0.2.5: one recheck correcting or filling one field, on a non-manipulated
report. This is a synthetic causal assumption, NOT an oracle for consensus methods.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import numpy as np

from .config import ScenarioConfig
from .event_emulator import order_events
from .models import TruthRecord
from .report_schema import (SUMMARY_FIELDS, candidate_vector_match,
                            complete_report_match, missing_observation_fields)


def _authentic_totals(truth: TruthRecord | dict[str, Any]) -> dict[str, int]:
    if isinstance(truth, dict):
        return {
            "claimed_valid_votes": truth["valid_votes"],
            "claimed_invalid_ballots": truth["invalid_ballots"],
            "claimed_ballots_cast": truth["ballots_cast"],
        }
    return {
        "claimed_valid_votes": truth.valid_votes,
        "claimed_invalid_ballots": truth.invalid_ballots,
        "claimed_ballots_cast": truth.ballots_cast,
    }


def _true_votes(truth: TruthRecord | dict[str, Any], candidates: tuple[str, ...]) -> dict[str, int]:
    if isinstance(truth, dict):
        return {c: truth["candidate_votes"][c] for c in candidates}
    return dict(zip(candidates, truth.candidate_votes))


def correctable_fields(report: dict, truth: TruthRecord | dict, candidates: tuple[str, ...]) -> list[str]:
    """Observed error or missing value: both are correction opportunities.

    A present value of zero is never considered missing.
    """
    true_votes = _true_votes(truth, candidates)
    true_totals = _authentic_totals(truth)
    fields = [f"candidate:{c}" for c in candidates
              if report["claimed_candidate_votes"].get(c) != true_votes[c]]
    fields.extend(k for k in SUMMARY_FIELDS if report[k] != true_totals[k])
    return fields


def _correct_field(report: dict, field: str, truth: TruthRecord, candidates: tuple[str, ...]) -> dict:
    corrected = deepcopy(report)
    if field.startswith("candidate:"):
        candidate = field.split(":", 1)[1]
        corrected["claimed_candidate_votes"][candidate] = _true_votes(truth, candidates)[candidate]
        # Keep candidate insertion order deterministic across platforms.
        corrected["claimed_candidate_votes"] = {
            c: corrected["claimed_candidate_votes"][c]
            for c in candidates if c in corrected["claimed_candidate_votes"]
        }
    else:
        corrected[field] = _authentic_totals(truth)[field]
    return corrected


def _revision_label(corrected: dict, truth: TruthRecord, candidates: tuple[str, ...], field: str, revision: str) -> dict:
    totals = {k: corrected[k] for k in SUMMARY_FIELDS}
    missing = missing_observation_fields(corrected["claimed_candidate_votes"], totals, candidates)
    return {
        "revision_id": revision,
        "supersedes_revision_id": "ORIGINAL",
        "corrected_field": field,
        "matches_authentic_vector": candidate_vector_match(
            corrected["claimed_candidate_votes"], truth.candidate_votes, candidates),
        "matches_authentic_report": complete_report_match(
            corrected["claimed_candidate_votes"], totals,
            truth.candidate_votes, _authentic_totals(truth), candidates),
        "is_partial_observation": bool(missing),
        "omitted_observation_fields": missing,
    }


def apply_report_corrections(
    config: ScenarioConfig,
    truth: list[TruthRecord],
    reports: list[dict],
    hidden_labels: list[dict],
    existing_events: list[dict],
    rng: np.random.Generator,
) -> tuple[list[dict], list[dict]]:
    """Schedule corrections after initial delivery; never mutate original reports.

    Non-manipulated contributors may recheck one missing or erroneous field. A
    correction is not guaranteed, may leave other errors, and is observable only
    when its delivery event occurs. The latent selection mechanism is sealed.
    """
    if config.raw["schema_version"] != "0.6":
        raise ValueError("Report corrections require schema 0.6")
    originals = {r["report_id"]: r for r in reports}
    base_deliveries = {
        e["payload"]["report_id"]: e["visible_minute"]
        for e in existing_events if e["type"] == "REPORT_DELIVERED"
    }
    truth_lookup = {r.station_id: r for r in truth}
    rate = config.raw["reporting"]["report_correction_probability"]
    low, high = config.raw["network"]["correction_delay_minutes_range"]
    candidates = config.candidates
    events = list(existing_events)
    labels = deepcopy(hidden_labels)
    for label in labels:
        label["correction_labels"] = []
        rid = label["report_id"]
        report = originals[rid]
        rec = truth_lookup[label["station_id"]]
        if label["is_manipulated"]:
            continue
        choices = correctable_fields(report, rec, candidates)
        if not choices or rng.random() >= rate:
            continue
        field = choices[int(rng.integers(0, len(choices)))]
        corrected = _correct_field(report, field, rec, candidates)
        t = base_deliveries[rid] + int(rng.integers(low, high + 1))
        corrected["capture_minute"] = t
        corrected["submission_minute"] = t
        revision = f"REV-{rid}-001"
        events.append({
            "visible_minute": t,
            "station_id": report["station_id"],
            "type": "REPORT_CORRECTED",
            "payload": {
                "report_id": rid,
                "revision_id": revision,
                "supersedes_revision_id": "ORIGINAL",
                "correction_reason": "CONTRIBUTOR_RECHECK",
                "corrected_report": corrected,
            },
        })
        label["correction_labels"].append(
            _revision_label(corrected, rec, candidates, field, revision)
        )
    return order_events(events), labels


def validate_generated_corrections(
    events: list[dict],
    labels: list[dict],
    truth_lookup: dict[str, dict],
    candidates: tuple[str, ...],
    counts: dict[str, int],
) -> None:
    """Restricted post-generation integrity checks, not callable by methods."""
    original = {e["payload"]["report_id"]: e["payload"]
                for e in events if e["type"] == "REPORT_DELIVERED"}
    correction_events = [e for e in events if e["type"] == "REPORT_CORRECTED"]
    correction_by_report = {}
    for event in correction_events:
        payload = event["payload"]
        rid = payload["report_id"]
        assert rid not in correction_by_report
        assert rid in original
        correction_by_report[rid] = event
    assert len(correction_events) == counts["correction_events"]
    assert len(correction_by_report) == counts["corrected_reports"]
    assert set(original) == {l["report_id"] for l in labels}

    for label in labels:
        rid = label["report_id"]
        corrections = label["correction_labels"]
        assert isinstance(corrections, list)
        event = correction_by_report.get(rid)
        if event is None:
            assert corrections == []
            continue
        assert not label["is_manipulated"]
        assert len(corrections) == 1
        record = corrections[0]
        payload = event["payload"]
        revised = payload["corrected_report"]
        prior = original[rid]
        truth = truth_lookup[label["station_id"]]
        expected_changes = [
            f"candidate:{c}" for c in candidates
            if prior["claimed_candidate_votes"].get(c) != revised["claimed_candidate_votes"].get(c)
        ] + [key for key in SUMMARY_FIELDS if prior[key] != revised[key]]
        assert expected_changes == [record["corrected_field"]]
        assert record["corrected_field"] in correctable_fields(prior, truth, candidates)
        assert payload["revision_id"] == record["revision_id"]
        assert payload["supersedes_revision_id"] == record["supersedes_revision_id"] == "ORIGINAL"
        assert revised["station_id"] == label["station_id"]
        assert event["visible_minute"] >= revised["submission_minute"]
        if record["corrected_field"].startswith("candidate:"):
            candidate = record["corrected_field"].split(":", 1)[1]
            assert revised["claimed_candidate_votes"][candidate] == truth["candidate_votes"][candidate]
        else:
            key = record["corrected_field"]
            assert revised[key] == _authentic_totals(truth)[key]
        matches = candidate_vector_match(
            revised["claimed_candidate_votes"], tuple(truth["candidate_votes"][c] for c in candidates), candidates
        )
        totals = {k: revised[k] for k in SUMMARY_FIELDS}
        missing = missing_observation_fields(revised["claimed_candidate_votes"], totals, candidates)
        assert record["matches_authentic_vector"] is matches
        assert record["matches_authentic_report"] is complete_report_match(
            revised["claimed_candidate_votes"], totals,
            tuple(truth["candidate_votes"][c] for c in candidates),
            _authentic_totals(truth), candidates,
        )
        assert record["is_partial_observation"] is bool(missing)
        assert record["omitted_observation_fields"] == missing
