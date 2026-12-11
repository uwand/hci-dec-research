# Step 7.6 — H5: Adaptive Predictive Performance (0.8.5)

Scope: FINAL_DIAGNOSTIC_LOCAL_NOT_CONFIRMATORY. Read-only archived primary predictions. No new worlds, model fits, threshold tuning, consensus computation or CDOP implementation. G11 and all gates remain unchanged. H4 veto remains in force.

## Estimand

For each independent reset trajectory, pool the same TRAIN_FEEDBACK reports from batches 3–6 and compute the mean squared probability error for each policy, using the archived probabilities and binary labels without additional rounding. Contrast STATIC minus GUARDED_CUMULATIVE; positive favors adaptation. Average trajectory contrasts equally within each pattern, then average ABRUPT, GRADUAL, RECURRENT equally. NO_DRIFT is a separate descriptive control using the same batches. Batch-level summaries use equal trajectory weights within each pattern; they are not a substitute for the primary report-weighted-within-trajectory estimand.

Sensitivity: STATIC minus each of GUARDED_SLIDING_2, SCHEDULED_CUMULATIVE, SCHEDULED_SLIDING_2. Same sampled indices, marginal intervals only, no secondary p-values. All comparisons are predictive loss, not operational consensus or absolute calibration. The synthetic complete feedback is released after prediction. The five policies have the same anchor, threshold and preprocessor. Guarded versus scheduled policies are descriptive comparisons, not an independently identified causal effect of the guard.

## Reproducibility

The analyzer verifies pinned Steps 7.1, 7.2, 6.3 and 7.5 archives. It reuses the extraction routine to match every adaptive row to the original primary campaign, including 400 state links, 480 batches, 72,151 feedback labels and 4,800 frozen consensus predictions; this is extraction replay, not experimental replay. It also checks the shared anchor, preprocessor and alert threshold. Missing or inconsistent inputs fail closed rather than selectively deleting observations. No replay observations enter the analysis. The locked H1 inference helper is reused and pinned. PCG64 seed derived using the H5 key, lexicographic trajectory order, draw-major ABRUPT/GRADUAL/RECURRENT, 9,999 draws with replacement. Conditional-defined percentile order statistics, centered one-sided diagnostic p, undefined draws count against rejection, >1% undefined or zero spread prohibits interval/test. Holm deferred to Step 7.7. No confirmatory rejection.

## Windows commands (repository root, PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
$env:MKL_NUM_THREADS="1"
python -m pip install -e . --no-deps
python -m pytest tests/test_phase7_h5_analysis.py -q
python -m pytest -q
$base="C:\dev\hci-dec-research"
$out="$base\outputs\step7-6\data"
$args76=@("--analysis-audit","$base\outputs\step7-1\step7-1-audit.zip","--extraction-audit","$base\outputs\step7-2\step7-2-audit.zip","--campaign-audit","$base\outputs\step6-3\step6-3-audit.zip","--predecessor-audit","$base\outputs\step7-5\step7-5-audit.zip","--out",$out)
python tools/phase7_h5_analysis.py analyze @args76
$hash=(Get-FileHash -Algorithm SHA256 -LiteralPath "$out\h5-manifest.json").Hash.ToLowerInvariant()
python tools/phase7_h5_analysis.py verify @args76 --expected-manifest-sha256 $hash
```

Fresh output directory required; verify reconstructs five files in a temporary directory and compares exact hashes. The manifest includes environment, so cross-platform manifest hashes need not match. Compare the four analytical files exactly; investigate any difference without adjusting the locked numeric policy.

Outputs: h5-report.json (primary, sensitivity, per-pattern and batch summaries), h5-trajectory-diagnostics.jsonl (80), h5-batch-diagnostics.jsonl (480), bootstrap-draws.jsonl (9,999), h5-manifest.json (inventory, source hashes, environment).

## Pre-commit cross-platform arithmetic correction

The original v0.8.5 Windows and Linux results had identical bootstrap streams and all four inferential/sensitivity summaries, but 27 descriptive numeric fields differed across three analytic files. Five underlying Brier scores differed by one ULP. A local diagnostic replacing exponentiation with multiplication reproduced two Windows differences, not all five; the precise Windows operation-level cause is not established. Preserve both initial outputs unchanged. The corrected implementation computes the binary64 residual and product explicitly, sums dyadic binary64 inputs exactly with integers, rounds the sum once to binary64, then divides by the count. This preserves the sum-then-divide aggregation and estimand, does not round outputs to decimal places, does not change the RNG, H1 inference helper, inputs, gates, or tolerance policy. New output directory and exact replay required. This is an implementation correction before the v0.8.5 commit, not new preregistration or experimental evidence.
