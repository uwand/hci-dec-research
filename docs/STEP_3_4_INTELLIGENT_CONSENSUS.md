# Step 3.4 — Intelligent Consensus and Abstention

**Package release:** `0.4.3`  
**Decision model:** `consensus-0.1`  
**Input and decision contract:** `0.1`  
**Status:** finite conditional-model acceptance operator and descriptive, public-only decision support. A fitted and empirically qualified likelihood family is not bundled.

## 1. Purpose and theoretical correspondence

This release implements a restricted instantiation of the decision operator of Chapter 7. It preserves the distinction between documentary quality, descriptive support, report manipulation risk, probability of an authentic station result, and a protocol decision. It does not complete the learned or calibrated assessment architecture of Chapter 6, and it is not an operational election-certification system.

| Thesis reference | Executable responsibility | Scope |
|---|---|---|
| §5.3, equations (5.3)–(5.5); §7.2, (7.2), (7.4) | Generate observed feasible candidate-vote hypotheses; retain the outside state | Candidate-vote projection for the synthetic single-choice contest |
| §7.3.1, (7.5)–(7.7) | Origin-group compatibility, normalized support and scenario sensitivity | Explicit finite partitions; not exhaustive partial identification |
| §6.8.1–2, (6.22)–(6.23); §7.3.2–3, (7.8)–(7.10) | Joint-likelihood/prior posterior normalization for an explicitly supplied finite family | Conditional Python API; no automatic fitted model or calibration |
| §7.4, (7.11)–(7.14) | Attributed field-conflict graph and grounded extension | Same-scope effective report claims; simplified symmetric attack relation |
| §7.5, (7.15)–(7.19) | Common-family probability bounds, robust margins, typed gates and acceptance set | Conditional model family only |
| §7.6.1, (7.21) | Review, validation, provisional hypothesis and abstention, in that order | Public CLI supports all but validation; conditional API exercises all four |
| §7.7 and §7.9 | Recompute at each cutoff; produce traceable decision | Append-only decision history and full explanation service remain deferred |

No claim is made that this release implements every subroutine of Algorithm 7.1. In particular, the empirical justification of priors, likelihoods, dependence ranges, and operating points is separate research work.

## 2. Public information boundary

`hybrid-consensus` calls `load_public_context()` and `build_hybrid_input()` exactly as the existing hybrid stages do. The authorized input is the effective station-contest report/evidence/provenance snapshot and public context, fingerprinted with `snapshot_sha256`. It has the same time-visible information as B0–B3. The command does not open restricted stores or construct paths to them. This is application/schema isolation, not OS sandboxing.

`assess_evidence_and_provenance()` and `screen_report_risk()` are reused with the same input and original default rules. The original risk JSON is embedded as `screening`; the documentary assessment is embedded as `documentary_assessment`. The report-level score remains `UNCALIBRATED_SCORE`. It is not used as a probability, likelihood, prior, or complement representing source reliability. The integrity findings and evidence grades are used for the support and review predicates below. The descriptive anomaly and screening scores are retained for inspection, not assigned decision thresholds in this release. They can be evaluated as qualified predictive features in a separately designed learning protocol.

## 3. Candidate hypotheses and outside option

Let R be the eligible reports available at the cutoff, and m the number of contest candidates. The implemented candidate space consists of the distinct complete vectors explicitly contained in R and passing the existing canonical whole-vector validator in `hybrid.contracts._vector()`: all m candidate scores occur in contest order, are nonnegative integers, and their sum does not exceed the public registered-voter bound. Hypothesis identifiers `H-0001`, `H-0002`, etc. are assigned to sorted vectors, and are local to the snapshot. Infeasible complete vectors are recorded separately.

The prototype validates the **candidate-vote projection**, not the entire ballot-accounting vector of (5.3). Claimed valid, invalid and cast totals remain report-level integrity diagnostics; missing ballot categories are not imputed. No new numerical vector is synthesized by recombining candidate fields across reports. A report-specific metadata contradiction does not delete a candidate that another observation may corroborate.

