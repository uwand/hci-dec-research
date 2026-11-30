# Step 3.3 — Fraud-Risk Inference: Integrity and Uncalibrated Screening

**Package:** `hci-dec-research 0.4.2`  
**Implementation:** `src/hci_dec/hybrid/risk.py`, `src/hci_dec/hybrid/risk_runner.py`  
**Contract:** [`schemas/hybrid_risk_v0_1.schema.json`](schemas/hybrid_risk_v0_1.schema.json)  
**Scientific alignment:** Chapter 6 §§6.3–6.5, 6.6–6.8; Chapters 9–10 information-access and replication rules.

## 1. Purpose and scientific scope

Step 3.3 executes deterministic numerical integrity checks, context-sensitive descriptive anomaly features and an explicitly **uncalibrated report-level screening score**. It builds upon the evidence/provenance assessments of Step 3.2 and the observable-only input contract of Step 3.1. This stage does **not** implement a supervised manipulation classifier, calibrated conditional probability, hypothesis-level authentic-vote posterior, uncertainty-aware consensus, or accusation of intentional wrongdoing.

An arithmetic contradiction is not proof of manipulation; a feasible reported vote vector is not proof of authenticity. Missing candidate values are unknown rather than zero. A report-level screening score is not a station-level truth estimate. In particular, **a score of 0 is not proof of honesty, and a score of 1 is not proof of manipulation**. These statements are not merely disclaimers: the JSON output records its semantic type and does not expose probabilistic predictions.

## 2. Functional Components and Implementation Status

| Component | Responsibility | Implementation status |
|---|---|---|
| **Integrity Assessment** | Check applicable electoral arithmetic using three-valued `PASS`, `FAIL`, and `UNKNOWN` findings | **IMPLEMENTED** — necessary checks on normalized public reports |
| **Anomaly Detection** | Characterize candidate-score incompleteness and cross-component numerical disagreement | **IMPLEMENTED** — descriptive non-learned detectors only; trained detectors deferred |
| **Feature Extraction** | Produce traceable observable features, including missingness and quality availability | **IMPLEMENTED** — deterministic feature records |
| **Fraud-Risk Inference** | Return a clearly typed report-level screening quantity | **PARTIAL** — `UNCALIBRATED_SCORE` only; no estimated `P(manipulation \| observations)` |
| **Probability Calibration** | Assess, fit and verify manipulation-event probability calibration | **DEFERRED** — requires explicitly released training labels, partition-safe fitting and independent validation |
| **Risk Traceability** | Record checks, features, source references, active detectors, weights, model versions and snapshot fingerprint | **IMPLEMENTED** — per-report trace and versioned JSON contract |

The status **PARTIAL** on risk inference reflects the difference between implementing a useful risk-*screening* computation and claiming a trained, calibrated manipulation-risk probability.

## 3. Input and output contracts

The CLI accepts only an event-time-visible public station/contest prefix using the same `load_public_context()` as B0–B3. This immutable context is passed to `build_hybrid_input()` with `model_version = risk-screen-0.1`. The evidence stage is computed on this exact `HybridInput`, then reused by the screening stage. The algorithm does not receive a `World`, scenario YAML metadata, restricted truth store, latent coordination graph or hidden manipulation labels. This is an application-level contract, **not an operating-system security sandbox**.

Every visible report receives the screening assessment (including a report not eligible for consensus, which is explicitly identified as such in the underlying immutable input); references used to construct peer comparisons are restricted to *eligible*, internally compatible observed provenance components.

The output carries `method_id = HCI-DEC`, `stage_id = RISK_SCREENING`, `contract_version = 0.1`, the source `snapshot_sha256`, `decision_status = NOT_EXECUTED`, and `calibration_status = NOT_PERFORMED`. Each report has typed `IntegrityFinding`, `AnomalyAssessment` and `ReportRiskEstimate` objects, feature-level observable trace IDs, and active/unavailable detector families. `risk_estimate.kind` is always `UNCALIBRATED_SCORE`, with `calibration_id = null`. The top-level `report_manipulation_probabilities` and `vector_authenticity_probabilities` are always `null`.

