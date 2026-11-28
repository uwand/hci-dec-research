# Step 1.2.5 — Report Corrections and Temporal Revision

**Research package:** `0.2.5`  
**Scenario schema:** `0.6`  
**Status:** implemented synthetic verification fixture, not experimental evidence for H1–H5.

## Scientific purpose

A contributor may discover that an already delivered station-contest report has an
incorrect or missing field and submit a correction. The original declaration must
remain in the **append-only event history**. A method operating at cutoff `t`
receives the effective report version as of `t`, **not the latest eventual version**.
This supports later evaluations of sequential consensus revision, timeliness and
explanation faithfulness without letting future information affect past decisions.

A *report correction* is different from transport redelivery: redelivery of an
existing report identifier does not change its content, while correction emits a
new `REPORT_CORRECTED` event, preserves the report identifier and introduces a
revision identifier. Neither changes the number of distinct reports.

## New scenario parameters

Schema `0.6` extends schema `0.5` and requires two additional configuration
parameters, even when the correction probability is zero.

| Configuration key | Meaning |
|---|---|
| `reporting.report_correction_probability` | Per-correctable, non-manipulated report probability of a contributor recheck, in `[0,1]`. |
| `network.correction_delay_minutes_range` | Inclusive positive integer interval `[min,max]` between initial report delivery and corrected delivery. |

Use `configs/step1_corrections.yaml` for a deterministic, deliberately high-rate
integration fixture. The chosen probabilities do **not** estimate correction rates
in actual elections.

## Event contract

A correction emits one public event with exactly these fields:

```json
{
  "type": "REPORT_CORRECTED",
  "visible_minute": 27,
  "station_id": "ST-0001",
  "payload": {
    "report_id": "R-000001",
    "revision_id": "REV-R-000001-001",
    "supersedes_revision_id": "ORIGINAL",
    "correction_reason": "CONTRIBUTOR_RECHECK",
    "corrected_report": {
      "...": "a complete report payload using the existing report schema"
    }
  }
}
```

The full event also carries the globally assigned `seq` and `event_id` fields.
The JSON example abbreviates `corrected_report`; the actual event contains all
required report fields. The correction reason is a **generic public recheck
notice**, not a generator truth label. The corrected report retains the same
report, station, contest, contributor, eligibility and evidence identifiers.
Only its vote claims and capture/submission timestamps may change.

For scenario 0.6, the generator emits **at most one** correction per original
report. The event-driven replay contract additionally rejects duplicate revision
identifiers, missing or mismatched predecessors, changing immutable identities,
no-op corrections, and delivery before submission. Strict field whitelists
prevent additional hidden labels from appearing in the inference interface.

## Synthetic correction mechanism

1. Generate ground truth, reports, hidden labels, documentary origins,
   coordinated interventions and initial event deliveries as in schema `0.5`.
2. In a separate deterministic random stream, identify reports whose generator
   label is **not intentionally manipulated**, and which have at least one
   missing or incorrectly reported field.
3. Draw the recheck indicator using the configured correction probability.
4. Choose **one** incorrect or omitted candidate-count or summary-count field.
   During generation only, use the restricted authentic result to model the
   contributor's successful recheck of that field. Other fields are unchanged.
5. Schedule the corrected report to arrive after its original delivery. Add a
   `REPORT_CORRECTED` event without changing the original `REPORT_DELIVERED`
   payload, evidence or documentary-source labels.
6. Store revision-specific factual and missingness labels in the existing
   **hidden-label store**, nested under the original report's label record.
   No revision labels are emitted in the public event log.
7. Assign event sequence identifiers to the **complete generated schedule**
   before exporting the world. After export, replay is read-only and never
   renumbers, edits or deletes existing events.

This recheck process is deliberately narrow. It models *a contributor
correcting a field after reassessment*, not a system method consulting ground
truth. It must not be interpreted as a model-facing oracle or as a measured
behavioral model of real observers.

## Replay and time consistency

`replay(events, station_id, cutoff_minute)` returns the latest report payload
that was **delivered by the cutoff**. The return structure is unchanged from
previous versions: `reports`, `evidence`, `disclosed_provenance`,
`event_prefix_ids`, `station_id`, and `cutoff_minute`.

- Before a correction's delivery minute, the original report is returned.
- At or after that minute, its corrected payload is returned.
- A correction never creates an additional entry in `reports`.
- The unchanged original and the correction event remain independently
  inspectable in `public/events.jsonl`.
- Duplicate deliveries do not restore previous content.
- As with other events, only evidence and disclosed origin relations received
  by the cutoff appear in the replay output.

The original and corrected payloads retain different capture/submission times.
The stream's `visible_minute` is the delivery time used for availability.

## Reproducible Windows commands

From the project root directory:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_corrections.yaml --out outputs\step1-corrections
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-corrections
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-corrections\public\events.jsonl --station ST-0001 --cutoff 26
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-corrections\public\events.jsonl --station ST-0001 --cutoff 27
```

At the fixed fixture seed, `R-000001` changes at synthetic minute **27**.
Its original `claimed_candidate_votes` are `{ "A": 88, "B": 103 }` and
its corrected values are `{ "A": 88, "B": 103, "C": 170 }`; its
`claimed_valid_votes` stays `null`. This is an **illustrative generated
case** only, not an H1–H5 experiment.

`validate` should display `"result": "PASS"`. The `run_manifest.json`
records total report and correction counts and checksums. The restricted
validator checks each revision label against the independently stored
synthetic authentic result and the public correction event. The previous
schemas (`0.1`–`0.5`) remain supported, including their old generation paths.

## Known limitations and next developments

- Only one correction per report is generated; chains of two or more
  corrections require an additional generator policy.
- Only non-manipulated reports are eligible for a generated recheck. The
  simulator does not yet model malicious corrections or corrected collusion.
- The generated recheck repairs **one** field to its authentic value; a report
  may remain partial or contain other incorrect fields afterward.
- The patch does not add new evidence attachments or a new documentary-source
  object for a correction; associated evidence identifiers remain unchanged.
- No method makes a consensus decision in this step. Belief revision,
  revalidation, abstention and decision/explanation histories belong to later
  implementation steps.
- Separate JSON files provide an interface boundary, not a file-system
  security boundary. Restricted stores must not be passed to algorithms.
- Generated correction times and probabilities are test settings, not real
  election estimates.

## Information-Access Boundaries

The simulation architecture separates synthetic ground-truth data and hidden generation labels
from the information accessible to evaluated methods. while baseline and HCI-DEC algorithms 
Ground-truth data are used during world generation and post-decision evaluation, 
operate exclusively on their authorized event-prefix observations.
