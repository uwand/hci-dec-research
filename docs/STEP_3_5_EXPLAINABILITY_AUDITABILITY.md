# Step 3.5 — Explainability and Auditability

**Package release:** `0.4.4`  
**Explanation version:** `explanation-0.1`  
**History version:** `decision-history-0.1`  
**Status:** deterministic explanation and fixed-policy public replay verification; no H4 performance findings.

## 1. Scientific alignment and scope

The explanation contract operationalizes Chapter 5 §5.8.4 (R4, equation 5.24) and Chapter 7 §7.9.2 (equation 7.31). Chapter 5 §5.9 and Chapter 7 §§7.7.1–7.7.3 specify event-based recomputation, append-only decision history (7.27), and descriptive status-revision rate (7.28). Chapter 10 §10.7.2 separates verified explanation completeness, factual/procedural faithfulness, and human understandability. The current implementation provides a computational basis for those evaluations; it does not execute the prespecified comparative H4 study.

The consensus operator, candidate generation, support, probabilistic semantics, gates, and thresholds from Step 3.4 are unchanged. The default CLI still has no qualified likelihood family or calibrated report-level risk model and cannot automatically validate. The Python explanation API accepts the same explicit `ConsensusPolicy` and `ConditionalModelFamily` as the consensus operator. Conditional model outputs remain conditional and uncalibrated.

## 2. Producer-version correction

The documentary assessment previously serialized the calling `HybridInput.model_version`. In the combined consensus pipeline this produced `risk-screen-0.1` for an `EVIDENCE` result even though the quality rule and assessors were `evidence-0.1`. The serialized `model_version` now comes from `quality_rule.version`. The screening envelope analogously uses `screening_rule.version` (the standard CLI already supplied that version). The in-memory input binding remains unchanged, including the equality check on evidence passed to screening. Neither assessment arithmetic nor snapshot fingerprint changes.

The stage manifest identifies the actual producing rules (`integrity-0.1`, `patterns-0.1`, `evidence-0.1`, `disclosed-origin-0.1`, `risk-screen-0.1`, `consensus-0.1`, `explanation-0.1`), the minimal legacy consensus trace version, input contracts, contest rule set and any conditional model family. The normalized context currently supports only `single_choice`; there is no separately versioned contest-rule artifact. Policy values and model assumptions are stored in the full consensus record. These semantic version labels are not source-code hashes. Legacy Step 3.4 results should be retained, not silently rewritten; replay of old records requires the producing release. The new certificate and history have separate versioned schemas. The original `hybrid-inspect` inventory remains the historical Step 3.1 contract-only view.

## 3. Explanation generation and verification

`explain_hybrid_snapshot(HybridInput, policy=None, family=None)` executes the existing operator on the authorized context and reconstructs the decision path. It checks the mandatory review flag, conjunction of gates, lower-probability and robust-margin thresholds (including the Step 3.4 tolerance), acceptance set, positive unique lower-support leader, branch precedence, reason code and selected vector against the actual decision. A disagreement raises an error; the explanation does not choose a replacement result. The four branch conditions are displayed as TRUE, FALSE or UNAVAILABLE; `SKIPPED_BY_PRECEDENCE` means the branch was not selected because an earlier branch won, even when its predicate value was already computable. UNAVAILABLE is never treated as a negative posterior. Rejected infeasible vectors are retained in the nested result. The selected vector of a provisional result remains a nonvalidated hypothesis.

The certificate contains the complete consensus output, its digest, scope and cutoff, actual producer versions, candidate context, observable event-prefix IDs, report/evidence IDs and content digests, disclosed origin pairs, all hypotheses and origin scenarios, evidence assessments, screening diagnostics, conflicts, argumentation, bounds and gates, and an explicit decision trace. A deterministic English summary identifies the review conflict or selected branch and limits of inference. The full record is an evaluator-facing research artifact; it is not a privacy-reviewed public disclosure format. Identifiers and hashes are not guaranteed anonymity. No hidden origin, authentic result, future report or manipulation label is read.

For version 0.1, canonical JSON uses UTF-8, sorted keys, compact separators, finite numbers only and a trailing LF. Let C be the normalized consensus record and X the certificate without its own digest. The implementation defines

```
consensus_sha256 = SHA256(canonical(C))
certificate_sha256 = SHA256(canonical(X))
```

The snapshot hash still follows the shared Step 2/3 contract and is independent of model metadata. `verify_explanation` recomputes the complete certificate from the authorized snapshot and explicitly supplied original policy and model family (if applicable). Equality includes every field; a fabricated reference, unsupported dependency, changed score, false reason, missing field or recomputed self-hash cannot substitute for replay equality. The CLI file verifier supports the default descriptive path, including UTF-8 BOM from Windows PowerShell. It requires an explicit station and cutoff. It rejects duplicate JSON keys. Exact reproducibility assumes the same input, implementation and numerical serialization environment.