The type-level `ReleasedTrainingLabel` contract defined at Step 3.1 is **not** admitted to this inference path. A future training/calibration workflow must independently govern temporal release, training/development/evaluation partitioning and provenance-linked data leakage.

## 4. Electoral integrity assessment

For each report, five named checks use only explicit numeric fields:

| Check ID | Computation | Missing-data policy |
|---|---|---|
| `REPORTED_CANDIDATE_SUM_BOUND` | Sum of explicitly present candidate counts does not exceed registered voters | Always decidable for a normalized report |
| `CANDIDATE_VALID_VOTES_CONSISTENCY` | Complete score sum equals declared valid votes; partial score sum must not exceed declared valid votes | `UNKNOWN` if required valid-vote count is absent |
| `VALID_INVALID_BALLOT_SUM` | Valid votes + invalid ballots equals declared cast ballots | `UNKNOWN` if any required field is absent |
| `CLAIMED_TOTAL_REGISTERED_BOUND` | Declared cast ballots do not exceed registered voters | `UNKNOWN` if cast ballots are missing |
| `CLAIMED_VALID_INVALID_REGISTERED_BOUND` | Declared valid + invalid ballots do not exceed registered voters | `UNKNOWN` if either category is missing |

An absent field is not imputed, and failing a check preserves the original reported figures. The `integrity_violation_fraction` is the number of failed checks divided by the number of **decidable** checks. An unknown check is excluded from both numerator and denominator. This fraction is a descriptive inconsistency feature, not a conditional probability.

These checks express necessary modeled constraints for the existing `single_choice` simulation schema. They are not a comprehensive statement of every electoral jurisdiction's counting rules.

## 5. Descriptive anomaly and evidence features

The risk screen currently extracts four feature records:

| Feature | Semantics |
|---|---|
| `integrity_violation_fraction` | Fraction of decidable checks that fail |
| `candidate_missing_fraction` | Number of absent candidate-score fields divided by contest candidate count |
| `cross_component_disagreement` | Scaled normalized L1 deviation from the coordinate-wise median of **other eligible, internally consistent observable provenance components** |
| `documentary_quality_deficit` | `1 - complete_evidence_fuzzy_minimum` from Step 3.2, only when all declared evidence is visible |

The disagreement reference includes **at most one full vector per observed component**; the target report's own component is excluded. At least two *other* qualifying components are needed; otherwise disagreement is `null` (unavailable). For a target report with observed candidate counts \(v_{r,c}\), other-component medians \(m_c\) and registered voters \(N\), the chosen illustrative descriptor is:

\[
d_r = \min\left(1, 5\frac{\sum_{c\in O_r}|v_{r,c}-m_c|}{\max(1,N)}\right),
\]

where \(O_r\) is the set of explicitly observed candidate scores. The factor `5` is a fixed illustrative scale, **not** a fitted anomaly threshold. The median is a numerical reference **not** an inferred authentic vote count. Distinct unlinked components are **not certified independent**; coordinated incorrect reports can distort the reference. Contradictory or partial-only components cannot supply a representative full vector. The stage does not manufacture provenance edges from numerical agreement.

Document quality comes from the prespecified Step 3.2 type-1 fuzzy membership, not from image authentication. If any declared evidence is pending, or none is declared, the documentary feature remains `null`. Missing evidence is **not scored as a negative finding or assigned perfect quality**. Documentary quality, numerical disagreement and missing fields are not interchangeable forms of evidence of intent.

## 6. Uncalibrated screening aggregation

The descriptive `PATTERNS` subscore is the unweighted mean of `candidate_missing_fraction` and `cross_component_disagreement` **when the latter exists**, or simply the former otherwise. The three active feature families are `INTEGRITY`, `PATTERNS` and `DOCUMENTARY`.

For available families \(F_r\), the bounded screening output is:

