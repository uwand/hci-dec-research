# HCI-DEC Research — Synthetic Electoral Simulator

**Package version:** 0.6.6  
**Generator schema:** 0.1–0.6  
**Scenario-plan schema:** 0.1

HCI-DEC Research provides a reproducible Python implementation of a synthetic electoral-world and event-history generator. The software constructs station-contest ground truth, contributor reports, documentary evidence surrogates, information-origin relations, ordinary reporting errors, deliberate manipulation mechanisms, and time-visible event streams.

This repository contains a **research simulator and four consensus baselines**, not an operational election system. Step 2.1 implements B0 (complete candidate-vector plurality), Step 2.2 implements B1 (fixed 70% candidate-level score agreement), Step 2.3 implements B2 (fixed 70% whole-vector agreement), and Step 2.4 implements B3 (fixed 70% whole-vector agreement over disclosed-origin components) through the same strict observable-input contract. Step 2.5 integrates all four methods on paired event prefixes, with versioned and hash-verified public-only decision logs. The HCI-DEC prototype now includes a conditional decision operator, descriptive default consensus, reproducible explanations, and guarded report-level adaptation; empirical hypothesis evaluation remains separate. Step 3.1 establishes the observable-only hybrid contracts; Step 3.2 executes descriptive evidence-quality and disclosed-provenance assessment. Step 3.3 adds arithmetic integrity checks and traceable, uncalibrated anomaly/risk-screening scores without probabilistic manipulation inference or electoral validation. Scenario parameters are synthetic design settings, not claims about real elections.

## Installation and tests

Python 3.11+ and NumPy, PyYAML, and pytest are required. Python 3.14 is supported in the target Windows development environment.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
```

The test suite covers both individual-world generation and multi-regime scenario-plan integrity.

## Single-world generation

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_smoke.yaml --out outputs\step1-demo
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-demo
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-demo\public\events.jsonl --station ST-0001 --cutoff 20
```

`replay` returns only observations received by the requested synthetic time, preserving the original event history when a report is corrected later.

## Multi-regime S0–S7 scenario plan

The versioned plan `configs/step1_scenarios.yaml` describes a small engineering fixture spanning eight scenarios. It uses two independent world replications per ordinary regime and two world replications in each of two ordered S7 phases (18 worlds in total). Its parameter values and sample sizes are not a finalized experimental design.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli plan-inspect --plan configs\step1_scenarios.yaml
.\.venv\Scripts\python.exe -m hci_dec.cli generate-plan --plan configs\step1_scenarios.yaml --out outputs\step1-scenarios
.\.venv\Scripts\python.exe -m hci_dec.cli validate-plan --run outputs\step1-scenarios
```

The generated plan contains a top-level `plan_manifest.json`, an immutable copy of each plan input, and one isolated world directory for every regime/phase/replication. Each world carries its own versioned configuration, manifest, checksums, public event artifacts and evaluation-only truth and label files.

See [Configurable Experimental Scenarios](docs/STEP_1_2_6_CONFIGURABLE_SCENARIOS.md) for the plan contract, the regime matrix and its limitations.

## Method-access boundaries

Method-facing replay uses only time-visible events and the public station/contest metadata. Synthetic authentic results and ground-truth generation labels are stored separately under `restricted/` for post-decision evaluation. Scenario settings and hidden result summaries are experimental-operator metadata, not algorithm inputs.

This is an API-level separation, not an operating-system security mechanism. Synthetic labels are generated for experimental evaluation; they must not be interpreted as legal or factual findings of electoral fraud.

## Functional audit of a generated scenario plan

The `audit-step1` operator command supplements `validate-plan` with temporal
replay probes, negative tests for hidden-field injection, deterministic
regeneration checks and descriptive counts of generated scenario mechanisms.
It reports unresolved experimental-readiness requirements explicitly, rather
than treating a passing engineering smoke test as completed H1–H5 evaluation.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli audit-step1 --run outputs\step1-scenarios --out outputs\step1-audit
```

The report files are `outputs/step1-audit/audit.json` and
`outputs/step1-audit/audit_report.md`. The destination must be empty.
See [Step 1 Functional Audit](docs/STEP_1_FUNCTIONAL_AUDIT.md) for the
assessment protocol and limitations.

