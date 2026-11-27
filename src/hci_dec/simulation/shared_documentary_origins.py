"""Scenario schema 0.4: latent documentary sources and dependent submissions.

An origin document is sampled once per information-origin group; several distinct
contributors may derive claims from that same source. Origin-level transcription
errors are not intentional report manipulation and are not individual errors.

Only public claims and delayed *disclosed* source relations enter the event log.
The actual group membership and source-level error labels remain sealed.
"""

from typing import Any

import numpy as np

from .config import ScenarioConfig
from .diverse_errors import apply_ordinary_error
from .models import TruthRecord
from .report_schema import (
    candidate_vector_match,
    complete_report_match,
    missing_observation_fields,
)


def _authentic_totals(rec: TruthRecord) -> dict[str, int]:
    return {
        "claimed_valid_votes": rec.valid_votes,
        "claimed_invalid_ballots": rec.invalid_ballots,
        "claimed_ballots_cast": rec.ballots_cast,
    }


def _create_source(
    rec: TruthRecord, rep_cfg: dict[str, Any], candidates: tuple[str, ...], rng: np.random.Generator
) -> dict[str, Any]:
    """Draw one latent document content per origin group from a separate RNG."""
    source_votes = rec.candidate_votes
    source_totals = _authentic_totals(rec)
    has_error = bool(rng.random() < rep_cfg["document_source_error_probability"])
    actual, requested = "NONE", "NONE"
    if has_error:
        source_votes, source_totals, actual, requested = apply_ordinary_error(
            source_votes,
            source_totals,
            rep_cfg["document_source_error_type_weights"],
            rng,
        )
    matches_truth = complete_report_match(
        dict(zip(candidates, source_votes)),
        source_totals, rec.candidate_votes, _authentic_totals(rec),
        candidates,
    )
    assert matches_truth is (not has_error)
    return {
        "votes": source_votes,
        "totals": source_totals,
        "has_error": has_error,
        "mechanism": actual,
        "requested_mechanism": requested,
        "matches_truth": matches_truth,
    }


