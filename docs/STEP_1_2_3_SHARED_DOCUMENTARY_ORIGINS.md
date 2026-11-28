# Step 1.2.3 — Shared Documentary Origins (Package 0.2.3)

## Research purpose

This increment implements a distinction between **contributors**, **reports**, and
**documentary information origins**. Different contributors can submit separately
identified reports that ultimately derive from the same latent document. Therefore,
numerical agreement across reports is not necessarily independent corroboration.

The design supports the Chapter 9 research distinction between a latent origin
graph and a potentially incomplete, delayed **disclosed provenance** graph. This
increment implements same-origin groups and truthful, optionally withheld or
delayed disclosure edges. Detailed origin types, erroneous disclosure claims,
provenance correction, and coordinated manipulation are outside this increment.

## Versioned configuration

A new strict `schema_version: "0.4"` extends v0.3 with two reporting settings:

| Parameter | Meaning |
|---|---|
| `document_source_error_probability` | Probability that **one newly created origin document** is distorted, independently of the individual reports derived from it. |
| `document_source_error_type_weights` | Probability distribution across five already supported ordinary-error families, evaluated **once per origin document** when distortion is selected. |

Existing `shared_origin_probability` controls whether a subsequent report in a
station joins an existing origin group or creates a new one. Existing
`provenance_disclosure_probability` controls the independent sampling of true
origin-group links for delayed public disclosure.

Three separate report-level mechanisms remain available:

- `ordinary_error_probability` applies to the **individual contributor's
  transcription** of its source. Its family is selected with
  `ordinary_error_type_weights`.
- `manipulated_report_probability` applies to an **intentional individual
  synthetic intervention**. It is a generating-mechanism label, not an assertion
  of legal fraud. When selected, it takes precedence over the report-level
  ordinary-error draw.
- `partial_report_probability` controls an **independent observation/omission
  process**. Missing candidate counts are absent; missing aggregates are JSON
  `null`. Omission does not automatically make a report manipulated.

### Data-generation sequence

1. Generate the authentic station-contest vote vector and summary fields.
2. Assign reports to latent origin groups independently of the contributor's
   claimed expertise and metadata.
3. Create one shared documentary source per group. Optionally introduce an
   ordinary source-level distortion, using its own pseudorandom stream.
4. For each contributor, copy the source claims and optionally apply an
   *individual* ordinary error or *individual* intentional manipulation.
5. Apply independent partial-observation omissions.
6. Emit the report and its separately simulated evidence-quality surrogate.
7. Emit time-ordered report and evidence deliveries, and only a sampled subset
   of actual shared-source links, delayed by `disclosure_delay_minutes`.

A report is free to have no personal error while faithfully copying an erroneous
source. If several members of its group do so, they can make exactly the same
incorrect but arithmetically feasible claim. This is **not** evidence that all
those contributors deliberately manipulated their reports.

## Public and sealed data contracts

The public `REPORT_DELIVERED`, `EVIDENCE_DELIVERED`, `REPORT_REDELIVERED`, and
`ORIGIN_DISCLOSED` event payload schemas are unchanged. No field identifying a
latent origin or a generating mechanism is included in an undisclosed report.

The `restricted/hidden_labels.json` records add the following **evaluation-only**
fields in v0.4:

| Hidden field | Meaning |
|---|---|
| `true_origin_group` | Actual documentary origin identity; pre-existing in earlier versions. |
| `document_source_has_error` | Whether the common source itself was synthetically distorted. |
| `document_source_error_mechanism` | Actual source-level distortion family, including any fallback. |
| `requested_document_source_error_mechanism` | Originally selected source-level family. |
| `document_source_matches_authentic_report` | Whether the complete latent source claim matches the authentic station result. |
| `document_source_claimed_candidate_votes` | The common document's complete latent candidate claim. |
| `document_source_claimed_totals` | The common document's complete latent summary fields. |

The hidden fields `is_ordinary_error`, `is_manipulated`, and
`generation_mechanism` still refer to **report-level** interventions, not to a
copied origin document's distortion. A report may be false with all three
individual indicators set to `False`, `False`, and `"NONE"` respectively.

Only the restricted post-decision evaluator may read the hidden labels and
simulated authentic vote vectors. The `replay()` API accepts public events only,
rejects unexpected fields, and discloses source relations **only at or after**
their actual visibility time. Evidence quality can differ between captures of
the same underlying source.

> This is an API-level, simulation contract. Separate file paths are **not** an
> operating-system access-control or cryptographic security mechanism.

## Reproduction on Windows PowerShell

From the project root directory:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_shared_origins.yaml --out outputs\step1-origins
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-origins
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-origins\public\events.jsonl --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-origins\public\events.jsonl --station ST-0006 --cutoff 52
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-origins\public\events.jsonl --station ST-0006 --cutoff 53
```

The demo fixture deliberately uses 100% sharing within each station, 100%
source-document distortion by an arithmetically preserving `BALANCED_TRANSFER`,
and **zero** report-level error or manipulation. These are stress-test values,
not empirical or representative prevalence estimates. The seed is `20261126`.

In the reference environment with the stated configuration, `ST-0001` has an
authentic vector `(88, 103, 170)` but its three reports reproduce the same
erroneous vector `(93, 103, 165)`. Reports remain independently identified.
No true-origin relation for that station is publicly disclosed in this fixed
sample, illustrating how the hidden dependency can remain unobserved even when
claims agree. At `ST-0006`, a true shared-origin relation becomes visible at
synthetic minute 53, not before.

The exact event bytes are stable for the pinned generation configuration,
seed, and compatible NumPy/runtime versions. No results from this verification
fixture constitute experimental findings for H1–H5.

## Verification guarantees and limitations

- The 65 earlier acceptance tests remain valid, including the published v0.1
  event-stream hash regression check.
- New tests cover all five source-error families, independent report and source
  errors, deliberate manipulation, missingness, deterministic generation,
  withheld and delayed disclosure, report redelivery, leakage protection, and
  restricted evaluation consistency checks.
- The restricted evaluator verifies that a disclosed same-origin link actually
  connects two reports with the same latent documentary origin.
- The current `ORIGIN_DISCLOSED` generator emits true links only, and it does
  not yet model false claims or corrections. It does **not** implement the full
  provenance graph or the downstream consensus methods B0–B3 and HCI-DEC.

Use scenario schema 0.4 for this increment; configurations 0.1, 0.2, and 0.3
continue to use their original generation paths without modification of their
existing event streams.
