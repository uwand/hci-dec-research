# Step 7.2 — Experimental Data Extraction and Validation (v0.8.1)

## Scope and source custody

This step is a deterministic projection of the frozen primary execution, not an evaluation, refit, new simulation, or confirmatory qualification. The Step 7.1 contract and verifier remain unchanged. The exact Step 6.3 and Step 7.1 ZIP byte hashes are pinned. The Step 7.1 manifest and analysis lock are verified, including the installed contract and verifier normalized-text hashes. The campaign report and design are pinned; every one of its 9,776 inventoried primary artifacts is reopened and checked against its byte count, canonical JSON and SHA-256. The replay data are not reopened as observations; their integrity is inherited from the pinned previously audited archive. Historical H2/H3 reports are referenced by the Step 7.1 pins, not reopened or merged here. Their semantics remain the responsibility of Step 7.4.

No inference, average precision, Brier loss, composite endpoint, bootstrap, significance test, coherence percentage or hypothesis verdict is calculated by this step. Existing committed prediction scores are copied without rounding; existing action records and nominal fixed-world counts are copied, not recalculated. The structural H4 veto is checked, not lifted. Historical restrictions and gate statuses are propagated unchanged.

## Output format and lineage

Canonical UTF-8 JSON Lines, one object per line, sorted object keys, LF endings, deterministic frozen design order and then original record order (mutation cells use the explicit registered arm/cutoff/mutation order). Each JSONL row has a unique composite key defined by `analysis/phase7_extraction_schema.json`. Joined labels use `(world_id, station_id, report_id)` with the station/report identity in the released member. Each source reference contains a full ZIP member path, SHA-256 and, where applicable, a zero-based array position or map of positions. `prediction_source.position.risk` is the risk-array index inside the indexed fixed prediction row. For adaptive predictions the `predictions` index is shared across each method array. Source members are immutable; not every field of the full source object is duplicated in a projection. The manifest is canonical JSON and lists each dataset's hash, size, and row count.

| Dataset | Grain | Fields / usage |
|---|---|---|
| units | fixed world or reset trajectory | original execution ledger, kind/group/status/failures, score digest, ledger reference |
| worlds | generated world | parent unit, role, batch, group, station/report counts, public/released source references, fixed nominal counts (null for adaptive worlds; trajectory-level historical nominal counts are accessible through score_source) |
| fixed_snapshots | world/station/arm/cutoff | frozen snapshot hash, prediction failure, selected decision families and grid, truth, prediction and label provenance |
| risk_reports | world/station/report | label, four method score/probability/alert maps, primary_H1 eligibility, score and prediction and released-label sources |
| h4_worlds | S6 world | veto, original failure reasons, snapshot and mutation counts, score reference; no world contrast calculated |
| h4_snapshots | world/station/arm/cutoff | raw paired full/minimal grades (null if absent), certificate SHA-256 (null if absent), snapshot and world failure flags, source reference; complete certificate remains in archive |
| h4_mutation_cells | world/arm/cutoff/mutation | target, original mutation record or null; status DETECTED, MISSED, NOT_APPLICABLE, or UNEXERCISED_UNKNOWN if certificate absence prevents determining applicability. 60 cells per world, 26,616 executed in original archive, 204 unexercised. Cells are not independent replicates. |
| adaptive_batches | trajectory/batch | pattern, phase, level, prediction and release ticks, transition links, original method actions and before/after hashes, source references |
| adaptive_reports | trajectory/batch/world/station/report | role, pattern, phase, label, five method score/probability/alert triples, primary_H5 eligibility, source references |
| frozen_stations | trajectory/batch/TRAIN_FEEDBACK world/station | fixed station decisions and robust comparator, truth, frozen prediction digest, failure, source references; not adaptive consensus evidence |

H1 primary eligibility is S1/S2, with S0 retained as separate control. H5 primary eligibility is TRAIN_FEEDBACK in batches 3–6 of ABRUPT, GRADUAL, RECURRENT; all other cases remain available for their authorized separate control/sensitivity analyses. Never treat report rows or successive batches as independent replicates. H4 retains every snapshot and every veto world. The archived grades and applicable mutation panel are not rerun or regraded; their recorded identities, categories, counts, grades and veto are reconciled. No new claim about operational performance or hidden-label blinding follows merely from checking archived release order/hash links.

## Execution

Run from the repository root with the established virtual environment. Do not change the earlier source files or archives. Output paths must be below repository `outputs/` and must not overlap inputs. The extraction directory must be fresh. Input archive paths should be absolute; no symlink or relative parent traversal. The program requires no third-party dependency beyond the repository environment. It creates no output archive until the researcher performs archival separately.

```powershell
$base = 'C:\dev\hci-dec-research'
$campaign = "$base\outputs\step6-3\step6-3-audit.zip"
$analysis = "$base\outputs\step7-1\step7-1-audit.zip"
$dataOut = "$base\outputs\step7-2\data"
$args72 = @('--campaign-audit',$campaign,'--analysis-audit',$analysis,'--out',$dataOut)
python tools/phase7_data_extraction.py extract @args72
```

Only a PASS and a complete `extraction-manifest.json` establish a completed extraction. If the operation fails, keep the incomplete directory and error log; do not use it as input for a later step. For verification use an independently computed expected manifest hash:

```powershell
$manifestHash = (Get-FileHash -Algorithm SHA256 -LiteralPath "$dataOut\extraction-manifest.json").Hash.ToLowerInvariant()
python tools/phase7_data_extraction.py verify @args72 --expected-manifest-sha256 $manifestHash
```

`verify` reconstructs all datasets into a temporary sibling directory, compares the exact inventory and SHA-256 of all eleven files, and returns `LOCAL_EXTRACTION_REPLAY_MATCH_NO_INFERENCE` only on success. The temporary reconstruction is discarded on exit, including on error; the original dataset directory and archives are never modified. For forensic comparison after a replay error, preserve the original and run `extract` into a different explicitly named fresh output directory. Never replace a failed run or relax a source pin. The manifest excludes volatile elapsed time and environment fields so exact reconstruction can be attempted on another platform; an exact match of extraction output is not a cross-platform numerical qualification of the experimental engine (G11 remains open).

## Acceptance

10 datasets / 169,294 total relational rows (not independent replications); 949 units, 2,309 worlds, 22,100 fixed snapshots, 21,358 fixed risk reports, 447 S6 worlds, 17,880 H4 snapshots, 26,820 mutation cells, 480 batches, 72,151 adaptive report rows, 4,800 frozen station predictions. The eight structural counts must equal those of the Step 6.3/7.1 reports, including 400 adaptive state links. Zero new metrics, worlds or fits; no scientific inference. H2 historical-only, H3 not estimable, H4 veto/no test/no interval. Subsequent analysis must bind the accepted manifest and source archives.
