"""Reports, hidden generation labels, and latent source-origin groups.

An intentional manipulation is a generating-mechanism label, not a legal fraud finding.
The independent ordinary-error draw is overridden when manipulation is present.
"""

import numpy as np

from .config import ScenarioConfig
from .diverse_errors import apply_ordinary_error
from .models import TruthRecord
from .report_schema import candidate_vector_match, complete_report_match, missing_observation_fields


def _ordinary_error(votes: tuple[int, ...], rng: np.random.Generator) -> tuple[tuple[int, ...], str]:
    revised = list(votes)
    a, b = (int(x) for x in rng.choice(len(votes), 2, replace=False))
    if rng.random() < 0.5 and revised[a] != revised[b]:
        revised[a], revised[b] = revised[b], revised[a]
        return tuple(revised), "CANDIDATE_SWAP"
    # Deliberately retain reported totals, making this ordinary transcription error infeasible.
    delta = -1 if revised[a] > 0 and rng.random() < 0.5 else 1
    revised[a] += delta
    return tuple(revised), "COUNT_TRANSCRIPTION_ERROR"


def _manipulate(votes: tuple[int, ...], rng: np.random.Generator) -> tuple[int, ...]:
    revised = list(votes)
    donors = [i for i, v in enumerate(revised) if v > 0]
    if not donors:
        # No plausible non-identical sum-preserving vector exists for valid_votes == 0.
        revised[0] += 1
        return tuple(revised)
    donor = int(rng.choice(donors))
    recipients = [i for i in range(len(votes)) if i != donor]
    receiver = int(rng.choice(recipients))
    count = int(rng.integers(1, min(5, revised[donor]) + 1))
    revised[donor] -= count
    revised[receiver] += count
    return tuple(revised)


