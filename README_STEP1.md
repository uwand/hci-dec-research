# HCI-DEC Research — Synthetic Electoral Simulator

**Package version:** 0.2.7  
**Generator schema:** 0.1–0.6  
**Scenario-plan schema:** 0.1

HCI-DEC Research provides a reproducible Python implementation of a synthetic electoral-world and event-history generator. The software constructs station-contest ground truth, contributor reports, documentary evidence surrogates, information-origin relations, ordinary reporting errors, deliberate manipulation mechanisms, and time-visible event streams.

This repository contains a **research simulator**, not an operational election system. It does not yet implement the B0–B3 consensus baselines, the HCI-DEC inference algorithms, or empirical hypothesis evaluation. Scenario parameters are synthetic design settings, not claims about real elections.

## Installation and tests

Python 3.11+ and NumPy, PyYAML, and pytest are required. Python 3.14 is supported in the target Windows development environment.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
```

The test suite covers both individual-world generation and multi-regime scenario-plan integrity.

## Single-world generation

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_smoke.yaml --out outputs\step1-demo
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-demo
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-demo\public\events.jsonl --station ST-0001 --cutoff 20
```

`replay` returns only observations received by the requested synthetic time, preserving the original event history when a report is corrected later.

## Multi-regime S0–S7 scenario plan

The versioned plan `configs/step1_scenarios.yaml` describes a small engineering fixture spanning eight scenarios. It uses two independent world replications per ordinary regime and two world replications in each of two ordered S7 phases (18 worlds in total). Its parameter values and sample sizes are not a finalized experimental design.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli plan-inspect --plan configs\step1_scenarios.yaml
.\.venv\Scripts\python.exe -m hci_dec.cli generate-plan --plan configs\step1_scenarios.yaml --out outputs\step1-scenarios
.\.venv\Scripts\python.exe -m hci_dec.cli validate-plan --run outputs\step1-scenarios
```

The generated plan contains a top-level `plan_manifest.json`, an immutable copy of each plan input, and one isolated world directory for every regime/phase/replication. Each world carries its own versioned configuration, manifest, checksums, public event artifacts and evaluation-only truth and label files.

See [Configurable Experimental Scenarios](docs/STEP_1_2_6_CONFIGURABLE_SCENARIOS.md) for the plan contract, the regime matrix and its limitations.

## Method-access boundaries

Method-facing replay uses only time-visible events and the public station/contest metadata. Synthetic authentic results and ground-truth generation labels are stored separately under `restricted/` for post-decision evaluation. Scenario settings and hidden result summaries are experimental-operator metadata, not algorithm inputs.

This is an API-level separation, not an operating-system security mechanism. Synthetic labels are generated for experimental evaluation; they must not be interpreted as legal or factual findings of electoral fraud.

## Functional audit of a generated scenario plan

The `audit-step1` operator command supplements `validate-plan` with temporal
replay probes, negative tests for hidden-field injection, deterministic
regeneration checks and descriptive counts of generated scenario mechanisms.
It reports unresolved experimental-readiness requirements explicitly, rather
than treating a passing engineering smoke test as completed H1–H5 evaluation.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli audit-step1 --run outputs\step1-scenarios --out outputs\step1-audit
```

The report files are `outputs/step1-audit/audit.json` and
`outputs/step1-audit/audit_report.md`. The destination must be empty.
See [Step 1 Functional Audit](docs/STEP_1_FUNCTIONAL_AUDIT.md) for the
assessment protocol and limitations.

## Earlier generator features

- [Partial and incomplete reports](docs/STEP_1_2_1_PARTIAL_REPORTS.md)
- [Ordinary transcription errors](docs/STEP_1_2_2_ORDINARY_ERRORS.md)
- [Shared documentary origins](docs/STEP_1_2_3_SHARED_DOCUMENTARY_ORIGINS.md)
- [Coordinated manipulations](docs/STEP_1_2_4_COORDINATED_MANIPULATIONS.md)
- [Report corrections and temporal revision](docs/STEP_1_2_5_REPORT_CORRECTIONS.md)

## Scientific scope and limitations

The reference configurations cover one synthetic single-choice contest. Evidence is represented by numeric quality surrogates, without authentic media or cryptographic verification. World generation uses independent, stable, named pseudorandom streams under NumPy PCG64. Byte-for-byte reproduction additionally depends on compatible software versions.

S0–S7 are **scenario-generator profiles**, not completed hypothesis tests. Some challenging circumstances (e.g. a station for which no report matches authentic truth) may occur probabilistically rather than in every world. S7 represents an abrupt distributional change across ordered world batches; continuous within-world drift, guarded adaptation and delayed label-release controls will require further experimental implementation. The H1–H5 evaluation protocol must be finalized and frozen separately before experimental findings are reported.
