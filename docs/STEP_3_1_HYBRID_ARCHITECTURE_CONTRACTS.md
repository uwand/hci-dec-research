# Step 3.1 — HCI-DEC Hybrid Architecture and Contracts

**Package release:** `0.4.0`  
**Contract release:** `0.1`  
**Status:** architecture and interface implementation; no hybrid model inference or H1–H5 findings.

## 1. Purpose and theoretical alignment

This step defines the typed information boundary, component responsibilities, inference/decision output shapes, and versioned explanation trace that the HCI-DEC algorithmic prototype will implement. The work implements interfaces and structural guards; it **does not** claim to instantiate the Chapter 6 predictive models, Chapter 7 intelligent consensus algorithm, or Chapter 8 optimization procedure.

The corresponding theoretical sections are:

- **Chapter 5, §§5.2, 5.3, 5.5–5.9:** time-bounded information, whole-result feasibility, provenance uncertainty, qualified evidence, abstention and explanation requirements R1–R4.
- **Chapter 6, §§6.2–6.9:** semantically typed integrity, pattern, documentary quality, reliability, risk and uncertainty assessments.
- **Chapter 7, §§7.2–7.9:** distinction between assessment, inference and action; constrained consensus and typed `VALIDATED`, `PROVISIONAL`, `ABSTAIN`, `REVIEW` outcomes.
- **Chapter 8, §§8.3–8.9:** versioned parameter state, guarded adaptation and controlled use of released feedback.
- **Chapter 9, §9.8:** time-bounded station-contest inference interface.
- **Chapter 10, §§10.4 and 10.9:** identical permissible observations for comparable methods; sealed ground truth, hidden labels and post-decision evaluation.

## 2. Public inference input and parity with B0–B3

`hybrid.runner.inspect_hybrid_snapshot()` obtains the exact same `ConsensusContext` through `consensus.runner.load_public_context()` that is used to execute B0–B3. Its read path consists solely of:

```text
public/
  contest.json
  stations.json
  events.jsonl
```

The existing replay algorithm determines the effective reports, evidence objects and disclosed provenance at `cutoff_minute`. Corrections are interpreted as the latest visible effective report versions while preserving the append-only event log. **No future event, withheld documentary relation, authentic election result or hidden manipulation label** is an authorized input.

`HybridInput` holds only this immutable normalized context, a version identifier and its SHA-256 fingerprint. The fingerprint is computed by the same canonical JSON serialization procedure used by the B0–B3 integration engine; therefore the fingerprints are identical for the same context. Changing the cutoff, correction, visible provenance or report content changes the fingerprint.

These checks constitute **schema and application-level information isolation**, not OS-enforced process sandboxing. Filesystem privileges and the future learner label-release service need additional governance.

## 3. Component responsibility registry

| Stage ID | Responsibility | Primary reference | Current implementation |
|---|---|---|---|
| `INTEGRITY` | Electoral feasibility, missingness and scope | §6.3 | Contract only |
| `PATTERNS` | Multiple anomaly detectors | §6.4 | Contract only |
| `EVIDENCE` | Evidence quality, disclosed origin/dependence | §§6.6–6.7 | Contract only |
| `RISK` | Report-level manipulation-risk assessment | §6.5 | Contract only |
| `UNCERTAINTY` | Qualified hypothesis support and sufficiency | §6.8 | Contract only |
| `CONSENSUS` | Full-result decision with withholding/review | §§7.5–7.9 | Contract only |
| `EXPLANATION` | Traceable reason and provenance certificate | §§5.8.4, 7.9.2 | Contract only |
| `ADAPTATION` | Versioned, guarded model updates | §§8.3–8.9 | Contract only |

The stage registry is an **architectural inventory**, not a runtime pipeline claiming that all stages are implemented. Assessment, inference and decision are separate responsibilities. Later modules may refine the registry while preserving versioned compatibility.

## 4. Semantic-type contracts

All contract objects are immutable Python dataclasses with explicit runtime validation. They must not be numerically substituted for one another:

| Contract | Semantics and constraints |
|---|---|
| `IntegrityFinding` | A particular constraint is `PASS`, `FAIL` or `UNKNOWN`; unknown is not pass |
| `AnomalyAssessment` | An explicitly **bounded, nonprobabilistic** score for one observable report |
| `EvidenceQuality` | Per-evidence legibility/completeness surrogates in `[0,1]`, with `None` for unknown |
| `ReportRiskEstimate` | Either `UNCALIBRATED_SCORE` or `CALIBRATED_REPORT_MANIPULATION_PROBABILITY`; calibrated probabilities require a calibration identifier |
| `SupportBound` | Hypothesis-level lower/upper support interval with uncertainty-model version; **not** report-level manipulation probability |
| `SufficiencyAssessment` | Evidential gate `PASS`, `FAIL` or `UNKNOWN`, with reason codes |
| `ExplanationCertificate` | Evidence/report references, disclosed links, alternative vectors, constraint checks, versions and limitations |
| `ReleasedTrainingLabel` | Separate future feedback type; only training/development labels whose `release_minute` has arrived |
| `HybridDecision` | A full-result or withholding decision in one of four explicit status states |

