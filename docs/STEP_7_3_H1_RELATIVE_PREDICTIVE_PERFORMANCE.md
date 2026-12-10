# Step 7.3 — H1: Relative Predictive Performance

Version 0.8.2. Scope: `FINAL_DIAGNOSTIC_LOCAL_NOT_CONFIRMATORY`. This step performs the previously locked local diagnostic H1 analysis, not a new confirmatory evaluation, new training, or generation. H2/H3/H4 statuses, all twelve gates and G11 remain unchanged. Holm adjustment is deferred to Step 7.7 (fixed five slots); no confirmatory verdict or rejection is produced. The implementation conventions below are fixed for this analysis and do not replace the pre-execution amendment.

## Inputs and integrity

Start at Step 7.2 commit `8d524bf0f16cff8a231c7bb809cfd4b69e2b8a5c`. Read only the pinned Step 7.1 and Step 7.2 archives. `load_parent` checks the contract and original analytical lock; the analyzer checks the complete Step 7.2 archive digest, safe unique member names, its archive inventory and every member digest, extraction manifest pin, local extractor/schema hashes, source bindings and scientific flags. The Step 6.3 campaign pin is inherited through the validated extraction; this is not a new run of the Step 6.3 auditor. The three input tables are `risk_reports.jsonl`, `worlds.jsonl` and `units.jsonl`. Per-row lineage is retained in the pinned input and report identifies their hashes. Replay observations are never pooled. No modifications to frozen `src/`, `configs/`, Step 7.1/7.2 code or data.

Require complete fixed-world status, zero prediction/fit failures, identical method key sets, finite scores/probabilities, valid labels and alerts, unique (world, station, report) keys, matching group/role/eligibility, and all world/report denominators. Reject missing or invalid required inputs; no endpoint inference, deletion, imputation or regeneration. Retain the source archive unchanged on failure. Primary S1/S2 contain 201 worlds each and 10,100/10,256 reports; S0 contains 20 worlds and 1,002 reports. Worlds without positives are not discarded. This is report-level intentional synthetic manipulation discrimination, not station-level consensus performance or real-election fraud detection.

## Estimand and bootstrap

Fusion minus enriched logit is the only primary comparator. Use exact equality of archived raw scores, descending score groups; AP = sum of (positive count in tie group / total positives) times cumulative precision. Both classes must occur in the pooled stratum; undefined AP is null. Do not round scores, refit calibrators, reselect thresholds or pool regimes. Primary effect is the arithmetic mean of the two within-regime pooled AP differences. Sensitivity comparators are enriched SVM and legacy proxy logit, using identical data and bootstrap indices. No secondary p-values. These contrasts cannot substitute for H1.

The efficient implementation maps exact float score groups and counts integer world multiplicities using NumPy bincount, then uses cumulative integer totals and `math.fsum` of terms in the same arithmetic order as historical `statistical_pilot.weighted_ap`. Independent reference checks use that unmodified historical function. Independent worlds are ordered lexicographically; draw-major S1 then S2, sample n indices with replacement using `Generator(PCG64(seed))`; seed is SHA-256 canonical JSON namespace derivation per Step 7.1 (`20261208110002`, key `H1`). Each method uses the same indices. 9,999 draws, retain undefined draws as null, no redraw. Store SHA-256 of the canonical index array for each stratum/draw and the world ID ordering in the report, sufficient to regenerate exact indices. Equal regime weight even when report counts differ.

Report raw double-precision effects, conditional-defined marginal percentile interval with floor(.025*(m-1)) and ceil(.975*(m-1)), no interpolation. If observed endpoint undefined, >1% undefined draws, or zero spread, p and interval null. Approximate centered p = (1 + undefined + count(D* - observed >= observed))/(B+1), matching `final_lock.centered_bootstrap_p`. Bootstrap sample SD measures uncertainty, SD/sqrt(m) is Monte Carlo SE of bootstrap mean (not SE of the original AP estimate); approximate p Monte Carlo SE sqrt(p*(1-p)/B) is descriptive only. No new significance cutoff or practical effect margin is introduced. Report all 9,999 draws and no confirmatory conclusions.

## Companion diagnostics

Prevalence and class-empty/all-positive world counts by regime; use stored alerts for confusion counts, precision, recall, FPR and false-alert incidence (FP/all reports). Undefined ratios are null, never zero by convenience. S0 has no positives: AP and recall undefined, no PR curve. PR points include initial precision 1, recall 0, null threshold, then one point per exact score tie group with cumulative TP/FP; no smoothing. Brier, log loss and ECE use the historical risk_models.calibration_metrics conventions (10 equal-width probability bins; 1e-12 clipping only for log loss; round these companion metrics to 12 decimals). No operational calibration claim. Nominal intrinsic and observable coherence fractions use archived counts / reports generated; S0 and S1 strictly >80% for both, report any failure without substitution; S2 has the predeclared stress exception. No additional independent replicates from reports or replay.

## Outputs and acceptance

A fresh directory under `outputs/` contains `h1-report.json` (metrics, primary and secondary estimates, population, source pins, world order), `bootstrap-draws.jsonl` (all draws and paired index digests), `precision-recall.jsonl` (exact threshold points), and `h1-manifest.json` (inventory, analyzer/schema hashes and actual environment). Canonical UTF-8 JSON with LF. Manifest written last; incomplete directories are not accepted. `verify` recomputes all four files in temporary storage and requires exact equality plus original manifest SHA-256. Keep the same environment, thread settings and package versions for local replay. Linux and Windows manifests intentionally differ because environment is recorded; report and dataset hashes may match, but do not assume exact cross-platform numerical agreement. Preserve discrepancies for review without relaxing the locked tolerance or changing seeds. No independent scientific authorization is claimed.

Windows PowerShell (from repo root, with venv active):

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
python -m pip install -e . --no-deps
python -m pytest tests/test_phase7_h1_analysis.py -q
python -m pytest -q
$base = "C:\dev\hci-dec-research"
$parent71 = "$base\outputs\step7-1\step7-1-audit.zip"
$parent72 = "$base\outputs\step7-2\step7-2-audit.zip"
$h1Out = "$base\outputs\step7-3\data"
$args73 = @("--analysis-audit", $parent71, "--extraction-audit", $parent72, "--out", $h1Out)
python tools/phase7_h1_analysis.py analyze @args73
$manifestHash = (Get-FileHash -Algorithm SHA256 -LiteralPath "$h1Out\h1-manifest.json").Hash.ToLowerInvariant()
python tools/phase7_h1_analysis.py verify @args73 --expected-manifest-sha256 $manifestHash
```

Stop if any command fails, retain evidence. Compare independently computed digest with analyze output before verify. Return full test results, both CLI JSON outputs and all four H1 output files for review prior to commit/archive. Local same-environment replay required; Linux reference is a cross-check, not a new acceptance tolerance.
