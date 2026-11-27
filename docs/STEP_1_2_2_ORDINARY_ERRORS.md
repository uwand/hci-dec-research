# Step 1.2.2 — Diverse Ordinary Transcription Errors

**Research prototype:** v0.2.2 (scenario schema `0.3`)  
**Status:** Implemented and tested with synthetic fixtures; not an empirical finding for H1–H5.

## Scope and motivation

The generator now models several *unintentional* alterations of a contributor's claim independently of deliberate synthetic manipulation and missingness. A numerically wrong report is **not** automatically a manipulated report. A coherent complete electoral vector may be wrong even when it satisfies all electoral sums.

This increment does **not** introduce coordinated manipulation, ground-truth exposure, consensus inference, or operational election administration. It does not assert that the configured frequencies resemble real elections.

## The five mechanisms

The v0.3 `reporting.ordinary_error_type_weights` mapping assigns a nonnegative probability to every family and must sum to `1.0`:

| Mechanism | Transformation | Electoral arithmetic |
|---|---|---|
| `CANDIDATE_SWAP` | Exchange two different candidate counts | Preserves valid-vote sum |
| `SINGLE_COUNT_OFFSET` | Increase or decrease one candidate count by one | Usually breaks the originally declared sum |
| `DIGIT_SUBSTITUTION` | Replace one decimal digit of one candidate count | May break the originally declared sum |
| `BALANCED_TRANSFER` | Move 1–5 votes from one candidate to another | Preserves valid-vote sum |
| `SUMMARY_COUNT_OFFSET` | Increase or decrease exactly one reported aggregate (`valid`, `invalid`, or `cast`) by one | Candidate vector remains unchanged; claimed aggregate may contradict other totals |

The candidate swap operates only on unequal counts. A balanced transfer requires a positive donor count. If the selected mechanism cannot change a degenerate vector, the generator falls back to `SINGLE_COUNT_OFFSET` and records **both** the requested and actual mechanisms in the restricted labels. All generated counts remain nonnegative integers.

A selected ordinary error always perturbs at least one latent claimed field before the optional missingness process. Omission may conceal the error: an ordinary-error label means the **generating process** selected an error, not necessarily that a contradiction is observable in the report.

## Precedence and independent processes

For each report, the ordinary-error and intentional-manipulation events are drawn separately, but if intentional manipulation is selected, it **takes precedence** in the observed claim. The new ordinary-error family and its transformation are sampled using the independent `diverse_errors` random stream, tag `909`.

The established `ordinary_errors`, `manipulation`, `partial_reporting`, `origins`, `contributors`, `truth`, `evidence`, and `network` streams are retained. Changing family weights therefore does not alter authentic electoral results or contributor identities. **Schema v0.1 remains byte-identical to its published smoke fixture**; schema v0.2 remains supported unchanged.

## Restricted evaluator labels

In schema v0.3 only, `restricted/hidden_labels.json` includes:

- `is_ordinary_error`: whether an ordinary-error process affected the latent claim (false if manipulation took precedence);
- `requested_error_mechanism`: selected mechanism, or `NONE`;
- `generation_mechanism`: actual mechanism after any fallback, or `NONE` / `INTENTIONAL_VECTOR_REPLACEMENT`;
- `matches_authentic_report`: three-valued comparison of **all observed candidate and aggregate fields** with authentic truth.

For `matches_authentic_report`, `false` means some observed field contradicts truth, `true` means **all** required fields are present and match, and `null` means every reported field matches truth but at least one required value is missing. `matches_authentic_vector` retains its narrower, candidate-only meaning, so a summary-only error may have `matches_authentic_vector = true` and `matches_authentic_report = false` simultaneously.

All labels, including actual origin groups and generation mechanisms, remain in the hidden-label store and are absent from the public event stream and `replay()` results. Authentic election truth remains in the separate restricted ground-truth store. Neither store may be supplied to a baseline or HCI-DEC method.

## Configuration example

Use `configs/step1_diverse_errors.yaml` for a deterministic verification world. It sets `ordinary_error_probability: 1.0` and `manipulated_report_probability: 0.0` **only to exercise the implementation**, not as estimated prevalence. Its five weights are each `0.20`. Missingness remains independently configurable, in the same way as schema v0.2.

## Run and verify (Windows PowerShell)

```powershell
cd C:\dev\hci-dec-research
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_diverse_errors.yaml --out outputs\step1-errors
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-errors
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-errors\public\events.jsonl --station ST-0001 --cutoff 1000
```

The demonstration fixture uses 12 stations, 53 reports, 130 events, and 0 deliberately manipulated reports. It generates ordinary-error labels using all five mechanisms. `validate` must return `"result": "PASS"` and the test suite should report **65 passed**, with versions and dependencies compatible with the lock file.

**Use a new or empty output directory.** The CLI refuses to overwrite an existing run. The restricted hidden labels are for post-decision evaluation and must not be read by the baseline or HCI-DEC algorithms.

## Regression and acceptance

Automated tests cover: strict configuration validation, normalized nonnegative weights, selected and actual error mechanisms, degenerate-vector fallbacks, summary-only errors, balanced transfers that preserve vote totals, manipulation precedence, error/missingness independence, report-level trivalent truth matching, deterministic repeated generation, legacy v0.1 event-byte regression, preservation of report timing, integrity validation, and the absence of restricted labels from public `replay()`.

Successful implementation verification does **not** establish HCI-DEC's advantage over any baseline or validate a hypothesis. The Step 1 simulator is only preparing reproducible experimental inputs for later steps.
