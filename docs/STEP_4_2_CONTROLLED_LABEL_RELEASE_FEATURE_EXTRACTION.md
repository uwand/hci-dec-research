# Step 4.2 — Controlled Label Release and Feature Extraction

**Release:** repository 0.5.1; bundle format `supervised-data-0.1`; extractor `fixed-cutoff-features-0.1`.

## 1. Scientific scope

Chapter 6, particularly Sections 6.3 and 6.5, distinguishes integrity findings, descriptive anomalies, missing information and supervised manipulation-risk estimation. Chapter 8, Sections 8.3–8.4, requires temporal admissibility and preservation of pre-update information. Chapter 9 separates observable inputs from authentic results and generating-mechanism labels; Sections 10.4, 10.5.1 and 10.9 define matched classifier inputs, label semantics and controlled release. This step provides the data interface for supervised development, not a fitted classifier or a hypothesis test.

The Step 4.1 frozen design and its five disjoint allocations remain unchanged. TRAIN fits candidate models; DEVELOPMENT selects models and operating points; CALIBRATION fits calibration mappings only. EVALUATION and ROBUSTNESS remain inaccessible through the new interface. The ENGINEERING design is a smoke fixture, not the final study. No final sample size or qualification decision is made here.

## 2. Responsibilities and access boundaries

| Module | Input | Output |
| --- | --- | --- |
| `experiment/features.py` | Frozen design, expected design digest, allowed partition's public files | Public feature rows and manifest |
| `experiment/labels.py` | Trusted operator, verified feature bundle, allocated partition and its expected manifest digest, explicit synthetic release and authorization times | Minimal authorized binary labels |
| `experiment/dataset.py` | Frozen design, committed feature and label bundles and their expected digests, authorized cutoff | Joined development dataset |
| `experiment/artifacts.py` | Local bundles | Strict structural checks, canonical serialization, scoped joins, predictor projection |

`extract_context` accepts only an immutable `ConsensusContext`. Extraction reads the three public artifacts per world and does not open the world manifest (which includes latent counts), generator configuration, ground truth or hidden-label file. It routes worlds using the frozen design. The design includes generator seeds and scenario parameters; those are operator routing metadata, not prediction inputs. The label authority separately checks source allocation and integrity through the existing restricted `verify_partition`, which reads both sealed stores. Only that operator pathway releases labels; the learner-side builder and loader do not take a world directory. A public-only copy of the allocated directory structure is sufficient for feature replay.

The feature producer reads the complete public event log to check its structure and source digest. Only the authorized prefix reaches the normalized snapshot. Full-file hashes are audit metadata; a later event can change the source hash without changing an earlier feature vector. This is not an online transport or an OS-level information-flow sandbox. The operator is trusted and files must remain stable throughout a single-writer invocation.

## 3. Observation unit and feature contract

One row per distinct eligible report visible at the fixed cutoff in the design, using the latest visible revision. Unreceived reports and ineligible reports are excluded; neither receives a label in this release. Visible and excluded report counts and the full station-snapshot count are recorded, including empty snapshots. Redelivery does not create a new row. This eligibility convention is fixed for this development bundle version; it must be carried into the eventual H1 evaluation population or explicitly revised before final qualification. Ineligible public observations can remain in the context used by the existing screening rules.

The key `(design_sha256, world_id, report_id)` is unique within and across the allowed partitions of a design. Report IDs are world-local; repeated IDs in different worlds are expected. The report and snapshot digests use the existing Phase 3 canonical serialization. A label is bound to the digest of the entire committed feature row, including both digests, cutoff, scoped identity and feature values. A change to a report revision, snapshot, or feature vector invalidates that binding.

Predictor fields are ordered as follows:

| Feature ID | Meaning | Missing value |
| --- | --- | --- |
| `integrity_violation_fraction` | Fraction of failed decidable integrity checks | null if no check is decidable |
| `candidate_missing_fraction` | Fraction of candidate fields not observed | Computable for every normalized report |
| `cross_component_disagreement` | Bounded discrepancy relative to other qualifying disclosed components | null when no adequate reference exists |
| `documentary_quality_deficit` | One minus the complete-evidence fuzzy minimum | null when complete documentary assessment is unavailable |

All available values are finite in [0,1]. Missing values are JSON null, not zero. The existing Step 3.3 definitions and uncalibrated rules remain unchanged. This step does not impute missing values, fit scalers, estimate probabilities or create authenticity targets. The next step must fit preprocessing on TRAIN only, then reuse it unchanged on DEVELOPMENT/CALIBRATION. `predictor_values` returns only these four values in the declared order. IDs, world/partition/regime, seeds, hashes, labels, release timing and station metadata are not predictors. `load_dataset` returns `(scoped_identity, nullable_predictor_tuple, binary_target)` tuples and requires an explicit permitted role and an as-of minute. This is a role-checked data API, not an adversarial security boundary.

## 4. Controlled offline release

The target is exactly `int(hidden_label.is_manipulated)` for the matched world and report. Ordinary errors, documentary errors and partial observations do not by themselves make a report positive. No authentic vote vector, true origin group, generating-mechanism subtype, ordinary-error flag, truth-match field or hidden correction outcome is released. The existing simulator permits corrections of non-manipulated reports only, so the report-level generating-mechanism label remains applicable to the latest visible revision. That assumption must be reconsidered if the simulation permits changing mechanism labels across revisions.

