# Step 4.3 — Supervised Risk Models and Calibration (0.5.2)

## Scope and scientific contract

This step instantiates supervised report-level manipulation-risk models using the authorized fixed-cutoff datasets of Step 4.2. It implements a development workflow, not a qualified held-out experiment. The estimand is the binary synthetic manipulation mechanism (Chapter 6, §§6.5, 6.9; Chapter 10, §§10.4, 10.5.1, 10.6.1). Ordinary errors remain negative labels. A report-risk estimate is neither a probability of an authentic electoral vector nor proof of fraud. The fixed consensus, provenance gates, explanation certificates and Step 3.6 adaptive screening are unchanged. No EVALUATION or ROBUSTNESS source is opened by these commands.

## Predictors and preprocessing

The four ordered nullable public predictors are `integrity_violation_fraction`, `candidate_missing_fraction`, `cross_component_disagreement`, `documentary_quality_deficit`. Metadata, labels, world IDs, generation parameters and fingerprints are not predictors. TRAIN medians impute missing numeric values, with a separate missingness indicator for each input; entirely missing TRAIN columns use the declared placeholder 0.5. Means and population standard deviations are fitted on TRAIN; scales at or below 1e-10 become 1.0. No statistic from DEVELOPMENT or CALIBRATION is used in this preprocessing. Fitted models can emit a score for an all-missing vector through their missingness representation; this is not evidence of sufficient information for electoral validation.

## Model families and finite selection budget

* INTEGRITY: binary score of any observed integrity violation; unavailable when the integrity fraction is missing.
* PATTERN: mean of the available missing-candidate fraction and cross-component disagreement; unavailable when both are missing.
* FUZZY: documentary deficit, unavailable when absent.
* LOGISTIC: regularized logistic regression on the four imputed features and four indicators.
* SVM: linear squared-hinge margin model on the same eight inputs. The loss is half the squared positive part of `1 - (2y-1)s`.
* HCI-DEC: initial supervised logistic fusion on the same eight inputs plus three interactions between the integrity value I, pattern mean P (the mean of the two imputed pattern inputs), and documentary deficit Q: I*P, I*Q, P*Q, formed before standardization. This is a restricted implementation choice under the modular hybrid assessment of Chapter 6, not a claim to instantiate every theoretical detector or a learned probabilistic consensus model.

The supervised objectives use mean weighted logistic cross-entropy or mean weighted squared-hinge loss plus `ridge * ||w||² / 2`, including the intercept. The positive-class weight is 1 or 3, negative-class weight 1, ridge 0.01 or 0.1; four configurations per family, twelve total. A deterministic damped Newton optimizer with at most 200 iterations, 50 line-search trials per iteration and gradient infinity-norm tolerance 1e-8 fails closed on nonconvergence. Parameters and ranks are rounded to 12 decimal places. No random split or random initialization is used. Both classes must be present in TRAIN and pooled DEVELOPMENT S1/S2. All TRAIN regimes enter fitting; selection pools the eligible reports of S1 and S2 in DEVELOPMENT with equal report weights. This pooled development criterion is not the final paired world-level estimand.

AP is the step-wise average precision: sum over unique descending score thresholds of the precision at that threshold times the increment in recall, with tied scores grouped. No positives, empty data, or any unavailable score gives null AP; an all-positive sample with complete scores has AP 1 but cannot qualify a discrimination contrast. Selection uses maximum AP, then stronger regularization, then lower positive weight. The strongest individual is selected from the five nonhybrid methods with defined AP; exact AP ties use lexicographic method ID. Missing scores are counted; the method is not eligible for selection if primary AP is unavailable. No score is invented for an unavailable deterministic detector. All selected models get a raw-score threshold minimizing (FNR+FPR)/2 on DEVELOPMENT S1/S2, with a conservative tie rule (higher threshold, including the no-alert option). A null threshold within a non-null operating point explicitly means no alert. A null operating point means selection unavailable. Diagnostic metrics are computed for pooled and per-regime development populations; conditional recall/FPR are null for missing score populations and undefined denominators. Precision is among scored alerts. No alert threshold is selected from CALIBRATION.

## Calibration

After selection is committed, the operator supplies its expected digest and the distinct CALIBRATION dataset digest. Only CALIBRATION enters this operation. For each of LOGISTIC, SVM, HCI-DEC, fit an unweighted, regularized sigmoid mapping of the selected raw score: `p = sigmoid(a + b*(s-mean)/scale)`, with mean/scale fitted on CALIBRATION, scale floor as above, ridge 0.001 including intercept, and b >= 0. If the unconstrained optimum has negative slope, fit the intercept-only boundary model. Both classes are required in pooled CALIBRATION. There is one pooled mapping per model, not a separate mapping per scenario. The original classifier and raw-score operating point remain frozen. A zero slope yields a constant mapping; alerts still use the committed raw ranks. INTEGRITY, PATTERN and FUZZY remain uncalibrated scores (probability null), even when they are strongest comparators.

