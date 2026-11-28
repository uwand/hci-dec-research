"""B1: fixed 70% threshold applied separately to every candidate score.

The primary denominator is *all effective eligible reports received at the
specified event cutoff*, including reports omitting a candidate. A missing
score never contributes support to zero or any other score.

This is a Whitepaper-inspired independent research baseline, not the TFASOFT
production consensus implementation and not an authentication mechanism.
"""

from collections import Counter, defaultdict

from .checks import has_inconsistent_summary
from .contracts import (
    CONTRACT_VERSION, CandidateThresholdResult, ConsensusContext,
    ConsensusDecision,
)

B1_VERSION = "1.0"
B1_THRESHOLD_PERCENT = 70
B1_DENOMINATOR_POLICY = "ELIGIBLE_RECEIVED"


def _required_support(denominator: int) -> int:
    """Smallest integer numerator meeting 70%, without floating-point rounding."""
    return (B1_THRESHOLD_PERCENT * denominator + 99) // 100


def decide_b1(context: ConsensusContext) -> ConsensusDecision:
    """Apply the fixed candidate-level threshold to a time-visible context.

    A report contributes at most one reported count per candidate. Missing
    candidate entries remain unobserved but are retained in the denominator.
    Once every candidate passes, combine the accepted scores. The composition
    is never repaired or replaced if its sum exceeds registered voters.
    """
    if not isinstance(context, ConsensusContext) or context.contract_version != CONTRACT_VERSION:
        raise ValueError("Unsupported or invalid consensus input contract")

    eligible = [r for r in context.reports if r.eligible_for_consensus]
    denominator = len(eligible)
    ineligible = len(context.reports) - denominator
    complete = [r for r in eligible if len(r.candidate_votes) == len(context.candidates)]
    partial = denominator - len(complete)
    required = _required_support(denominator) if denominator else 0

    # These diagnostics have the same definitions as in B0, but do not affect
    # candidate-level selection or resolve candidate-level disputes.
    full_vectors: Counter[tuple[tuple[str, int], ...]] = Counter(r.candidate_votes for r in complete)
    vector_leading = max(full_vectors.values(), default=0)
    vector_ties = sum(count == vector_leading for count in full_vectors.values()) if full_vectors else 0
    inconsistent = sum(
        has_inconsistent_summary(r, r.candidate_votes, context.registered_voters)
        for r in complete
    )

    candidate_results: list[CandidateThresholdResult] = []
    accepted: list[tuple[str, int]] = []
    accepted_support_sets: list[set[str]] = []
    for candidate in context.candidates:
        ids_by_score: dict[int, list[str]] = defaultdict(list)
        for report in eligible:
            votes = dict(report.candidate_votes)
            if candidate in votes:
                ids_by_score[votes[candidate]].append(report.report_id)

        observed = sum(len(ids) for ids in ids_by_score.values())
        passing = [score for score, ids in ids_by_score.items() if len(ids) >= required] if denominator else []
        # At any threshold strictly above 50%, two distinct scores cannot
        # both pass. Keep a defensive check in case the contract is altered.
        if len(passing) > 1:
            raise ValueError("Non-unique candidate threshold result")
        score = passing[0] if passing else None
        supporters = tuple(sorted(ids_by_score[score])) if score is not None else ()
        if score is not None:
            accepted.append((candidate, score))
            accepted_support_sets.append(set(supporters))
        candidate_results.append(CandidateThresholdResult(
            candidate_id=candidate, accepted_score=score,
            supporting_report_ids=supporters, observed_reports=observed,
            missing_reports=denominator - observed,
            score_frequencies=tuple(
                (v, len(ids_by_score[v])) for v in sorted(ids_by_score)
            ),
        ))

    selected = None
    feasibility = None
    common_support = ()
    if denominator == 0:
        status, reason = "UNRESOLVED", "NO_ELIGIBLE_REPORTS"
    elif len(accepted) != len(context.candidates):
        status, reason = "UNRESOLVED", "CANDIDATE_THRESHOLD_NOT_MET"
    else:
        common_support = tuple(sorted(set.intersection(*accepted_support_sets)))
        feasibility = sum(value for _, value in accepted) <= context.registered_voters
        if feasibility:
            selected = tuple(accepted)
            status, reason = "VALIDATED", "ALL_CANDIDATES_AT_THRESHOLD"
        else:
            status, reason = "UNRESOLVED", "INFEASIBLE_COMPOSED_VECTOR"

    return ConsensusDecision(
        contract_version=CONTRACT_VERSION,
        method_id="B1", method_version=B1_VERSION,
        contest_id=context.contest_id, station_id=context.station_id,
        cutoff_minute=context.cutoff_minute,
        status=status, reason=reason,
        selected_candidate_votes=selected,
        supporting_report_ids=common_support,
        eligible_received_reports=denominator,
        complete_eligible_reports=len(complete),
        partial_eligible_reports=partial,
        ineligible_received_reports=ineligible,
        distinct_complete_vectors=len(full_vectors),
        leading_support=vector_leading,
        leading_tie_count=vector_ties,
        inconsistent_summary_reports=inconsistent,
        vector_feasible=feasibility,
        event_prefix_ids=context.event_prefix_ids,
        candidate_threshold_results=tuple(candidate_results),
        threshold_min_percent=B1_THRESHOLD_PERCENT,
        threshold_required_support=required,
        threshold_denominator_policy=B1_DENOMINATOR_POLICY,
    )
