# Step 7.7 — Statistical Synthesis and Sensitivity Analysis (v0.8.6)

## Scope and immutable inputs

This step consolidates the local diagnostic evidence, not a confirmatory evaluation. The six final Step 7.1–7.6 archives are the only runtime evidence inputs. Their complete archive hashes, member counts, commits and selected record hashes are pinned in `analysis/phase7_synthesis_schema.json`, itself pinned by the analyzer. Each member other than the archive manifest is streamed and compared with its inventory (which also checks ZIP CRC on reading). Nested inventories, locked source files (UTF-8 LF-normalized), contract, extraction provenance, historical report registry, predecessor links and scientific restrictions are checked. The two mutable files README.md and pyproject.toml are not compared against earlier versions. This is a synthesis of authenticated archived results; it does not rerun the campaign, recreate scores, regenerate bootstrap indices, or reopen the underlying historical pilot archives. The earlier steps provide those distinct verification records. H5 uses the corrected Step 7.6 data, while retaining the original report and bootstrap equivalence and the incident record.

## Fixed five-slot Holm procedure

The family is H1–H5, alpha 0.05. Use the two available primary approximate centered-bootstrap p-values. H2, H3 and H4 are unavailable, assigned 1 only internally, and published as null for both raw and adjusted p. Sort by internal p and hypothesis ID, multiply by the remaining family size, take the cumulative maximum capped at 1. Decimal arithmetic on the decimal representation of each archived p-value prevents unnecessary platform-dependent formatting differences. Output the internal trace separately and label it computation-only. The adjusted values are diagnostic references: no confirmatory rejection, no SUPPORTED verdict, no familywise-error guarantee from approximate diagnostic p-values. A favorable diagnostic contrast is not scientific qualification.

Verify the archived H1/H5 draw rows, indices-digest registry shape, comparator sets, sequential draw IDs, finite or null contrasts, defined/undefined counts, zero spread, the locked marginal interval order statistics and the centered p for the two primary comparisons. Do not generate draws or new hypothesis tests. Do not compute secondary p-values. Retain the five sensitivity intervals versus the original comparators, shared draws, and separate descriptive controls. No direct statistical comparison among alternative adaptive methods, no post-hoc comparator substitution, no pooled cross-hypothesis effect. H1's pooled AP is not comparable in units to H5's Brier loss. Do not mix historical pilot observations with the final campaign.

## Expected analytical findings

| Endpoint | Status | Diagnostic raw p | Diagnostic Holm p |
|---|---|---:|---:|
| H1 | INCONCLUSIVE | 0.2658 | 1.0 |
| H2 | HISTORICAL_ONLY | null | null |
| H3 | NOT_ESTIMABLE | null | null |
| H4 | VETO_NO_TEST_NO_INTERVAL | null | null |
| H5 | DIAGNOSTIC_FAVORABLE | 0.0003 | 0.0015 |

H1: incremental discrimination gain of the fusion over enriched logistic regression remains uncertain. Larger descriptive fusion-versus-legacy gains do not isolate the causal contribution of any individual feature. S0 no-positive controls retained. S2 observable coherence stress exception retained.

H2: historical wrong-validation incidence contrast 0.325 with historical interval [0.2825, 0.3650], at zero operational coverage. No useful-coverage or conditional-error superiority claim. Historical interval is not an interval of the final diagnostic campaign. H3: no positive matched-coverage point; no contrast. The retained COMMON_UPSTREAM mixture ceiling is model/grid-specific, not a general impossibility theorem. H4: full and minimal checklist counts and exercised mutations are descriptive. The ten veto worlds remain, and the bounded world composite is not an inferential estimate. No human comprehension claim. Targeted post-execution checker investigation is distinct from archived grades.

H5: small Brier reduction versus STATIC; all four adaptives descriptively improve over STATIC, but no superiority among adaptives is established. NO_DRIFT is separate. The consensus remains frozen, so the predictive contrast is not a consensus improvement. H5 arithmetic correction retained original evidence and did not change the four comparisons or the archived draw file. Corrected Linux reference was a recalculation on locked extracted data, not a full corrected CLI replay. Do not relax numerical tolerances or resolve historical G11 retrospectively. CDOP remains an analytical specialization and future research direction, not a new evaluated implementation.

## Outputs

All output files must be below `outputs/` in a fresh directory. No archive is modified. `hypothesis-summary.jsonl` contains exactly five rows in hypothesis order; absent inferential values stay null, and historical/descriptive values are separate. `sensitivity-summary.jsonl` contains seven rows (two primary plus five secondary comparisons). Each row names its metric, unit, contrast, source report digest, effect, marginal interval, and p-value availability. `synthesis-report.json` contains the detailed provenance, internal Holm trace, seven contrast records, control/stratum summaries, H2/H3 structural context, H4 descriptive details, incident and reservations. `synthesis-manifest.json` contains output inventory, source hashes, restrictions and actual environment. Only the manifest includes the local environment. Files use canonical JSON and LF.

## Windows validation

Install the six-file incremental patch on v0.8.5 commit `e55d751811756ca931c68ae6a3146b784e24f6a8`. No earlier analysis file changes are needed. Activate the existing venv; set OPENBLAS_NUM_THREADS, OMP_NUM_THREADS and MKL_NUM_THREADS to 1. Install editable with `python -m pip install -e . --no-deps`. Run `python -m pytest tests/test_phase7_statistical_synthesis.py -q`, then `python -m pytest -q`.

```powershell
$base = 'C:\dev\hci-dec-research'
$parent71 = "$base\outputs\step7-1\step7-1-audit.zip"
$parent72 = "$base\outputs\step7-2\step7-2-audit.zip"
$parent73 = "$base\outputs\step7-3\step7-3-audit.zip"
$parent74 = "$base\outputs\step7-4\step7-4-audit.zip"
$parent75 = "$base\outputs\step7-5\step7-5-audit.zip"
$parent76 = "$base\outputs\step7-6\step7-6-audit.zip"
$synthesisOut = "$base\outputs\step7-7\data"
$args77 = @('--analysis-audit',$parent71,'--extraction-audit',$parent72,'--h1-audit',$parent73,'--h2-h3-audit',$parent74,'--h4-audit',$parent75,'--h5-audit',$parent76,'--out',$synthesisOut)
python tools/phase7_statistical_synthesis.py analyze @args77
$manifestHash = (Get-FileHash -Algorithm SHA256 -LiteralPath "$synthesisOut\synthesis-manifest.json").Hash.ToLowerInvariant()
python tools/phase7_statistical_synthesis.py verify @args77 --expected-manifest-sha256 $manifestHash
```

Analyze must return `LOCAL_STATISTICAL_SYNTHESIS_COMPLETE_NOT_CONFIRMATORY`; verify must return `LOCAL_SYNTHESIS_REPLAY_MATCH_NOT_CONFIRMATORY`. Compare all three analytical hashes with the delivered Linux reference; no cross-platform identity requirement for the environment manifest. The replay compares all four bytestrings within the local environment. On failure, preserve evidence rather than overwrite. Report tests, analyze/verify JSON, individual hashes and the four files before commit. Scientific NO-GO and all twelve gates remain unchanged.
