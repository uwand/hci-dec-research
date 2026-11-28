"""B3: disclosed-origin-aware, nonhybrid whole-vector consensus.

B3 groups reports by the transitive closure of *publicly disclosed* shared
documentary-origin links. Every eligible-containing observed component counts
as one potential information-support unit in a fixed 70% component-level
threshold. A component supplies at most one unit for a complete candidate
vector, and only if every eligible report in that component is compatible with
that vector. Partial or internally conflicting components remain in the
denominator but supply no vector support. Hidden origins, manipulation labels,
authentic vote vectors and evidence-quality scores are never used.

Distinct observed components are not certified to be independent. The fixed
threshold and conservative conflict policy are explicit experimental design
choices, not a posterior authenticity probability.
"""

from collections import Counter, defaultdict

from .checks import has_inconsistent_summary
from .contracts import (
    CONTRACT_VERSION, ConsensusContext, ConsensusDecision,
    ObservedOriginComponent, ProvenanceConsensusResult,
)

B3_VERSION = "1.0"
B3_THRESHOLD_PERCENT = 70
B3_DENOMINATOR_POLICY = "ELIGIBLE_OBSERVED_ORIGIN_COMPONENTS"
B3_COMPONENT_POLICY = "DISCLOSED_SHARED_ORIGIN_TRANSITIVE_CLOSURE"


def _required_support(denominator: int) -> int:
    return (B3_THRESHOLD_PERCENT * denominator + 99) // 100


