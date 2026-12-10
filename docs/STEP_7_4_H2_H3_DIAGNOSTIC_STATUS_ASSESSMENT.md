# Step 7.4 — H2 and H3: Diagnostic Status Assessment (v0.8.3)

## Scope and inputs

Historical diagnostic assessment only. No new statistical tests, bootstrap, fit, simulation, seed substitution, pooling, hold-out access, or scientific qualification. H2 is `HISTORICAL_ONLY`; H3 is `NOT_ESTIMABLE`. The five-slot Holm family remains fixed; raw/adjusted p-values for H2/H3 are null, not empirical ones. Preserve all gate states and numerical reservations. Step 7.1 and Step 7.2 sources remain unchanged, as do frozen sources/configs. The source commit is the closed Step 7.3 baseline `026984f4893e5048cdebec33cb2f6ec28d565d14`.

Read the pinned Step 7.1 archive, the original Step 5.3b and Step 5.6 archives (their filenames may differ locally, but bytes must match). Validate archive hashes, member counts, safe normalized historical Windows names, CRC, exact selected report hashes, and the producer hashes of the historical statistical and likelihood implementations. No extraction of ZIP members onto disk. The Step 5.3b report-bound prediction commitment is opened only for checking the recorded lower bounds and statuses. The Step 5.6 report-bound score records for S3/S4/S5 (60 records) are opened only to reconcile denominators, statuses and archived aggregates; no new predictions or bootstrap. The Step 5.6 Linux reference is not another sample and is not reopened.

## H2

Use `analysis.H2`, `analysis.decisions.S3.RICH:1000`, and `analysis.decisions.S4.SPARSE:1000` from `run/report.json`. Historical B1 uses a candidate-wise 70% vote threshold on the projection. OPERATIONAL is review/abstain because the model/channel is not qualified. A validation in these metrics means a non-null numeric vector (conditional acceptance, not certification). N is all evaluated stations, V is validated, W is wrong validated. Coverage C=V/N; incidence I=W/N; conditional error R=W/V, undefined when V=0. Preserve all cases including abstentions and review. Validate all three ratios using the original 12-decimal convention, count/status reconciliation, and per-world aggregation. The historical H2 estimate is the equal-regime mean B1 minus OPERATIONAL incidence; copy the original pilot interval and bootstrap diagnostics verbatim. Do not calculate a new interval or p-value. Zero wrong-validation incidence with zero coverage does not establish useful validation, equal-coverage improvement, or lower conditional error. The result does not isolate the causal contribution of dependence awareness.

## H3

Use `analysis.H3` verbatim. The historical implementation defines its grid on S5/RICH:1000; the corresponding decision counts and 20 score records are read only to verify the denominator/coverage interpretation. The same-lower-threshold selective comparator is the forced vector selected under the central COMMON_UPSTREAM model with a confidence cutoff. The robust grid requires documentary and contributor gates, no review, a lower probability threshold and positive robust margin across all 27 models including OUTSIDE. A match requires no execution failure, positive coverage on both sides and absolute coverage gap <=0.05. Both-zero coverage is not an estimable match. All nine historical differences are null; retain them, do not replace with zeros. No estimate, interval or p-value.

## Structural context (not additional H2/H3 observations)

Use Step 5.3b `report/report.json`: nine arm/stratum groups (NOISY/RICH/SPARSE x DERIVED_HEAVY/MIXED/SAME_HEAVY), 240 snapshots each. The 2,160 snapshots include repeated arms of the same worlds, not 2,160 independent units. verify the report-bound `commit/commit.json`, the archived robust lower bounds across the 27-model family, zero operational/robust coverage and status counts; verify all 81 grid matches are undefined. Preserve documentary-only conditional passes, wrong passes, shared upstream counts, and supporting-object-bound categories per group. Distinct documentary objects do not prove independent upstream errors. Do not pool this context with S3/S4/S5.

The historical Step 5.3b structural argument uses a single common upstream latent U and uniform prior over feasible projected vectors: P(Y=h|E)=q P(U=h|E)+(1-q)/|Omega|. At q=0.4, 600 registered voters and three candidates, |Omega|=C(603,3), the upper bound is 0.4000000165011505. The maximum archived robust lower bound is 0.3999911307934866 (read from the pinned prediction commitment). Every frozen lower threshold is >=0.50. This is a model/grid-specific ceiling, not a universal impossibility result. The historical TRAIN-selected q does not authorize dropping the q=0.4 model; a future justified restriction would require a fresh, independently qualified protocol. No threshold or family is changed here. See the existing `docs/STEP_5_3B_ENRICHED_RISK_AND_CONSENSUS_MODEL_QUALIFICATION.md` and the hash-checked historical producer files for semantics.

## Commands (PowerShell)

From repository root, after installing version 0.8.3, set three thread environment variables to 1. Execute the full test suite. Then:

```powershell
$base = 'C:\dev\hci-dec-research'
$history = "$base\outputs\historical-audits"
$dest = "$base\outputs\step7-4\data"
$args74 = @('--analysis-audit', "$base\outputs\step7-1\step7-1-audit.zip", '--context-audit', "$history\step5-3b-audit.zip", '--pilot-audit', "$history\step5-6-audit.zip", '--out', $dest)
python tools/phase7_h2_h3_analysis.py assess @args74
$mh = (Get-FileHash -Algorithm SHA256 -LiteralPath "$dest\h2-h3-manifest.json").Hash.ToLowerInvariant()
python tools/phase7_h2_h3_analysis.py verify @args74 --expected-manifest-sha256 $mh
```

Destination must be fresh and under outputs/. The report is platform-independent canonical JSON and includes provenance for each historical source and score record. The manifest contains environment and source hashes; its cross-platform bytes may differ, unlike the report. `verify` reconstructs both files in a temporary directory and requires exact same-environment equality. A failed or incomplete run must not be used or overwritten. Preserve all results and report any discrepancy; no retrospective tolerance changes. Expected status `LOCAL_H2_H3_HISTORICAL_ASSESSMENT_COMPLETE_NO_NEW_INFERENCE`, replay `LOCAL_H2_H3_REPLAY_MATCH_NO_NEW_INFERENCE`. No new inferential p-values or new bootstrap draws. Scientific qualification remains NO-GO.