## B0 consensus baseline (Step 2.1)

B0 selects the uniquely most frequent **complete candidate vote vector** among eligible reports visible at a specified station/time cutoff. Missing candidate counts are never treated as zero; tied pluralities and absent complete eligible vectors remain unresolved. B0 makes no probability, independence or authentic-truth claim, and its selected vector must satisfy a necessary registered-voter feasibility constraint.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b0 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
```

The B0 runner reads only `public/contest.json`, `public/stations.json` and `public/events.jsonl`, obtains a time-bounded replay snapshot and constructs immutable public-only inputs. The method does not consume synthetic truth, labels, scenario configuration or generation metadata. This is an application-level information-access contract, not a process isolation guarantee.

See [Consensus contracts and B0](docs/STEP_2_1_CONSENSUS_INTERFACES_B0.md) for the exact selection rule, diagnostics, missing-data conventions and integration contract.

## B1 candidate-level threshold baseline (Step 2.2)

B1 applies a fixed **70% threshold separately to each candidate's explicitly reported score**. Its primary denominator is all eligible effective reports received by the station at the selected cutoff; an omitted candidate score remains missing, not zero. Each candidate must reach the threshold before a full vector can be validated. If the composed vector exceeds the registered-voter count, B1 remains unresolved and reports the inconsistency rather than altering the accepted values.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b1 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
```

The decision contains candidate-level supporting scores and report frequencies. B1 does not reweight observations by provenance, inspect hidden truth or use probabilistic uncertainty. See [B1 candidate-level threshold consensus](docs/STEP_2_2_B1_CANDIDATE_THRESHOLD.md) for the exact rule, denominator and arithmetic-feasibility conventions.

## B2 whole-vector threshold baseline (Step 2.3)

B2 applies a fixed **70% threshold to a single complete, exactly matching candidate vote vector**. As in B1, the denominator is all eligible effective reports received by the station at the specified cutoff, including incomplete reports. A partial report provides no support for a complete vector. B2 requires a unique threshold-passing vector whose sum does not exceed the public registered-voter count; ties, insufficient support and infeasible vectors remain unresolved.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli --help
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b2 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
```

The CLI help command serves as an additional Python 3.14 regression check for `argparse` descriptions containing a percent sign. B2 does not score evidence quality, reweight disclosed documentary origins or access restricted electoral truth. See [B2 whole-vector threshold consensus](docs/STEP_2_3_B2_WHOLE_VECTOR_THRESHOLD.md) for the exact threshold rule, denominator, diagnostic outputs and boundaries.

## B3 disclosed-origin-aware baseline (Step 2.4)

B3 applies a fixed **70% threshold over observable origin components**, not raw reports. It groups reports by the transitive closure of documentary-origin links *disclosed by the cutoff*. An eligible-containing component supplies at most one supporting unit for a complete vector; conflicting and partial-only components remain in the component denominator but supply no complete-vector support. The rule does not inspect authentic truth, hidden group labels, unannounced future disclosures or evidence-quality scores. An undisclosed relation is **unknown**, not evidence of genuine independence.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b3 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b3 --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
```

B3 reports component-level provenance diagnostics and observed component membership; `VALIDATED` denotes a baseline rule decision, not demonstrated correctness. The 70% component policy is a frozen comparator convention for subsequent tests. See [B3 disclosed-origin-aware consensus](docs/STEP_2_4_B3_DEPENDENCE_AWARE_CONSENSUS.md) for component formation, conflict handling, time boundaries, reasons and limitations.

## Paired B0–B3 integration and engineering verification (Step 2.5)

