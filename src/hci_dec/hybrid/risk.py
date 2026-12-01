"""Step 3.3: deterministic integrity/anomaly screening and UNCALIBRATED risk.

This module never imports restricted evaluators or uses simulated manipulation labels.
A descriptive score is NOT P(manipulation | observation) and cannot by itself
establish intent, reported-vector authenticity or a consensus decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections import defaultdict
from statistics import median
from typing import Any
import math

from .contracts import (
    AnomalyAssessment, CheckStatus, HybridInput, IntegrityFinding,
    ReportRiskEstimate,
)
from .evidence import EvidenceProvenanceResult, assess_evidence_and_provenance

INTEGRITY_VERSION = "integrity-0.1"
PATTERN_VERSION = "patterns-0.1"
RISK_VERSION = "risk-screen-0.1"
SCORE_KIND = "UNCALIBRATED_SCORE"


@dataclass(frozen=True)
class ScreeningRule:
    """Fixed *illustrative* screening coefficients, not optimized risk weights.

    Weights are normalized over AVAILABLE detector families only. Absent
    documentary information cannot be silently converted into zero risk.
    """

    integrity_weight: float = 0.40
    pattern_weight: float = 0.35
    documentary_weight: float = 0.25
    candidate_disagreement_scale: float = 5.0
    version: str = RISK_VERSION

    def __post_init__(self) -> None:
        for name in ("integrity_weight", "pattern_weight", "documentary_weight"):
            value = getattr(self, name)
            if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a nonnegative finite number")
        if self.integrity_weight + self.pattern_weight + self.documentary_weight <= 0:
            raise ValueError("At least one screening weight must be positive")
        value = self.candidate_disagreement_scale
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError("candidate_disagreement_scale must be positive and finite")
        if self.version != RISK_VERSION:
            raise ValueError("Unsupported screening rule version")

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_version": self.version,
            "integrity_weight": self.integrity_weight,
            "pattern_weight": self.pattern_weight,
            "documentary_weight": self.documentary_weight,
            "candidate_disagreement_scale": self.candidate_disagreement_scale,
            "weights_semantics": "ILLUSTRATIVE_NOT_TRAINED_OR_CALIBRATED",
        }


@dataclass(frozen=True)
class FeatureValue:
    feature_id: str
    value: float | None
    source_report_ids: tuple[str, ...]
    source_evidence_ids: tuple[str, ...]
    source_disclosed_pairs: tuple[tuple[str, str], ...]
    interpretation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature_id": self.feature_id,
            "value": self.value,
            "source_report_ids": list(self.source_report_ids),
            "source_evidence_ids": list(self.source_evidence_ids),
            "source_disclosed_pairs": [list(p) for p in self.source_disclosed_pairs],
            "interpretation": self.interpretation,
        }


@dataclass(frozen=True)
class RiskScreeningReport:
    report_id: str
    integrity_findings: tuple[IntegrityFinding, ...]
    features: tuple[FeatureValue, ...]
    anomaly_assessment: AnomalyAssessment
    risk_estimate: ReportRiskEstimate
    active_detector_families: tuple[str, ...]
    unavailable_detector_families: tuple[str, ...]
    normalized_active_weights: tuple[tuple[str, float], ...]
    observed_component_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "integrity_findings": [
                {"subject_id": x.subject_id, "check_id": x.check_id,
                 "status": x.status.value, "rule_version": x.rule_version}
                for x in self.integrity_findings
            ],
            "features": [x.to_dict() for x in self.features],
            "anomaly_assessment": {
                "report_id": self.anomaly_assessment.report_id,
                "bounded_score": self.anomaly_assessment.bounded_score,
                "detector_version": self.anomaly_assessment.detector_version,
                "score_semantics": "DESCRIPTIVE_ANOMALY_NOT_PROBABILITY",
            },
            "risk_estimate": {
                "report_id": self.risk_estimate.report_id,
                "value": self.risk_estimate.value,
                "kind": self.risk_estimate.kind,
                "model_version": self.risk_estimate.model_version,
                "calibration_id": self.risk_estimate.calibration_id,
            },
            "active_detector_families": list(self.active_detector_families),
            "unavailable_detector_families": list(self.unavailable_detector_families),
            "normalized_active_weights": dict(self.normalized_active_weights),
            "observed_component_id": self.observed_component_id,
        }


@dataclass(frozen=True)
class RiskScreeningResult:
    state: HybridInput
    rule: ScreeningRule
    reports: tuple[RiskScreeningReport, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.state.to_summary(),
            "model_version": self.rule.version,
            "stage_id": "RISK_SCREENING",
            "executed_stages": ["INTEGRITY", "PATTERNS", "EVIDENCE", "RISK_SCREENING"],
            "execution_status": "DESCRIPTIVE_UNCALIBRATED_SCREENING_ONLY",
            "assessment_status": "EXECUTED",
            "decision_status": "NOT_EXECUTED",
            "calibration_status": "NOT_PERFORMED",
            "probabilistic_risk_inference_status": "NOT_EXECUTED",
            "report_manipulation_probabilities": None,
            "vector_authenticity_probabilities": None,
            "screening_rule": self.rule.to_dict(),
            "scientific_scope": (
                "Uncalibrated report-level screening, not a manipulation probability, "
                "intent finding or station-wide authenticity posterior"
            ),
            "reports": [x.to_dict() for x in self.reports],
        }


def _check(report_id: str, name: str, result: bool | None) -> IntegrityFinding:
    status = CheckStatus.UNKNOWN if result is None else (CheckStatus.PASS if result else CheckStatus.FAIL)
    return IntegrityFinding(report_id, name, status, INTEGRITY_VERSION)


def check_report_integrity(report: Any, *, candidates: tuple[str, ...], registered: int) -> tuple[IntegrityFinding, ...]:
    """Three-valued arithmetic checks using only current *reported* figures.

    The normalized public contract validates nonnegative integer fields. A
    partial vector is not treated as a complete known total.
    """
    votes = dict(report.candidate_votes)
    total = sum(votes.values())
    complete = len(votes) == len(candidates)
    valid = report.claimed_valid_votes
    invalid = report.claimed_invalid_ballots
    cast = report.claimed_ballots_cast
    return (
        _check(report.report_id, "REPORTED_CANDIDATE_SUM_BOUND", total <= registered),
        _check(report.report_id, "CANDIDATE_VALID_VOTES_CONSISTENCY",
               None if valid is None and not complete else
               (total <= valid if not complete and valid is not None else
                total == valid if complete and valid is not None else None)),
        _check(report.report_id, "VALID_INVALID_BALLOT_SUM",
               None if valid is None or invalid is None or cast is None else valid + invalid == cast),
        _check(report.report_id, "CLAIMED_TOTAL_REGISTERED_BOUND",
               None if cast is None else cast <= registered),
        _check(report.report_id, "CLAIMED_VALID_INVALID_REGISTERED_BOUND",
               None if valid is None or invalid is None else valid + invalid <= registered),
    )


def _component_references(state: HybridInput, ev: EvidenceProvenanceResult):
    """One representative per internally consistent, observable component.

    No component is certified independent. A target's OWN component is always
    excluded, making repeat copying inside a disclosed component non-amplifying.
    """
    by_id = {r.report_id: r for r in state.observable.reports}
    components = ev.provenance.components
    component_for = {rid: c.component_id for c in components for rid in c.report_ids}
    reference = {
        c.component_id: c.compatible_complete_vector
        for c in components
        if c.classification == "CONSISTENT_COMPLETE_VECTOR" and c.compatible_complete_vector is not None
    }
    if set(component_for) != set(by_id):
        raise ValueError("Provenance coverage does not match public reports")
    return component_for, reference


def screen_report_risk(
    state: HybridInput, *, rule: ScreeningRule | None = None,
    evidence: EvidenceProvenanceResult | None = None,
) -> RiskScreeningResult:
    """Return a traceable UNCALIBRATED_SCORE for each currently visible report."""
    if type(state) is not HybridInput:
        raise TypeError("Risk screening requires the validated observable-only HybridInput")
    rule = ScreeningRule() if rule is None else rule
    if type(rule) is not ScreeningRule:
        raise TypeError("Screening rule must be ScreeningRule")
    evidence = assess_evidence_and_provenance(state) if evidence is None else evidence
    if type(evidence) is not EvidenceProvenanceResult or evidence.state != state:
        raise ValueError("Evidence assessment must belong to the same authorized snapshot and model")

    ctx = state.observable
    summary_by_id = {r.report_id: r for r in evidence.report_assessments}
    component_for, references = _component_references(state, evidence)
    output: list[RiskScreeningReport] = []

    for report in sorted(ctx.reports, key=lambda r: r.report_id):
        rid = report.report_id
        info = summary_by_id[rid]
        checks = check_report_integrity(report, candidates=ctx.candidates, registered=ctx.registered_voters)
        known = [c for c in checks if c.status is not CheckStatus.UNKNOWN]
        violation_rate = (sum(c.status is CheckStatus.FAIL for c in known) / len(known)
                          if known else None)
        missing_fraction = 1.0 - info.candidate_field_completeness
        own_component = component_for[rid]
        other = [(cid, v) for cid, v in sorted(references.items()) if cid != own_component]
        # A single different component is inadequate as a population reference.
        # The median is descriptive, not an inferred authentic station result.
        if len(other) >= 2 and report.candidate_votes:
            other_vectors = [dict(v) for _, v in other]
            discrepancy = sum(
                abs(score - median(vec[candidate] for vec in other_vectors))
                for candidate, score in report.candidate_votes
            ) / max(1, ctx.registered_voters)
            disagreement = min(1.0, rule.candidate_disagreement_scale * discrepancy)
            reference_ids = tuple(cid for cid, _ in other)
            observed_pairs = tuple(sorted({p for comp in evidence.provenance.components
                                           for p in comp.disclosed_pairs
                                           if comp.component_id in reference_ids or comp.component_id == own_component}))
        else:
            disagreement, reference_ids, observed_pairs = None, (), ()
        # Missing evidence is unknown, not zero quality. Only fully delivered
        # evidence permits a documentary deficit computation.
        quality = info.complete_evidence_fuzzy_minimum
        documentary_deficit = 1.0 - quality if quality is not None else None
        features = (
            FeatureValue("integrity_violation_fraction", violation_rate, (rid,), (), (),
                         "Arithmetic violations among observable, decidable checks; intent unknown"),
            FeatureValue("candidate_missing_fraction", missing_fraction, (rid,), (), (),
                         "Field missingness, not a manipulation indicator by itself"),
            FeatureValue("cross_component_disagreement", disagreement,
                         tuple(sorted({rid} | {r for cid, _ in other for comp in evidence.provenance.components
                                            if comp.component_id == cid for r in comp.eligible_report_ids})),
                         (), observed_pairs,
                         "Deviation from other disclosed components; no independence or truth claim"),
            FeatureValue("documentary_quality_deficit", documentary_deficit, (rid,), info.visible_evidence_ids,
                         (), "Uncalibrated fuzzy-quality deficit; unknown when evidence pending"),
        )
        # Two family sub-scores: numerical integrity is not mixed with inferred
        # intent; pattern family treats incompleteness and relative disagreement
        # as one family to avoid counting missingness twice.
        pattern_values = [missing_fraction]
        if disagreement is not None:
            pattern_values.append(disagreement)
        pattern_score = sum(pattern_values) / len(pattern_values)
        families = {
            "INTEGRITY": (violation_rate, rule.integrity_weight),
            "PATTERNS": (pattern_score, rule.pattern_weight),
            "DOCUMENTARY": (documentary_deficit, rule.documentary_weight),
        }
        active = {k: (v, w) for k, (v, w) in families.items() if v is not None and w > 0}
        denom = sum(weight for _, weight in active.values())
        if not denom:
            # The mandatory PATTERNS/missingness detector is available for
            # every report, but callers may suppress all positive weights except
            # documentary with no available evidence. Reject, don't emit 0.
            raise ValueError("No available positively weighted screening detector")
        score = sum(value * weight for value, weight in active.values()) / denom
        weights = tuple((name, weight / denom) for name, (_, weight) in sorted(active.items()))
        output.append(RiskScreeningReport(
            report_id=rid, integrity_findings=checks, features=features,
            anomaly_assessment=AnomalyAssessment(rid, pattern_score, PATTERN_VERSION),
            risk_estimate=ReportRiskEstimate(rid, score, SCORE_KIND, rule.version),
            active_detector_families=tuple(sorted(active)),
            unavailable_detector_families=tuple(sorted(set(families) - set(active))),
            normalized_active_weights=weights,
            observed_component_id=own_component,
        ))
    return RiskScreeningResult(state, rule, tuple(output))
