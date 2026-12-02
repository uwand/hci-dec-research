# Step 4.1 — Experimental Protocol and Data Partitioning

**Package:** 0.5.0  
**Design contract:** `experimental-design-0.1`  
**Scope:** operator-side candidate design and allocation integrity, not a qualified final experiment or an H1–H5 result.

## 1. Scientific commitments

This milestone implements the allocation and design-control layer of Chapters 9 and 10, especially §§10.2.1–10.3.3, 10.4, 10.8 and 10.9 (Algorithm 10.1). It preserves the distinction between a report-level prediction, a station-contest decision, and an independent generated world. Station histories and intermediate cutoffs remain nested observations, not independent replications. H5 follows the report-level primary endpoint specified in §10.7.3 and Table 10.3; station-level measures are companion outcomes.

Five disjoint world allocations are defined. TRAIN is for candidate fitting, DEVELOPMENT for model and operating-point selection, CALIBRATION for fitting probability mappings only, EVALUATION for the reserved primary held-out study, and ROBUSTNESS for reserved stress configurations. The calibration and model-selection worlds are distinct. The final evaluation is not accessible through the new materialization interface at this stage. The policy for sequential feedback during a future H5 experiment is a separate qualification item: a frozen initial model and adaptation policy need not mean frozen model parameters throughout a properly controlled online evaluation. Step 3.6's fully locked EVALUATION partition is not silently reinterpreted here.

The design records the primary contrasts without computing them:

| Hypothesis | Primary comparison | Proposed regime scope | Companion measures |
|---|---|---|---|
| H1 | Hybrid minus development-selected single-model PR-AUC | S1, S2 | Prevalence, precision/recall, false alarms, calibration and cost |
| H2 | B1 minus HCI-DEC wrong-validation incidence | S3, S4 | Coverage, conditional error, provenance and revision time |
| H3 | Forced/selective comparator minus full conditional error at matched coverage | S5 | Full-population wrong-validation incidence, coverage, abstention/review |
| H4 | Full minus minimal explanation verified structural completeness | S6 | Faithfulness failures and traceability |
| H5 | Static minus guarded adaptive post-drift report predictive loss | S7 | Scheduled retraining, feedback timing, cost, stability, calibration |

The design retains paired world-level contrasts, equal scenario weights for the proposed H2 regime average, the Holm family-wise correction when conventional primary hypothesis testing is used, undefined all-negative PR-AUC and zero-coverage conditional risk, and separate execution failures. It records fixed-cutoff and sequential observation targets separately. These commitments do not yet specify all estimators, eligibility rules, matching tolerances or the final sampling design.

## 2. Candidate designs and scenario factors

`configs/step4_1_protocol_smoke.json` is an engineering allocation only. `configs/step4_1_protocol_candidate.json` is a provisional scientific design inspired by the candidate factors in §10.3.2. Both are self-contained JSON: base configuration and regime overrides are embedded, so no mutable external template is needed to reconstruct the allocation. Neither is a final prespecified H1–H5 experiment.

| Partition | Engineering worlds (12 stations each) | Candidate worlds (250 stations each) |
|---|---:|---:|
| TRAIN | 18 | 180 |
| DEVELOPMENT | 18 | 90 |
| CALIBRATION | 18 | 90 |
| EVALUATION | 18 | 900 |
| ROBUSTNESS | 6 | 60 |
| Total | 78 | 1,320 |

There are nine core slots: S0–S6 and S7's `pre_shift` and `post_shift` phases. Replicates are per slot (including each S7 phase), not per combined regime. The engineering design allocates two worlds per slot. The candidate uses 20/10/10/100 per core slot, respectively; the three stress regimes each reserve 20 candidate worlds. These nonfinal allocations are implementation choices. Final replication counts require a prespecified precision-based pilot without held-out outcome access. The candidate allocation represents 330,000 station-world objects; inspecting the plan does not generate them. Two to eight contributors per station are specified by the base configuration.

The new core configurations are not the old Phase 3 smoke worlds. In particular, S0 is nonadversarial with zero shared-origin intervention probability; S1 uses 0.01 independent-manipulation intervention probability and 0.25 shared-origin intervention probability; S2 uses 0.15 independent manipulation with nonzero missingness and document-source errors; S3 uses 0.65 coordinated-station probability and 0.50 shared-origin probability; S4 uses 0.05 independent manipulation, 0.35 coordinated-station probability and delayed/partly concealed origin disclosure. S5–S7 retain the previous engineering mechanisms for scarcity, explanation stress and ordered distribution-shift world batches. The reserved robustness configurations intensify S2 manipulation, S4 dependence/concealment, and S5 scarcity/outages. Exact parameters are in the JSON files. The numeric probabilities are generator intervention settings, not realized positive-label prevalences, independent-origin fractions or empirical election frequencies. Factor overlap, label balance, plausibility and stress-case adequacy still need pilot assessment. The reserved stress configurations differ in their effective factor fingerprints from the core configurations; this does not establish disjoint statistical support between distributions.

The proposed fixed cutoff is synthetic minute 1000 and the sequential grid is `[0,20,60,120,1000]`. They are illustrative schedule choices subject to final justification; they do not assert complete event delivery or correspond to a particular real election clock. S7 represents ordered independent world batches; it is not a within-world drift generator or a paired H5 feedback stream. Abrupt/gradual/recurring/temporary/adversarial regimes and the final feedback schedule require further implementation and qualification.

## 3. Allocation and identity

