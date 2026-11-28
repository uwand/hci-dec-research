"""Schema 0.5: station-level, deliberately coordinated false electoral claims.

Intentional coordination is a latent *generation mechanism*, not a diagnosis of
real-world fraud. Documentary source sharing and coordination group membership
are distinct: coordinating contributors may have different documentary origins.

The intervention is applied after ordinary report generation and before event
emission. No coordination metadata is inserted into observable event payloads.
"""

from collections import defaultdict
from math import ceil

import numpy as np

from .config import ScenarioConfig
from .models import TruthRecord
from .report_schema import candidate_vector_match, complete_report_match


def _feasible_false_target(
    authentic: tuple[int, ...], transfer_range: list[int], rng: np.random.Generator
) -> tuple[int, ...] | None:
    """Choose one feasible and necessarily different false vector, if possible.

    An equal-size transfer between two candidates conserves total valid votes.
    If the prescribed minimum transfer cannot be made, return None rather than
    fabricating votes or constructing an arithmetically impossible claim.
    """
    minimum, maximum = transfer_range
    donors = [i for i, n in enumerate(authentic) if n >= minimum]
    if not donors:
        return None
    donor = int(rng.choice(donors))
    receiver = int(rng.choice([i for i in range(len(authentic)) if i != donor]))
    amount = int(rng.integers(minimum, min(maximum, authentic[donor]) + 1))
    result = list(authentic)
    result[donor] -= amount
    result[receiver] += amount
    target = tuple(result)
    assert target != authentic and sum(target) == sum(authentic)
    assert all(x >= 0 for x in target)
    return target


def apply_coordinated_manipulations(
    config: ScenarioConfig,
    truth: list[TruthRecord],
    reports: list[dict],
    labels: list[dict],
    rng: np.random.Generator,
) -> tuple[list[dict], list[dict]]:
    """Overlay at most one coordinating group per station onto existing reports.

    Membership is sampled only among *eligible* contributors. The number
    selected is max(min_participants, ceil(fraction * eligible_count)), bounded
    by eligible_count. A station lacking enough eligible contributors or donor
    votes cannot host a coordinated intervention and is left unchanged.

    The same complete false target is used by every participant, while each
    report preserves its original omission mask, its contributor ID, its event
    timing and its documentary source membership. Deliberate falsification
    takes precedence over that participant's original individual error draw.
    """
    if config.raw["schema_version"] not in ("0.5", "0.6"):
        raise ValueError("Coordinated manipulation overlay requires schema_version 0.5 or 0.6")
    rep_cfg = config.raw["reporting"]
    candidates = config.candidates
    reports_by_station: dict[str, list[dict]] = defaultdict(list)
    label_by_id = {label["report_id"]: label for label in labels}
    for report in reports:
        reports_by_station[report["station_id"]].append(report)
    if len(label_by_id) != len(reports):
        raise ValueError("Every report must have one unique hidden label")

    # Always create the new v0.5 sealed fields, including in no-attack worlds.
    for label in labels:
        label["is_coordinated_manipulation"] = False
        label["coordination_group_id"] = None
        label["coordination_target_candidate_votes"] = None

    for record in truth:
        if rng.random() >= rep_cfg["coordinated_station_probability"]:
            continue
        eligible = [r for r in reports_by_station[record.station_id] if r["eligible_for_consensus"]]
        minimum = rep_cfg["coordinated_min_participants"]
        if len(eligible) < minimum:
            continue
        target = _feasible_false_target(
            record.candidate_votes, rep_cfg["coordinated_vote_transfer_range"], rng
        )
        if target is None:
            continue
        fraction = rep_cfg["coordinated_participant_fraction"]
        take = min(len(eligible), max(minimum, ceil(fraction * len(eligible))))
        indices = rng.choice(len(eligible), size=take, replace=False)
        group_id = f"COORD-{record.station_id}-001"
        target_votes = dict(zip(candidates, target))
        authentic_totals = {
            "claimed_valid_votes": record.valid_votes,
            "claimed_invalid_ballots": record.invalid_ballots,
            "claimed_ballots_cast": record.ballots_cast,
        }
        for index in indices:
            report = eligible[int(index)]
            label = label_by_id[report["report_id"]]
            # Retain the old observation mask: missing counts remain missing,
            # and explicit JSON null summaries remain null rather than zero.
            for candidate in tuple(report["claimed_candidate_votes"]):
                report["claimed_candidate_votes"][candidate] = target_votes[candidate]
            for name, authentic_value in authentic_totals.items():
                if report[name] is not None:
                    report[name] = authentic_value
            label["is_manipulated"] = True
            label["is_ordinary_error"] = False
            label["generation_mechanism"] = "COORDINATED_VECTOR_REPLACEMENT"
            label["requested_error_mechanism"] = "NONE"
            label["is_coordinated_manipulation"] = True
            label["coordination_group_id"] = group_id
            label["coordination_target_candidate_votes"] = dict(target_votes)
            observed_totals = {key: report[key] for key in authentic_totals}
            label["matches_authentic_vector"] = candidate_vector_match(
                report["claimed_candidate_votes"], record.candidate_votes, candidates
            )
            label["matches_authentic_report"] = complete_report_match(
                report["claimed_candidate_votes"], observed_totals,
                record.candidate_votes, authentic_totals, candidates,
            )
    return reports, labels
