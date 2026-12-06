# Step 5.3 — Risk–Coverage Qualification (v0.6.2)

## Scope and fixed protocol

This investigation addresses Chapter 7's robust decision operator and Chapter 10 §§10.6.2 and 10.7.1. It is not final H2/H3 evaluation. G04 and G05 remain blocked; G08 requires final sensitivity review. G03 and the Step 5.1 reproducibility/audit reservations remain open. Neither Step 5.2 likelihood family is scientifically qualified. No report-manipulation probability enters the consensus likelihood.

`configs/step5_3_risk_coverage.json` is a fixed, digest-checked policy. The plan binds the externally supplied, audited Step 5.2 `fitted/fit.json` and checks its plan, producer, grid and within-family selection. It does not refit or independently re-verify its TRAIN data; the trusted operator supplies the prior audit digest. The design uses 36 new worlds (four per regime-phase stratum, twelve stations per world), disjoint seeds and world identities across the historical smoke, candidate, adaptive, risk and dependence designs, including their reserved slots. QUALIFICATION is the only exposed logical role, implemented as a separate engineering DEVELOPMENT allocation; no final held-out role is opened. This is application-level role separation under a trusted local operator, not an OS security boundary.

The lower-probability grid is {0.50, 0.70, 0.90}; the robust-margin grid is {0.05, 0.10, 0.20}. The fixed primary point is (0.70, 0.10), and the primary H3 diagnostic comparator is SELECTIVE_0.70. Documentary grade 0.50, two documented groups, full-vector feasibility on the projected candidate simplex and visible mandatory review are not relaxed. The finite-model margin compares the candidate to every competing candidate and OUTSIDE *within the same model*, then minimizes across models. The existing operator's tolerance and strict positive margin are preserved. A compact grid evaluator reuses the invariant documentary gates and robust lower bound/margin; the primary point is checked against the native operator on every evaluated scenario. Tests also compare all grid points on constructed cases.

## Policy separation

- OPERATIONAL is the existing observable-only decision operator, with no qualified likelihood family. No automatic validation is authorized. With positive-only shared-origin links, COMMON is admissible for every nonempty eligible report set, and at most one documentary group exists in that scenario. The robust requirement of two documented groups therefore cannot hold, independently of the probability thresholds. This structural ceiling is specific to the current public contract and policy.
- EXTREMES uses both Step 5.2 families and all nine likelihood grid points under DISCLOSED and COMMON (one partition when identical). It is a finite conditional diagnostic, not exhaustive provenance uncertainty.
- ALL_COARSENINGS enumerates every coarsening of the disclosed components when their count is at most four. The same two-family, nine-point grid is used for every partition, at most 270 models per station. Larger sets are explicitly marked COARSENING_BUDGET_EXCEEDED; no truncated family is passed off as exhaustive. No validation is authorized in that case. The all-case metric records these as incomplete diagnostics, not ordinary abstentions. Bounds are finite-family bounds, not bounds over arbitrary likelihoods or all conditional dependence structures.
- DISCLOSED uses the two-family full likelihood grid only on the observed partition. This conditional diagnostic assumes the disclosed components are the groups in the model, which the public contract does not establish.
- TRUE_ORIGIN uses the restricted true-origin partition, only after public commitment verification and truth release. It uses the same two-family grid and preserves the public review rule. If the oracle partition contradicts a disclosed positive link, the diagnostic is marked incomplete instead of bypassing the operator's partition contract. True origins do not establish conditional independence.
- B1 is the unchanged native baseline with native output and failure checks. FORCED selects the highest central REFERENCE–DISCLOSED posterior among feasible enumerated hypotheses (lexical hypothesis-ID tie rule). It abstains if none exists, and deliberately bypasses review, documentary and OUTSIDE competition gates. SELECTIVE_{0.50,0.70,0.90} applies the specified central posterior threshold to the same candidate, not a calibrated confidence guarantee. These are diagnostic comparators, not authorized operational decisions.

## Metrics and matching

For all eligible station-contests, including no-report and incomplete diagnostic cases, C=validated/N and W=wrong validated/N. Conditional error R=wrong validated/validated is null at zero coverage; W=C*R when C is positive. Failures and budget skips are separate from intentional withholding. An incomplete diagnostic's C and W count only actual outputs, not imputed outcomes for missing calculations. No risk contrast is produced when either execution is incomplete. No timeout supervisor or final failure estimand is claimed.

