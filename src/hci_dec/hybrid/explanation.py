"""Faithful, replay-verifiable explanations of the existing Chapter 7 operator.

This is a public-snapshot engineering certificate, not a finding of electoral
truth or an independently scored H4 explanation evaluation.
"""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import json
from typing import Any

from .contracts import HybridInput
from .consensus import ConsensusPolicy, ConditionalModelFamily, decide_hybrid_consensus
from .risk import INTEGRITY_VERSION, PATTERN_VERSION
from .evidence import EVIDENCE_RULE_VERSION

EXPLANATION_VERSION = "explanation-0.1"


def canonical_bytes(value: Any) -> bytes:
    """Version 0.1 canonical JSON: sorted keys, UTF-8, LF, finite numbers only."""
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def digest(value: Any) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _test(value: bool | None) -> str:
    return "UNAVAILABLE" if value is None else "TRUE" if value else "FALSE"


def _decision_trace(result: dict[str, Any], eligible: int, complete: int) -> dict[str, Any]:
    """Reconstruct the precedence and predicate results without selecting new votes.

    The operator is executed separately; contradictions between its decision and
    this reconstruction are errors. Conditional thresholds use the same documented
    numerical tolerance, including strict positivity of the robust margin.
    """
    p = result["decision_rule"]
    tol = result["numerical_tolerance"]
    hs = result["hypotheses"]
    mandatory = [c for c in result["conflicts"] if c["mandatory_review"]]
    review = bool(mandatory)
    _require(review == result["mandatory_review"], "Mandatory review trace mismatch")
    conditional = result["conditional_models"] is not None
    predicates = []
    accepted = []
    for h in hs:
        gates = h["gates"]
        sufficiency = ("FAIL" if "FAIL" in gates.values() else
                       "UNKNOWN" if "UNKNOWN" in gates.values() else "PASS")
        _require(sufficiency == h["sufficiency_status"], "Sufficiency trace mismatch")
        bound = h["posterior_bound"]
        margin = h["robust_margin"]
        _require((bound is not None) == conditional and (margin is not None) == conditional,
                 "Conditional quantities trace mismatch")
        lower_pass = None if bound is None else bound["lower"] >= p["minimum_lower_probability"] - tol
        margin_pass = None if margin is None else (margin > 0 and margin >=
                        p["minimum_robust_margin"] - min(tol, p["minimum_robust_margin"] / 2))
        accept = None if not conditional else sufficiency == "PASS" and lower_pass and margin_pass
        _require(accept is h["accepted"], "Acceptance predicate trace mismatch")
        if accept:
            accepted.append(h["hypothesis_id"])
        predicates.append({"hypothesis_id": h["hypothesis_id"], "feasibility": "PASS",
                           "gates": gates, "sufficiency_status": sufficiency,
                           "lower_probability_test": _test(lower_pass),
                           "robust_margin_test": _test(margin_pass), "accepted": accept})
    _require(len(accepted) <= 1 and result["acceptance_set"] == (accepted if conditional else None),
             "Acceptance set trace mismatch")
    scores = sorted((h for h in hs if h["descriptive_support_lower"] is not None),
                    key=lambda h: (-h["descriptive_support_lower"], h["hypothesis_id"]))
    best = scores[0]["descriptive_support_lower"] if scores else None
    second = scores[1]["descriptive_support_lower"] if len(scores) > 1 else None
    leader = (scores[0]["hypothesis_id"] if best is not None and best > tol and
              (second is None or best - second > tol) else None)
    _require(leader == result["descriptive_leader_id"], "Descriptive leader trace mismatch")
    conditions = [("REVIEW", review), ("VALIDATED", bool(accepted) if conditional else None),
                  ("PROVISIONAL", leader is not None), ("ABSTAIN", True)]
    path = []
    chosen = None
    for branch, condition in conditions:
        selected = chosen is None and condition is True
        path.append({"branch": branch, "condition": _test(condition),
                     "evaluation": "SKIPPED_BY_PRECEDENCE" if chosen else
                     "SELECTED" if selected else "NOT_SELECTED"})
        if selected:
            chosen = branch
    hid = accepted[0] if chosen == "VALIDATED" else leader if chosen == "PROVISIONAL" else None
    if chosen == "REVIEW":
        reason = "DOCUMENTED_SHARED_ORIGIN_CONFLICT"
    elif chosen == "VALIDATED":
        reason = "ROBUST_ACCEPTANCE_CONDITIONAL_ON_MODEL_FAMILY"
    elif chosen == "PROVISIONAL":
        reason = "ROBUST_ACCEPTANCE_NOT_MET" if conditional else "PROBABILISTIC_INFERENCE_UNAVAILABLE"
    else:
        reason = ("NO_ELIGIBLE_REPORTS" if not eligible else "NO_COMPLETE_ELIGIBLE_VECTOR" if not complete
                  else "NO_FEASIBLE_COMPLETE_VECTOR" if not hs else "NO_DEFENSIBLE_DESCRIPTIVE_LEADER")
    votes = next((h["candidate_votes"] for h in hs if h["hypothesis_id"] == hid), None)
    decision = result["decision"]
    _require((chosen, reason, votes) == (decision["status"], decision["reason"], decision["candidate_votes"])
             and chosen == result["decision_status"], "Decision precedence trace mismatch")
    return {"precedence": path, "hypothesis_predicates": predicates,
            "mandatory_review_conflicts": mandatory,
            "descriptive_ranking": {"best_lower_support": best, "second_lower_support": second,
                                    "unique_positive_leader_id": leader},
            "acceptance_set": result["acceptance_set"], "selected_hypothesis_id": hid,
            "status": chosen, "reason": reason, "candidate_votes": votes,
            "selection_semantics": "CONDITIONAL_VALIDATION" if chosen == "VALIDATED" else
                                   "NONVALIDATED_HYPOTHESIS" if chosen == "PROVISIONAL" else "NO_SELECTION"}


