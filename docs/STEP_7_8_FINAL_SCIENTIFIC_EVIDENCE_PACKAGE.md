# Step 7.8 — Final Scientific Evidence Package (v0.8.7)

Scope: `FINAL_DIAGNOSTIC_LOCAL_NOT_CONFIRMATORY`. Scientific qualification remains `NO_GO`.

The generator authenticates all seven closed Phase 7 archives by pinned SHA-256, safe member names and inventories. It reuses the frozen Step 7.7 verifier, reconstructs its synthesis from retained records, and compares the report and summary bytes to Step 7.7. No new statistical tests or random draws are performed. Raw Phase 6 and historical archives are not reopened at this step. All previous source-specific files stay frozen. The Step 7.8 schema records the agreed writing-plan hash for traceability; the writing plan is not a runtime input.

## Run (from repository root, installed environment)

```powershell
$base = (Get-Location).Path
$args78 = @(
    '--analysis-audit', "$base\outputs\step7-1\step7-1-audit.zip",
    '--extraction-audit', "$base\outputs\step7-2\step7-2-audit.zip",
    '--h1-audit', "$base\outputs\step7-3\step7-3-audit.zip",
    '--h2-h3-audit', "$base\outputs\step7-4\step7-4-audit.zip",
    '--h4-audit', "$base\outputs\step7-5\step7-5-audit.zip",
    '--h5-audit', "$base\outputs\step7-6\step7-6-audit.zip",
    '--synthesis-audit', "$base\outputs\step7-7\step7-7-audit.zip",
    '--out', "$base\outputs\step7-8\data"
)
python tools/phase7_evidence_package.py package @args78
$manifestHash = (Get-FileHash -Algorithm SHA256 -LiteralPath "$base\outputs\step7-8\data\evidence-manifest.json").Hash.ToLowerInvariant()
python tools/phase7_evidence_package.py verify @args78 --expected-manifest-sha256 $manifestHash
```

Fresh output only, under `outputs/`. Local replay compares every file exactly, including environment manifest. Across environments compare all inventory files, excluding the environment-bearing manifest. Preserve any discrepancy; do not relax tolerances. Expected statuses: `LOCAL_FINAL_EVIDENCE_PACKAGE_COMPLETE_NOT_CONFIRMATORY`, `LOCAL_EVIDENCE_PACKAGE_REPLAY_MATCH_NOT_CONFIRMATORY`.

## Deliverables

Seven candidate main tables T11.1–T11.7, four supplemental CSV tables, readable Markdown tables, six standalone SVG figures and captions, complete source evidence register, twelve editorial claims with restrictions, thesis mapping, reproducibility register, README and manifest. Display rounding does not replace unrounded source records. Figures use fixed integer coordinates derived with decimal arithmetic, with no external plotting dependency or embedded fonts. Visual appearance may vary with installed fonts; SVG bytes are deterministic. Select compact material for actual typesetting: Chapter 11 <=16 pages; overall target 41, max 45. The exact page count is not certified by this generator.

H2 historical estimate and H4 descriptive composite are not substituted for unavailable primary inferential estimates. H3 remains not estimable. The three missing empirical p-values remain null; H1/H5 remain diagnostic only. All four blocked gates, eight review gates, historical G11 reservation, H4 veto and H5 arithmetic incident remain preserved. CDOP is an analytical specialization and future qualification direction, not a retrospectively implemented or empirically validated alternative.
