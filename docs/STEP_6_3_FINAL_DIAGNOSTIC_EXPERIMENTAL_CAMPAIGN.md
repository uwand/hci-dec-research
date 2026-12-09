# Step 6.3 — Final Diagnostic Experimental Campaign

Version 0.7.2, candidate for local Windows validation. The Step 5.7 NO-GO, G03–G05/G12 blocked and all other gates REVIEW_REQUIRED remain unchanged. H1/H5 relative comparisons, H4 structural fidelity, H2 historical diagnostic only and H3 NOT_ESTIMABLE. No Phase 7 inference, model reselection, tolerance change, held-out evaluation or independent authorization. Historical flags stay false; the separate `local_diagnostic_execution_authorized` flag records only the operator's explicit local permission for this exact diagnostic design.

## Windows validation and execution

Apply the patch at the repository root after confirming a clean v0.7.1 checkout. Activate the same virtual environment as the Windows Step 6.2 audit. In PowerShell:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
python -m pip install -e '.[test]'
python -m pytest -q
```

Do not upgrade NumPy/PyYAML/Python. The exact environment dictionary from the audited Windows smoke is required, including platform string, Python version, NumPy 2.5.5, PyYAML 6.0.4 and thread variables. If anything differs, stop; do not relax the check.

Set these four paths to the actual existing historical files (the names are examples; the byte pins are authoritative):

```powershell
$evidence = 'C:\path\to\historical-audits'
$parent57 = 'C:\path\to\step5-7-audit.zip'
$parent61 = 'C:\path\to\step6-1-audit.zip'
$parent62 = 'C:\path\to\step6-2-audit.zip'
$common = @('--evidence-dir', $evidence, '--parent-audit', $parent57, '--diagnostic-audit', $parent61, '--pipeline-audit', $parent62)
python tools/phase6_diagnostic_campaign.py preflight @common
```

**Stop after preflight for review.** A successful preflight reconstructs the pinned allocation and historical training/calibration anchors only. It does not generate final worlds. The 13 historical archives must be in `$evidence` under the exact names in `configs/step5_7_final_lock.json`. Keep the PowerShell output. Only after review and explicit operator approval:

```powershell
python tools/phase6_diagnostic_campaign.py authorize @common --ack LOCAL_DIAGNOSTIC_ONLY_NO_SCIENTIFIC_AUTHORIZATION
python tools/phase6_diagnostic_campaign.py run @common
```

Check each command's exit code before continuing (`$LASTEXITCODE` must be zero). The final primary output is `outputs/step6-3-campaign/primary`. Its 949 units cover 2,309 worlds, 23,090 stations, 80 trajectories, 480 batches and 17,880 H4 snapshots. The pinned design and audited engine are reused unchanged. The registry retains authorization, attempt metadata, logs, scientific artifacts, resource accounting, completion status, and failed/partial files. Do not delete, rename, or move registry contents to enable another primary attempt. No automatic retry or resume is implemented; any technical restart requires separately reviewed procedure preserving the original. The local registry is not independent custody or a security sandbox.

After primary completion and review, a separate full same-environment replay is available:

```powershell
python tools/phase6_diagnostic_campaign.py verify @common
```

This generates a second copy of the identical allocation strictly for verification, not a new independent population. It preserves both copies, excludes only `resources.json` from scientific byte comparisons, and writes `verification.json` only on exact match. A replay mismatch is a failure, even if only a floating-point margin differs. G11 and historical numeric reservations remain unchanged. No automatic second replay.

## Resources and archive

Each supervised attempt uses the locked 86,400-second / 10-GiB budget; checkpoint and sampled disk monitoring are not a hard OS quota. Preflight and primary audit before replay are outside the per-attempt supervisor budget; the final validation is checked at exit. A forced host shutdown can interrupt supervision. Keep sufficient free disk for primary, replay and archive. Never discard partial evidence. The archive is manual after verified success, and must include the entire registry with both attempts and the authorization/verification files; preserve the archive SHA-256 separately. Do not use the results for inference before Phase 7 review.

## Delivery qualification

The patch adds the launcher and tests, without changing frozen sources, configuration, or Step 6.1/6.2 producers. The provided exact Step 6.2 audit was checked against the new reader. The targeted Step 6.1–6.3 tests passed in the Linux development environment. Full Windows regression, complete historical preflight, final execution and replay remain unperformed in this delivery. No final data were generated. The exact-environment restriction is deliberately stronger than a portable runtime check.