The report retains pooled counts and rates overall and per regime and world. H2 uses equal weights for the means of paired world wrong-incidence contrasts B1 minus OPERATIONAL in S3 and S4, without complete-case deletion or zero-imputation. It is a descriptive diagnostic; zero operational coverage rules out a useful superiority interpretation. H3 uses S5, the primary OPERATIONAL/SELECTIVE_0.70 pair and its FORCED companion; positive coverage is mandatory for both, the coverage gap must be at most 0.05 (integer-count check on the same population), and incomplete executions invalidate the comparison. The report retains the primary per-world matches and all nine prespecified same-lower-threshold conditional pairs per scenario on pooled S5. No post-hoc matching, random downsampling, interpolation, threshold optimization or claim of a common coverage target is made. World-level uncertainty and final matched-coverage design remain open at Step 5.6. Twelve-station worlds have discrete coverage increments of 1/12, so a 0.05 tolerance effectively demands exact counts within each world.

## Reference campaign (Linux, Python 3.13.5, NumPy 2.3.5)

The following are qualification diagnostics, not Chapter 11 final tests. All 432 stations were committed publicly and scored after release tick 1001. The primary results were:

| Policy | Validated | Wrong | Incomplete | Coverage | Conditional error |
|---|---:|---:|---:|---:|---:|
| B1 | 245 | 50 | 0 | 0.567130 | 0.204082 |
| OPERATIONAL | 0 | 0 | 0 | 0 | undefined |
| EXTREMES | 0 | 0 | 0 | 0 | undefined |
| ALL_COARSENINGS | 0 | 0 | 202 | 0 (observed) | undefined |
| DISCLOSED | 262 | 42 | 0 | 0.606481 | 0.160305 |
| TRUE_ORIGIN | 232 | 36 | 0 | 0.537037 | 0.155172 |
| FORCED | 408 | 85 | 0 | 0.944444 | 0.208333 |
| SELECTIVE_0.50 | 368 | 62 | 0 | 0.851852 | 0.168478 |
| SELECTIVE_0.70 | 367 | 62 | 0 | 0.849537 | 0.168937 |
| SELECTIVE_0.90 | 362 | 60 | 0 | 0.837963 | 0.165746 |

In DISCLOSED, 263 stations have at least one feasible hypothesis with two sufficiently documented groups and no mandatory review; 323 have a hypothesis meeting the probability and margin conditions without review (ignoring documentary sufficiency). These are separate ceilings, not additive counts or a qualified coverage estimate. The mutually exclusive first blocker diagnostic counts 24 no feasible vector, 46 mandatory review, 99 insufficient documentary groups, 1 probability/margin/joint requirement, and 262 conditional acceptances. The oracle documentary ceiling is 233, with no incompatible disclosed links in this run. The actual operational ceiling remains zero under the current positive-only provenance contract. OUTSIDE contains the projected authentic result in 74 stations.

The full coarsening grid is evaluated on 230 stations; 202 exceed the four-component limit. From the committed compact assessments, the enumerated subset contains 25,128 conditional models (17,352 in addition to the two-extreme family), with lower bounds strictly reduced by more than 1e-12 on 33 stations and robust margins reduced on 16. These comparisons do not cover the 202 skipped stations or unmodeled likelihoods; no default status changes in the evaluated subset. All nine threshold/margin combinations produce identical validation counts for the conditional scenarios on this population. No additional search follows from these observations.

On S3/S4 (8 worlds, 96 stations), B1 validates 66 and is wrong on 39; OPERATIONAL validates none. The equal-regime mean incidence difference is +0.40625, not evidence of useful resistance to manipulation by itself. On S5 (4 worlds, 48 stations), FORCED validates 24 (4 wrong), SELECTIVE_0.70 validates 21 (1 wrong), DISCLOSED and TRUE_ORIGIN each validate 2 (0 wrong), and OPERATIONAL validates none. The primary H3 contrast and all four world pairs are undefined. None of the conditional same-threshold pairs is estimable at the fixed tolerance; ALL_COARSENINGS also has 30 skipped S5 stations. No positive matched coverage is established.

## Artefacts, replay and stopping rule

The six `experiment-risk-coverage-*` commands freeze the plan, prepare the only logical population, persist public predictions, replay them, score after digest-checked commitment, and replay the restricted report. `plan/plan.json` and `plan/design.json`, `commit/commit.json`, `report/report.json` are canonical JSON. Every stage binds the Step 5.2 fit and externally supplied plan/commit/partition hashes. Public prediction replay accesses no restricted store. Restricted scoring checks the full partition, joins exact identities and derives oracle diagnostics only after public commitment replay. The report contains oracle diagnostics; it is not a public prediction artefact. Final scientific generation/evaluation flags are false throughout.

The investigation stops at the fixed grid and budget. Its disposition is `NO_DEFENSIBLE_POSITIVE_COVERAGE_H3_NOT_ESTIMABLE`. No threshold reduction or deletion of COMMON is justified. A positive operational coverage claim would require defensible new public provenance information and a qualified probability family, or an explicit amendment of the scientific question. A reduced-scope experiment cannot silently omit H3; independent authorization is still required. Final resource ceilings, failure supervision, independent explanation checking and cross-environment qualification remain open.