def make_shared_origin_observations(
    config: ScenarioConfig, truth: list[TruthRecord], streams: dict
) -> tuple[list[dict], list[dict], list[dict], dict[str, list[list[str]]]]:
    """Generate individual reports from shared latent documentary content.

    Source errors are shared by all group members. Individual transcription
    errors and deliberate manipulation are separately sampled per contributor;
    missingness is then applied to the observed fields without imputation.
    """
    # Imported only in schema 0.4 to avoid altering any earlier generation path.
    from .observer_generator import _manipulate

    rng_c = streams["contributors"]
    rng_e = streams["ordinary_errors"]
    rng_m = streams["manipulation"]
    rng_o = streams["origins"]
    rng_q = streams["evidence"]
    rng_p = streams["partial_reporting"]
    rng_d = streams["diverse_errors"]
    rng_source = streams["document_sources"]
    contrib_cfg = config.raw["contributors"]
    rep_cfg = config.raw["reporting"]
    candidates = config.candidates
    reports: list[dict] = []
    evidence: list[dict] = []
    labels: list[dict] = []
    latent_groups: dict[str, list[list[str]]] = {}
    running_id = 0

    for rec in truth:
        low, high = contrib_cfg["per_station_range"]
        n = int(rng_c.integers(low, high + 1))
        station_groups: list[list[str]] = []
        documentary_sources: list[dict[str, Any]] = []
        for j in range(n):
            running_id += 1
            rid = f"R-{running_id:06d}"
            eid = f"E-{running_id:06d}"
            cid = f"C-{rec.station_id}-{j + 1:03d}"
            eligible = bool(rng_c.random() < contrib_cfg["fair_like_eligibility_probability"])
            manipulated = bool(rng_m.random() < rep_cfg["manipulated_report_probability"])
            ordinary_error_draw = bool(rng_e.random() < rep_cfg["ordinary_error_probability"])

            if station_groups and rng_o.random() < rep_cfg["shared_origin_probability"]:
                group_index = int(rng_o.integers(0, len(station_groups)))
            else:
                group_index = len(station_groups)
                station_groups.append([])
                # Keep internal source content out of observable reports and events.
                documentary_sources.append(_create_source(rec, rep_cfg, candidates, rng_source))
            station_groups[group_index].append(rid)
            origin_id = f"ORIGIN-{rec.station_id}-{group_index + 1:03d}"
            source = documentary_sources[group_index]

            claimed = source["votes"]
            latent_totals = dict(source["totals"])
            error_type = "NONE"
            requested_error_type = "NONE"
            if manipulated:
                claimed = _manipulate(claimed, rng_m)
                error_type = "INTENTIONAL_VECTOR_REPLACEMENT"
            elif ordinary_error_draw:
                claimed, latent_totals, error_type, requested_error_type = apply_ordinary_error(
                    claimed, latent_totals, rep_cfg["ordinary_error_type_weights"], rng_d
                )

            capture = 10 + int(rng_c.integers(0, 9))
            submit = capture + int(rng_c.integers(0, 4))
            observed_votes = dict(zip(candidates, claimed))
            observed_totals = dict(latent_totals)
            if rng_p.random() < rep_cfg["partial_report_probability"]:
                candidate_missing = [
                    name for name in candidates
                    if rng_p.random() < rep_cfg["candidate_omission_probability"]
                ]
                if len(candidate_missing) == len(candidates):
                    candidate_missing.remove(str(rng_p.choice(candidates)))
                summary_missing = [
                    name for name in observed_totals
                    if rng_p.random() < rep_cfg["summary_omission_probability"]
                ]
                if not candidate_missing and not summary_missing:
                    if rep_cfg["candidate_omission_probability"] > 0:
                        candidate_missing = [str(rng_p.choice(candidates))]
                    else:
                        summary_missing = [str(rng_p.choice(list(observed_totals)))]
                for name in candidate_missing:
                    del observed_votes[name]
                for name in summary_missing:
                    observed_totals[name] = None

            missing = missing_observation_fields(observed_votes, observed_totals, candidates)
            reports.append({
                "report_id": rid,
                "station_id": rec.station_id,
                "contest_id": rec.contest_id,
                "contributor_id": cid,
                "eligible_for_consensus": eligible,
                "claimed_candidate_votes": observed_votes,
                **observed_totals,
                "capture_minute": capture,
                "submission_minute": submit,
                "evidence_ids": [eid],
            })
            # Two photographs or captures of one source can have distinct quality.
            evidence.append({
                "evidence_id": eid, "report_id": rid,
                "document_type": "SYNTHETIC_RESULTS_SHEET_SURROGATE",
                "legibility": round(float(rng_q.beta(5, 2)), 4),
                "completeness": round(float(rng_q.beta(6, 2)), 4),
            })
            labels.append({
                "report_id": rid,
                "station_id": rec.station_id,
                "is_manipulated": manipulated,
                "generation_mechanism": error_type,
                "true_origin_group": origin_id,
                "matches_authentic_vector": candidate_vector_match(
                    observed_votes, rec.candidate_votes, candidates
                ),
                "is_partial_observation": bool(missing),
                "omitted_observation_fields": missing,
                "is_ordinary_error": bool(ordinary_error_draw and not manipulated),
                "requested_error_mechanism": requested_error_type,
                "matches_authentic_report": complete_report_match(
                    observed_votes, observed_totals, rec.candidate_votes,
                    _authentic_totals(rec), candidates,
                ),
                "document_source_has_error": source["has_error"],
                "document_source_error_mechanism": source["mechanism"],
                "requested_document_source_error_mechanism": source["requested_mechanism"],
                "document_source_matches_authentic_report": source["matches_truth"],
                "document_source_claimed_candidate_votes": dict(zip(candidates, source["votes"])),
                "document_source_claimed_totals": dict(source["totals"]),
            })
        latent_groups[rec.station_id] = station_groups
    return reports, evidence, labels, latent_groups
