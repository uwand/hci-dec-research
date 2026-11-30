"""Chapter 7: finite-model robust acceptance and observable-only decision support.

No fitted likelihood model is bundled. Explicitly supplied model assumptions
are conditional research inputs, not verified truth or calibrated forecasts.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from itertools import combinations
from math import fsum, log, exp
from typing import Any

from .contracts import (
    HybridInput, HybridDecision, DecisionStatus, CheckStatus, IntegrityFinding,
    ExplanationCertificate, SufficiencyAssessment, SupportBound,
    validate_hybrid_decision, build_hybrid_input, _fraction, _version, _vector,
)
from .evidence import assess_evidence_and_provenance
from .risk import RISK_VERSION, screen_report_risk

VERSION = "consensus-0.1"
OUTSIDE = "OUTSIDE"
TOL = 1e-12
Vector = tuple[tuple[str, int], ...]
Partition = tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class ConsensusPolicy:
    """Illustrative development policy; not a calibrated operating point."""
    minimum_lower_probability: float = .70
    minimum_robust_margin: float = .10
    minimum_documentary_grade: float = .50
    minimum_documented_groups: int = 2
    version: str = VERSION

    def __post_init__(self):
        for name in ("minimum_lower_probability", "minimum_robust_margin", "minimum_documentary_grade"):
            _fraction(getattr(self, name), name)
        if self.minimum_robust_margin <= 0:
            raise ValueError("Robust margin must be positive")
        if type(self.minimum_documented_groups) is not int or self.minimum_documented_groups < 1:
            raise ValueError("Positive integer documented-group requirement needed")
        if self.version != VERSION:
            raise ValueError("Unsupported decision policy version")


@dataclass(frozen=True)
class ConditionalModel:
    """One explicit joint likelihood/prior and origin scenario (7.8–7.10).

    Likelihoods are for the entire observed information, not products of
    uncalibrated per-report scores. OUTSIDE requires an explicit aggregate model.
    The caller is responsible for substantive justification and authorized data.
    """
    model_id: str
    origin_groups: Partition
    prior: tuple[tuple[str, float], ...]
    likelihood: tuple[tuple[str, float], ...]
    justification: str
    outside_definition: str


@dataclass(frozen=True)
class ConditionalModelFamily:
    version: str
    snapshot_sha256: str
    models: tuple[ConditionalModel, ...]


def _probability_map(values, ids, name):
    if (not isinstance(values, tuple) or len(values) != len(ids) or
            any(not isinstance(pair, tuple) or len(pair) != 2 or not isinstance(pair[0], str) for pair in values)):
        raise ValueError(f"{name} must cover the common augmented hypothesis space")
    result = dict(values)
    if set(result) != set(ids):
        raise ValueError(f"{name} must cover the common augmented hypothesis space")
    for value in result.values():
        _fraction(value, name)
    return result


def _partition(groups, observed):
    if not isinstance(groups, tuple) or any(not isinstance(g, tuple) or not g for g in groups):
        raise ValueError("Nonempty immutable origin groups required")
    flat = [r for g in groups for r in g]
    eligible = {r for g in observed for r in g}
    if len(flat) != len(set(flat)) or set(flat) != eligible:
        raise ValueError("Origin scenario must partition exactly the eligible reports")
    if any(not any(set(g) <= set(h) for h in groups) for g in observed):
        raise ValueError("Origin scenario may not split a disclosed-origin component")
    return tuple(sorted(tuple(sorted(g)) for g in groups))


def _posteriors(family, state, ids, observed):
    if type(family) is not ConditionalModelFamily or family.snapshot_sha256 != state.snapshot_sha256:
        raise ValueError("Model family must be typed and bound to the current snapshot")
    _version(family.version, "model family version")
    if not isinstance(family.models, tuple) or not family.models:
        raise ValueError("A nonempty immutable model family is required")
    result = []
    seen = set()
    for model in family.models:
        if type(model) is not ConditionalModel:
            raise TypeError("Expected ConditionalModel")
        _version(model.model_id, "conditional model id")
        if model.model_id in seen:
            raise ValueError("Duplicate model identifier")
        seen.add(model.model_id)
        if any(not isinstance(s, str) or not s.strip() for s in (model.justification, model.outside_definition)):
            raise ValueError("Explicit model and outside-state justification required")
        groups = _partition(model.origin_groups, observed)
        prior = _probability_map(model.prior, ids, "prior")
        likelihood = _probability_map(model.likelihood, ids, "likelihood")
        if abs(fsum(prior.values()) - 1) > TOL:
            raise ValueError("Prior must sum to one")
        # Log-space normalization avoids underflow in products of tiny values.
        logs = {h: log(prior[h]) + log(likelihood[h]) for h in ids if prior[h] > 0 and likelihood[h] > 0}
        if not logs:
            raise ValueError("Zero marginal likelihood")
        peak = max(logs.values())
        scaled = {h: exp(logs[h] - peak) if h in logs else 0.0 for h in ids}
        total = fsum(scaled.values())
        posterior = {h: scaled[h] / total for h in ids}
        result.append({"model_id": model.model_id, "origin_groups": groups, "prior": prior,
                       "likelihood": likelihood, "posterior": posterior,
                       "justification": model.justification, "outside_definition": model.outside_definition})
    return sorted(result, key=lambda m: m["model_id"])


def robust_assessments(posteriors: list[dict[str, float]], ids: tuple[str, ...], version: str):
    """Equations 7.15–7.16, with a common model for each margin comparison."""
    _version(version, "uncertainty model version")
    if not posteriors or len(ids) < 2 or len(set(ids)) != len(ids) or OUTSIDE not in ids:
        raise ValueError("Nonempty family over a common augmented space required")
    for p in posteriors:
        if set(p) != set(ids):
            raise ValueError("Posterior hypothesis space mismatch")
        for value in p.values():
            _fraction(value, "posterior")
        if abs(fsum(p.values()) - 1) > TOL:
            raise ValueError("Posterior must sum to one")
    return {
        h: (SupportBound(h, min(p[h] for p in posteriors), max(p[h] for p in posteriors), version),
            min(p[h] - max(p[z] for z in ids if z != h) for p in posteriors))
        for h in ids
    }


def _compatible(fields, target):
    return bool(fields) and all(target.get(k) == v for k, v in fields)


def _conflict(a, b):
    bd = dict(b)
    return any(k in bd and bd[k] != v for k, v in a)


def grounded_extension(nodes, attacks):
    """Finite grounded extension (7.13–7.14). Edges are (attacker, attacked)."""
    nodes = set(nodes)
    attackers = {n: set() for n in nodes}
    for a, b in attacks:
        if a not in nodes or b not in nodes:
            raise ValueError("Unknown argument in attack relation")
        attackers[b].add(a)
    accepted = set()
    while True:
        defended = {n for n in nodes if all(attackers[a] & accepted for a in attackers[n])}
        if defended == accepted:
            return tuple(sorted(accepted))
        accepted = defended


def _group_assessment(group, vector, reports, clean, documented, m):
    target = dict(vector)
    conflict = any(_conflict(reports[a].candidate_votes, reports[b].candidate_votes)
                   for a, b in combinations(group, 2))
    compatible = tuple(r for r in group if _compatible(reports[r].candidate_votes, target))
    opposing = tuple(r for r in group if reports[r].candidate_votes and r not in compatible)
    # A conflicted group is not positive corroboration, nor is an internally
    # consistent group whose partial or complete claims contradict the target.
    support = max((len(reports[r].candidate_votes) / m for r in compatible if r in clean), default=0.0)
    if conflict or opposing:
        support = 0.0
    documented_complete = any(r in documented and reports[r].candidate_votes == vector for r in group)
    return {"report_ids": group, "compatible_report_ids": compatible, "opposing_report_ids": opposing,
            "internally_conflicting": conflict, "weight": 1.0, "compatibility": support,
            "documented_complete_support": bool(documented_complete and not conflict and not opposing)}


def decide_hybrid_consensus(state: HybridInput, *, policy: ConsensusPolicy | None = None,
                            family: ConditionalModelFamily | None = None) -> dict[str, Any]:
    """Execute Chapter 7's decision operator on one authorized snapshot.

    The default observable-only path cannot validate; no justified likelihood
    family is bundled. A conditional family can exercise robust acceptance via
    the Python API, never by transforming the Step 3.3 screening score.
    """
    if type(state) is not HybridInput:
        raise TypeError("Consensus requires HybridInput")
    if state.model_version != VERSION:
        raise ValueError("Consensus requires its explicit model version")
    policy = ConsensusPolicy() if policy is None else policy
    if type(policy) is not ConsensusPolicy:
        raise TypeError("Consensus requires ConsensusPolicy")
    ctx = state.observable
    screening_state = build_hybrid_input(ctx, model_version=RISK_VERSION)
    evidence = assess_evidence_and_provenance(screening_state)
    risk = screen_report_risk(screening_state, evidence=evidence)
    reports = {r.report_id: r for r in ctx.reports if r.eligible_for_consensus}
    clean = {r.report_id for r in risk.reports if r.report_id in reports and
             not any(c.status is CheckStatus.FAIL for c in r.integrity_findings)}
    documented = {r.report_id for r in evidence.report_assessments if r.report_id in clean and
                  r.complete_evidence_fuzzy_minimum is not None and
                  r.complete_evidence_fuzzy_minimum >= policy.minimum_documentary_grade}
    observed = tuple(sorted(tuple(sorted(c.eligible_report_ids)) for c in evidence.provenance.components
                            if c.eligible_report_ids))
    complete = sorted({r.candidate_votes for r in reports.values() if len(r.candidate_votes) == len(ctx.candidates)})
    feasible, rejected = [], []
    for v in complete:
        try:
            _vector(v, ctx.candidates, ctx.registered_voters)
        except ValueError:
            rejected.append(v)
        else:
            feasible.append(v)
    hypotheses = {f"H-{i+1:04d}": v for i, v in enumerate(feasible)}
    ids = (*hypotheses, OUTSIDE)
    if family is not None and not hypotheses:
        raise ValueError("Conditional candidate inference requires a feasible numerical hypothesis")
    models = None if family is None else _posteriors(family, state, ids, observed)
    # Two explicitly illustrative sensitivity scenarios when no model family is
    # supplied. They are not an exhaustive bound over all possible partitions.
    scenarios = {"DISCLOSED_COMPONENTS": observed}
    if observed and len(observed) > 1:
        scenarios["ALL_ELIGIBLE_COMMON_ORIGIN"] = (tuple(sorted(reports)),)
    if models is not None:
        scenarios = {m["model_id"]: m["origin_groups"] for m in models}
    posterior_stats = None if models is None or not hypotheses else robust_assessments(
        [m["posterior"] for m in models], ids, family.version)
    # Claim arguments are separate from origin edges; attacks are symmetric
    # observed same-scope field contradictions. No attack asserts intent.
    arguments = tuple(sorted(r for r in reports if reports[r].candidate_votes))
    conflicts = []
    attacks = []
    group_for = {r: g for g in observed for r in g}
    for a, b in combinations(arguments, 2):
        av, bv = dict(reports[a].candidate_votes), dict(reports[b].candidate_votes)
        fields = sorted(k for k in av.keys() & bv.keys() if av[k] != bv[k])
        if not fields:
            continue
        attacks.extend(((a, b), (b, a)))
        linked = group_for[a] == group_for[b]
        actionable = linked and a in documented and b in documented
        conflicts.append({"report_ids": (a, b), "candidate_ids": fields,
                          "disclosed_common_origin": linked,
                          "evidence_ids": tuple(sorted(set(reports[a].evidence_ids + reports[b].evidence_ids) &
                                                       {e.evidence_id for e in ctx.evidence})),
                          "mandatory_review": actionable})
    review = any(c["mandatory_review"] for c in conflicts)
    assessments = []
    for hid, vector in hypotheses.items():
        support = []
        for sid, groups in sorted(scenarios.items()):
            ga = [_group_assessment(g, vector, reports, clean, documented, len(ctx.candidates)) for g in groups]
            support.append({"scenario_id": sid, "groups": ga,
                            "descriptive_support": fsum(g["compatibility"] for g in ga) / len(ga) if ga else None,
                            "documented_complete_groups": sum(g["documented_complete_support"] for g in ga)})
        values = [s["descriptive_support"] for s in support]
        lower, upper = (min(values), max(values)) if values and all(x is not None for x in values) else (None, None)
        group_requirements = [s["documented_complete_groups"] >= policy.minimum_documented_groups for s in support]
        if all(group_requirements):
            evidence_gate = "PASS"
        elif models is None and any(group_requirements):
            # Illustrative sensitivity scenarios do not identify actual origin
            # groups. Mixed outcomes cannot establish insufficiency as fact.
            evidence_gate = "UNKNOWN"
        else:
            evidence_gate = "FAIL"
        gates = {
            "context": "PASS",  # normalized public single-choice scope only
            "evidence": evidence_gate,
            "provenance": "PASS" if models is not None else "UNKNOWN",
            "conflict": "FAIL" if review else "PASS",
        }
        gate_status = CheckStatus.FAIL if "FAIL" in gates.values() else (CheckStatus.UNKNOWN if "UNKNOWN" in gates.values() else CheckStatus.PASS)
        bound, margin = posterior_stats[hid] if posterior_stats is not None else (None, None)
        accepted = (None if bound is None else
                    gate_status is CheckStatus.PASS and
                    bound.lower >= policy.minimum_lower_probability - TOL and
                    margin >= policy.minimum_robust_margin - min(TOL, policy.minimum_robust_margin / 2) and margin > 0)
        assessments.append({"hypothesis_id": hid, "candidate_votes": dict(vector), "descriptive_support_lower": lower,
                            "descriptive_support_upper": upper, "support_scenarios": support,
                            "gates": gates, "sufficiency_status": gate_status.value,
                            "posterior_bound": asdict(bound) if bound else None, "robust_margin": margin,
                            "accepted": accepted})
    accepted = [a for a in assessments if a["accepted"] is True]
    if len(accepted) > 1:
        raise RuntimeError("Common-model positive-margin invariant violated")
    ranked = sorted((a for a in assessments if a["descriptive_support_lower"] is not None),
                    key=lambda a: (-a["descriptive_support_lower"], a["hypothesis_id"]))
    lead = (ranked[0] if ranked and ranked[0]["descriptive_support_lower"] > TOL and
            (len(ranked) == 1 or ranked[0]["descriptive_support_lower"] - ranked[1]["descriptive_support_lower"] > TOL) else None)
    selected = None
    if review:
        status, reason = DecisionStatus.REVIEW, "DOCUMENTED_SHARED_ORIGIN_CONFLICT"
    elif accepted:
        selected = accepted[0]
        status, reason = DecisionStatus.VALIDATED, "ROBUST_ACCEPTANCE_CONDITIONAL_ON_MODEL_FAMILY"
    elif lead is not None:
        selected = lead
        status, reason = DecisionStatus.PROVISIONAL, ("PROBABILISTIC_INFERENCE_UNAVAILABLE" if models is None else "ROBUST_ACCEPTANCE_NOT_MET")
    else:
        status = DecisionStatus.ABSTAIN
        reason = ("NO_ELIGIBLE_REPORTS" if not reports else "NO_COMPLETE_ELIGIBLE_VECTOR" if not complete else
                  "NO_FEASIBLE_COMPLETE_VECTOR" if not hypotheses else "NO_DEFENSIBLE_DESCRIPTIVE_LEADER")
    if selected is not None:
        suff = SufficiencyAssessment(CheckStatus(selected["sufficiency_status"]), VERSION,
                                     tuple(k.upper() + "_" + v for k, v in selected["gates"].items() if v != "PASS"))
        vector = hypotheses[selected["hypothesis_id"]]
    else:
        suff = SufficiencyAssessment(CheckStatus.FAIL if review else CheckStatus.UNKNOWN, VERSION, (reason,))
        vector = None
    cert = ExplanationCertificate(
        explanation_version="consensus-trace-0.1", snapshot_sha256=state.snapshot_sha256,
        inference_rule_version=VERSION, model_version=state.model_version,
        constraint_checks=tuple(IntegrityFinding(h, "WHOLE_VECTOR_FEASIBILITY", CheckStatus.PASS, VERSION) for h in hypotheses),
        report_ids=tuple(sorted(r.report_id for r in ctx.reports)),
        evidence_ids=tuple(sorted(e.evidence_id for e in ctx.evidence)),
        disclosed_origin_pairs=evidence.provenance.disclosed_pairs,
        alternative_vectors=tuple(feasible), event_prefix_ids=ctx.event_prefix_ids,
        caveats=("Disclosed links do not establish independence", "Documentary grades and screening scores are not probabilities",
                 "Outside hypothesis retained", "Conditional model assumptions are not empirically verified"),
    )
    decision = HybridDecision(ctx.contest_id, ctx.station_id, ctx.cutoff_minute, status, reason, vector, suff, cert)
    validate_hybrid_decision(decision, state)
    return {
        **state.to_summary(), "stage_id": "CONSENSUS", "decision_rule": asdict(policy),
        "execution_status": "CONDITIONAL_MODEL_CONSENSUS" if models is not None else "DESCRIPTIVE_DECISION_SUPPORT_ONLY",
        "executed_stages": ["INTEGRITY", "PATTERNS", "EVIDENCE", "RISK_SCREENING"] +
                           (["UNCERTAINTY"] if models is not None else []) + ["CONSENSUS"],
        "assessment_status": "EXECUTED", "decision_status": status.value, "decision": decision.to_dict(),
        "calibration_status": "NOT_PERFORMED", "probabilistic_risk_inference_status": "NOT_EXECUTED",
        "probabilistic_hypothesis_inference_status": "CONDITIONAL_MODEL_ONLY" if models is not None else "UNAVAILABLE",
        "report_manipulation_probabilities": None,
        "vector_authenticity_probabilities": None if posterior_stats is None else {h: asdict(b) for h, (b, _) in posterior_stats.items()},
        "model_family_version": family.version if family is not None else None, "conditional_models": models,
        "outside_hypothesis": {"hypothesis_id": OUTSIDE, "probability_defined": models is not None},
        "candidate_generation": "OBSERVED_COMPLETE_ELIGIBLE_FEASIBLE_ONLY",
        "numerical_tolerance": TOL,
        "policy_semantics": "ILLUSTRATIVE_UNCALIBRATED_DEVELOPMENT_POLICY",
        "rejected_infeasible_vectors": [dict(v) for v in rejected], "hypotheses": assessments,
        "descriptive_support_semantics": "UNWEIGHTED_GROUP_COMPATIBILITY_SCENARIO_SENSITIVITY_NOT_PROBABILITY",
        "provenance_scenario_scope": "SUPPLIED_MODEL_PARTITIONS" if models is not None else "TWO_ILLUSTRATIVE_EXTREMES_NOT_EXHAUSTIVE",
        "acceptance_set": None if posterior_stats is None else [a["hypothesis_id"] for a in accepted],
        "descriptive_leader_id": lead["hypothesis_id"] if lead else None,
        "mandatory_review": review, "conflicts": conflicts,
        "argumentation": {"arguments": [{"report_id": r, "candidate_votes": dict(reports[r].candidate_votes),
                          "evidence_ids": tuple(sorted(set(reports[r].evidence_ids) & {e.evidence_id for e in ctx.evidence})),
                          "observed_origin_group": group_for[r], "rule_version": VERSION} for r in arguments],
                          "attacks": sorted(attacks), "grounded_extension": grounded_extension(arguments, attacks)},
        "observed_provenance": evidence.provenance.to_dict(),
        "documentary_assessment": evidence.to_dict(), "screening": risk.to_dict(),
        "review_policy": "VISIBLE_QUALITY_QUALIFIED_NONFAILING_REPORT_CONTRADICTION_WITHIN_DISCLOSED_COMPONENT",
        "scientific_scope": "Conditional finite-model decision operator; default CLI cannot validate without justified likelihoods. No calibrated inference or H1-H5 findings.",
    }