The partition master seed is the first 64 bits of SHA-256 over the ASCII string `hci-dec-experiment-v1|study_id|study_seed|partition`, interpreted big-endian. The existing `ScenarioPlan` seed derivation then allocates each regime/phase/replicate. Collision checks cover all five partitions and the 18 known Phase 3 smoke seeds. The two shipped designs have distinct study identifiers, master seeds and world allocations. These deterministic domain-separated seeds are not a mathematical proof of independence of outcomes. The underlying generator retains PCG64 and the separate stream tags of Step 1.

The generator uses local station, report, evidence and origin identifiers (e.g. `ST-0001` or `R-000001`) in each world. A cross-world join must use `(design_sha256, world_id, local_id)`; origin and station identities must be scoped in the same way. No generated world is split between partitions, and generator-created origin groups are contained within their worlds. This prevents accidental cross-partition sharing of a *generated family*, not coincidentally equal numerical values or identical identifier strings. The future feature and label interfaces must enforce those keys. Scenario factors, seeds, world manifests and restricted data are operator-only, not predictor features.

The frozen design binds effective scenario configurations and factor signatures, partition assignments, source-code digests of the simulation package (UTF-8 with normalized newlines), generator schema, RNG stream tags, and analysis commitments. Changing generator code requires a new reviewed design. No dependency is added. World manifests retain actual runtime versions; final model/runtime/resource qualification remains pending. Keep a registry of used allocations when adding further studies; this implementation checks a single design and the known smoke allocation, not every dataset ever created by an operator. Do not reuse an inspected held-out sample under a new protocol identifier.

## 4. Operator interfaces and integrity

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m hci_dec.cli experiment-design-inspect --protocol configs\step4_1_protocol_smoke.json
& $py -m hci_dec.cli experiment-design-inspect --protocol configs\step4_1_protocol_candidate.json
$lock = "outputs\step4-1\design.json"
$d = (& $py -m hci_dec.cli experiment-design-freeze --protocol configs\step4_1_protocol_smoke.json --out $lock) | ConvertFrom-Json
$h = $d.design_sha256
& $py -m hci_dec.cli experiment-design-verify --design $lock --expected-design $h
$run = "outputs\step4-1\TRAIN"
$t = (& $py -m hci_dec.cli experiment-partition-generate --design $lock --expected-design $h --partition TRAIN --out $run) | ConvertFrom-Json
& $py -m hci_dec.cli experiment-partition-verify --design $lock --expected-design $h --partition TRAIN --run $run --expected-manifest $t.plan_manifest_sha256
```

Repeat generation and verification for DEVELOPMENT and CALIBRATION with fresh output directories. Save the external design and partition-manifest digests separately from the artifacts. `experiment-design-freeze` uses exclusive creation. Design verification regenerates the full allocation deterministically and checks the external SHA-256; it does not generate electoral worlds. `experiment-partition-generate` stages the entire partition, validates it, then publishes it at the requested fresh directory. A failure does not publish a partial partition under ordinary single-writer operation. `experiment-partition-verify` checks the external partition-manifest digest, world inventory, configuration and seed assignments, and calls the existing restricted integrity verifier. It is an operator-side verification of stored data, not a second independent deterministic generation of every world. It requires Python assertions enabled because the existing simulator verifier uses assertions. The generation result reports `external_manifest_checked: false` (it establishes the initial digest); subsequent verification with the expected digest reports `true`.

All generated partition directories retain the established scenario-plan format and can be consumed by the public-only integration runner. A learner must not receive the operator directory, the partition index, scenario config or world manifests (the latter include restricted counts). Give inference code only the appropriate public snapshot through the existing interface. The actual control of label release is Step 4.2, not implemented in this step. The previous generic generator is intentionally unchanged; the Step 4.1 held-out lock is enforced by the new CLI/API, not a global security sandbox. A trusted operator can bypass it by calling earlier tools directly, which would compromise the experimental protocol. Hashes are not signatures or trusted timestamps; use an external record of expected digests and access control. No concurrent writes, crash-proof immutability or OS isolation are claimed.

The structural schema is `schemas/experimental_protocol_v0_1.schema.json` (input protocol and frozen design). Runtime validation additionally enforces effective configurations, strict cutoff ordering, uniqueness and separation, nonadversarial S0, source digests, and partition integrity.

## 5. Executed engineering verification

On the engineering allocation, all 78 reservations were verified; 54 permitted worlds (648 station-world objects) were actually generated across TRAIN, DEVELOPMENT and CALIBRATION, and each partition passed `PARTITION_ALLOCATION_AND_INTEGRITY_MATCH` with an independently retained expected manifest digest. The 24 held-out reservations were not generated. Design replay returned `DESIGN_REPLAY_MATCH`. A TRAIN S4 station was successfully processed by the existing five-method public comparison. The candidate design was inspected only. Both protocol inputs and the generated engineering design passed Draft 2020-12 schema validation. The complete suite passed 987 tests (936 existing and 51 new). Symlink tests may be skipped on Windows without the necessary privilege; see the private guide.

## 6. Remaining qualification

The design lock deliberately has scope `DESIGN_FROZEN_NOT_EXPERIMENT_QUALIFIED`. Before final evaluation, resolve the precision-based allocation, exact PR-AUC convention and empty-class handling, qualified trained model and calibration digests, consensus likelihood/outside model qualification, matched coverage grid/tolerance, independent explanation checklist, H5 feedback/phase/loss definition, final robustness/sensitivity grid, computational budgets/failure estimands, and statistical analysis lock. No report label has been exported for learning, no model trained, no calibration fitted, no held-out world generated, and no hypothesis endpoint estimated by this milestone. See Chapter 10 for the governing scientific protocol; do not report engineering checks as Chapter 11 findings.
