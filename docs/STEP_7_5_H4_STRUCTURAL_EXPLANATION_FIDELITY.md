# Step 7.5 — H4: Structural Explanation Fidelity (v0.8.4)

## Scope and locked endpoint

The Step 7.1 analysis contract binds this assessment to the 447 S6 worlds of the primary Step 6.3 local diagnostic campaign. Step 7.2 extraction is the analytical input. The replay is not an additional sample. The full explanation has nine checklist categories; the sealed minimal explanation retains scope and decision. The original grades, including all failures, remain authoritative. There are 40 snapshots per world (10 stations, NOISY/LATE, cutoffs 50/1000). A world is vetoed for any absent/invalid certificate, shared-grade discrepancy, full checklist failure, prediction failure or missed applicable mutation. The registered descriptive composite is zero for the entire failed world; otherwise it is the mean of the paired snapshot contrasts (number of correctly graded full categories minus number of correctly graded minimal categories, divided by nine). Equal weighting of all 447 worlds is required. The raw grade difference is kept separately and is not used to replace the bounded composite. With any veto the inferential estimate, interval, raw and adjusted p-value must be null. No Hoeffding calculation or test is run. Holm H4 slot is unavailable (Step 7.7 uses 1 internally only).

## Provenance and additional targeted diagnostic

The analyzer verifies exact SHA-256 pins of the Step 7.1, 7.2, 6.3, 7.4 and historical Step 5.3b archives. It validates the analysis lock, extraction archive inventory, local source bindings, the primary campaign report, world identities, source pointers and original per-world prediction/score commitments. All 17,880 archived certificates are checked for presence, body seal and scope/decision binding; this is not a full new semantic re-grading. Original grade pairs and mutation cells are compared to the archived records. Only the ten recorded failed snapshots receive a complementary, post-execution replay of the existing independently implemented checker against the public station and the original anchored fit and representation/policy. The fit and base plan are read from the pinned Step 5.3b archive, with the base plan and frozen producer hashes checked against the campaign execution contract. No generation, refitting, rerun of the prediction producer, mutation execution, or changes to tolerances or tie-breaking. The targeted replay is not a preregistered endpoint and its grades never replace archived grades. Any inter-environment disagreement must be retained and reviewed, not silently normalized. The archived top-two gap in ULPs compares two candidate probabilities *within the same archived prediction*, not a cross-environment error measurement or a new tolerance.

The mutation panel contains 60 cells per world: 2 arms x 2 cutoffs x 15 mutation types. Each executed mutation is the archived first applicable station within that cell. DETECTED and MISSED are grades for exercised cells; NOT_APPLICABLE and UNEXERCISED_UNKNOWN remain distinct. Detection rate uses executed cells only, not all planned cells. Applicability is inherited from the archived panel and extraction, not re-exercised. Missing grade arrays are UNAVAILABLE, not the recorded MISSING grade. Denominators for full and minimal checklist proportions both include all nine slots per snapshot, including intentionally absent minimal categories.

## Execution (PowerShell, repository root)

Install v0.8.4 editable without dependency changes and activate the same environment used for Step 7.4. Set the three thread variables to 1. Keep the original archives unchanged.

```powershell
$base = "C:\dev\hci-dec-research"
$history = "$base\outputs\historical-audits"
$h4Out = "$base\outputs\step7-5\data"
$args75 = @(
    "--analysis-audit", "$base\outputs\step7-1\step7-1-audit.zip",
    "--extraction-audit", "$base\outputs\step7-2\step7-2-audit.zip",
    "--campaign-audit", "$base\outputs\step6-3\step6-3-audit.zip",
    "--context-audit", "$history\step5-3b-audit.zip",
    "--predecessor-audit", "$base\outputs\step7-4\step7-4-audit.zip",
    "--out", $h4Out
)
python -m pytest tests/test_phase7_h4_analysis.py -q
python -m pytest -q
python tools/phase7_h4_analysis.py analyze @args75
$manifestHash = (Get-FileHash -Algorithm SHA256 -LiteralPath "$h4Out\h4-manifest.json").Hash.ToLowerInvariant()
python tools/phase7_h4_analysis.py verify @args75 --expected-manifest-sha256 $manifestHash
```

Use a fresh output directory for analyze. A failed/incomplete output without its manifest is not analytical evidence; preserve it separately before a supervised retry. Verify recreates files in a temporary directory and compares the complete inventory byte-for-byte. The manifest records actual environment; the Linux and Windows manifests need not match. Compare the three analytical file digests and inspect any forensic cross-platform divergence without relaxing rules. No new simulation is necessary. Do not commit until the local validation has been reviewed.

## Outputs

- `h4-report.json`: global/category/arm/cutoff counts, exact rational composite, mutation counts by type, veto registry, targeted replay summary, null inferential fields and provenance.
- `h4-world-diagnostics.jsonl`: one record per S6 world, unaltered grade counts, failures, bounded composite and source lineage.
- `h4-failure-details.jsonl`: each archived failed snapshot, original grades, exact source position, certificate digest/seal, and separate targeted checker results. The original and reconstructed FORCED selections remain distinct.
- `h4-manifest.json`: inventory of the three outputs, source and analyzer pins, restrictions and environment. Written last.

## Interpretation and limitations

The expected status is `LOCAL_H4_STRUCTURAL_ASSESSMENT_COMPLETE_VETO_NO_INFERENCE`, with H4 `VETO_NO_TEST_NO_INTERVAL`. PASS means the evidence and its descriptive assessment are consistent, not that H4 passed. Checklist fidelity is structural, not human comprehension, decision usability, operational correctness or external validation. The checker is independently implemented, not independently authored or externally qualified. A valid cryptographic seal is not semantic correctness. No empirical p-value or interval may be supplied for H4. Preserve the historical G11 reservation and all four BLOCKED/eight REVIEW_REQUIRED gates. The CDOP remains an analytically developed future instantiation; there is no CDOP implementation or empirical qualification here. Thesis writing follows the locked Chapter 11–14 plan, in particular Section 11.6 for H4 and subsequent cross-hypothesis synthesis.
