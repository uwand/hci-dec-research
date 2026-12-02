# Step 3.7 — Integration and Verification

**Package:** 0.4.6  
**Integration contract:** `hybrid-integration-0.1`  
**Scope:** public-only engineering verification of the fixed prototype, with a separate authorized-feedback cross-check of report-level adaptation.

## 1. Purpose and specification

The integration layer joins the observable-input contract and four baselines from Step 2.5 to the hybrid prototype developed in Steps 3.1–3.6. It implements the matched-information comparison, separate invocation outcomes, and reproducibility safeguards specified in Chapters 7 (§7.8–7.11), 8 (§8.9–8.10), and 10 (§10.8.3, §10.9). The simulator and existing methods are not redesigned. This is an engineering verification milestone, not a truth-aware comparative evaluation or an H1–H5 finding.

Each station-contest/cutoff observation is replayed once and normalized into an immutable `ConsensusContext`. The same object is supplied to B0, B1, B2 and B3 and wrapped as a `HybridInput` for HCI-DEC. The hash of the canonical context is the common snapshot fingerprint. Native methods retain their versions, output contracts, reasons, status semantics and vector-selection rules. The baseline output validator is factored into a shared function; the original `consensus-all` and `baseline-batch` commands remain compatible. The integrated HCI-DEC record contains the full Step 3.5 explanation certificate, including its Step 3.4 consensus and nested Step 3.2–3.3 assessments. No conditional family is silently introduced. The default operator remains fixed and descriptive.

The only authorized fixed-run inputs are the plan index and the three public world artifacts (`contest.json`, `stations.json`, `events.jsonl`). The plan index identifies the generation units, but no seed, hidden label, authentic vector, scenario parameter or filesystem location is supplied to the decision methods. The complete public event history is an input to the replay service, not to the algorithms; only the prefix visible by the cutoff reaches them. The loader rejects unexpected observable fields and premature references. The runner rejects escaping public-file symlinks, invalid cutoffs and unsafe world paths. The boundary is enforced at the application level, not by an OS sandbox: trusted operators must supply genuine public artifacts, prevent concurrent writers, and enforce access controls when conducting experiments.

## 2. Native decisions and invocation outcomes

The integration envelope distinguishes `execution_status` from `decision_status`. The latter retains the native values `VALIDATED`, `UNRESOLVED`, `PROVISIONAL`, `ABSTAIN`, and `REVIEW`, or is null on a failed invocation. A valid provisional vector is not an automatic validation. A successful method withholding an electoral result is not an implementation failure.

| Execution status | Interpretation |
|---|---|
| `VALID_DECISION` | Native `VALIDATED` or `PROVISIONAL` with a feasible selected candidate-vote vector. |
| `INTENTIONAL_WITHHOLDING` | Native `UNRESOLVED`, `ABSTAIN`, or `REVIEW`, with no selected vector. |
| `INVALID_VECTOR` | Returned selection violates the vector contract. |
| `INVALID_OUTPUT` | Returned native object, trace, metadata, or serialization violates the output contract. |
| `TIMEOUT` | Method raised `TimeoutError`; no hard wall-clock deadline is imposed by this runner. |
| `NUMERICAL_ERROR` | Method raised an arithmetic exception. |
| `MISSING_OUTPUT` | Method returned `None`. |
| `EXECUTION_ERROR` | Other method exception. |

A failure contains a controlled diagnostic `failure_kind`, null native output and null decision/vector/automatic-validation fields. Arbitrary exception messages are not serialized. An exception raised within a method is classified by its observed exception type; for example, an internal feasibility check raising an ordinary `ValueError` is an execution error rather than a returned invalid vector. The other methods still execute. In contrast, malformed shared inputs, source changes, unsafe paths, or storage failures invalidate the run itself: the staged batch is not committed. Process termination, a hung method, external resource exhaustion, and OS-level errors are not guaranteed to be recoverable as per-method outcomes. The experiment supervisor must handle these separately.

