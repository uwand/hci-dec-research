# Step 3.2 — Evidence and Provenance Reasoning

**Package release:** `0.4.1`  
**Hybrid input contract:** `0.1`  
**Evidence rule:** `evidence-0.1`  
**Observed provenance rule:** `disclosed-origin-0.1`  
**Scientific status:** implemented descriptive inference stage; **not** a fraud classifier, calibrated truth model, or intelligent consensus decision.

## 1. Purpose and research commitments

This module implements the first executable HCI-DEC assessment stage from the conceptual architecture defined in Step 3.1. It is aligned with the typed provenance model in Chapter 5 §§5.5–5.6, evidence-quality and dependence semantics in Chapter 6 §§6.6–6.7, and observable-event rules in Chapter 9 §§9.4 and 9.6–9.8.

It supports the following operations within one station–contest and a specified event cutoff:

1. Extract visible documentary features with provenance to their evidence identifiers.
2. Calculate **illustrative, explicitly uncalibrated** type-1 fuzzy membership grades for sufficient observed legibility and completeness.
3. Track report-level candidate-field completeness, declared supporting evidence, delivered evidence, and evidence still unavailable at the cutoff.
4. Construct undirected connected components from **disclosed** `SHARED_DOCUMENTARY_ORIGIN` relations only, including transitive links.
5. Detect incompatible eligible claims within an observed component while retaining partial and noneligible reports for their appropriate informational roles.
6. Return deterministic, immutable, versioned assessments tied to the SHA-256 fingerprint of precisely the same normalized public snapshot used by B0–B3.

**No** source reliability parameter, postulated source independence, report manipulation probability, station-vector authenticity posterior, risk decision or HCI-DEC consensus decision is computed in this step.

## 2. Implemented Functional Components

Step 3.2 implements the following functional components:

| Component | Implemented functionality |
|---|---|
| **Evidence Quality Assessment** | Documentary feature extraction and descriptive type-1 fuzzy memberships |
| **Report–Evidence Association** | Available, pending, and missing documentary evidence |
| **Report Completeness Assessment** | Explicit candidate-score completeness without imputation |
| **Observable Provenance Graph** | Connected components from disclosed documentary-origin relations |
| **Dependence and Contradiction Reasoning** | Detection of conflicting claims within observed provenance components |
| **Temporal Reasoning and Traceability** | Cutoff-aware observations, deterministic assessments, and snapshot fingerprints |

These components provide descriptive evidence and provenance assessments based exclusively on authorized observable information. They do not perform probabilistic fraud-risk inference or intelligent electoral consensus.

## 3. Information-access boundary

The CLI runs on:

```text
public/
  contest.json
  stations.json
  events.jsonl
```

`hci_dec.consensus.runner.load_public_context()` replays the event prefix and validates the observable-only `ConsensusContext`; `build_hybrid_input()` preserves its fingerprint. Neither the stage nor its runner reads the `restricted/` directory, scenario-generation metadata, unreleased training labels, latent origin graph or authentic result vectors.

An `EvidenceProvenanceResult` includes the same observable snapshot digest as the baseline `consensus-all` command at an identical station and cutoff. This protects parity at the application-contract level; it is not an operating-system security sandbox.

The `hybrid-inspect` command remains the Step 3.1 **architecture snapshot** (`CONTRACTS_ONLY`): it is intentionally retained for backward compatibility. The new `hybrid-evidence` command reports the executable `EVIDENCE` stage (`ASSESSMENT_STATUS: EXECUTED`) while the other hybrid stages remain outside this release.

## 4. Evidence quality: feature values and descriptive memberships

For each delivered synthetic documentary surrogate, the public observable record currently contains:

| Coordinate | Meaning | Semantics |
|---|---|---|
| `legibility` | Simulator-provided surrogate for observable document legibility | Feature in `[0,1]` |
| `completeness` | Simulator-provided surrogate for observable document completeness | Feature in `[0,1]` |
| `legibility_membership` | Degree satisfying a prespecified adequate-legibility fuzzy rule | **Not a probability** |
| `completeness_membership` | Degree satisfying a prespecified adequate-completeness fuzzy rule | **Not a probability** |
| `conjunctive_membership` | Minimum of the two memberships | Descriptive type-1 grade only |

The illustrative right-shoulder membership rule is

\[
\mu(x;\ell,h)=\begin{cases}
0,&x\le\ell,\\
(x-\ell)/(h-\ell),&\ell<x<h,\\
1,&x\ge h.
\end{cases}
\]

The fixed engineering defaults are `low = 0.25` and `high = 0.75`, with `0 <= low < high <= 1`. They are **prespecified illustrative design constants**, not expert-elicited thresholds, learned calibration settings, or evidence of fraud-detection accuracy. The conjunction is `min(legibility_membership, completeness_membership)`, consistent with the transparent minimum t-norm in Chapter 6 §6.6.2. An experimental analysis of alternative membership functions, interval type-2 rules, reducts or rough-set boundaries is deferred and must be separately specified, justified and tested.

These outputs must **never** be interpreted as percentages of documentary authenticity, voter-result correctness, observer honesty, or electoral manipulation.

## 5. Report-to-evidence linkage and missingness

Each effective report lists its **declared** evidence IDs. The stage separates:

- `visible_evidence_ids`: declared evidence received by the cutoff;
- `pending_evidence_ids`: declared evidence not yet received;
- `linkage_status`: `NO_EVIDENCE_DECLARED`, `AWAITING_EVIDENCE`, `PARTIALLY_AVAILABLE`, or `ALL_DECLARED_AVAILABLE`;
- `candidate_field_completeness`: fraction of contest candidates with **explicit** reported scores;
- `omitted_candidates`: absent candidate scores, never imputed as zero.

`complete_evidence_fuzzy_minimum` is calculated over the two feature memberships of all declared evidence objects **only if every declared evidence object is visible**. Otherwise it is `null` (unknown); missing evidence is never assigned a favorable score. If no evidence is declared, the membership is also `null`. No evidence delivered for a different report can satisfy a report's declared evidence ID.

The normalized public contract currently requires legibility and completeness values for **delivered** evidence surrogates. Future evidence formats may include unknown feature coordinates: the `EvidenceQuality` contract already permits `None`; a future schema revision will need to specify how partial delivered features propagate to membership calculations. No claim is made that the simulator's surrogate attributes represent image-processing measurements on actual documents.

## 6. Observable provenance and dependence

`disclosed-origin-0.1` constructs a graph whose vertices are **visible reports** and whose undirected edges are **already disclosed** `SHARED_DOCUMENTARY_ORIGIN` relations. It finds transitive connected components in deterministic report-ID order. Reports ineligible for consensus may connect other reports through a disclosed origin path, but their vote claims do not establish consensus support or create eligibility. Report numerical equality, shared contributor characteristics or equal quality grades are **not** treated as an origin link.

Each component preserves all report IDs, eligible report IDs and the exact disclosed edge IDs (report pairs), as well as one of:

| Classification | Interpretation |
|---|---|
| `NO_ELIGIBLE_REPORTS` | No eligible claim is available in this component |
| `CONFLICTING_ELIGIBLE_CLAIMS` | Eligible reports contain incompatible explicit candidate values |
| `PARTIAL_ONLY` | Claims are not contradictory, but no eligible full candidate vector exists |
| `CONSISTENT_COMPLETE_VECTOR` | At least one full vector exists and no eligible claim contradicts it |

For `CONSISTENT_COMPLETE_VECTOR`, `compatible_complete_vector` is **only an internally compatible reported vector**, not an authentic result or a validated decision. In all other cases it is `null`. The policy tracks similarity **within an established component**, but does not infer hidden provenance links from similar scores.

Observed components are **not certified independent origins**. Missing provenance edges leave dependence unknown. This is especially important for coordinated manipulations that imitate separate documentary origins; the future uncertainty operator must address unobserved dependence with explicit model assumptions and sensitivity analysis.

## 7. Temporal interpretation

Only information received by `cutoff_minute` is admissible. A provenance edge disclosed after the cutoff must not appear in the result or connect components retroactively. A delivered document changes quality visibility only from its delivery event onward. Report corrections are processed by the existing append-only replay engine: the visible effective report may change at a later cutoff, and prior snapshots remain reproducible.

A fixed reproducible fixture demonstrates delayed provenance disclosure for station `ST-0006` in `configs/step1_shared_origins.yaml`: no disclosed links are available at synthetic minute 52; two become available at minute 53. This verifies time-gating, **not** the effectiveness of a fraud detector.

## 8. Public CLI

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-evidence --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
```

To compare information-access parity on the same source:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli hybrid-inspect --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-all --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
```

All commands should report the same `snapshot_sha256`. The hybrid evidence stage returns `execution_status: EVIDENCE_AND_PROVENANCE_ONLY`, `assessment_status: EXECUTED`, and `decision_status: NOT_EXECUTED`. Its JSON structure is documented in [`schemas/hybrid_evidence_v0_1.schema.json`](schemas/hybrid_evidence_v0_1.schema.json); the schema also provides a language-independent target for future JVM implementations.

## 9. Verification coverage

The automated checks cover frozen contracts; input type validation; fuzzy membership boundaries and invalid settings; null versus zero semantics; report/document linkage; candidate missingness; visible/pending evidence; component transitivity; contradictions; partial components; noneligible bridges; deterministic ordering; consistency with B3's **observable** origin partition; cutoff-gated provenance; corrected reports; JSON serialization; CLI help and invocation; and public-directory-only operation. All pre-existing baseline tests remain part of the regression suite.

Tests of these deterministic operations are **engineering evidence**. They do not estimate uncertainty of H1–H5, establish calibration, prove actual source independence or provide a scientific estimate of performance.

## 10. Limitations and next interfaces

- Current observed evidence fields are synthetic surrogate grades; real image analysis, metadata verification and independent document authentication are absent.
- The type-1 memberships are explicitly **illustrative and uncalibrated**; they do not implement interval type-2 inference or rough-set classification from Chapter 6 §6.6 in full.
- The provenance stage models disclosed shared-origin links only; unknown dependence remains unknown and no reliability weights or joint likelihoods are learned.
- The stage detects internal candidate-claim conflict inside observed components. It does not resolve contradictions between distinct components or calculate a posterior station-wide result probability.
- Model calibration, supervised manipulation-risk estimation and label-release governance belong to later steps; no hidden labels enter this stage.
- Intelligent consensus, abstention, decision certificates and hypothesis evaluation are not executed here.

The next modules may use these **typed features**, subject to an explicitly versioned interface and separate validation of any transformation into risk or uncertainty quantities. No stage should promote a fuzzy grade into an authenticity probability without a justified statistical model.