\[
s_r = \frac{\sum_{k\in F_r}w_k f_{r,k}}{\sum_{k\in F_r}w_k}.
\]

The prespecified illustrative weights are `INTEGRITY = 0.40`, `PATTERNS = 0.35`, `DOCUMENTARY = 0.25`. **Only available positively weighted families** enter the denominator. All active and unavailable families and effective normalized weights are recorded in the output. A configuration with no applicable positively weighted detector is rejected instead of returning zero. These weights have **not** been learned, optimized, cross-validated, calibrated or shown to identify manipulations. An ablation can explicitly set one or more family weights to zero, but must still leave an available positive-weight family.

The mathematical screening output is represented by `ReportRiskEstimate(kind="UNCALIBRATED_SCORE", calibration_id=None)`. It MUST NOT be read, relabeled, plotted or evaluated as a calibrated manipulation probability. Screening inputs can share underlying fields: this prototype does not claim detector independence, and ablations of the family set and weighting policy are required for scientific performance claims.

## 7. Temporal provenance and traceability

Feature derivation uses effective report states at the requested cutoff. Corrections replace only the **visible effective state** within the replayed snapshot, while the append-only original event history remains available outside the normalized snapshot. A later provenance disclosure cannot affect earlier component membership or peer medians. Evidence not yet delivered remains pending and cannot enter quality features. The model and rule versions, original report IDs, visible evidence IDs, disclosed pairs and snapshot fingerprint are retained as observable trace references.

The candidate-score peer comparison is descriptive; more observations need not reduce uncertainty when reports share undisclosed origins. Scores are not interpreted as evidence that a particular contributor is dishonest.

## 8. Public CLI usage

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-risk --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
```

A prefix with no observations is also valid:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-risk --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 0
```

For input parity, compare `snapshot_sha256` with the existing `hybrid-evidence`, `hybrid-inspect` and `consensus-all` commands on the same station and cutoff. Their shared input fingerprint is a contract test; it does not validate empirical inference quality.

## 9. Verification and reproducibility

`tests/test_hybrid_risk.py` tests the integrity check statuses and unknown fields; partial reports; screening-rule validation; deterministic feature trace; document availability; disclosure-aware reference components; transitive and conflicting provenance; insufficient peer references; omission versus zero; rate semantics; optional detector ablation; threshold configuration errors; type validation; immutable results; unknown-field rejection; public-only CLI operation; corrected effective reports and empty temporal prefixes. Prior simulator, baseline, hybrid-contract and evidence tests remain part of the complete regression suite.

Tests verify **software behavior and interface conformity**. They do not evaluate H1–H5, establish detector sensitivity/specificity, classify actual electoral fraud, validate model calibration or prove the authenticity of electoral results.

## 10. Limitations and deferred capabilities

- No trained neural, margin-based, isolation, statistical-distribution or probabilistic classifier is used in this step. The Chapter 6 §6.4 multi-detector design is represented here by a small prespecified descriptive feature ensemble, not a claim of fully implemented hybrid fraud detection.
- Neither explicit manipulation labels nor ordinary-error labels are accessible to the screening algorithm. Calibration requires separate authorized released-label training artifacts, with release-time enforcement and grouping at world / documentary-origin levels to prevent train/test leakage.
- Calibration, Brier/reliability analyses, prevalence-shift evaluation and post-hoc fitting remain **DEFERRED**. `P(manipulation | observed report information)` remains **undefined**.
- The prototype does not use simulated ground truth to define disagreement or document quality, and **does not estimate** `P(authentic station vector | observations)`.
- Low evidence availability or field incompleteness may occur legitimately. A high screen cannot be treated as proof of malfeasance; a low score cannot establish honesty.
- Temporal revision and provenance relations can change screening scores. A decision protocol with `PROVISIONAL`, `REVIEW`, `ABSTAIN` and `VALIDATED` states will be implemented and tested separately in later stages.
- Context stratification, empirically chosen anomaly detector thresholds, detector covariance evaluation, and ablations are future experimental work; no H1–H5 findings are claimed here.
