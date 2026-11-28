# HCI-DEC — Step 1: Synthetic Electoral Simulator (v0.1)

**Research prototype, not an operational election system.** This package introduces a small, reproducible synthetic electoral world as a verification milestone. Its numerical settings are illustrative, not empirical prevalence estimates. It does **not** implement the B0–B3 baseline comparators or the HCI-DEC method and produces **no H1–H5 empirical findings**.

This starter is designed to be extracted into an **existing** project root directory repository. It deliberately contains no `.venv`, no `requirements.txt`, no `.gitignore`, and no generated data, so the local setup is preserved.

## Prerequisites

- Python 3.14 and an existing `.venv` (already set up by the researcher)
- NumPy, PyYAML and pytest already installed in `.venv`
- VS Code with the Python extension

## Windows PowerShell — first run

Open the project root directory in VS Code and run:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_smoke.yaml --out outputs\step1-demo
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-demo
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-demo\public\events.jsonl --station ST-0001 --cutoff 20
```

The tests should pass; the validation command should print `"result": "PASS"`. The replay command only returns events observable at synthetic time 20. Choose another cutoff, e.g. `--cutoff 1000`, to see later information.

To generate a second world with the same scenario but a different master seed, copy `configs/step1_smoke.yaml`, change `master_seed`, and use a different `--out` directory.

## Data model and access boundary

| Output | Meaning | Method access |
|---|---|---|
| `public/contest.json` | Rule set and ordered candidate IDs | Yes |
| `public/stations.json` | Synthetic station IDs, hierarchy and registered-voter counts | Yes |
| `public/events.jsonl` | Append-only ordered observable events | Only events received by the cutoff |
| `restricted/ground_truth.json` | Authentic vote vectors and totals | No |
| `restricted/hidden_labels.json` | Manipulation labels and actual document-origin groups | No |
| `scenario.yaml`, `run_manifest.json` | Reproduction configuration, versions and checksums | Experiment operator, not model input |

**Important:** Storing restricted and public data in separate files does not implement operating-system security. The v0.1 guarantee is a **software-contract boundary**: the method-facing `replay()` API accepts only the public event stream and rejects unexpected hidden fields. Real access controls will be a later engineering task.

## Reproducibility and experimental validity

The random generator is NumPy `PCG64`, initialized with separate `SeedSequence([master_seed, stable_stream_tag])` streams for world truth, contributors, ordinary errors, manipulations, documentary origin groups, evidence quality, and network delivery. The manifest records package versions and SHA-256 hashes. Exact byte-level reproducibility requires compatible Python/NumPy/PyYAML versions as well as identical configuration and seed.

Transport redelivery preserves the original report ID and is not counted as an additional report. Genuine shared documentary origins are kept in the hidden labels and may be disclosed later through a visible event. The principal positive report label means **deliberate manipulation by the synthetic generator**, not a verified criminal or legal finding.

## Explicit limitations of v0.1

- One single-choice contest, complete candidate vectors, no genuine media processing.
- Hierarchical region/department/constituency/center IDs are synthetic.
- Ordinary errors are count changes or candidate swaps. Intentional manipulations are artificial vector replacements; coordinated collusion and partial reports will be expanded later.
- Evidence quality is represented only by numerical surrogates, with no image generation or cryptographic provenance verification.
- Network model provides delayed delivery, duplicates, delayed evidence and delayed true-origin disclosures, but not a full connectivity-state or correction-event model.
- No baseline or HCI-DEC decisions, no train/calibration/test partitions and no hypothesis tests in this version.

## Git hygiene

Verify that your existing `.gitignore` contains both `outputs/` and `.venv/`. Commit source files, configuration, tests, and documentation. **Do not publish** an experimental evaluation partition's withheld labels or authentic truths before decisions have been committed. For research reproducibility, a published toy fixture with known ground truth should be explicitly marked as a demonstration, never a withheld evaluation set.

To commit:

```powershell
git status
git add pyproject.toml README_STEP1.md configs docs src tests
# Review staged files before committing:
git diff --cached --stat
git commit -m "feat(simulation): add step 1 synthetic electoral world generator"
git push
```

## Incremental Step 1 updates

The v0.1 workflow above remains a stable legacy verification scenario. Later increments are versioned separately and documented in English:

- [Step 1.2.1: Partial and Incomplete Electoral Reports](docs/STEP_1_2_1_PARTIAL_REPORTS.md) — scenario schema `0.2`, sparse observations and explicit `null` aggregates.
- [Step 1.2.2: Diverse Ordinary Transcription Errors](docs/STEP_1_2_2_ORDINARY_ERRORS.md) — scenario schema `0.3`, five weighted ordinary-error mechanisms and expanded restricted evaluation labels.
- [Step 1.2.3: Shared Documentary Origins](docs/STEP_1_2_3_SHARED_DOCUMENTARY_ORIGINS.md) — scenario schema `0.4`, common documentary claims and distinct source-level versus report-level error labels, including delayed partial provenance disclosure.

- [Step 1.2.4: Coordinated Manipulations](docs/STEP_1_2_4_COORDINATED_MANIPULATIONS.md) — scenario schema `0.5`, synchronized deliberately false full vectors across eligible contributors, with sealed coordination labels.

- [Step 1.2.5: Report Corrections and Temporal Revision](docs/STEP_1_2_5_REPORT_CORRECTIONS.md) — scenario schema `0.6`, append-only correction events with time-cutoff replay and restricted revision labels.

The current research package version is `0.2.5`. The original configuration `configs/step1_smoke.yaml` remains compatible. Execute `python -m pytest -q` in your selected environment before interpreting any generated fixture; none of these fixtures is an H1–H5 experimental result.