Report Brier, log loss (clipped only in the log at 1e-12), ten equal-width reliability bins, and ECE, pooled and by regime. These are **in-sample calibration-fit diagnostics**, not independent calibration validation. Empty bins carry null means and frequencies. The probability status is `FITTED_NOT_INDEPENDENTLY_QUALIFIED`. A calibration fitted across regimes may be miscalibrated in any particular regime. S1 has zero CALIBRATION positives in the smoke design, which precludes reliable regime-specific qualification. Do not use these fitted probabilities as a likelihood for electoral truth.

## Interfaces and reproducibility

`experiment-risk-select` and `experiment-risk-select-verify` accept the frozen design, trusted TRAIN and DEVELOPMENT dataset manifest digests, and synthetic as-of time. Selection receives no CALIBRATION path. `experiment-risk-calibrate` and `experiment-risk-calibrate-verify` accept the committed selection and CALIBRATION dataset only, with their expected digests and the design/time. The corresponding replay statuses are `RISK_SELECTION_REPLAY_MATCH` and `RISK_CALIBRATION_REPLAY_MATCH`. Each output directory contains exactly one canonical JSON artifact (`selection.json` or `calibration.json`). Outputs are staged and published to a fresh destination. Model artifacts preserve ordered predictors, selected coefficients, imputation and scale parameters, all candidate AP values, operating points, source row and manifest digests, source-code digests and diagnostics. Calibration binds the exact selection digest. Verification rebuilds the appropriate artifact and compares canonical bytes, not just hashes.

`experiment-risk-predict` requires the two trusted artifact digests and a JSON array of four nullable public values. No dataset, world or label path is accepted. It emits six raw scores, alerts, and nullable calibrated manipulation probabilities. It is a standalone model consumer; integration into public report-level inference and consensus requires later steps. The program validates prediction-critical fields when loading artifacts. The replay contract additionally verifies all candidate and diagnostic fields. A caller must retain independently trusted expected digests; these are not signatures or an OS-level sandbox. Source-code digests use normalized text line endings. Exact replay is required within the compatible local runtime. The archive of a final experiment must also preserve Python, NumPy and BLAS versions and hardware; different numerical implementations may introduce tiny differences even with fixed precision. Do not substitute Linux manifest anchors for local ones. Differences due to parent manifests are expected; numerical differences must be audited before qualification.

Schema: `docs/schemas/supervised_risk_v0_1.schema.json` (Draft 2020-12). Runtime checks additionally enforce partition roles, artifact linkage, shapes, numerical domains and deterministic replay.

## Engineering reference

Smoke design `41667612f9d19e7bc52dd1bcb2321d6083261dba9111f2efd65e210365a22302`. The regenerated Step 4.2 dataset row hashes match the audited Windows row hashes. TRAIN 1074 (197 positive), DEVELOPMENT 1048 (215 positive), CALIBRATION 1075 (222 positive). Pooled S1/S2 DEVELOPMENT: 241 reports, 19 positives. AP results:

| Model | AP | Balanced error at selected threshold |
|---|---:|---:|
| INTEGRITY | 0.077613 | 0.500000 |
| PATTERN | 0.244902 | 0.132172 |
| FUZZY | 0.089370 | 0.422001 |
| LOGISTIC | 0.063263 | 0.478307 |
| SVM | 0.065237 | 0.478307 |
| HCI-DEC | 0.067741 | 0.485657 |

PATTERN is the strongest individual. Selected `(ridge, positive_weight)` are LOGISTIC `(0.1, 1)`, SVM `(0.01, 1)`, HCI-DEC `(0.1, 1)`. Pooled calibration-fit Brier scores: 0.162067909750, 0.161560227263, 0.161862708430 respectively. These results document the weaker initial fusion; no post-hoc grid changes were made to improve its ranking. Engineering smoke results are not evidence for or against H1. Pooled calibration is not an independent performance estimate. Larger development pilots, prespecified feature/architecture comparisons and independent calibration assessment remain necessary before final qualification; the final paired world-level analysis and class-empty policy remain to be locked in Steps 4.6–4.7. H2–H5 are not tested here. The design remains frozen but not experiment-qualified.

## Limitations

The current fit is memory-resident and uses an illustrative feature representation, fixed finite grid and simple linear/fusion families. It does not train neural detectors, estimate source likelihoods, alter consensus validation, model weak labels, or implement adaptive recalibration. It does not enforce actual OS access controls or establish label authenticity. Future H5 work must use authorized temporal feedback and independent post-drift scoring. Computational budgets and timing measurements on the candidate study require later qualification. The smoke workflow can be reproduced using the commands in the private guide; the original Step 4.1 and 4.2 artifacts are reused unchanged.
