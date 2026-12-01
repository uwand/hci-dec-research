"""Step 3.2: descriptive documentary quality and disclosed-provenance reasoning.

Only the immutable, time-visible HybridInput is accepted. Quality membership is
an *illustrative uncalibrated fuzzy grade*, never a probability of authenticity.
Unlinked origins are not assumed to be independent. No truth/label access exists.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from collections import defaultdict
import math
from typing import Any

from .contracts import EvidenceQuality, HybridInput

EVIDENCE_RULE_VERSION = "evidence-0.1"
PROVENANCE_RULE_VERSION = "disclosed-origin-0.1"
QUALITY_SEMANTICS = "ILLUSTRATIVE_UNCALIBRATED_TYPE1_MEMBERSHIP"
PROVENANCE_SCOPE = "DISCLOSED_LINKS_ONLY_INDEPENDENCE_UNKNOWN"


@dataclass(frozen=True)
class FuzzyQualityRule:
    """Prespecified illustrative shoulder memberships; not fitted/calibrated.

    Each input attribute x maps to 0 at/below low, 1 at/above high, and a
    linear ramp in between. The minimum t-norm combines the two dimensions.
    """

    low: float = 0.25
    high: float = 0.75
    version: str = EVIDENCE_RULE_VERSION

    def __post_init__(self) -> None:
        if (type(self.low) not in (int, float) or type(self.high) not in (int, float)
            or not math.isfinite(self.low) or not math.isfinite(self.high)
            or not 0 <= self.low < self.high <= 1):
            raise ValueError("Quality membership thresholds require 0 <= low < high <= 1")
        if self.version != EVIDENCE_RULE_VERSION:
            raise ValueError("Unsupported evidence rule version")

    def grade(self, value: float) -> float:
        if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError("Observed evidence feature must be a finite value in [0,1]")
        return min(1.0, max(0.0, (value - self.low) / (self.high - self.low)))

    def to_dict(self) -> dict[str, Any]:
        return {"rule_version": self.version, "low": self.low, "high": self.high,
                "membership": "LINEAR_RIGHT_SHOULDER", "conjunction": "MINIMUM_T_NORM",
                "semantics": QUALITY_SEMANTICS}


@dataclass(frozen=True)
class EvidenceAssessment:
    quality: EvidenceQuality
    legibility_membership: float | None
    completeness_membership: float | None
    conjunctive_membership: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.quality.evidence_id,
            "legibility": self.quality.legibility,
            "completeness": self.quality.completeness,
            "legibility_membership": self.legibility_membership,
            "completeness_membership": self.completeness_membership,
            "conjunctive_membership": self.conjunctive_membership,
            "assessor_version": self.quality.assessor_version,
        }


@dataclass(frozen=True)
class ReportEvidenceAssessment:
    report_id: str
    eligible_for_consensus: bool
    candidate_field_completeness: float
    omitted_candidates: tuple[str, ...]
    declared_evidence_ids: tuple[str, ...]
    visible_evidence_ids: tuple[str, ...]
    pending_evidence_ids: tuple[str, ...]
    linkage_status: str
    complete_evidence_fuzzy_minimum: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProvenanceComponent:
    component_id: str
    report_ids: tuple[str, ...]
    eligible_report_ids: tuple[str, ...]
    disclosed_pairs: tuple[tuple[str, str], ...]
    classification: str
    compatible_complete_vector: tuple[tuple[str, int], ...] | None

    def to_dict(self) -> dict[str, Any]:
        return {
            **{key: value for key, value in asdict(self).items() if key != "compatible_complete_vector"},
            "compatible_complete_vector": (
                dict(self.compatible_complete_vector)
                if self.compatible_complete_vector is not None else None
            ),
        }


@dataclass(frozen=True)
class ProvenanceAssessment:
    rule_version: str
    disclosed_pairs: tuple[tuple[str, str], ...]
    components: tuple[ProvenanceComponent, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_version": self.rule_version,
            "scope": PROVENANCE_SCOPE,
            "independence_caveat": "Absence of a disclosed link does not establish independence",
            "disclosed_pairs": [list(pair) for pair in self.disclosed_pairs],
            "observed_component_count": len(self.components),
            "linked_component_count": sum(len(c.report_ids) > 1 for c in self.components),
            "conflicting_component_count": sum(c.classification == "CONFLICTING_ELIGIBLE_CLAIMS"
                                               for c in self.components),
            "components": [c.to_dict() for c in self.components],
        }


@dataclass(frozen=True)
class EvidenceProvenanceResult:
    state: HybridInput
    quality_rule: FuzzyQualityRule
    evidence_assessments: tuple[EvidenceAssessment, ...]
    report_assessments: tuple[ReportEvidenceAssessment, ...]
    provenance: ProvenanceAssessment

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.state.to_summary(),
            "model_version": self.quality_rule.version,
            "stage_id": "EVIDENCE",
            "execution_status": "EVIDENCE_AND_PROVENANCE_ONLY",
            "assessment_status": "EXECUTED",
            "decision_status": "NOT_EXECUTED",
            "scientific_scope": "Descriptive quality and disclosed-dependence assessment; no trained risk or authenticity inference",
            "quality_rule": self.quality_rule.to_dict(),
            "evidence_assessments": [e.to_dict() for e in self.evidence_assessments],
            "report_assessments": [r.to_dict() for r in self.report_assessments],
            "provenance_assessment": self.provenance.to_dict(),
        }


def _disclosed_components(state: HybridInput) -> ProvenanceAssessment:
    """Time-visible undirected connected components, preserving ineligible bridges."""
    ctx = state.observable
    by_id = {r.report_id: r for r in ctx.reports}
    parent = {rid: rid for rid in by_id}

    def find(rid: str) -> str:
        while parent[rid] != rid:
            parent[rid] = parent[parent[rid]]
            rid = parent[rid]
        return rid

    def union(a: str, b: str) -> None:
        root_a, root_b = find(a), find(b)
        if root_a != root_b:
            parent[max(root_a, root_b)] = min(root_a, root_b)

    pairs: set[tuple[str, str]] = set()
    for rel in ctx.disclosed_provenance:
        if rel.relation != "SHARED_DOCUMENTARY_ORIGIN":
            raise ValueError("Unsupported disclosed provenance relation")
        if rel.report_a not in parent or rel.report_b not in parent or rel.report_a == rel.report_b:
            raise ValueError("Disclosed relation must connect two observed reports")
        pair = tuple(sorted((rel.report_a, rel.report_b)))
        if pair in pairs:
            raise ValueError("Duplicate disclosed origin edge")
        pairs.add(pair)
        union(*pair)

    grouped: dict[str, list[str]] = defaultdict(list)
    for rid in sorted(by_id):
        grouped[find(rid)].append(rid)

    components: list[ProvenanceComponent] = []
    for members in sorted(grouped.values(), key=lambda g: g[0]):
        eligible = [by_id[rid] for rid in members if by_id[rid].eligible_for_consensus]
        complete = [r for r in eligible if len(r.candidate_votes) == len(ctx.candidates)]
        fields: dict[str, int] = {}
        contradictory = False
        for report in eligible:
            for candidate, value in report.candidate_votes:
                if candidate in fields and fields[candidate] != value:
                    contradictory = True
                else:
                    fields[candidate] = value
        if not eligible:
            classification = "NO_ELIGIBLE_REPORTS"
            vector = None
        elif contradictory:
            classification = "CONFLICTING_ELIGIBLE_CLAIMS"
            vector = None
        elif not complete:
            classification = "PARTIAL_ONLY"
            vector = None
        else:
            classification = "CONSISTENT_COMPLETE_VECTOR"
            vector = complete[0].candidate_votes

        member_set = set(members)
        components.append(ProvenanceComponent(
            component_id=members[0],
            report_ids=tuple(members),
            eligible_report_ids=tuple(r.report_id for r in eligible),
            disclosed_pairs=tuple(sorted(p for p in pairs if set(p) <= member_set)),
            classification=classification,
            compatible_complete_vector=vector,
        ))
    return ProvenanceAssessment(PROVENANCE_RULE_VERSION, tuple(sorted(pairs)), tuple(components))


def assess_evidence_and_provenance(
    state: HybridInput, *, rule: FuzzyQualityRule | None = None,
) -> EvidenceProvenanceResult:
    """Compute a deterministic, public-only descriptive assessment.

    No individual evidential grade is a manipulation probability or a source
    reliability estimate. Grouping is only on *disclosed* edges, never similarity.
    """
    if type(state) is not HybridInput:
        raise TypeError("Evidence stage requires a validated HybridInput")
    rule = FuzzyQualityRule() if rule is None else rule
    if type(rule) is not FuzzyQualityRule:
        raise TypeError("Quality rule must be FuzzyQualityRule")
    context = state.observable
    evidence_by_id = {e.evidence_id: e for e in context.evidence}
    assessments: list[EvidenceAssessment] = []
    for e in sorted(context.evidence, key=lambda x: x.evidence_id):
        legibility = rule.grade(e.legibility)
        completeness = rule.grade(e.completeness)
        assessments.append(EvidenceAssessment(
            quality=EvidenceQuality(e.evidence_id, e.completeness, e.legibility, rule.version),
            legibility_membership=legibility,
            completeness_membership=completeness,
            conjunctive_membership=min(legibility, completeness),
        ))
    assessments_by_id = {a.quality.evidence_id: a for a in assessments}
    report_outputs: list[ReportEvidenceAssessment] = []
    for report in sorted(context.reports, key=lambda r: r.report_id):
        declared = tuple(sorted(report.evidence_ids))
        for eid in declared:
            if eid in evidence_by_id and evidence_by_id[eid].report_id != report.report_id:
                raise ValueError("Visible evidence is associated with a different report")
        visible = tuple(eid for eid in declared if eid in evidence_by_id)
        pending = tuple(eid for eid in declared if eid not in evidence_by_id)
        if not declared:
            linkage = "NO_EVIDENCE_DECLARED"
        elif not visible:
            linkage = "AWAITING_EVIDENCE"
        elif pending:
            linkage = "PARTIALLY_AVAILABLE"
        else:
            linkage = "ALL_DECLARED_AVAILABLE"
        combined = (min(assessments_by_id[eid].conjunctive_membership for eid in visible)
                    if declared and not pending else None)
        known = {candidate for candidate, _ in report.candidate_votes}
        omitted = tuple(candidate for candidate in context.candidates if candidate not in known)
        report_outputs.append(ReportEvidenceAssessment(
            report_id=report.report_id,
            eligible_for_consensus=report.eligible_for_consensus,
            candidate_field_completeness=len(known) / len(context.candidates),
            omitted_candidates=omitted,
            declared_evidence_ids=declared,
            visible_evidence_ids=visible,
            pending_evidence_ids=pending,
            linkage_status=linkage,
            complete_evidence_fuzzy_minimum=combined,
        ))
    return EvidenceProvenanceResult(
        state=state, quality_rule=rule,
        evidence_assessments=tuple(assessments),
        report_assessments=tuple(report_outputs),
        provenance=_disclosed_components(state),
    )