`OUTSIDE` is the representation of the unresolved state in (7.2), not a candidate vote vector. In the default CLI it is retained explicitly with `probability_defined=false`. The probabilistic API requires a documented aggregate definition, prior and likelihood for it under every supplied model. An outside state can prevent acceptance but cannot be selected as an electoral vector.

## 4. Group support and descriptive sensitivity

The initial observed partition is the transitive closure of disclosed shared-documentary-origin relations, projected onto eligible reports. Ineligible reports can mediate a disclosed path but are not positive corroboration. A group without eligible reports is excluded from the denominator. Distinct observed components do **not** establish independent sources.

For a candidate vector y, a report r is compatible when it has at least one reported candidate field and all its reported scores equal those in y. A report with a failed observable arithmetic check is not positive corroboration, but its incompatible claims are retained in the conflict register. Unknown checks are not converted into pass findings. The expression "nonfailing" denotes absence of an observed failure, not successful verification of every missing field.

For a group g, let c(r) be the fraction of candidate fields reported. Define the descriptive group compatibility psi(g,y) as zero if any eligible claims in g contradict one another on an overlapping candidate field, or if any nonempty claim in g contradicts y. Otherwise psi(g,y) is the maximum c(r) among compatible nonfailing reports in g (zero if none). A partial report therefore contributes at most its observed field fraction and is never awarded perfect support simply for failing to contradict y. Complementary partial reports are not combined into an invented complete observation. Redundant identical copies within the same group do not add to the maximum. New, nonredundant information can change it.

For (7.6) use equal nonnegative group weights, w(g)=1, and compute:

```
S(y; G) = sum(psi(g,y) for g in G) / number_of_groups(G)
```

The denominator includes eligible groups with incomplete, incompatible, or internally conflicting claims. It is undefined when no eligible group exists. Equal weights avoid inventing reliability estimates from uncalibrated screening scores. This choice, the hard suppression of group conflicts, and the fractional partial support are explicit illustrative development policies, not statistically optimized weights.

The default sensitivity analysis evaluates the disclosed partition and, when different, the limiting hypothetical partition in which all eligible reports share one origin. These are two illustrative extreme assumptions, **not an exhaustive family of plausible partitions or a proven sharp bound over all possible origins**. When a finite conditional model family is supplied, the descriptive scenarios are the partitions supplied by those models. The lower and upper reported descriptive support are the minimum and maximum over the evaluated scenarios only. The CLI ranks using the lower of its two illustrative scores, requiring a strict positive unique leader (tolerance `1e-12`). This conservative development rule can withhold provisional ranking even when the disclosed partition favors one candidate. It must not be treated as a calibrated or final research operating point.

## 5. Conflict and review policy

Argument nodes are eligible nonempty effective report claims. Their trace records report IDs, visible evidence IDs, observed origin groups, candidate fields and the decision-rule version. Two claims attack one another if they disagree on an explicitly reported common candidate field. Same-origin disclosure is not itself an attack. The context normalization and replay define scope and effective report version; the simulator does not independently identify mid-count documentary content. The grounded extension starts at the empty set and iterates the characteristic defense function of (7.13) to a fixed point, as in (7.14). It organizes claim conflicts but is not a probability or proof of authenticity. Grounded membership is not an additional numerical acceptance criterion.

The initial mandatory-review policy is deliberately narrow and versioned. Review is required when two incompatible eligible reports within the **same disclosed component** both have no failed integrity check, have all their declared evidence visible, and have complete-evidence fuzzy grade at or above `minimum_documentary_grade` (default 0.50). This is an actionable conflict of observed claims associated with quality-qualified documentary surrogates, not a finding that the actual documents or their contents are verified. Hypothetically merged groups are not sufficient to trigger this review flag. Cross-component disagreements and incomplete documentation remain recorded even when the review policy does not trigger. Other types of procedural and documentary disputes, verified source challenges and asymmetric defeat rules remain for extension.

