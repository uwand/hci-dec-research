"""HCI-DEC Step 3.1: typed, observable-only architecture contracts.

These classes establish interfaces, NOT trained predictors or a working
intelligent-consensus operator. Inference truth and hidden labels are absent.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from hashlib import sha256
import json
import math
import re
from typing import Any, Protocol

from hci_dec.consensus.contracts import ConsensusContext

HYBRID_CONTRACT_VERSION = "0.1"
HYBRID_METHOD_ID = "HCI-DEC"
MODEL_VERSION = "architecture-0.1"
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")


def _id(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")


def _version(value: str, name: str) -> None:
    if not isinstance(value, str) or not _VERSION_RE.fullmatch(value):
        raise ValueError(f"{name} must be a safe, nonempty version identifier")


def _fraction(value: float, name: str) -> None:
    if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be a finite number in [0,1]")


def _unique_ids(values: tuple[str, ...], name: str) -> None:
    if not isinstance(values, tuple) or len(values) != len(set(values)):
        raise ValueError(f"{name} must be an immutable sequence of distinct IDs")
    for value in values:
        _id(value, name)


def _vector(value: tuple[tuple[str, int], ...], candidates: tuple[str, ...], registered: int) -> None:
    if (not isinstance(value, tuple) or len(value) != len(candidates)
        or tuple(k for k, _ in value) != candidates):
        raise ValueError("Decision vector must include all candidates in canonical order")
    if any(type(count) is not int or count < 0 for _, count in value):
        raise ValueError("Decision vector counts must be nonnegative integers")
    if sum(n for _, n in value) > registered:
        raise ValueError("Decision vector exceeds registered-voter constraint")


class DecisionStatus(str, Enum):
    VALIDATED = "VALIDATED"
    PROVISIONAL = "PROVISIONAL"
    ABSTAIN = "ABSTAIN"
    REVIEW = "REVIEW"


class CheckStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class StageSpec:
    stage_id: str
    responsibility: str
    input_types: tuple[str, ...]
    output_types: tuple[str, ...]
    thesis_section: str
    implemented: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Explicit component registry: the algorithms are not implemented in Step 3.1.
STAGES: tuple[StageSpec, ...] = (
    StageSpec("INTEGRITY", "Scope, missingness and electoral constraints", ("HybridInput",),
              ("IntegrityFinding",), "6.3"),
    StageSpec("PATTERNS", "Multi-detector pattern and anomaly assessment", ("HybridInput", "IntegrityFinding"),
              ("AnomalyAssessment",), "6.4"),
    StageSpec("EVIDENCE", "Document quality, source provenance and dependence", ("HybridInput",),
              ("EvidenceQuality", "ProvenanceAssessment"), "6.6-6.7"),
    StageSpec("RISK", "Report-level manipulation-risk inference", ("AnomalyAssessment", "EvidenceQuality"),
              ("ReportRiskEstimate",), "6.5"),
    StageSpec("UNCERTAINTY", "Qualified hypothesis uncertainty and sufficiency", ("HybridInput", "ReportRiskEstimate", "ProvenanceAssessment"),
              ("SupportBound", "SufficiencyAssessment"), "6.8"),
    StageSpec("CONSENSUS", "Whole-vector constrained consensus and abstention", ("HybridInput", "SupportBound", "SufficiencyAssessment"),
              ("HybridDecision",), "7.5-7.9"),
    StageSpec("EXPLANATION", "Traceable explanation and decision certificate", ("HybridDecision", "HybridInput"),
              ("ExplanationCertificate",), "5.8.4; 7.9.2"),
    StageSpec("ADAPTATION", "Guarded versioned updates using released training feedback", ("ReleasedTrainingLabel",),
              ("ModelUpdateCertificate",), "8.3-8.9"),
)


@dataclass(frozen=True)
class HybridInput:
    """Same authorized station/cutoff facts as B0--B3, without privileged data."""

    observable: ConsensusContext
    snapshot_sha256: str
    model_version: str = MODEL_VERSION
    contract_version: str = HYBRID_CONTRACT_VERSION

    def __post_init__(self) -> None:
        if type(self.observable) is not ConsensusContext:
            raise TypeError("HybridInput requires a baseline-validated ConsensusContext")
        _version(self.model_version, "model_version")
        if self.contract_version != HYBRID_CONTRACT_VERSION:
            raise ValueError("Unsupported hybrid contract version")
        if self.snapshot_sha256 != fingerprint(self.observable):
            raise ValueError("Observable context fingerprint mismatch")

    def to_summary(self) -> dict[str, Any]:
        context = self.observable
        return {
            "contract_version": self.contract_version,
            "method_id": HYBRID_METHOD_ID,
            "model_version": self.model_version,
            "contest_id": context.contest_id,
            "station_id": context.station_id,
            "cutoff_minute": context.cutoff_minute,
            "snapshot_sha256": self.snapshot_sha256,
            "observation_counts": {
                "reports": len(context.reports),
                "eligible_reports": sum(1 for r in context.reports if r.eligible_for_consensus),
                "evidence": len(context.evidence),
                "disclosed_origin_links": len(context.disclosed_provenance),
                "event_prefix": len(context.event_prefix_ids),
            },
        }


def fingerprint(context: ConsensusContext) -> str:
    if type(context) is not ConsensusContext:
        raise TypeError("Fingerprint requires ConsensusContext")
    payload = json.dumps(asdict(context), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256((payload + "\n").encode("utf-8")).hexdigest()


def build_hybrid_input(context: ConsensusContext, *, model_version: str = MODEL_VERSION) -> HybridInput:
    """Accept only the normalized public context already used by B0--B3."""
    return HybridInput(observable=context, snapshot_sha256=fingerprint(context), model_version=model_version)


@dataclass(frozen=True)
class IntegrityFinding:
    subject_id: str
    check_id: str
    status: CheckStatus
    rule_version: str

    def __post_init__(self) -> None:
        _id(self.subject_id, "subject_id")
        _id(self.check_id, "check_id")
        _version(self.rule_version, "rule_version")
        if type(self.status) is not CheckStatus:
            raise ValueError("Integrity status must be PASS, FAIL or UNKNOWN")


@dataclass(frozen=True)
class AnomalyAssessment:
    report_id: str
    bounded_score: float
    detector_version: str

    def __post_init__(self) -> None:
        _id(self.report_id, "report_id")
        _fraction(self.bounded_score, "bounded_score")
        _version(self.detector_version, "detector_version")
        # Bounded anomaly scores are explicitly NOT probabilities.


@dataclass(frozen=True)
class EvidenceQuality:
    evidence_id: str
    completeness: float | None
    legibility: float | None
    assessor_version: str

    def __post_init__(self) -> None:
        _id(self.evidence_id, "evidence_id")
        _version(self.assessor_version, "assessor_version")
        for name in ("completeness", "legibility"):
            value = getattr(self, name)
            if value is not None:
                _fraction(value, name)
        # None represents unknown, never a measured quality value of zero.


@dataclass(frozen=True)
class ReportRiskEstimate:
    report_id: str
    value: float
    kind: str  # UNCALIBRATED_SCORE or CALIBRATED_REPORT_MANIPULATION_PROBABILITY
    model_version: str
    calibration_id: str | None = None

    def __post_init__(self) -> None:
        _id(self.report_id, "report_id")
        _fraction(self.value, "risk estimate")
        _version(self.model_version, "model_version")
        if self.kind not in {"UNCALIBRATED_SCORE", "CALIBRATED_REPORT_MANIPULATION_PROBABILITY"}:
            raise ValueError("Risk estimate requires an explicit semantic kind")
        if self.kind == "CALIBRATED_REPORT_MANIPULATION_PROBABILITY":
            if self.calibration_id is None:
                raise ValueError("A calibrated probability requires a calibration identifier")
            _version(self.calibration_id, "calibration_id")
        elif self.calibration_id is not None:
            raise ValueError("Uncalibrated score cannot claim a calibration identifier")


@dataclass(frozen=True)
class SupportBound:
    """Hypothesis-level interval; distinct from report manipulation risk."""

    hypothesis_id: str
    lower: float
    upper: float
    uncertainty_model_version: str

    def __post_init__(self) -> None:
        _id(self.hypothesis_id, "hypothesis_id")
        _version(self.uncertainty_model_version, "uncertainty_model_version")
        _fraction(self.lower, "lower probability")
        _fraction(self.upper, "upper probability")
        if self.lower > self.upper:
            raise ValueError("Support bounds must be ordered")
        # Model-level coherence of an entire interval family is assessed in Step 3.4.


@dataclass(frozen=True)
class SufficiencyAssessment:
    status: CheckStatus
    rule_version: str
    blocking_reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.status) is not CheckStatus:
            raise ValueError("Sufficiency must be PASS, FAIL or UNKNOWN")
        _version(self.rule_version, "rule_version")
        _unique_ids(self.blocking_reasons, "blocking_reasons")
        if self.status is CheckStatus.PASS and self.blocking_reasons:
            raise ValueError("Sufficient evidence cannot have blocking reasons")


@dataclass(frozen=True)
class ExplanationCertificate:
    """Typed explanation trace, not a free-text claim of electoral truth."""

    explanation_version: str
    snapshot_sha256: str
    inference_rule_version: str
    model_version: str
    constraint_checks: tuple[IntegrityFinding, ...]
    report_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    disclosed_origin_pairs: tuple[tuple[str, str], ...]
    alternative_vectors: tuple[tuple[tuple[str, int], ...], ...]
    caveats: tuple[str, ...]
    event_prefix_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for label in ("explanation_version", "inference_rule_version", "model_version"):
            _version(getattr(self, label), label)
        _unique_ids(self.report_ids, "report_ids")
        _unique_ids(self.evidence_ids, "evidence_ids")
        _unique_ids(self.caveats, "caveats")
        _unique_ids(self.event_prefix_ids, "event_prefix_ids")
        if (not isinstance(self.disclosed_origin_pairs, tuple) or
            len(set(self.disclosed_origin_pairs)) != len(self.disclosed_origin_pairs)):
            raise ValueError("Disclosed-origin pairs must be unique")


@dataclass(frozen=True)
class HybridDecision:
    contest_id: str
    station_id: str
    cutoff_minute: int
    status: DecisionStatus
    reason: str
    candidate_votes: tuple[tuple[str, int], ...] | None
    sufficiency: SufficiencyAssessment
    explanation: ExplanationCertificate

    def __post_init__(self) -> None:
        _id(self.contest_id, "contest_id")
        _id(self.station_id, "station_id")
        _id(self.reason, "reason")
        if type(self.cutoff_minute) is not int or self.cutoff_minute < 0:
            raise ValueError("Decision cutoff must be a nonnegative integer")
        if type(self.status) is not DecisionStatus:
            raise ValueError("Unsupported hybrid decision status")
        if type(self.sufficiency) is not SufficiencyAssessment or type(self.explanation) is not ExplanationCertificate:
            raise TypeError("Hybrid decisions require typed sufficiency and explanation objects")
        if self.status in {DecisionStatus.VALIDATED, DecisionStatus.PROVISIONAL}:
            if self.candidate_votes is None:
                raise ValueError("Validated/provisional decisions require a full vector")
        elif self.candidate_votes is not None:
            raise ValueError("Abstention/review must not publish a selected result")
        if self.status is DecisionStatus.VALIDATED and self.sufficiency.status is not CheckStatus.PASS:
            raise ValueError("Validation requires a passing evidential sufficiency gate")

    def to_dict(self) -> dict[str, Any]:
        output = asdict(self)
        output["method_id"] = HYBRID_METHOD_ID
        output["contract_version"] = HYBRID_CONTRACT_VERSION
        output["status"] = self.status.value
        output["sufficiency"]["status"] = self.sufficiency.status.value
        for check in output["explanation"]["constraint_checks"]:
            check["status"] = check["status"].value
        output["candidate_votes"] = dict(self.candidate_votes) if self.candidate_votes is not None else None
        output["explanation"]["alternative_vectors"] = [dict(v) for v in self.explanation.alternative_vectors]
        return output


def validate_hybrid_decision(decision: HybridDecision, input_state: HybridInput) -> None:
    """Reject structurally invalid or untraceable decisions, without claiming correctness."""
    if type(decision) is not HybridDecision or type(input_state) is not HybridInput:
        raise TypeError("Hybrid decision validation requires typed contracts")
    context = input_state.observable
    if (decision.contest_id, decision.station_id, decision.cutoff_minute) != (
        context.contest_id, context.station_id, context.cutoff_minute
    ):
        raise ValueError("Decision scope or cutoff does not match its authorized input")
    cert = decision.explanation
    if cert.snapshot_sha256 != input_state.snapshot_sha256 or cert.model_version != input_state.model_version:
        raise ValueError("Explanation does not reference the original input/model version")
    report_ids = {r.report_id for r in context.reports}
    evidence_ids = {e.evidence_id for e in context.evidence}
    disclosed = {tuple(sorted((o.report_a, o.report_b))) for o in context.disclosed_provenance}
    if not set(cert.report_ids) <= report_ids or not set(cert.evidence_ids) <= evidence_ids:
        raise ValueError("Explanation references future or unknown observable inputs")
    if not set(cert.disclosed_origin_pairs) <= disclosed:
        raise ValueError("Explanation references undisclosed provenance")
    if not set(cert.event_prefix_ids) <= set(context.event_prefix_ids):
        raise ValueError("Explanation references future or unknown event-prefix IDs")
    if any(type(c) is not IntegrityFinding for c in cert.constraint_checks):
        raise ValueError("Explanation constraint checks must be typed")
    if decision.candidate_votes is not None:
        _vector(decision.candidate_votes, context.candidates, context.registered_voters)
    for alternative in cert.alternative_vectors:
        _vector(alternative, context.candidates, context.registered_voters)
    if decision.status is DecisionStatus.VALIDATED:
        if not any(c.check_id == "WHOLE_VECTOR_FEASIBILITY" and c.status is CheckStatus.PASS
                   for c in cert.constraint_checks):
            raise ValueError("Validation requires an explicit feasibility check")
        if any(c.status is CheckStatus.FAIL for c in cert.constraint_checks):
            raise ValueError("Validation cannot override failed hard constraint checks")


@dataclass(frozen=True)
class ReleasedTrainingLabel:
    """Future controlled-release payload; not admitted to HybridInput inference."""

    report_id: str
    label: str  # MANIPULATED or NOT_MANIPULATED
    release_minute: int
    training_cutoff_minute: int
    partition: str  # TRAIN or DEVELOPMENT
    release_id: str

    def __post_init__(self) -> None:
        _id(self.report_id, "report_id")
        _id(self.release_id, "release_id")
        if self.label not in {"MANIPULATED", "NOT_MANIPULATED"}:
            raise ValueError("Unsupported released report-level training label")
        if self.partition not in {"TRAIN", "DEVELOPMENT"}:
            raise ValueError("Evaluation/test labels must not enter training")
        if (type(self.release_minute) is not int or type(self.training_cutoff_minute) is not int
            or self.release_minute < 0 or self.training_cutoff_minute < self.release_minute):
            raise ValueError("Label is not released at the training cutoff")


class HybridStage(Protocol):
    """Type-level extension point; a stage may not read restricted stores."""

    def __call__(self, state: HybridInput) -> object: ...
