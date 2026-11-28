"""B0: simple plurality of complete, eligible candidate vote vectors.

No fixed threshold, learned model, documentary dependence adjustment or access
to true counts / hidden manipulation labels is used.
"""

from collections import defaultdict

from .contracts import CONTRACT_VERSION, ConsensusContext, ConsensusDecision

B0_VERSION = "1.0"


def _has_inconsistent_summary(report, vector: tuple[tuple[str, int], ...], registered: int) -> bool:
    """Diagnostic only: never substitute a missing value or alter a vote count."""
    valid = sum(value for _, value in vector)
    v = report.claimed_valid_votes
    i = report.claimed_invalid_ballots
    b = report.claimed_ballots_cast
    if v is not None and v != valid:
        return True
    if b is not None and (b < valid or b > registered):
        return True
    if i is not None and valid + i > registered:
        return True
    if i is not None and b is not None and b < i:
        return True
    if i is not None and b is not None and valid + i != b:
        return True
    return False


def decide_b0(context: ConsensusContext) -> ConsensusDecision:
    """Evaluate B0 against an immutable, observable station-contest context.

    All received eligible reports with every candidate score contribute one
    vote to their exact candidate-count vector. Missing candidate fields are
    never treated as zero; transport redelivery and later corrections are
    handled upstream by time-bounded replay. Ineligible and partial reports
    remain observable but do not participate in the plurality.

    Optional aggregate claims do not add inferred candidate votes. Their
    contradictions are reported as a diagnostic, not used as a tie-breaker.
    A unique leading candidate vector is only accepted if its sum does not
    exceed the public registered-voter count. This is a necessary feasibility
    check, not a certificate that unknown totals or document claims are true.
    """
    if not isinstance(context, ConsensusContext) or context.contract_version != CONTRACT_VERSION:
        raise ValueError("Unsupported or invalid consensus input contract")
    groups: dict[tuple[tuple[str, int], ...], list[str]] = defaultdict(list)
    eligible = partial = ineligible = inconsistent = 0
    for r in context.reports:
        if not r.eligible_for_consensus:
            ineligible += 1
            continue
        eligible += 1
        if len(r.candidate_votes) != len(context.candidates):
            partial += 1
            continue
        vector = r.candidate_votes
        groups[vector].append(r.report_id)
        if _has_inconsistent_summary(r, vector, context.registered_voters):
            inconsistent += 1
    complete = eligible - partial
    selected: tuple[tuple[str, int], ...] | None = None
    support: tuple[str, ...] = ()
    leading = 0
    ties = 0
    feasibility: bool | None = None
    if not groups:
        status, reason = "UNRESOLVED", "NO_COMPLETE_ELIGIBLE_VECTOR"
    else:
        leading = max(len(ids) for ids in groups.values())
        leaders = [v for v, ids in groups.items() if len(ids) == leading]
        ties = len(leaders)
        if len(leaders) > 1:
            status, reason = "UNRESOLVED", "TIED_PLURALITY"
        else:
            winner = leaders[0]
            support = tuple(sorted(groups[winner]))
            feasibility = sum(v for _, v in winner) <= context.registered_voters
            if feasibility:
                selected = winner
                status, reason = "VALIDATED", "UNIQUE_FEASIBLE_PLURALITY"
            else:
                status, reason = "UNRESOLVED", "INFEASIBLE_LEADING_VECTOR"
    return ConsensusDecision(
        contract_version=CONTRACT_VERSION,
        method_id="B0", method_version=B0_VERSION,
        contest_id=context.contest_id, station_id=context.station_id,
        cutoff_minute=context.cutoff_minute,
        status=status, reason=reason,
        selected_candidate_votes=selected, supporting_report_ids=support,
        eligible_received_reports=eligible,
        complete_eligible_reports=complete,
        partial_eligible_reports=partial,
        ineligible_received_reports=ineligible,
        distinct_complete_vectors=len(groups),
        leading_support=leading, leading_tie_count=ties,
        inconsistent_summary_reports=inconsistent,
        vector_feasible=feasibility,
        event_prefix_ids=context.event_prefix_ids,
    )
