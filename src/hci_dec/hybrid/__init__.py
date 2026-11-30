"""Versioned public-only contracts for the planned HCI-DEC hybrid prototype."""

from .contracts import (
    HYBRID_CONTRACT_VERSION, MODEL_VERSION, STAGES, DecisionStatus, CheckStatus,
    HybridInput, IntegrityFinding, AnomalyAssessment, EvidenceQuality,
    ReportRiskEstimate, SupportBound, SufficiencyAssessment,
    ExplanationCertificate, HybridDecision, ReleasedTrainingLabel,
    build_hybrid_input, fingerprint, validate_hybrid_decision,
)
from .runner import inspect_hybrid_snapshot

__all__ = [
    "HYBRID_CONTRACT_VERSION", "MODEL_VERSION", "STAGES", "DecisionStatus", "CheckStatus",
    "HybridInput", "IntegrityFinding", "AnomalyAssessment", "EvidenceQuality",
    "ReportRiskEstimate", "SupportBound", "SufficiencyAssessment", "ExplanationCertificate",
    "HybridDecision", "ReleasedTrainingLabel", "build_hybrid_input", "fingerprint",
    "validate_hybrid_decision", "inspect_hybrid_snapshot",
]
