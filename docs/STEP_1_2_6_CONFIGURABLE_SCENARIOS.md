# Step 1.2.6 — Configurable Experimental Scenarios

**Research package:** `0.2.6`  
**Generator schema:** `0.6`  
**Scenario-plan schema:** `0.1`

## Purpose

A *regime* defines a fixed set of synthetic data-generating conditions. A *replicate* is one independently seeded electoral world generated under that regime. Each world contains multiple stations, contributors, reports, documents, and temporally ordered events. Within-world observations are not treated as independent simulation replications.

This module implements **scenario construction and integrity checks**, not the B0–B3 or HCI-DEC decision algorithms. No simulated event is evidence of real electoral misconduct. The configured rates, counts and timing parameters are engineering settings rather than empirical estimates.

## Regime matrix

The fixture `configs/step1_scenarios.yaml` maps the Chapter 10 scenario families to existing generator mechanisms:

| Regime | Generation controls emphasized | Experimental question prepared |
|---|---|---|
| S0 — Ordinary reporting | Ordinary and documentary errors, zero generated intentional manipulation | Specificity / false alarms |
| S1 — Sparse manipulation | Low independent intentional manipulation probability | Class imbalance and precision–recall |
| S2 — Plausible incorrect vectors | Intentional, sum-preserving vector replacements; complete reports | Arithmetic feasibility versus authenticity |
| S3 — Coordinated false agreement | Eligible contributors sharing deliberately false vectors; variable origins | Wrong consensus under coordination |
| S4 — Concealed or delayed provenance | Shared documentary origins and delayed or partial disclosures | Decisions before and after origin revelations |
| S5 — Evidence scarcity | High omission probability, long evidence delays and reporting outages | Selective validation and abstention |
| S6 — Explanation stress | Disagreement, report corrections, and provenance disclosures | Auditability of changing explanations |
| S7 — Distributional change | Ordered `pre_shift` and `post_shift` independent-world batches with changed generating parameters | Preliminary environment for adaptation experiments |

The fixture **does not guarantee every rare event in every world**. For example, S1 may contain no positive report in a given small replicate; S5 does not force every station to lack an authentic submitted vector; S6 does not yet evaluate any generated explanation. These properties require evaluation-time case-selection, stratification or additional specialized mechanisms if they are part of a prespecified study.

S7 currently demonstrates an **abrupt shift between consecutive world batches**, not continuous within-world concept drift or an operational online learning system. It does not generate staged verified-label releases; methods must not treat all hidden labels as available training data. Broader H5 drift patterns, delayed label release and adaptation controls belong to a subsequent experimental implementation.

## Plan format

`configs/step1_scenarios.yaml` contains:

- `plan_schema`: plan schema identifier, currently `0.1`.
- `plan_id`: immutable label for one scenario plan.
- `plan_seed`: nonnegative integer used to derive distinct replicate seeds.
- `replicates_per_regime`: number of independent world generations in each regime (and in each S7 phase).
- `base_config`: relative path to a complete generator schema-0.6 YAML file.
- `regimes`: unique regime identifiers S0–S7, each with partial `overrides` to existing station, contributor, reporting, or network settings.
- `phases`: for S7 only, an ordered list of named overrides. The phase values must differ.

An override changes only the explicitly listed parameters; all other values inherit from `base_config`. Each resolved world is subjected to the same strict generator-config validation as a standalone simulation. The plan cannot override the seed or a contest specification: seed assignment is controlled centrally, while the contest is fixed in the base configuration.

## Stable, independent world allocation

For each world, a distinct 64-bit seed is derived by SHA-256 hashing the plan seed, regime identifier, optional phase identifier and one-based replicate index. Seeds are deterministic and unchanged if the regime list is reordered. Within a world, the existing NumPy `PCG64` streams remain separated by stable stream tags.

Within-regime replication is independent in the pseudorandom generation sense, subject to the assumptions of the model. **Reports inside the same world are not additional independent replicates.** Competing inference methods can subsequently evaluate the same world event prefixes, enabling paired world-level comparisons.

## Commands

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli plan-inspect --plan configs\step1_scenarios.yaml
.\.venv\Scripts\python.exe -m hci_dec.cli generate-plan --plan configs\step1_scenarios.yaml --out outputs\step1-scenarios
.\.venv\Scripts\python.exe -m hci_dec.cli validate-plan --run outputs\step1-scenarios
```

For manual inspection of one simulated world:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-scenarios\S3\replicate-0001\public\events.jsonl --station ST-0001 --cutoff 1000
```

S7 world directories are instead nested under the phase label, for example `S7\pre_shift\replicate-0001`.

`generate-plan` requires an empty destination; it will not overwrite earlier artifacts. `validate-plan` checks the frozen plan, base configuration, derived seeds, world configurations and world-level file hashes, and invokes the restricted world verifier for every replicate.

## Artifact organization

A generated plan has this logical structure:

```text
step1-scenarios/
├── plan.yaml
├── base_config.yaml
├── plan_manifest.json
├── S0/
│   ├── replicate-0001/
│   │   ├── public/
│   │   ├── restricted/
│   │   ├── scenario.yaml
│   │   └── run_manifest.json
│   └── replicate-0002/
├── ...
└── S7/
    ├── pre_shift/
    │   └── replicate-0001/ ...
    └── post_shift/
        └── replicate-0001/ ...
```

The plan manifest contains file checksums and the index of generated worlds. Each world preserves its own original-report, correction and provenance event histories and segregated authentic vectors and hidden labels. The top-level manifests, seed allocations, scenario parameters and sealed outcomes are **operator/evaluator artifacts**, not method-facing input.

## Reproducibility and validity limits

The fixture has 12 stations per world, two independent worlds per ordinary regime and two per S7 phase, for **18 worlds**. This is sufficient for an integration test only; it is not a statistically powered design for H1–H5. The eventual study requires a separate frozen experimental manifest defining scenario settings, independent replication count, development/test partitioning, method implementations, decision cutoffs, information-access rules, prequential label-release policies and inferential procedures.

The simulator does not currently produce a fully fledged adversarial election campaign model, genuine document scans, streaming network sockets, or an adaptive consensus algorithm. Its programmatic access boundary prevents restricted records from being included in method-facing replay, but does not replace real file-system authorization.