For successful invocations `automatic_validation` is true if and only if the native status is `VALIDATED`. `withheld` in the descriptive summary means a successful invocation without automatic validation, including `PROVISIONAL`. Every method has the same denominator of attempted snapshots. For each method `attempted = validated + withheld + failed`. No conditional error, authentic-result accuracy or wrong-validation incidence is estimated: the truth-dependent fields are null. A run containing failures retains all attempted method records, reports `result: FAIL`, and the CLI exits nonzero. A deterministic replay of a failed run returns `PUBLIC_REPLAY_MATCH_WITH_FAILURES`, not a successful integration result.

Comparison classes describe agreement only: `NO_AUTOMATIC_VALIDATION`, `MIXED_VALIDATED_WITHHELD`, `CONFLICTING_VALIDATIONS`, `ALL_VALIDATED_SAME_VECTOR` (structural vocabulary, unavailable under the default nonvalidating HCI-DEC policy), and `INCOMPLETE_EXECUTION` (precedence when any invocation fails). The number and identities of distinct successful validated methods remain visible even when execution is incomplete. The comparison never chooses an electoral winner or reconciles conflicting results.

## 3. Integration guards

The baseline validator checks the method/scope/version, event prefix, report counts, supporting report references, and complete candidate-vector feasibility. The new HCI-DEC adapter checks the producer versions and default consensus/screening/documentary rules, stage scope, observation counts, exact observation manifest (including hashes of normalized reports and evidence), disclosed-origin relations, selected and alternative observed hypotheses, and agreement between the native decision and reconstructed precedence trace. It recomputes the consensus and certificate digests. The default branch cannot automatically validate; calibrated manipulation probabilities, authenticity probabilities, posterior bounds, robust margins, and an evaluated acceptance set must remain unavailable. The `OUTSIDE` possibility is retained. The candidate-vote projection remains the encoded feasibility domain, rather than a complete electoral result with every ballot field.

The adapter is not an independent scientific verifier of all detector calculations or the model's assumptions. Faithful reconstruction of the current deterministic implementation does not establish authentic electoral results, correctness of source dependence assumptions, or H4 explanatory performance. The Step 3.4 conditional Python API remains available for separately justified, explicitly supplied model families; the fixed paired CLI does not exercise that branch.

## 4. Reproducible paired batches

The CLI commands (PowerShell examples, from repository root) are:

```powershell
$py = '.\.venv\Scripts\python.exe'
$plan = 'outputs\step1-scenarios'
$public = "$plan\S4\replicate-0001\public"
& $py -m hci_dec.cli hybrid-compare --public-dir $public --station ST-0001 --cutoff 1000
& $py -m hci_dec.cli hybrid-integration-run --plan-dir $plan --cutoffs 0 20 1000 --out outputs\step3-7-integration
& $py -m hci_dec.cli hybrid-integration-verify --plan-dir $plan --run outputs\step3-7-integration
```

`hybrid-compare` produces one JSON object containing five method outcomes and a comparison. `hybrid-integration-run` traverses the indexed worlds, sorted station IDs and sorted unique cutoffs, executing all five methods per snapshot. Output is streamed to a staging directory and committed to a fresh target outside the input plan. It refuses overwrite. Source hashes are checked before and after computation. The four committed artifacts are:

| File | Contents |
|---|---|
| `comparisons.jsonl` | One summary row per world/station/cutoff. |
| `decisions.jsonl` | Five consecutive outcomes per paired snapshot, with native decisions and the full hybrid certificate. |
| `summary.json` | Descriptive counts, reason counts, invocation status counts and all-attempt denominators. |
| `integration_manifest.json` | Public-source file hashes, plan-index hash, method/producer versions, policy, cutoffs and output hashes. |