## 6. Conditional probabilistic inference and robust acceptance

No default likelihood or prior is manufactured. Without a supplied model family, `conditional_models`, `vector_authenticity_probabilities`, each posterior bound and margin, and `acceptance_set` are null. In particular, a null acceptance set denotes *unavailable inference*, not a successfully evaluated empty set. No automatic validation occurs on the default path.

The Python API `decide_hybrid_consensus(state, policy=..., family=...)` accepts a `ConditionalModelFamily` tied to the exact snapshot fingerprint. Its nonempty tuple of `ConditionalModel` objects defines distinct model IDs, immutable eligible-report partitions respecting every disclosed component, priors and joint observed-information likelihoods covering the same augmented hypothesis space, and nonempty model and outside-state justifications. Model IDs, prior probabilities and likelihood bounds, normalization, missing/duplicate hypotheses, origin partitions and marginal likelihood are checked. Nonempty model families are accepted only when at least one feasible numerical hypothesis exists. Incorrect contracts fail closed by raising an exception; they are not repaired by selecting another model.

For each model gamma, compute (7.9):

```
p_gamma(y) = prior_gamma(y) * likelihood_gamma(I | y) /
             sum_z prior_gamma(z) * likelihood_gamma(I | z)
```

Normalization uses log-space scaling to avoid underflow in products of tiny positive numbers. The function accepts joint likelihoods; it does not impose conditional independence or multiply report-level screening scores. It verifies mathematical coherence, not whether the caller's model, its scientific justification, or its training provenance is substantively adequate. These inputs are an explicit conditional research interface, not proof of calibrated inference. They must be supplied only by an authorized model provider under the development/calibration separation of Chapter 10; a general caller is responsible for this boundary. The CLI does not admit an external model or hidden truth path.

For each candidate y over the common family P, compute (7.15) and (7.16):

```
lower(y) = min_p p(y)
upper(y) = max_p p(y)
margin(y) = min_p [p(y) - max_{z != y} p(z)]
```

The competing set includes `OUTSIDE`, even if only one numerical candidate exists. The margin uses probabilities **within the same model**, not the difference between independently selected extrema from different models. This is a finite family calculation, not general continuous credal-set optimization.

### 6.1. Evidential gate (7.17)

For each feasible candidate, the initial development policy defines:

- `context`: PASS for the normalized single-choice contest and station scope.
- `evidence`: requires at least `minimum_documented_groups` (default 2) with a nonconflicting, compatible complete report having no failed integrity finding and all declared documentary evidence visible at or above the required fuzzy grade. Each group counts once. For a supplied model family the requirement must hold in every admitted partition; otherwise FAIL. For the default illustrative scenarios, disagreement on whether it holds gives UNKNOWN, unanimous failure gives FAIL, and unanimous satisfaction gives PASS. Missing evidence never counts as positive documentary support.
- `provenance`: UNKNOWN without a supplied family; PASS **conditional on** the supplied family meeting the structural provenance constraints. This is not proof of actual independence or verification of real-world origin metadata.
- `conflict`: FAIL if mandatory review applies, PASS otherwise under the limited review policy above.

The conjunctive gate is FAIL if any predicate is FAIL, UNKNOWN if none fails but one is UNKNOWN, and PASS only if all pass. The per-candidate results are exposed, not replaced by a composite confidence value. Required evidence and provenance assumptions in a final experimental protocol may be stronger than this illustrative gate.

### 6.2. Acceptance and status precedence

`ConsensusPolicy` fixes the default lower probability threshold at 0.70 and strictly positive robust margin at 0.10, matching the illustrative values of §7.5.4. They are not fitted or calibrated. The two documentary parameters above are new illustrative operational definitions. These values must be frozen or selected using authorized development/calibration data before final evaluation. No tuning was performed against S4 or B0–B3.