def make_observations(config: ScenarioConfig, truth: list[TruthRecord], streams: dict) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    if config.raw["schema_version"] in ("0.4", "0.5", "0.6"):
        from .shared_documentary_origins import make_shared_origin_observations
        return make_shared_origin_observations(config, truth, streams)
    rng_c = streams["contributors"]
    rng_e = streams["ordinary_errors"]
    rng_m = streams["manipulation"]
    rng_o = streams["origins"]
    rng_q = streams["evidence"]
    rng_p = streams["partial_reporting"]
    rng_d = streams["diverse_errors"]
    contrib_cfg = config.raw["contributors"]
    rep_cfg = config.raw["reporting"]
    candidates = config.candidates
    reports: list[dict] = []
    evidence: list[dict] = []
    labels: list[dict] = []
    latent_origin_groups: dict[str, list[list[str]]] = {}
    running_id = 0
    for rec in truth:
        low, high = contrib_cfg["per_station_range"]
        n = int(rng_c.integers(low, high + 1))
        station_groups: list[list[str]] = []
        for j in range(n):
            running_id += 1
            rid = f"R-{running_id:06d}"
            eid = f"E-{running_id:06d}"
            cid = f"C-{rec.station_id}-{j + 1:03d}"
            eligible = bool(rng_c.random() < contrib_cfg["fair_like_eligibility_probability"])
            manipulated = bool(rng_m.random() < rep_cfg["manipulated_report_probability"])
            ordinary_error_draw = bool(rng_e.random() < rep_cfg["ordinary_error_probability"])
            error_type = "NONE"
            requested_error_type = "NONE"
            claimed = rec.candidate_votes
            latent_totals = {
                "claimed_valid_votes": rec.valid_votes,
                "claimed_invalid_ballots": rec.invalid_ballots,
                "claimed_ballots_cast": rec.ballots_cast,
            }
            if manipulated:
                claimed = _manipulate(claimed, rng_m)
                error_type = "INTENTIONAL_VECTOR_REPLACEMENT"
            elif ordinary_error_draw:
                if config.raw["schema_version"] == "0.3":
                    claimed, latent_totals, error_type, requested_error_type = apply_ordinary_error(
                        claimed, latent_totals,
                        rep_cfg["ordinary_error_type_weights"], rng_d,
                    )
                else:
                    claimed, error_type = _ordinary_error(claimed, rng_e)
            # This origin relation is concealed until a disclosure event occurs.
            if station_groups and rng_o.random() < rep_cfg["shared_origin_probability"]:
                group_index = int(rng_o.integers(0, len(station_groups)))
            else:
                station_groups.append([])
                group_index = len(station_groups) - 1
            station_groups[group_index].append(rid)
            origin_id = f"ORIGIN-{rec.station_id}-{group_index + 1:03d}"
            capture = 10 + int(rng_c.integers(0, 9))
            submit = capture + int(rng_c.integers(0, 4))
            # Missingness is a distinct observation process: it never alters truth
            # or changes the latent manipulation/error-generating label.
            observed_votes = dict(zip(candidates, claimed))
            observed_totals = dict(latent_totals)
            if config.raw["schema_version"] in ("0.2", "0.3") and rng_p.random() < rep_cfg["partial_report_probability"]:
                candidate_missing = [
                    name for name in candidates if rng_p.random() < rep_cfg["candidate_omission_probability"]
                ]
                # At least one candidate count must remain observable in this version.
                if len(candidate_missing) == len(candidates):
                    candidate_missing.remove(str(rng_p.choice(candidates)))
                summary_missing = [
                    name for name in observed_totals if rng_p.random() < rep_cfg["summary_omission_probability"]
                ]
                if not candidate_missing and not summary_missing:
                    # A selected partial report must actually omit some information.
                    if rep_cfg["candidate_omission_probability"] > 0:
                        candidate_missing = [str(rng_p.choice(candidates))]
                    else:
                        summary_missing = [str(rng_p.choice(list(observed_totals)))]
                for name in candidate_missing:
                    del observed_votes[name]
                for name in summary_missing:
                    observed_totals[name] = None
            missing = missing_observation_fields(observed_votes, observed_totals, candidates)
            report = {
                "report_id": rid, "station_id": rec.station_id,
                "contest_id": rec.contest_id, "contributor_id": cid,
                "eligible_for_consensus": eligible,
                "claimed_candidate_votes": observed_votes,
                **observed_totals,
                "capture_minute": capture, "submission_minute": submit,
                "evidence_ids": [eid],
            }
            reports.append(report)
            evidence.append({
                "evidence_id": eid, "report_id": rid,
                "document_type": "SYNTHETIC_RESULTS_SHEET_SURROGATE",
                "legibility": round(float(rng_q.beta(5, 2)), 4),
                "completeness": round(float(rng_q.beta(6, 2)), 4),
            })
            label = {
                "report_id": rid, "station_id": rec.station_id,
                "is_manipulated": manipulated,
                "generation_mechanism": error_type,
                "true_origin_group": origin_id,
                # A partial vector is UNKNOWN unless some observed count contradicts truth.
                "matches_authentic_vector": candidate_vector_match(observed_votes, rec.candidate_votes, candidates),
            }
            if config.raw["schema_version"] in ("0.2", "0.3"):
                label["is_partial_observation"] = bool(missing)
                label["omitted_observation_fields"] = missing
            if config.raw["schema_version"] == "0.3":
                label["is_ordinary_error"] = bool(ordinary_error_draw and not manipulated)
                label["requested_error_mechanism"] = requested_error_type
                label["matches_authentic_report"] = complete_report_match(
                    observed_votes, observed_totals, rec.candidate_votes,
                    {
                        "claimed_valid_votes": rec.valid_votes,
                        "claimed_invalid_ballots": rec.invalid_ballots,
                        "claimed_ballots_cast": rec.ballots_cast,
                    }, candidates,
                )
            labels.append(label)
        latent_origin_groups[rec.station_id] = station_groups
    return reports, evidence, labels, latent_origin_groups