The `consensus-all` command runs B0–B3 against the exact same immutable
public station/cutoff context. `baseline-batch` extends this to every station
in every world of an existing scenario plan, at a versioned set of synthetic
minute cutoffs. It writes paired `decisions.jsonl` and `comparisons.jsonl`
records, a descriptive `summary.json`, a hash-bound `batch_manifest.json` and
an `integration_report.md`. The `baseline-verify` command independently
recomputes the logs from public inputs and verifies the recorded hashes.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-all --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli baseline-batch --plan-dir outputs\step1-scenarios --out outputs\step2-baselines --cutoffs 0 20 1000
.\.venv\Scripts\python.exe -m hci_dec.cli baseline-verify --plan-dir outputs\step1-scenarios --run outputs\step2-baselines
```

The destination of `baseline-batch` must not exist before execution. Only the
plan index and public files are read; restricted ground truth and hidden
labels are not opened. The 18-world example yields 648 paired snapshots and
2,592 decisions, **not** 2,592 independent scientific replications.
Engineered agreement, abstention and deterministic replay are **not** evidence
of electoral accuracy. A separate post-decision evaluator is still required.

See [Baseline integration and verification](docs/STEP_2_5_BASELINE_INTEGRATION_VERIFICATION.md)
for precise batch schemas, source hashes, temporal pairing, negative tests,
scientific limitations and instructions for reproduction.

## HCI-DEC hybrid architecture contracts (Step 3.1)

The first hybrid-prototype module provides **observable-only, immutable contracts** for HCI-DEC and a documented eight-stage architecture. It reuses the exact same time-bounded `ConsensusContext` as B0–B3; for a matching station/cutoff, `hybrid-inspect` and `consensus-all` share the same canonical snapshot SHA-256 fingerprint. All hybrid stages remain **contract-only** in this release; no intelligent decision, report-risk probability or H1–H5 measurement is produced.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-inspect --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-inspect --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 0
.\.venv\Scripts\python.exe -m pytest -q
```

The inspection output is explicitly labeled `CONTRACTS_ONLY` and `NOT_EXECUTED`. Model training, probability calibration, evidence-based acceptance and restricted post-decision evaluation are not implemented by this command. See [Step 3.1 — Hybrid Architecture and Contracts](docs/STEP_3_1_HYBRID_ARCHITECTURE_CONTRACTS.md) and the [portable inspection schema](docs/schemas/hybrid_inspection_v0_1.schema.json) for exact interface details.

## Earlier generator features

- [Partial and incomplete reports](docs/STEP_1_2_1_PARTIAL_REPORTS.md)
- [Ordinary transcription errors](docs/STEP_1_2_2_ORDINARY_ERRORS.md)
- [Shared documentary origins](docs/STEP_1_2_3_SHARED_DOCUMENTARY_ORIGINS.md)
- [Coordinated manipulations](docs/STEP_1_2_4_COORDINATED_MANIPULATIONS.md)
- [Report corrections and temporal revision](docs/STEP_1_2_5_REPORT_CORRECTIONS.md)

## Scientific scope and limitations

The reference configurations cover one synthetic single-choice contest. Evidence is represented by numeric quality surrogates, without authentic media or cryptographic verification. World generation uses independent, stable, named pseudorandom streams under NumPy PCG64. Byte-for-byte reproduction additionally depends on compatible software versions.

S0–S7 are **scenario-generator profiles**, not completed hypothesis tests. Some challenging circumstances (e.g. a station for which no report matches authentic truth) may occur probabilistically rather than in every world. S7 represents an abrupt distributional change across ordered world batches; continuous within-world drift, guarded adaptation and delayed label-release controls will require further experimental implementation. The H1–H5 evaluation protocol must be finalized and frozen separately before experimental findings are reported.


## HCI-DEC evidence and observed provenance (Step 3.2)

The `hybrid-evidence` command computes reproducible evidence-quality feature memberships, report-to-evidence availability and disclosed shared-origin components from the **same public snapshot** used by B0–B3. Its illustrative type-1 fuzzy membership grades are uncalibrated and are **not probabilities of authenticity**. Unknown origin links are not treated as evidence of independence, and the stage does not make a vote-vector decision.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-evidence --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
```

The output includes the original `snapshot_sha256`, visible documentary grades, missingness-aware report linkage and transitive disclosed-origin components. See [Evidence and Provenance Reasoning](docs/STEP_3_2_EVIDENCE_PROVENANCE_REASONING.md) and the [language-independent JSON schema](docs/schemas/hybrid_evidence_v0_1.schema.json). The `hybrid-inspect` command remains the historical Step 3.1 architectural inspection and does not represent executed inference.

## Step 3.3 — Integrity, anomaly features and uncalibrated risk screening

Step 3.3 provides public-only, deterministic and traceable report-level **screening scores**. Its `UNCALIBRATED_SCORE` is **not** a manipulation probability or an inference about authentic station results; no training labels enter the command and no intelligent consensus decision is made. The stage carries structured integrity checks (`PASS`, `FAIL`, `UNKNOWN`), descriptive numerical and documentary features, disclosed-origin-aware peer comparisons, active detector weights, and the snapshot fingerprint shared with B0–B3.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-risk --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
```