Acceptance requires feasibility, all gates passing, and both probability conditions meeting their thresholds. Numerical comparisons permit absolute tolerance `1e-12`; the margin tolerance is capped at half of the positive configured margin and the observed robust margin must itself be strictly positive. At most one candidate can be accepted under a common model family; any violation raises an error rather than selecting arbitrarily. The status precedence is:

1. `REVIEW` if the mandatory review condition holds, with no selected vector.
2. `VALIDATED` if a unique candidate meets the conditional acceptance predicate.
3. `PROVISIONAL` if a unique positive lower-descriptive-support leader exists but no candidate is accepted. Its vector is a nonvalidated hypothesis only.
4. `ABSTAIN` otherwise, with no selected vector.

Stable decision reasons include `DOCUMENTED_SHARED_ORIGIN_CONFLICT`, `ROBUST_ACCEPTANCE_CONDITIONAL_ON_MODEL_FAMILY`, `PROBABILISTIC_INFERENCE_UNAVAILABLE`, `ROBUST_ACCEPTANCE_NOT_MET`, `NO_ELIGIBLE_REPORTS`, `NO_COMPLETE_ELIGIBLE_VECTOR`, `NO_FEASIBLE_COMPLETE_VECTOR`, and `NO_DEFENSIBLE_DESCRIPTIVE_LEADER`. An API `VALIDATED` result is conditional on supplied assumptions; it does not establish empirical calibration or certification of an authentic count. The default CLI cannot produce it. Constructed fixtures exercise all branches and do not constitute scientific performance findings.

## 7. CLI and serialization

```
python -m hci_dec.cli hybrid-consensus --public-dir outputs/step1-scenarios/S4/replicate-0001/public --station ST-0001 --cutoff 1000
python -m hci_dec.cli hybrid-consensus --public-dir outputs/step1-scenarios/S4/replicate-0001/public --station ST-0001 --cutoff 0
```

The output preserves the shared fingerprint, observation counts and exact cutoff. It includes `decision_status`, the existing `HybridDecision` serialization under `decision`, `hypotheses` (feasible vectors and their per-scenario support, gates, conditional bounds and margins), rejected infeasible vectors, outside status, review flag, conflicts, grounded extension, original screening and evidence traces, and conditional model assumptions when applicable. `decision.candidate_votes` is null for ABSTAIN/REVIEW. The minimal certificate is validated by `validate_hybrid_decision()`; the more complete explanation, reason-path evaluation and history service are Step 3.5 responsibilities.

See [`schemas/hybrid_consensus_v0_1.schema.json`](schemas/hybrid_consensus_v0_1.schema.json) for the envelope schema. Its URN references resolve against the existing decision, risk and evidence schemas in the same directory. Cross-field mathematical invariants are enforced by the Python operator rather than JSON Schema alone.

`hybrid-inspect` remains the historical Step 3.1 contract-only view, including its frozen registry. `hybrid-risk` and `hybrid-evidence` retain their independent assessment-only contracts. `consensus-all` and `baseline-batch` remain B0–B3 commands. A combined full-hybrid experimental comparison is not introduced in this release.

## 8. Verification and remaining scientific work

Engineering verification includes hand-computable posterior and common-model margin examples, incomplete and infeasible vectors, outside competition, contradictory and redundant origins, model-family coherence and snapshot binding, positive-margin uniqueness, gate boundaries, review precedence, evidence timing, argumentation, deterministic serialization, public-only execution and baseline regression.

The original S0–S7 scenario-generator plan remains an engineering smoke plan. No comparison with restricted authentic results is needed for the CLI checks. A single illustrative output cannot establish H2 or H3. In particular, default CLI validation coverage is zero by construction, so conditional validation risk is undefined; this is not evidence of improved accuracy or robustness.

Remaining work includes an empirically justified dependence-aware likelihood family and outside-state model, authorized training/calibration and held-out verification, more complete admissible provenance modeling, additional conflict and sufficiency predicates, full explanation and audit-history evaluation, adaptation, integration, and the prespecified H1–H5 evaluation. The current default configuration is a partial computational instantiation of Chapter 7, not the full evaluated HCI-DEC method.
