"""Report-level observation contracts; absence is never silently interpreted as zero.

A reported zero is an observed integer 0. A missing candidate entry is absent
from claimed_candidate_votes. A missing aggregate is explicit JSON null.
The functions in this module do not require or inspect the hidden-label store.
"""

from collections.abc import Mapping, Sequence
from typing import Any

SUMMARY_FIELDS = (
    "claimed_valid_votes",
    "claimed_invalid_ballots",
    "claimed_ballots_cast",
)


def missing_observation_fields(
    votes: Mapping[str, int],
    totals: Mapping[str, int | None],
    candidates: Sequence[str],
) -> list[str]:
    """Return deterministic names of omitted fields, using a public contest schema."""
    return [f"candidate:{c}" for c in candidates if c not in votes] + [
        key for key in SUMMARY_FIELDS if totals[key] is None
    ]


def candidate_vector_match(
    votes: Mapping[str, int],
    authentic_votes: Sequence[int],
    candidates: Sequence[str],
) -> bool | None:
    """Three-valued authentic-vector comparison (restricted evaluator only).

    False: at least one observed count contradicts truth.
    True:  all candidates are observed and every count matches truth.
    None:  the observed counts agree, but at least one is missing.
    """
    if any(votes[c] != count for c, count in zip(candidates, authentic_votes) if c in votes):
        return False
    if set(votes) == set(candidates):
        return True
    return None


def complete_report_match(
    reported_votes: Mapping[str, int],
    reported_totals: Mapping[str, int | None],
    authentic_votes: Sequence[int],
    authentic_totals: Mapping[str, int],
    candidates: Sequence[str],
) -> bool | None:
    """Restricted-evaluator comparison of ALL explicitly observed vote fields.

    False if any observed candidate or summary differs from truth; True if all
    fields are present and agree; None if all observed fields agree but some
    required values were omitted. This does not infer unreported values.
    """
    if candidate_vector_match(reported_votes, authentic_votes, candidates) is False:
        return False
    if any(reported_totals[key] is not None and reported_totals[key] != authentic_totals[key]
           for key in SUMMARY_FIELDS):
        return False
    if not missing_observation_fields(reported_votes, reported_totals, candidates):
        return True
    return None


def validate_report_payload(payload: Mapping[str, Any], candidates: Sequence[str] | None = None) -> None:
    """Validate structure and types, NOT electoral correctness.

    Contradictory arithmetic may indicate an ordinary transcription error,
    so this validator intentionally does not reject such observations.
    """
    votes = payload.get("claimed_candidate_votes")
    if not isinstance(votes, dict) or not votes:
        raise ValueError("Report must include at least one observed candidate count")
    if any(not isinstance(k, str) or not k for k in votes):
        raise ValueError("Candidate IDs must be nonempty strings")
    if any(type(v) is not int or v < 0 for v in votes.values()):
        raise ValueError("Observed candidate counts must be nonnegative integers; omit missing entries")
    if candidates is not None and not set(votes).issubset(set(candidates)):
        raise ValueError("Report contains unknown candidate IDs")
    missing_key = object()
    for key in SUMMARY_FIELDS:
        value = payload.get(key, missing_key)
        if value is missing_key or (value is not None and (type(value) is not int or value < 0)):
            raise ValueError(f"{key} must be a nonnegative integer or explicit null")
    for key in ("capture_minute", "submission_minute"):
        if type(payload.get(key)) is not int or payload[key] < 0:
            raise ValueError(f"{key} must be a nonnegative integer")
    if payload["submission_minute"] < payload["capture_minute"]:
        raise ValueError("Submission cannot precede capture")