The CLI returns the summary with `manifest_sha256`, the SHA-256 of the canonical manifest bytes. Retain that value separately and pass `--expected-manifest HASH` during verification. The verifier checks inventory, canonical manifest, source hashes, external digest (when supplied), output hashes and recomputes the entire batch byte-for-byte. All canonical integration objects are UTF-8 JSON with sorted keys, finite numbers, compact separators and a terminal LF. The JSONL artifacts use one object per line. The schema [`hybrid_integration_v0_1.schema.json`](schemas/hybrid_integration_v0_1.schema.json) describes the standalone comparison, both row types, stored summary, and manifest, referencing the earlier hybrid decision and explanation schemas by their URNs. The CLI summary adds convenience fields and is not the stored summary schema. Cross-record counts and semantic constraints require the Python verifier. No new runtime dependency is introduced.

Hashes and fresh-directory creation support reproducibility and tamper detection but do not provide digital signatures, external time attestations, an OS-enforced immutable store, or concurrent-writer protection. Byte-identical replay requires compatible software, frozen input artifacts, and deterministic methods. Absolute execution time is not stored in canonical logs; a separate experiment supervisor must measure time, memory, and enforce resource limits. Keep generated output out of Git.

## 5. Authorized-feedback cross-verification

The adaptive report-level predictor from Step 3.6 is not a sixth electoral consensus comparator. Its weights/threshold can change while the Chapter 7 operator remains fixed. The separate command first calls the existing authorized-feedback verifier with the original plan, release files and recorded history. It then independently runs the fixed five-method comparison for each scheduled prediction and checks the full fixed HCI-DEC certificate, fixed screening score and alert threshold for each report, state continuity, prediction/update digest linkage and final head/state. The fixed comparison receives only the public context, never the authorized feedback. An optional `--expected-head` binds the history to a separately retained SHA-256 head. The command reports `AUTHORIZED_FEEDBACK_CROSS_REPLAY_MATCH` when all checks and all fixed invocations succeed; `AUTHORIZED_FEEDBACK_CROSS_REPLAY_MATCH_WITH_FAILURES` retains a nonzero failure result if a baseline fails while the hybrid certificate remains reproducible. A hybrid certificate mismatch invalidates verification.

```powershell
& $py -m hci_dec.cli hybrid-integration-verify-adaptation --plan configs\step3_6_s4_no_feedback.json --run outputs\step3-6-s4-run
& $py -m hci_dec.cli hybrid-integration-verify-adaptation --plan outputs\step3-6-demo-inputs\plan.json --run outputs\step3-6-demo-run
```

The authorized-feedback plan and its paths must be supplied by a trusted operator; no claim of release-label correctness or provenance independence follows from replay. A restricted evaluator, not the inference module, must control label production. The current fixed-policy integration and the authorized-feedback cross-verification deliberately do not score manipulation labels or authentic results from sealed stores.

## 6. Reference engineering run

The unchanged S0–S7 smoke plan (`configs/step1_scenarios.yaml`) contains 18 world-generation units, 216 station-world objects, and 648 snapshots at cutoffs 0, 20 and 1000. It yields 3,240 attempted method invocations. The reference execution and deterministic replay have no failures:

| Method | VALIDATED | UNRESOLVED | PROVISIONAL | ABSTAIN | REVIEW |
|---|---:|---:|---:|---:|---:|
| B0 | 352 | 296 | 0 | 0 | 0 |
| B1 | 243 | 405 | 0 | 0 | 0 |
| B2 | 229 | 419 | 0 | 0 | 0 |
| B3 | 221 | 427 | 0 | 0 | 0 |
| HCI-DEC | 0 | 0 | 175 | 448 | 25 |

There are 352 `MIXED_VALIDATED_WITHHELD` and 296 `NO_AUTOMATIC_VALIDATION` comparisons. These are descriptive counts; successive snapshots and stations within a world are not independent replications, and the smoke plan is not a prespecified hypothesis-testing sample. HCI-DEC's zero automatic validation count is a direct consequence of unavailable qualified probability models. It does not establish zero incorrect-validation risk or improved consensus; conditional risk at zero validation coverage is undefined.

