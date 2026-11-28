"""B2: fixed 70% consensus on one *entire* candidate vote vector.

The denominator is every effective, eligible report received by the cutoff,
including partial reports. Only complete, exactly matching candidate vectors
can contribute support. Neither disclosed source dependence nor hidden truth
is consulted; a validated baseline decision is not an authenticity claim.
"""

from collections import defaultdict

from .checks import has_inconsistent_summary
from .contracts import CONTRACT_VERSION, ConsensusContext, ConsensusDecision

B2_VERSION = "1.0"
B2_THRESHOLD_PERCENT = 70
B2_DENOMINATOR_POLICY = "ELIGIBLE_RECEIVED"


def _required_support(denominator: int) -> int:
    """Inclusive threshold ceil(70 * denominator / 100), without floats."""
    return (B2_THRESHOLD_PERCENT * denominator + 99) // 100


def decide_b2(context: ConsensusContext) -> ConsensusDecision:
    """Compute time-bounded whole-vector agreement from public observations.

    Incomplete reports are not silently completed and remain in the eligible
    denominator. A unique leading vector must reach the 70% threshold and
    satisfy the public registered-voter feasibility check to be validated.
    Optional aggregate fields affect diagnostics only. No alternative vector
    is substituted if the threshold winner is arithmetically infeasible.
    """
    if not isinstance(context, ConsensusContext) or context.contract_version != CONTRACT_VERSION:
        raise ValueError("Unsupported or invalid consensus input contract")

    groups: dict[tuple[tuple[str, int], ...], list[str]] = defaultdict(list)
    eligible = partial = ineligible = inconsistent = 0
    for report in context.reports:
        if not report.eligible_for_consensus:
            ineligible += 1
            continue
        eligible += 1
        if len(report.candidate_votes) != len(context.candidates):
            partial += 1
            continue
        groups[report.candidate_votes].append(report.report_id)
        if has_inconsistent_summary(report, report.candidate_votes, context.registered_voters):
            inconsistent += 1

    required = _required_support(eligible) if eligible else 0
    leading = max((len(ids) for ids in groups.values()), default=0)
    leaders = [vector for vector, ids in groups.items() if len(ids) == leading] if groups else []
    ties = len(leaders)
    selected = None
    supporters: tuple[str, ...] = ()
    feasibility: bool | None = None

    if eligible == 0:
        status, reason = "UNRESOLVED", "NO_ELIGIBLE_REPORTS"
    elif not groups:
        status, reason = "UNRESOLVED", "NO_COMPLETE_ELIGIBLE_VECTOR"
    elif ties > 1:
        status, reason = "UNRESOLVED", "TIED_LEADING_VECTORS"
    else:
        leader = leaders[0]
        supporters = tuple(sorted(groups[leader]))
        if leading < required:
            status, reason = "UNRESOLVED", "WHOLE_VECTOR_THRESHOLD_NOT_MET"
        else:
            feasibility = sum(votes for _, votes in leader) <= context.registered_voters
            if feasibility:
                selected = leader
                status, reason = "VALIDATED", "WHOLE_VECTOR_AT_THRESHOLD"
            else:
                status, reason = "UNRESOLVED", "INFEASIBLE_THRESHOLD_VECTOR"

    return ConsensusDecision(
        contract_version=CONTRACT_VERSION,
        method_id="B2", method_version=B2_VERSION,
        contest_id=context.contest_id, station_id=context.station_id,
        cutoff_minute=context.cutoff_minute,
        status=status, reason=reason,
        selected_candidate_votes=selected, supporting_report_ids=supporters,
        eligible_received_reports=eligible,
        complete_eligible_reports=eligible - partial,
        partial_eligible_reports=partial,
        ineligible_received_reports=ineligible,
        distinct_complete_vectors=len(groups),
        leading_support=leading,
        leading_tie_count=ties,
        inconsistent_summary_reports=inconsistent,
        vector_feasible=feasibility,
        event_prefix_ids=context.event_prefix_ids,
        threshold_min_percent=B2_THRESHOLD_PERCENT,
        threshold_required_support=required,
        threshold_denominator_policy=B2_DENOMINATOR_POLICY,
    )