def _observed_components(context: ConsensusContext) -> tuple[ObservedOriginComponent, ...]:
    """Deterministic connected components over ALL observed report identifiers.

    Noneligible reports may supply a disclosed connection between eligible
    reports but never contribute scores or extra denominator units.
    """
    reports = {report.report_id: report for report in context.reports}
    parent = {rid: rid for rid in reports}

    def find(rid: str) -> str:
        while parent[rid] != rid:
            parent[rid] = parent[parent[rid]]
            rid = parent[rid]
        return rid

    def merge(a: str, b: str) -> None:
        a, b = find(a), find(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    for edge in context.disclosed_provenance:
        if edge.relation != "SHARED_DOCUMENTARY_ORIGIN":
            raise ValueError("Unsupported disclosed provenance relation")
        if edge.report_a not in parent or edge.report_b not in parent:
            raise ValueError("Disclosed provenance references an absent report")
        if edge.report_a == edge.report_b:
            raise ValueError("Self-linked provenance relation")
        merge(edge.report_a, edge.report_b)

    groups: dict[str, list[str]] = defaultdict(list)
    for rid in sorted(reports):
        groups[find(rid)].append(rid)

    output: list[ObservedOriginComponent] = []
    for group_ids in sorted(groups.values(), key=lambda ids: ids[0]):
        eligible = [reports[rid] for rid in group_ids if reports[rid].eligible_for_consensus]
        complete = [r for r in eligible if len(r.candidate_votes) == len(context.candidates)]
        seen_votes: dict[str, int] = {}
        conflicting = False
        for report in eligible:
            for candidate, score in report.candidate_votes:
                if candidate in seen_votes and seen_votes[candidate] != score:
                    conflicting = True
                else:
                    seen_votes[candidate] = score

        if not eligible:
            disposition = "NO_ELIGIBLE_REPORTS"
            vector = None
        elif conflicting:
            disposition = "CONFLICTING_ELIGIBLE_CLAIMS"
            vector = None
        elif not complete:
            disposition = "PARTIAL_ONLY"
            vector = None
        else:
            # The absence of conflicting candidate claims guarantees that all
            # complete eligible vectors in this observed component are equal.
            disposition = "SUPPORTS_COMPLETE_VECTOR"
            vector = complete[0].candidate_votes

        output.append(ObservedOriginComponent(
            component_id=group_ids[0],
            report_ids=tuple(group_ids),
            eligible_report_ids=tuple(sorted(r.report_id for r in eligible)),
            complete_eligible_report_ids=tuple(sorted(r.report_id for r in complete)),
            disposition=disposition,
            supported_candidate_votes=vector,
        ))
    return tuple(output)


def decide_b3(context: ConsensusContext) -> ConsensusDecision:
    """Select a unique feasible whole vector at 70% of observed eligible components.

    No learning, fuzzy inference, probabilistic weighting, latent-origin
    reconstruction or privileged labels are involved.
    """
    if not isinstance(context, ConsensusContext) or context.contract_version != CONTRACT_VERSION:
        raise ValueError("Unsupported or invalid consensus input contract")

    eligible_reports = [r for r in context.reports if r.eligible_for_consensus]
    eligible_count = len(eligible_reports)
    complete_reports = [r for r in eligible_reports if len(r.candidate_votes) == len(context.candidates)]
    raw_vectors = Counter(r.candidate_votes for r in complete_reports)
    inconsistent = sum(
        has_inconsistent_summary(r, r.candidate_votes, context.registered_voters)
        for r in complete_reports
    )

    components = _observed_components(context)
    considered = [c for c in components if c.eligible_report_ids]
    denominator = len(considered)
    required = _required_support(denominator) if denominator else 0
    supporting: dict[tuple[tuple[str, int], ...], list[ObservedOriginComponent]] = defaultdict(list)
    for c in considered:
        if c.supported_candidate_votes is not None:
            supporting[c.supported_candidate_votes].append(c)

    leading = max((len(groups) for groups in supporting.values()), default=0)
    leaders = [v for v, groups in supporting.items() if len(groups) == leading] if supporting else []
    ties = len(leaders)
    selected = None
    feasibility = None
    supporting_report_ids: tuple[str, ...] = ()
    supporting_component_ids: tuple[str, ...] = ()

    if eligible_count == 0:
        status, reason = "UNRESOLVED", "NO_ELIGIBLE_REPORTS"
    elif not complete_reports:
        status, reason = "UNRESOLVED", "NO_COMPLETE_ELIGIBLE_VECTOR"
    elif not supporting:
        status, reason = "UNRESOLVED", "NO_UNCONTESTED_COMPLETE_COMPONENT"
    elif ties > 1:
        status, reason = "UNRESOLVED", "TIED_LEADING_COMPONENT_VECTORS"
    else:
        leader = leaders[0]
        supporters = supporting[leader]
        supporting_component_ids = tuple(sorted(c.component_id for c in supporters))
        supporting_report_ids = tuple(sorted(
            rid for c in supporters for rid in c.complete_eligible_report_ids
        ))
        if leading < required:
            status, reason = "UNRESOLVED", "ORIGIN_COMPONENT_THRESHOLD_NOT_MET"
        else:
            feasibility = sum(votes for _, votes in leader) <= context.registered_voters
            if feasibility:
                selected = leader
                status, reason = "VALIDATED", "ORIGIN_COMPONENTS_AT_THRESHOLD"
            else:
                status, reason = "UNRESOLVED", "INFEASIBLE_THRESHOLD_VECTOR"

    provenance = ProvenanceConsensusResult(
        component_policy=B3_COMPONENT_POLICY,
        disclosed_relation_count=len(context.disclosed_provenance),
        observed_component_count=len(components),
        eligible_component_count=denominator,
        linked_component_count=sum(len(c.report_ids) > 1 for c in components),
        unlinked_eligible_component_count=sum(len(c.report_ids) == 1 and bool(c.eligible_report_ids) for c in components),
        conflicting_component_count=sum(c.disposition == "CONFLICTING_ELIGIBLE_CLAIMS" for c in considered),
        partial_only_component_count=sum(c.disposition == "PARTIAL_ONLY" for c in considered),
        supporting_component_ids=supporting_component_ids,
        components=components,
    )

    return ConsensusDecision(
        contract_version=CONTRACT_VERSION, method_id="B3", method_version=B3_VERSION,
        contest_id=context.contest_id, station_id=context.station_id,
        cutoff_minute=context.cutoff_minute,
        status=status, reason=reason,
        selected_candidate_votes=selected,
        supporting_report_ids=supporting_report_ids,
        eligible_received_reports=eligible_count,
        complete_eligible_reports=len(complete_reports),
        partial_eligible_reports=eligible_count - len(complete_reports),
        ineligible_received_reports=len(context.reports) - eligible_count,
        distinct_complete_vectors=len(raw_vectors),
        leading_support=leading,
        leading_tie_count=ties,
        inconsistent_summary_reports=inconsistent,
        vector_feasible=feasibility,
        event_prefix_ids=context.event_prefix_ids,
        threshold_min_percent=B3_THRESHOLD_PERCENT,
        threshold_required_support=required,
        threshold_denominator_policy=B3_DENOMINATOR_POLICY,
        threshold_denominator_override=denominator,
        provenance_consensus=provenance,
    )