The operator explicitly supplies `--release-minute` and `--as-of`; the constraint is `fixed_cutoff < release_minute <= authorized_as_of_minute`. The public features must already be committed and are replayed before restricted verification. The authority then verifies the anchored Step 4.1 partition and projects only labels for rows in that bundle. The join requires `dataset_as_of >= authorized_as_of_minute`, identical design, partition and cutoff, the exact feature-manifest digest and a one-to-one population match. Missing, duplicate, extra, mis-scoped or differently bound labels fail closed. A missing class is not fabricated; a valid empty dataset is retained as empty and must not be silently fitted.

The reference offline authorization is cutoff 1000, release 1001, as-of 1001. These are synthetic times, not wall-clock timestamps or a prespecified H5 feedback schedule. Step 4.2 has no sequential prediction, no prequential loss, no adaptive training and no independent signer or cumulative release ledger. For H5, a separate controlled temporal release policy will have to preserve test-before-update, match the feedback budget and allow only the frozen online policy to evolve. The original Step 3.6 fixture contract remains unchanged; it does not admit CALIBRATION labels into adaptation.

## 5. Bundle format and verification

Each fresh output directory contains exactly two files: `manifest.json` and `features.jsonl`, `labels.jsonl` or `dataset.jsonl`. Files use sorted compact JSON, UTF-8, no nonfinite values and one LF per object. Empty JSONL has zero bytes. Manifest SHA-256 is the hash of the exact canonical manifest bytes; `rows_sha256` is the hash of the JSONL bytes. The manifest records versions, population counts, partition role, source commitments and parent-bundle commitments. Feature manifests additionally bind normalized source-code digests of the extractor and feature-producing dependencies, rule versions and the three public-file hashes per world. Release manifests bind the existing partition manifest; dataset manifests bind the exact feature and label manifests. Row schemas are disjoint and reject unknown fields.

| Command | Required source arguments in addition to design, expected-design and partition |
| --- | --- |
| `experiment-features-build` | `--run`, `--out` |
| `experiment-features-verify` | `--run`, `--features`, `--expected-features` |
| `experiment-labels-release` | `--run`, `--expected-partition`, `--features`, `--expected-features`, `--release-minute`, `--as-of`, `--out` |
| `experiment-labels-verify` | Same as release, replacing `--out` with `--labels`, `--expected-labels` |
| `experiment-dataset-build` | `--features`, `--expected-features`, `--labels`, `--expected-labels`, `--as-of`, `--out` |
| `experiment-dataset-verify` | Same as build, replacing `--out` with `--dataset`, `--expected-dataset` |

Verification compares the stored canonical data to a complete replay of the corresponding pathway. The operator's release replay checks the generating-mechanism targets against the anchored restricted source. Dataset replay checks the join, not the truth of an independently forged label. A rehashed label flip can be detected by authority replay; a learner alone cannot establish authenticity of arbitrary rehashed labels. Expected digests must be retained outside the bundle, under the operator's control. Passing a digest returned by the same local run verifies the anchor and replay, but is not independent signature authentication. A signature system, OS permissions, concurrent mutation protection, durable append-only storage and controlled H5 release scheduling remain separate work. Directory publication stages locally and refuses overwrites or overlap with input folders. Symlink paths are rejected; trusted storage without concurrent changes is assumed.

`docs/schemas/supervised_data_v0_1.schema.json` describes the three manifests and three row types (Draft 2020-12). Cross-row invariants, temporal comparisons, canonical bytes, digest checks and deterministic replay are checked by Python. No new execution dependency is introduced. This implementation materializes a partition's rows in memory; resource budgets and streaming for full candidate-study scale remain to be qualified.

## 6. Engineering reference (Step 4.1 smoke design)

Design SHA-256: `41667612f9d19e7bc52dd1bcb2321d6083261dba9111f2efd65e210365a22302`.

| Partition | Worlds | Station snapshots | Rows | Positive | Negative | Missing cross-component disagreement |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TRAIN | 18 | 216 | 1074 | 197 | 877 | 274 |
| DEVELOPMENT | 18 | 216 | 1048 | 215 | 833 | 292 |
| CALIBRATION | 18 | 216 | 1075 | 222 | 853 | 243 |
| Total | 54 | 648 | 3197 | 634 | 2563 | 809 |

For this reference, all visible reports are eligible and the other three features have no null values at cutoff 1000; observed zero is still not missingness. Early-cutoff tests exercise unavailable evidence and later report corrections. S0 is all negative by construction. S1 has only 3, 1 and 0 positives in TRAIN, DEVELOPMENT and CALIBRATION respectively in the smoke design: these small samples are inadequate for reliable regime-specific scientific calibration. World-level identity is retained for future paired and stratified analysis. The sample counts are not independent world replications and the pooled prevalence is not an estimated electoral prevalence.

The three replay statuses are `PUBLIC_FEATURE_REPLAY_MATCH`, `AUTHORIZED_LABEL_RELEASE_REPLAY_MATCH`, and `SUPERVISED_DATASET_REPLAY_MATCH`. Exact manifest digests can differ between environments because partition manifests include runtime metadata. Feature and label rows are separately hashed to distinguish actual content changes from provenance metadata changes. No EVALUATION or ROBUSTNESS generation, no H1–H5 metric, and no model fitting occur in this step.

The final Linux verification completed 1,042 tests (987 existing and 55 new), including the symlink tests. All 9,600 JSON objects (three row sets of 3,197 and nine manifests) passed the bundled Draft 2020-12 schema. The six eligible S4 TRAIN report feature rows match the previously supplied Windows certificate in their feature values, report fingerprints and snapshot fingerprint. The Windows source partition manifests are not available in this environment; the end-to-end tests use the locally regenerated partitions from the same frozen design.
