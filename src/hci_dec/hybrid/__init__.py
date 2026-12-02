"""Versioned public-only contracts for the planned HCI-DEC hybrid prototype."""

from .contracts import (
    HYBRID_CONTRACT_VERSION, MODEL_VERSION, STAGES, DecisionStatus, CheckStatus,
    HybridInput, IntegrityFinding, AnomalyAssessment, EvidenceQuality,
    ReportRiskEstimate, SupportBound, SufficiencyAssessment,
    ExplanationCertificate, HybridDecision, ReleasedTrainingLabel,
    build_hybrid_input, fingerprint, validate_hybrid_decision,
)
from .runner import inspect_hybrid_snapshot
from .evidence import (
    EVIDENCE_RULE_VERSION, FuzzyQualityRule, EvidenceAssessment,
    ReportEvidenceAssessment, ProvenanceComponent, ProvenanceAssessment,
    EvidenceProvenanceResult, assess_evidence_and_provenance,
)
from .evidence_runner import inspect_evidence_snapshot
from .risk import (
    INTEGRITY_VERSION, PATTERN_VERSION, RISK_VERSION, SCORE_KIND,
    ScreeningRule, FeatureValue, RiskScreeningReport, RiskScreeningResult,
    check_report_integrity, screen_report_risk,
)
from .risk_runner import inspect_risk_snapshot

from .consensus import (ConsensusPolicy, ConditionalModel, ConditionalModelFamily,
                        decide_hybrid_consensus, robust_assessments, grounded_extension)
from .consensus_runner import inspect_consensus_snapshot

from .explanation import EXPLANATION_VERSION, explain_hybrid_snapshot, verify_explanation
from .audit import HISTORY_VERSION, inspect_explanation_snapshot, verify_explanation_file, create_history, append_history, verify_history

from .adaptation import (AdaptiveParameters, AdaptationPolicy, ParameterState, AdaptiveSession,
                         drift_statistic, classification_metrics, dominates, search)
from .adaptation_runner import run_adaptation, verify_adaptation, create_demo

from .integration import (compare_methods, compare_public_snapshot, run_integration, verify_integration, verify_integration_adaptation)

__all__ = [
    "compare_methods", "compare_public_snapshot", "run_integration", "verify_integration", "verify_integration_adaptation",
    "AdaptiveParameters", "AdaptationPolicy", "ParameterState", "AdaptiveSession",
    "drift_statistic", "classification_metrics", "dominates", "search",
    "run_adaptation", "verify_adaptation", "create_demo",
    "EXPLANATION_VERSION", "explain_hybrid_snapshot", "verify_explanation", "HISTORY_VERSION",
    "inspect_explanation_snapshot", "verify_explanation_file", "create_history", "append_history", "verify_history",
    "ConsensusPolicy", "ConditionalModel", "ConditionalModelFamily",
    "decide_hybrid_consensus", "robust_assessments", "grounded_extension", "inspect_consensus_snapshot",
    "HYBRID_CONTRACT_VERSION", "MODEL_VERSION", "STAGES", "DecisionStatus", "CheckStatus",
    "HybridInput", "IntegrityFinding", "AnomalyAssessment", "EvidenceQuality",
    "ReportRiskEstimate", "SupportBound", "SufficiencyAssessment", "ExplanationCertificate",
    "HybridDecision", "ReleasedTrainingLabel", "build_hybrid_input", "fingerprint",
    "validate_hybrid_decision", "inspect_hybrid_snapshot", "EVIDENCE_RULE_VERSION",
    "FuzzyQualityRule", "EvidenceAssessment", "ReportEvidenceAssessment",
    "ProvenanceComponent", "ProvenanceAssessment", "EvidenceProvenanceResult",
    "assess_evidence_and_provenance", "inspect_evidence_snapshot",
    "INTEGRITY_VERSION", "PATTERN_VERSION", "RISK_VERSION", "SCORE_KIND",
    "ScreeningRule", "FeatureValue", "RiskScreeningReport", "RiskScreeningResult",
    "check_report_integrity", "screen_report_risk", "inspect_risk_snapshot",
]
