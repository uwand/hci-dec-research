# Step 1 — Functional Audit and Experimental-Readiness Assessment

**Research package:** `0.2.7`  
**Generator schema:** `0.1`–`0.6`  
**Scenario-plan schema:** `0.1`  
**Audit schema:** `0.1`

## Scope

The Step 1 functional audit assesses the synthetic-world generator, event-history model, observable-prefix replay API, storage boundaries, reproducibility and realized scenario mechanisms. It is an **operator/evaluator-side audit**: the audit process may inspect restricted synthetic truth and hidden generation labels in order to verify the generator. This privilege is not available to the algorithms evaluated in a subsequent study.

The audit **does not** implement or evaluate the B0–B3 consensus rules or HCI-DEC. Its mechanism counts are descriptive engineering observations rather than measures of manipulation-detection accuracy, consensus correctness or electoral prevalence. A passing generator integrity check is not evidence for research hypotheses H1–H5.

## Assessment axes

| Axis | Requirement | What the functional audit establishes | Remaining qualification |
|---|---|---|---|
| **A1 — Electoral integrity** | Authentic results obey the specified ballot constraints; report observations and hidden labels are internally consistent. | All worlds pass the existing full restricted verifier, including candidate counts, report identities, revision labels and document/coordination checks. | Intentional or ordinary reports may contain contradictory totals by design. Authentic truth and reported claims must not be confused. |
| **A2 — Temporal integrity** | Decisions may use only information visible at the selected time. | Each generated station is replayed at all distinct observed event times; prefixes are monotonic, replay outputs are deterministic, duplicated deliveries do not create extra reports, and returned snapshots cannot mutate event history. | A future decision-history service must record the exact prefix and the model version used. |
| **A3 — Information isolation** | Evaluated methods must not see hidden generation labels or future evidence. | Public event schemas reject injected hidden-label fields; audit checks public event structures and observable replay outputs. | The current separation is at the API/data-schema level, not a process or filesystem security boundary. Controlled training-label releases and a sandboxed method runner are not yet implemented. |
| **A4 — Reproducibility** | Generated worlds can be verified and reproduced. | Plan/world checksums are checked; the audit regenerates every world from its resolved seed and configuration and compares data artifacts byte-for-byte. | Cross-platform byte identity depends on compatible Python, NumPy and PyYAML versions. |
| **A5 — Scenario compliance** | S0–S7 produce the intended classes of synthetic conditions. | The audit counts realized manipulation, coordination, partial reports, documentary errors, corrections and provenance disclosures in each regime/phase. | Rare events may be absent from small worlds; this engineering fixture does not replace a prespecified experimental design. S7 currently represents different batches of worlds, not an online learning stream. |
| **A6 — Experimental readiness** | The generator can feed paired algorithms without information leakage and support hypothesis evaluation. | Public contest/station descriptions and event-prefix snapshots form an initial input surface. | Versioned method contracts, B0–B3, HCI-DEC, immutable decision logs, development/test splits, staged label release and the restricted post-decision evaluator remain to be implemented. |

A status of `PARTIAL` indicates that a verified mechanism has important scope limitations. `PENDING` means a required experimental component is not yet available. The final result remains **CONDITIONAL** until those requirements are addressed; this does not invalidate the demonstrated generator functions.

## Replay isolation improvement

Package version `0.2.7` ensures that `replay()` returns independent copies of its nested report, evidence and disclosed-provenance structures. Previously, mutable payload dictionaries were exposed by reference. Although callers should treat data as immutable, defensive copying prevents a consumer from inadvertently changing the original in-memory event sequence by editing a replay snapshot. This correction changes neither generated public events nor synthetic truth/label content. Newly generated run manifests record the updated package version, while existing v0.2.6 artifacts remain valid audit inputs.

## Running the audit

First, install the package and run its regression tests.

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
```

Generate the engineering scenario plan if it has not already been generated:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli generate-plan --plan configs\step1_scenarios.yaml --out outputs\step1-scenarios
```

Run the existing integrity verifier and the extended functional audit:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli validate-plan --run outputs\step1-scenarios
.\.venv\Scripts\python.exe -m hci_dec.cli audit-step1 --run outputs\step1-scenarios --out outputs\step1-audit
```

The audit writes `audit.json` and `audit_report.md` to the specified fresh output directory. It refuses to overwrite an existing audit report. If the same plan has already been audited, choose a different output directory. If a checksum, regeneration, temporal-invariance or information-boundary check fails, the command raises an error instead of emitting a `PASS` report.

## Reading the report

- `validated_plan`: the result of the existing plan and per-world integrity checks.
- `axes`: evidence and status for A1–A6.
- `tested_station_time_prefixes`: number of distinct station/cutoff snapshots examined.
- `worlds`: indexed world identifiers, derived seeds and digests for public event files. This list does not contain individual hidden labels or authentic vote vectors.
- `observed_mechanisms_by_regime`: **descriptive synthetic counts** for the scenario fixture, not experimental performance statistics.

The standard small fixture has 18 independently generated worlds, 12 stations per world, and two replicates per regime/phase. This is intended for software verification, not significance testing or Monte Carlo precision assessment.

## Experimental integration prerequisites

Before drawing H1–H5 conclusions, a separate experimental implementation must provide versioned observable-input contracts, comparable method configurations, an explicit development/calibration/test partition, controlled label-release times, frozen decisions/explanations, restricted post-decision scoring, prespecified endpoints and sufficient independent world replications. The generator's current scenario and audit outputs are inputs to that work, not its results.

The model is intentionally synthetic and simplified. Evidence objects are numerical surrogates rather than photographic authenticity checks; the communication emulator does not implement real peer-to-peer networking; and hidden manipulation labels describe simulated generating mechanisms, not adjudicated legal fraud.