See [Step 3.3 — Fraud-Risk Inference](docs/STEP_3_3_FRAUD_RISK_INFERENCE.md) for the component implementation status, exact screening rules, semantic restrictions and deferred calibration requirements.


## Step 3.4 — Intelligent consensus and abstention

`hybrid-consensus` executes a restricted Chapter 7 decision operator on the same public context as B0–B3. It generates feasible complete candidate-vote hypotheses, retains an unresolved outside state, evaluates descriptive group-support sensitivity, represents claim conflicts, and applies typed sufficiency and status precedence. A finite, explicitly supplied conditional model family can be evaluated through the Python API using coherent priors and joint likelihoods, posterior bounds and a common-model robust margin. No default model is fitted or calibrated; the CLI therefore produces only `PROVISIONAL`, `ABSTAIN`, or `REVIEW`, not automatic validation. The Step 3.3 score is not a probability or a source reliability estimate.

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-consensus --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
```

See [Step 3.4 — Intelligent Consensus and Abstention](docs/STEP_3_4_INTELLIGENT_CONSENSUS.md) for the mathematical rules, conditional-model interface, status semantics, development-policy assumptions and deferred scientific work. The existing baseline and assessment-only commands remain unchanged. This milestone does not establish H1–H5 performance.


## Step 3.5 — Explainability and auditability

`hybrid-explain` produces a versioned explanation certificate for one public snapshot; `hybrid-explain-verify` verifies a saved default certificate by replay. `hybrid-history`, `hybrid-history-append`, and `hybrid-history-verify` create, extend and verify fixed-policy hash-linked histories. The documentary producer version is now correctly reported even inside the consensus result. These commands preserve the Step 3.4 decision semantics and do not introduce calibrated inference or H4 performance findings.

See [Step 3.5 — Explainability and Auditability](docs/STEP_3_5_EXPLAINABILITY_AUDITABILITY.md) for the specification, commands, schemas and verification limits.

## Step 3.6 — Guarded adaptive optimization

`hybrid-adaptation-run` executes a time-ordered public-snapshot plan and explicitly authorized TRAIN/DEVELOPMENT releases, committing each prediction before feedback. The additional uncalibrated report-level alert predictor can update its weights and threshold through a bounded, two-objective development search. The Chapter 7 consensus operator, prior predictions, and the original fixed-policy CLI remain unchanged. `hybrid-adaptation-verify` replays the protected adaptation history with the same authorized releases; `hybrid-adaptation-demo` generates a constructed engineering fixture. Evaluation is locked, and no calibrated probabilities or H5 performance findings are produced.

See [Step 3.6 — Guarded Adaptive Optimization](docs/STEP_3_6_ADAPTIVE_OPTIMIZATION.md) for the policy, contracts, commands, limitations and verification procedure.

## Step 3.7 — Integration and verification

`hybrid-compare` executes B0–B3 and the fixed HCI-DEC prototype on one immutable public snapshot. `hybrid-integration-run` writes paired engineering logs with five native decisions per snapshot, distinct method execution outcomes, full HCI-DEC certificates, descriptive counts, and source/output hashes. `hybrid-integration-verify` recomputes the entire batch without opening the sealed stores. `hybrid-integration-verify-adaptation` separately cross-checks fixed certificates and screening scores in an authorized-feedback history. The adaptive report predictor is not a sixth consensus method.

See [Step 3.7 — Integration and Verification](docs/STEP_3_7_INTEGRATION_VERIFICATION.md) for contracts, commands, reference smoke counts, limitations and the remaining scientific prerequisites. Phase 3 completes an integrated research prototype, not the qualified probabilistic model or H1–H5 evaluation.

## Phase 4 — Step 4.1: Experimental Protocol and Data Partitioning (0.5.0)

The operator-side experimental design layer allocates disjoint TRAIN, DEVELOPMENT, CALIBRATION, EVALUATION and ROBUSTNESS worlds, binds generator source and configuration digests, and freezes a candidate design before model fitting. Only the first three partitions can be generated through the new interface. The engineering protocol allocates 78 worlds (54 open, 24 reserved); the provisional scientific candidate allocates 1,320 worlds and is not an approved final experiment. Existing Phase 1–3 commands and public inference semantics are unchanged. See [Step 4.1 documentation](docs/STEP_4_1_EXPERIMENTAL_PROTOCOL_PARTITIONING.md) for commands, limitations, and final qualification requirements. No H1–H5 result is produced.

### Step 4.2 — Controlled Label Release and Feature Extraction (0.5.1)

The supervised-development data interface builds committed fixed-cutoff public features, operator-authorized binary manipulation-label releases, and joined datasets for TRAIN, DEVELOPMENT and CALIBRATION. It preserves the Step 4.1 design and held-out lock. Features retain nulls and use the existing observable-only screening rules. The learner-side join requires externally retained parent-manifest digests and a permitted synthetic cutoff; it has no source-world path. No model fitting, calibration or hypothesis evaluation occurs here.

See [Step 4.2 documentation](docs/STEP_4_2_CONTROLLED_LABEL_RELEASE_FEATURE_EXTRACTION.md) and [bundle schema](docs/schemas/supervised_data_v0_1.schema.json). The CLI exposes `experiment-features-build`, `experiment-features-verify`, `experiment-labels-release`, `experiment-labels-verify`, `experiment-dataset-build` and `experiment-dataset-verify`.

### Step 4.3 — Supervised Risk Models and Calibration (0.5.2)

Role-separated report-risk development fits regularized logistic, linear squared-hinge SVM and a supervised interaction fusion on TRAIN, selects models and raw operating points on DEVELOPMENT S1/S2, and fits monotone sigmoid mappings on CALIBRATION only. Integrity, pattern and fuzzy comparators retain uncalibrated scores. `experiment-risk-select`, `experiment-risk-select-verify`, `experiment-risk-calibrate`, `experiment-risk-calibrate-verify` and `experiment-risk-predict` use digest-anchored artifacts. No held-out experiment or probabilistic consensus is introduced. See [Step 4.3 documentation](docs/STEP_4_3_SUPERVISED_RISK_MODELS_CALIBRATION.md) and [artifact schema](docs/schemas/supervised_risk_v0_1.schema.json).

### Step 4.4 — Probabilistic consensus model instantiation (0.5.3)

An explicit projected-count latent-origin likelihood and uniform-simplex prior are integrated analytically, including the complete OUTSIDE complement. A central grid point is fitted by the trusted TRAIN operator; the fixed full sensitivity grid retains disclosed and common-origin scenarios. DEVELOPMENT diagnostics do not change the model or qualify it. The legacy consensus and supervised-risk paths remain unchanged. See [Step 4.4 specification](docs/STEP_4_4_PROBABILISTIC_CONSENSUS_MODEL_INSTANTIATION.md) and the four `experiment-consensus-*` CLI commands. Held-out partitions remain locked; automatic validation is withheld under the conservative provenance family. No H1–H5 evaluation is performed.

### Step 4.5 — Qualified adaptive learning (0.5.4)

The new `experiment-adaptive-run` and `experiment-adaptive-verify` commands compare STATIC, SCHEDULED and GUARDED report-risk policies from the same trained and calibrated HCI-DEC state on fresh, disjoint engineering S7 worlds. The operator persists predictions before batch-scoped binary feedback, separates fitting, calibration and guard worlds, and records versioned update/rollback certificates. The frozen Step 4.4 consensus remains independent of the risk updates. The guarded constraints and descriptive detector are engineering choices, not independently qualified scientific results. See [Step 4.5 specification](docs/STEP_4_5_QUALIFIED_ADAPTIVE_LEARNING.md) and [artifact schema](docs/schemas/adaptive_learning_v0_1.schema.json). EVALUATION and ROBUSTNESS remain locked.

### Step 4.6 — Restricted scientific evaluation infrastructure (0.5.5)

`experiment-evaluation-commit` persists public predictions and complete certificates; `experiment-evaluation-commit-verify` replays them without restricted files. `experiment-evaluation-score` and `experiment-evaluation-score-verify` require an externally pinned public commitment, exact replay and authorized DEVELOPMENT truth access before computing world/cutoff and regime/cutoff metrics for H1–H4. `experiment-evaluation-adaptive-audit` independently rescores previously verified Step 4.5 prediction and feedback commitments for H5 without refitting. Fixed and sequential metrics are separated; undefined AP and zero-coverage conditional risk remain null. The development-only results are not held-out findings. Candidate, EVALUATION and ROBUSTNESS execution remains locked. See [Step 4.6 specification](docs/STEP_4_6_RESTRICTED_SCIENTIFIC_EVALUATION.md) and [artifact schema](docs/schemas/restricted_evaluation_v0_1.schema.json).

### Step 4.7 — Experimental readiness verification (0.5.6)

A pinned historical engineering-evidence registry, independent Linux reference, numerical-equivalence comparator and versioned readiness report expose the unresolved scientific gates. `experiment-readiness-check` and `experiment-readiness-verify` validate the evidence and reproduce a **NO_GO** decision; a successful audit is not permission to generate or evaluate held-out worlds. See [Step 4.7 specification](docs/STEP_4_7_EXPERIMENTAL_READINESS_VERIFICATION.md).

## Phase 5 — Step 5.1: Risk model qualification (0.6.0)

The [revised seven-phase roadmap](docs/PHASE_5_SCIENTIFIC_QUALIFICATION_ROADMAP.md) separates qualification from experimental execution. Step 5.1 freezes disjoint development and independent qualification allocations, compares the historical interaction fusion with two bounded alternatives, reports four ablations, and checks separately calibrated probabilities after a persistent prediction commitment. The reference campaign selects QUADRATIC but fails calibration qualification; G03 remains blocked and held-out generation/evaluation remain disabled. See the [Step 5.1 specification](docs/STEP_5_1_RISK_MODEL_QUALIFICATION.md) and [schema](docs/schemas/risk_qualification_v0_1.schema.json). Historical Phase 4 artifacts remain unchanged.

## Phase 5 — Step 5.2: Consensus and dependence qualification (0.6.1)

The [Step 5.2 specification](docs/STEP_5_2_CONSENSUS_AND_DEPENDENCE_QUALIFICATION.md) defines a bounded comparison of the unchanged reference projected likelihood and a group-shared contamination alternative, a separate rational oracle, independent diagnostic allocations, public commitments, restricted true-origin diagnostics, and intermediate-partition sensitivity checks. COMMON is retained; the mathematical checks do not certify provenance or model adequacy. See the [artifact schema](docs/schemas/consensus_qualification_v0_1.schema.json). G04/G05 remain blocked and G08 requires review; no held-out authorization is granted.

## Phase 5 — Step 5.3: Risk–coverage qualification (0.6.2)

The [Step 5.3 specification](docs/STEP_5_3_RISK_COVERAGE_QUALIFICATION.md) freezes a nine-point decision grid with the audited Step 5.2 fit, new disjoint qualification worlds, finite coarsening sensitivity, diagnostic SELECTIVE/FORCED and true-origin comparisons, and all-case coverage/error accounting. The zero operational ceiling follows from the current public provenance contract and retained two-group requirement. H3 remains non-estimable; G05 remains blocked. Six `experiment-risk-coverage-*` commands provide persistent public commitments and restricted scoring/replay. See the [artifact schema](docs/schemas/risk_coverage_qualification_v0_1.schema.json). No held-out access is authorized.

### Revised Step 5.3.A (v0.6.2.1)

The new versioned engineering generator and observable-only assessment introduce causal typed multi-document evidence, numeric transcript discrepancy and conditional source-object diversity without reusing historical risk or likelihood parameters. Start with `python -m hci_dec.cli experiment-enriched-documentary-plan --config configs/step5_3a_enriched_documents.json --out outputs/step5-3a-revised/plan`. See `docs/STEP_5_3A_DOCUMENTARY_PROVENANCE_REPRESENTATION.md` and `docs/STEP_5_3A_ENRICHED_DOCUMENTARY_PROVENANCE_SPEC.md`; local instructions in `docs_private/STEP5_3A_REVISED_GUIDE_FR.md`. Historical results and held-out locks remain intact.

### Step 5.3.B — Enriched risk and consensus model qualification (v0.6.2.2)

The unchanged enriched generator supports role-disjoint fitting, development selection, calibration and independent qualification. New observable content features, matched-budget risk comparisons, hierarchical multi-document likelihoods with explicit common upstream error and positive OUTSIDE complement, and finite-family decision sensitivity are implemented by eight `experiment-enriched-model-*` commands. The mixed consistency criteria pass; calibrated risk and positive robust coverage are not qualified. See [Step 5.3.B](docs/STEP_5_3B_ENRICHED_RISK_AND_CONSENSUS_MODEL_QUALIFICATION.md) and [schema](docs/schemas/enriched_model_qualification_v0_1.schema.json). No held-out authorization.

### Step 5.4 — Explanation and reproducibility qualification (v0.6.3)

The public-only `experiment-explanation-qualify` and `experiment-explanation-verify` commands bind four audited ZIP inputs, reconstruct enriched documentary/likelihood/decision explanations with a separately coded checker, test a bounded semantic mutation panel, and compare historical fixed and enriched predictions under explicit numeric policies. This is an engineering check, not a confirmatory H4 result or a final numerical qualification. Historical models remain frozen; the proposed Step 5.3.C extension is deferred. See [Step 5.4](docs/STEP_5_4_EXPLANATION_AND_REPRODUCIBILITY_QUALIFICATION.md). No held-out access is authorized.

### Step 5.5 — Repeated Adaptive Trajectories

The v0.6.4 engineering extension binds the audited Step 5.3.B fit, compares five paired static/scheduled/guarded policies across 16 reset synthetic trajectories, and verifies prequential feedback commitments. See [the scientific engineering report](docs/STEP_5_5_REPEATED_ADAPTIVE_TRAJECTORIES.md) and the Phase 5 roadmap. The final S7 experiment and scientific qualification remain locked.

### Step 5.6 — Statistical and Computational Pilot (v0.6.5)

`experiment-statistical-pilot-plan`, `experiment-statistical-pilot-run`, and `experiment-statistical-pilot-verify` bind the audited enriched initial model and one independent precision-only wave. The pilot documents the enriched regime proxies, stratified paired bootstrap, rare-class handling, fixed-family Holm helper, non-estimable coverage contrasts, precision proposals and separately bound local computational observations. H2/H3 remain blocked; H4's conservative zero-spread sizing exceeds the unit cap. See [Step 5.6](docs/STEP_5_6_STATISTICAL_AND_COMPUTATIONAL_PILOT.md). No held-out generation/evaluation authorization.

### Step 5.7 — Final Experimental Lock (v0.6.6)

`experiment-final-lock` consolidates pinned historical evidence and freezes a proposed reduced-scope protocol. `experiment-final-lock-verify` reproduces the dossier. **NO_GO remains**: neither command can authorize, allocate, generate or evaluate final held-out worlds. See [the scientific authorization dossier](docs/STEP_5_7_FINAL_EXPERIMENTAL_PROTOCOL_AND_SCIENTIFIC_AUTHORIZATION_DOSSIER.md). The CDOP specialization is deferred to theoretical discussion and future qualification. No existing scientific operator has been changed.

## Phase 6 — Step 6.1: Local diagnostic execution contract (v0.7.0)

Option B is a versioned restriction to a predeclared local diagnostic campaign, not independent confirmatory authorization. The standalone `tools/phase6_diagnostic_lock.py` plans and verifies the amendment and fresh allocations without changing the frozen source/config inventory or the historical CLI. No simulation, scoring, fitting, or held-out access is enabled. See [the Phase 6.1 amendment](docs/STEP_6_1_LOCAL_DIAGNOSTIC_EXECUTION_CONTRACT.md). The next runner must be implemented and audited separately.

### Step 6.2 — Experimental Execution Pipeline (0.7.1)

The standalone `tools/phase6_diagnostic_pipeline.py` implements the smoke-only technical execution and replay of the prespecified Option B pipeline. It checks the pinned Step 6.1/5.7 parents and frozen producers, archives public/released worlds, complete commitments and adaptive transitions, and preserves failures. See [the pipeline contract](docs/STEP_6_2_EXPERIMENTAL_EXECUTION_PIPELINE.md). No final diagnostic worlds or held-out partitions are generated and no scientific gate is cleared. The final campaign launcher is reserved for Step 6.3.