## 4. Decision history and transitions

The history service records one station-contest and strictly increasing cutoffs under a fixed configuration. Each entry is a canonical JSON file named `00000001.json`, `00000002.json`, etc. The first entry has `previous_record_sha256 = null`; every later entry contains the previous record's digest. Define R_i as the entry including sequence, previous digest, complete certificate and transition but excluding its own digest. Then `record_sha256 = SHA256(canonical(R_i))`. Initial records have no preceding decision; later entries preserve the old and new status, reason and selected vector. The event prefix must extend the previous prefix. The fixed-policy service rejects model/policy or contest changes.

The transition records newly visible event IDs, added and changed reports, added evidence, new disclosed origin links, status/vector/reason changes and changes in the hypothesis assessments (matched by complete numerical vector, not snapshot-local hypothesis ID). A concise English summary describes the transition. It records observed changes, not a causal attribution or a claim that a revision was correct. A cutoff with no new visible events must not change observed content or decision status, vector or reason. Corrections can change the content digest of an existing report without adding a new report identifier. Prior records are not overwritten.

The service creates a fresh directory with exclusive file creation, and appends only after verifying existing entries by complete public replay. The verifier rejects missing intermediate sequences, unexpected entries, malformed/noncanonical JSON, altered certificates, inconsistent transitions and broken hash links. An independently retained expected head detects truncation or replacement of an entire otherwise valid history. Without an external head, a valid prefix can still pass verification. This is application-level append-only storage and tamper detection, not signed storage, OS-enforced immutability, a multiwriter transactional database or a cryptographic proof of authenticity. A crash during writing can leave an incomplete final record that fails verification. Use a single writer and trusted local storage; retain the head digest separately from the history directory.

For T recorded snapshots, the status-revision rate follows (7.28): number of adjacent status changes divided by T−1. The separate decision-revision rate also counts changes in the selected numerical vector (Chapter 5 §5.9). Reason-only changes are traced but do not increment either rate. Both rates are null for a single snapshot. Validation withdrawal is recorded when a validated status or vector changes; the default descriptive CLI has zero automatic validations, so real withdrawal behavior awaits qualified inference integration. Constructed conditional API fixtures test the transition semantics. Fixed-policy history currently supports the default CLI only; model adaptation and external model-family history are deferred.

## 5. CLI

```sh
python -m hci_dec.cli hybrid-explain --public-dir outputs/step1-scenarios/S4/replicate-0001/public --station ST-0001 --cutoff 1000
python -m hci_dec.cli hybrid-explain-verify --public-dir outputs/step1-scenarios/S4/replicate-0001/public --station ST-0001 --cutoff 1000 --certificate outputs/explanation.json
python -m hci_dec.cli hybrid-history --public-dir outputs/step1-scenarios/S4/replicate-0001/public --station ST-0001 --cutoffs 0 1000 --out outputs/step3-5-history
python -m hci_dec.cli hybrid-history-verify --public-dir outputs/step1-scenarios/S4/replicate-0001/public --run outputs/step3-5-history
python -m hci_dec.cli hybrid-history-append --public-dir outputs/step1-scenarios/S4/replicate-0001/public --run outputs/step3-5-history --cutoffs 1001
```

The first command prints a certificate that can be saved as UTF-8 JSON for the second command. For history verification and append, `--expected-head` accepts the last independently retained record digest. Both creation and append print the current head, cutoff list, statuses and revision metrics. History files and generated certificates belong in the excluded `outputs/` directory. No restricted-data paths are needed. Existing baseline and assessment-only CLI commands retain their decision semantics.

Schemas: [`hybrid_explanation_v0_1.schema.json`](schemas/hybrid_explanation_v0_1.schema.json), [`hybrid_decision_history_v0_1.schema.json`](schemas/hybrid_decision_history_v0_1.schema.json). Their URN references resolve against the existing schemas in `docs/schemas/`. JSON Schema checks structure; cross-record and computational invariants require the Python verifier.

## 6. Verification boundaries and deferred work

Engineering tests exercise all four statuses and reason paths, conditional threshold behavior, producer versions, false citations, tampering even with recomputed hashes, deterministic replay, prefix extension, delayed disclosed origins, report corrections, unchanged cutoffs, external-head truncation detection, and default CLI execution on public-only data. The S4 development example at cutoffs 0 and 1000 yields ABSTAIN then REVIEW. The history records one status change across one transition, not an empirical revision-rate estimate across independent worlds.

H4 still requires prespecified case-specific requirements, an independent evaluator checking citation and reasoning correctness, matched comparisons with minimal or provenance-ablated explanations, and analysis at the independent-world level. Replay against the same implementation does not prove the correctness of that implementation or establish human understandability. No H1–H5 outcome, real-election integrity finding, calibrated posterior or deployment-ready audit guarantee follows from this step. Step 3.6 will address guarded adaptive mechanisms, including model changes that the present fixed-policy history deliberately rejects.