An individual `SupportBound` checks ordering and valid probability bounds. **Consistency of an entire joint credal set, robust lower support probabilities and calibration must be established by the future uncertainty module.** No source quality number or anomaly score is silently promoted to a posterior authenticity probability.

The `ReleasedTrainingLabel` dataclass specifies a potential authorized feedback payload, not a finished label-release service. It is not a property of `HybridInput`; inference cannot receive its contents through the contract. Future training code will need to verify release authority, train/development partitioning, feedback availability times and model-update audit certificates. Synthetic hidden labels must never be loaded as ordinary inference input.

## 5. Decision and explanation contracts

Four distinct status values are reserved:

- `VALIDATED`: accepted computational result, **not legal certification**; a complete vote vector and passing sufficiency gate are mandatory.
- `PROVISIONAL`: a full candidate result may be presented without claiming sufficient evidence for validation.
- `ABSTAIN`: the protocol cannot responsibly select a result; no selected vector.
- `REVIEW`: unresolved procedural, evidential or conflict conditions warrant human examination; no selected vector.

`validate_hybrid_decision()` checks identity and cutoff correspondence, presence and ordering of all candidate scores, nonnegative counts, and the registered-voter upper bound. It checks that the certificate references the same input and model versions, only visible reports/evidence/provenance/event IDs, and includes an explicit passing whole-vector feasibility check before `VALIDATED`.

These are **structural safeguards**. They do not prove that a model actually computed the checks faithfully, that calibration is correct or that a vector is authentic. Computable support thresholds, conflict resolution, admitted uncertainty models and review gates belong to Steps 3.3–3.4. A certificate is not a substitute for post-decision evaluator checks.

The structured decision serialization is described in [`schemas/hybrid_decision_v0_1.schema.json`](schemas/hybrid_decision_v0_1.schema.json). It is a language-independent interoperability target for future implementations, including JVM backends. Application-level checks such as exact candidate membership, unique selected alternatives, snapshot correspondences and truth-free provenance tracing remain additional to JSON Schema validation.

## 6. Inspection command (no prediction)

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-inspect --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
```

The output includes:

```json
{
  "method_id": "HCI-DEC",
  "contract_version": "0.1",
  "model_version": "architecture-0.1",
  "execution_status": "CONTRACTS_ONLY",
  "assessment_status": "NOT_EXECUTED",
  "decision_status": "NOT_EXECUTED"
}
```

This is an illustrative **partial extract**; the actual JSON also includes the station/contest scope, cutoff, source fingerprint, observation counts and complete planned-stage registry. The output must not contain a `selected_candidate_votes` field, report-level risk probabilities or labels generated by the simulator. Its schema is [`schemas/hybrid_inspection_v0_1.schema.json`](schemas/hybrid_inspection_v0_1.schema.json).

To check that an empty event prefix contains no available reports:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-inspect --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 0
```

To run the full regression suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

All commands remain available from the installed console entry point `hci-dec` where that entry point is on the PATH.

## 7. Verification requirements

The Step 3.1 automated tests check:

1. Immutable, exactly typed public input and versioned snapshot fingerprint.
2. Identical fingerprint for the public context used by B0–B3.
3. Rejection of unexpected hidden fields, unknown stations and future provenance references.
4. Separate semantics for anomaly scores, evidence quality, report manipulation probabilities and hypothesis support.
5. Explicit admissibility and temporal boundaries for a *future* training-feedback release.
6. Structural whole-vector constraints, status restrictions and sufficiency/certificate requirements.
7. Reproducible CLI output under unchanged cutoff, and divergent fingerprints across different cutoffs.
8. Correct execution from a **public-only copy** with no restricted store present.
9. CLI compatibility with B0–B3, including the Python `argparse` percent-sign regression check.

These are **software contract verification tests**, not measured predictive performance or confirmation of H1–H5.

## 8. Known boundaries and next implementation stages

- **Step 3.2:** compute evidence-quality and observed-provenance assessments using the typed inputs.
- **Step 3.3:** implement independent, reproducible anomaly and report-level risk components with explicit training/calibration arrangements.
- **Step 3.4:** implement robust candidate-hypothesis inference, sufficiency, constrained intelligent consensus, and explicit abstention/review.
- **Step 3.5:** produce faithful, reviewable explanation certificates.
- **Step 3.6:** implement guarded optimization and delayed, explicitly controlled feedback releases.
- **Step 3.7:** integrate and verify the resulting prototype, comparing like-for-like public snapshots against B0–B3.

`hybrid-inspect` must not be interpreted as `hybrid-decide`; Step 3.1 deliberately has **no prediction or decision engine**. Empirical evaluation against restricted truth and manipulation labels remains a later, separately authorized, **post-decision** process.
