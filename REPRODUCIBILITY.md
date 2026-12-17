# Reproducibility and historical provenance

## Distinct verification claims

The original research snapshots, original audit archives and their recorded SHA-256 digests are immutable historical evidence. Public distribution snapshots omit non-scientific local material and have distinct Git identities where affected. A source digest identifies exact bytes, not scientific equivalence. `tools/historical_provenance.py` recognizes only explicit path-specific pairs of original and sanitized normalized-text digests. It does not replace archive hashes or authorize arbitrary source changes. This is a trusted local integrity mechanism, not independent scientific certification.

- **Software validation:** building, installing, importing, and testing a chosen source snapshot.
- **Historical archive verification:** validating exact pinned source archives, member inventories and report bindings.
- **Analytical replay:** reconstructing a specified output from authenticated inputs without changing the statistical contract.
- **Experimental replay:** executing the same historical allocation again under its recorded environment. It is not an additional independent sample.

The public v0.8.8 distribution retains the sanitized v0.8.7 scientific code and step schema versions. Its package version is 0.8.8; a Step 7.8 output still identifies the historical 0.8.7 evidence procedure. Its generated scientific package has 24 files rather than the original 25, with a scientific projection of the authenticated contract. The original archive is not overwritten. The seven Phase 7 parents remain pinned to the actual research archive hashes. A sanitized output must not be substituted for an original pinned archive.

## Installation and environment

Install a selected Git tag into a fresh virtual environment, as described in [README.md](README.md). For the numerical checks, fix `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to `1` before running Python. Keep the exact interpreter and dependency versions recorded for environment-locked historical procedures. The historical primary Windows execution used Python 3.14.10, NumPy 2.5.5 and PyYAML 6.0.4. The complementary Linux checks used Python 3.13.5, NumPy 2.3.5 and PyYAML 6.0.3. These are documented configurations, not claims of compatibility across all installations.

## Original archive requirements

For exact Step 5.7 and full Step 7.1 historical verification, the 13 original ZIPs listed in `configs/step5_7_final_lock.json` are required. Their names, exact member counts and SHA-256 digests are authoritative. Step 6 requires the original Step 5.7 and Step 6.1 archives; Step 6.3 also requires the Step 6.2 archive and exact historical environment. The full Step 7.1 check additionally requires the original Step 6.3 archive. See the [Step 7.1 instructions](docs/STEP_7_1_SCIENTIFIC_ANALYSIS_CONTRACT.md) for the distinction between core-only `check` and full `lock`/`verify`.

The final analytical package requires seven original archives, Steps 7.1–7.7, named by the arguments in the [Step 7.8 instructions](docs/STEP_7_8_FINAL_SCIENTIFIC_EVIDENCE_PACKAGE.md). `package` produces a fresh scientific projection; `verify` reconstructs its contents and checks exact equality in the same environment. This procedure does not regenerate the underlying populations or bootstrap draws. Do not overwrite original archives or loosen tolerances. The original and sanitized packages have separate manifests and digests. Across environments compare the actual scientific outputs, not execution metadata.

The repository distributes source and configurations, not the original audit archives or full campaign outputs. Access to the original inputs is a separate prerequisite for historical verification. The sanitized scientific evidence package, when distributed separately with its manifest and a trusted archive digest, permits inspection and integrity checking of the released numerical results. It is not a replacement for the original parent chain and does not by itself enable end-to-end replay from exclusively sanitized inputs. A self-contained public archive chain would require separately validated projections and provenance bindings.

## Scientific limitations

HCI-DEC's final campaign was diagnostic rather than confirmatory. Four gates (G03, G04, G05, G12) remain blocked and eight require review. The retained H4 veto and numerical reservation G11 are not cleared by a software test, successful local replay or public distribution. The corrected H5 analytical outputs were compared with a Linux recalculation on the locked extracted datasets; full corrected CLI replay was verified on Windows only. The CDOP alternatives are not implemented or empirically qualified. Independent replication, operational calibration and field suitability remain outside the established claims.