def _summary(trace: dict[str, Any], conditional: bool) -> str:
    status, reason = trace["status"], trace["reason"]
    if status == "REVIEW":
        pairs = "; ".join(" / ".join(c["report_ids"]) + " (" + ", ".join(c["candidate_ids"]) + ")"
                          for c in trace["mandatory_review_conflicts"])
        text = f"Review is required under the development policy: {pairs}. No electoral vector is selected."
    elif status == "VALIDATED":
        text = f"{trace['selected_hypothesis_id']} satisfies the conditional acceptance rule; this is not electoral certification."
    elif status == "PROVISIONAL":
        text = f"{trace['selected_hypothesis_id']} is the unique positive lower-support leader, retained as a nonvalidated hypothesis ({reason})."
    else:
        text = f"The operator abstains ({reason}); no electoral vector is selected."
    return text + (" Probability inference is conditional on the supplied model family, not calibrated."
                   if conditional else " Qualified hypothesis probabilities are unavailable; automatic validation is not enabled.")


def explain_hybrid_snapshot(state: HybridInput, *, policy: ConsensusPolicy | None = None,
                            family: ConditionalModelFamily | None = None) -> dict[str, Any]:
    """Execute, explain and bind the complete consensus record to one snapshot."""
    result = decide_hybrid_consensus(state, policy=policy, family=family)
    ctx = state.observable
    complete = sum(r.eligible_for_consensus and len(r.candidate_votes) == len(ctx.candidates) for r in ctx.reports)
    eligible = sum(r.eligible_for_consensus for r in ctx.reports)
    trace = _decision_trace(result, eligible, complete)
    documentary = result["documentary_assessment"]
    screening = result["screening"]
    cert = result["decision"]["explanation"]
    _require(all(x["snapshot_sha256"] == state.snapshot_sha256 for x in (documentary, screening, cert)),
             "Stage snapshot mismatch")
    _require(documentary["model_version"] == documentary["quality_rule"]["rule_version"] == EVIDENCE_RULE_VERSION,
             "Documentary version mismatch")
    # Hash individual normalized observations to distinguish a corrected report
    # from a newly visible report without displaying contributor identifiers.
    observation_manifest = {
        "event_prefix_ids": list(ctx.event_prefix_ids),
        "report_sha256": {r.report_id: digest(asdict(r)) for r in sorted(ctx.reports, key=lambda r: r.report_id)},
        "evidence_sha256": {e.evidence_id: digest(asdict(e)) for e in sorted(ctx.evidence, key=lambda e: e.evidence_id)},
        "disclosed_origin_pairs": cert["disclosed_origin_pairs"],
    }
    versions = {"input_contract": state.contract_version, "observable_contract": ctx.contract_version,
                "contest_rule_set": "single_choice", "INTEGRITY": INTEGRITY_VERSION,
                "PATTERNS": PATTERN_VERSION, "EVIDENCE": documentary["model_version"],
                "PROVENANCE": documentary["provenance_assessment"]["rule_version"],
                "RISK_SCREENING": screening["model_version"], "CONSENSUS": result["model_version"],
                "decision_rule": result["decision_rule"]["version"], "consensus_trace": cert["explanation_version"],
                "conditional_model_family": result["model_family_version"], "EXPLANATION": EXPLANATION_VERSION}
    payload = {"certificate_version": EXPLANATION_VERSION, "method_id": result["method_id"],
               "contest_id": ctx.contest_id, "station_id": ctx.station_id, "cutoff_minute": ctx.cutoff_minute,
               "snapshot_sha256": state.snapshot_sha256, "stage_id": "EXPLANATION",
               "executed_stages": [*result["executed_stages"], "EXPLANATION"],
               "versions": versions, "observation_manifest": observation_manifest,
               "context": {"candidate_ids": list(ctx.candidates), "registered_voters": ctx.registered_voters,
                           "complete_eligible_reports": complete, "eligible_reports": eligible},
               "decision_trace": trace, "human_readable_summary": _summary(trace, family is not None),
               "consensus_sha256": digest(result), "consensus": result,
               "verification_scope": "DETERMINISTIC_PUBLIC_REPLAY_AND_DECISION_PATH_CHECK_NOT_H4_VALIDATION"}
    # Normalize tuples for identical Python/JSON and round-trip comparisons.
    normalized = json.loads(canonical_bytes(payload))
    return {**normalized, "certificate_sha256": digest(normalized)}


def verify_explanation(state: HybridInput, certificate: dict[str, Any], *, policy: ConsensusPolicy | None = None,
                       family: ConditionalModelFamily | None = None) -> None:
    """Recompute from the authorized input, rejecting changed or omitted fields.

    A matching self-hash alone is insufficient; callers must supply the original
    policy and family for conditional API certificates.
    """
    expected = explain_hybrid_snapshot(state, policy=policy, family=family)
    _require(canonical_bytes(certificate) == canonical_bytes(expected), "Explanation replay mismatch")
