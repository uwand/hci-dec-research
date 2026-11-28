# Step 1.2.1 — Partial and Incomplete Electoral Reports

**Version:** HCI-DEC research prototype 0.2.1  
**Status:** Implemented and verified against deterministic synthetic fixtures. **Not** an H1–H5 result.

## Scope

This increment extends the v0.1 synthetic report generator with **missing observations**, while retaining complete authentic electoral truth and preventing hidden-label leakage to evaluated methods. It does not implement the later stages of coordinated manipulation, report revisions, or HCI-DEC consensus decisions.

This feature operationalizes the Chapter 9 distinction between an authentic station-contest result and a contributor's potentially incomplete claim. The generator's omission process is independent of its previously defined manipulation and ordinary-error processes.

## Public report representation

The existing `REPORT_DELIVERED` structure and top-level payload field names are unchanged:

- `claimed_candidate_votes`: a **sparse mapping**. An omitted candidate key means that the contributor did not provide that count. A present key with value `0` means that the contributor explicitly reported **zero** votes. `null` and negative/noninteger candidate counts are rejected.
- `claimed_valid_votes`, `claimed_invalid_ballots`, `claimed_ballots_cast`: each remains present in the report payload. A missing aggregate is represented as JSON `null`; a reported zero is the integer `0`.
- The v0.2 generator retains **at least one candidate count** in a partial report. Fully absent candidate vectors are out of scope for this increment.
- Arithmetic inconsistencies between *reported* fields are allowed as observations and can be assessed later as anomalies. The generator never modifies the authentic result to accommodate an incomplete or inconsistent report.

Example excerpt (all values synthetic):

```json
{
  "report_id": "R-000001",
  "claimed_candidate_votes": {"A": 88, "B": 103},
  "claimed_valid_votes": null,
  "claimed_invalid_ballots": 14,
  "claimed_ballots_cast": 375
}
```

Candidate `C` is **not reported**. Its count is neither `0` nor inferred from the other totals. `claimed_valid_votes` is also **not reported**. Complete report identifiers, provenance, evidence references, and timestamps remain in the full delivered event payload.

## Configuration contract

`schema_version: "0.1"` continues to accept exactly the original config keys and generates the same public event bytes for the published `step1_smoke.yaml` seed. In v0.2, specify **all three** new `reporting` fields:

| Field | Interpretation |
|---|---|
| `partial_report_probability` | Probability that a generated report enters the partial-observation process |
| `candidate_omission_probability` | Conditional probability of omitting each candidate count |
| `summary_omission_probability` | Conditional probability of omitting each aggregate total |

All are in `[0, 1]`. For an enabled partial-observation process, at least one omission mechanism must be positive. If selection produces no omissions by chance, a field is withheld to ensure that the selected report is genuinely partial. When every candidate would be omitted, one candidate entry is retained.

The v0.2 generator uses a separate pseudorandom stream (`partial_reporting: 808`) to preserve the other generation mechanisms when only missingness parameters change. All probabilities are **controlled simulation inputs**, not estimates of real-world reporting prevalence.

## Evaluation-only matching semantics

The restricted evaluator compares a partial candidate vector to the authentic candidate vector using **three-valued logic**:

- `true`: every candidate count is present and all counts equal the authentic vector;
- `false`: at least one *observed* candidate count contradicts authentic truth;
- `null`: the observed counts agree with truth but at least one candidate count is missing.

An incomplete vector cannot be declared authentic solely because its observed subset matches. The restricted labels `is_partial_observation` and `omitted_observation_fields` are added for v0.2 and stored **only in** `restricted/hidden_labels.json`. The synthetic manipulation label `is_manipulated` is **independent of missingness**: a partial report is not automatically a manipulated report.

The public replay API does not inspect authentic results or restricted labels. A method can derive missingness from the visible sparse mapping and the public `contest.json` schema; it cannot derive the correct omitted values.

## Reproduction (Windows PowerShell)

From the project root directory:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_partial.yaml --out outputs\step1-partial
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-partial
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-partial\public\events.jsonl --station ST-0001 --cutoff 1000
```

Use an **empty** output directory. The included demonstration scenario selects partial reporting with probability `1.0` intentionally, to create deterministic coverage of missing-field cases. It is **not** a proposed experimental prevalence. With the included seed and configuration, the generator produces 12 stations, 53 reports, 130 events, and 53 partial reports. The local test suite should report **41 passed**.

## Limits and implementation notes

- This release does **not** attempt to infer missing candidate counts, impute totals, or validate aggregate arithmetic during report ingestion; such behavior would risk confusing an unobserved field with a true reported zero.
- A station-level consensus method must distinguish a complete, feasible claimed vote vector from a partial observation before comparing reports or selecting a result. B0–B3 and HCI-DEC will implement their policies later.
- Evidence objects are still quality surrogates, not real images or documents.
- Version 0.2 uses `null` for missing aggregate counts but preserves the exact report-level event-key schema for backwards compatibility.
- Generated worlds are verification fixtures, not empirical tests of H1–H5.

## Acceptance criteria

The automated tests verify v0.1 output regression, strict config validation, sparse-vector semantics, zero-vs-unknown distinction, three-valued evaluator matching, partial/replay visibility, evaluator integrity, no privileged-label exposure, and stable random-stream separation.