For S4 / replicate-0001 / ST-0001 / cutoff 1000, the snapshot fingerprint is `308dfb79bad8c56123707b288aa4985ac81b1b3b0136314688f722f42aa879b0`, the hybrid certificate fingerprint is `73f7ef0e6f3a28bc2ee7a57f1e5da54369dff37c23c9d86c75d07f95afca2e8b`, and native statuses are B0 `VALIDATED`, B1–B3 `UNRESOLVED`, HCI-DEC `REVIEW`. The S4 no-feedback history cross-check covers three fixed certificates and 12 report predictions; the constructed three-world adaptation fixture covers 11 fixed certificates and 11 report predictions, with a single committed threshold update. Both reproduce the Step 3.6 histories. The test suite includes method-failure isolation, infeasible vectors, missing outputs, forged hashes and references, redelivery, delayed disclosure, public-only execution with sealed stores removed, and adaptation cross-replay. The full run and replay are engineering checks, not H1–H5 evidence.

## 7. Phase 3 implementation traceability and scientific readiness

| Thesis component | Implemented scope | Remaining qualification or implementation |
|---|---|---|
| Chapters 5, 9 — observable state, feasible result, simulation | Typed station/contest/cutoff state; public event replay; single-choice candidate-vote projection; S0–S7 fixtures; separate sealed artifacts | Full ballot-field result semantics if required; final scenario design; documented generator assumptions and independent development/evaluation world splits |
| Chapter 6 — hybrid assessment | Integrity, descriptive anomalies, fuzzy quality surrogates, disclosed-origin components, uncalibrated fixed and adaptive report scores | Trained report predictors and matched single-detector comparators; separate calibration; substantive conditional source reliability/dependence models |
| Chapter 7 — intelligent consensus | Observed complete hypotheses, outside option, two illustrative provenance extremes, typed gates, argument graph, precedence and conditional robust-acceptance API | Qualified joint likelihood/prior provider including OUTSIDE; scientifically justified model family and dependence sensitivity; coverage-aware calibration/qualification; integration of the qualified branch |
| Chapters 5, 7 — explanation and audit | Structured versioned certificates, replay and local hash-linked history | Independent explanation requirements/checkers and H4 comparison, human interpretability measures if required; protected durable storage for experimental commitments |
| Chapter 8 — adaptation | Guarded local weight/threshold optimization, temporal releases, fixed comparator, prequential predictions, rollback and report-level FNR/FPR objectives | Report-level calibrated training, delayed/selective-feedback experiment, scheduled-retraining comparator and matched compute budgets; qualified probabilistic/consensus adaptation if included in the prespecified method |
| Chapter 10 — matched comparison and evaluation | Fixed paired records, invocation outcome typing, replay verification; authorized-feedback cross-replay | Frozen study manifest, controlled feedback-release service, held-out evaluator, prespecified H1–H5 losses/metrics and denominators, failure supervision, timing, paired world-level uncertainty and multiplicity control |

Phase 3 establishes an integrated, reproducible research prototype; it is not an empirically qualified full HCI-DEC implementation. In particular, the baseline-versus-hybrid smoke counts cannot support H2 or H3 while the default hybrid method cannot validate. Before scientific evaluation, prioritize (1) instantiation of trained/calibrated report models and a justified joint hypothesis likelihood family, without translating anomaly/fuzzy scores directly into probabilities; (2) a controlled data/feedback partition and experiment manifest; (3) a separately authorized post-commit evaluator with explicit handling of withholding, invalid outputs and failures, independent H4 requirements and matched H5 sequences; and (4) preregistered or frozen comparative protocols, including positive coverage or matched-coverage criteria where appropriate. No final parameter selection may use held-out evaluation outcomes. These are technical/scientific prerequisites, not new empirical conclusions or a change to the thesis hypotheses.
