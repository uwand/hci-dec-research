# Step 2.2 — B1 Candidate-Level Fixed-Threshold Consensus

**Research package:** `0.3.1`  
**Public consensus input/output contract:** `1.0` (additive B1-specific result fields)  
**Baseline B1 version:** `1.0`

## Purpose and scope

B1 is a **Whitepaper-inspired research comparator** applying a fixed 70% threshold to independently reported candidate scores at a single station and information cutoff. The TFASOFT Whitepaper describes a configurable `poolConsensusLevel` with a default of 70% and individual candidate-score confirmation. This repository defines the exact experimental conventions needed for an independently implementable B1 baseline; it is **not** the deployed TFASOFT algorithm or an evaluation of an operational TFASOFT installation.

B1 requires no model training, probability calibration, evidential-quality scoring or inferred source-independence weights. It does not access electoral ground truth, manipulation labels, undisclosed provenance, or generation metadata.

## Input and eligibility conventions

The same `ConsensusContext` introduced in Step 2.1 is used by B0 and B1. Its inputs are public station/contest data and the effective replay snapshot of events received by `cutoff_minute`. The snapshot includes one effective report per contributor. Duplicate deliveries do not increase support, and a report correction updates the effective observation only from the correction delivery time onward.

For a fixed station and cutoff, let \(R_t\) be the **received, eligible, effective reports** and \(N_t = |R_t|\). This primary denominator includes eligible reports that omit some candidate scores. It excludes ineligible reports and reports not yet received. Registration of eligible contributors who have remained silent is **not available in the current public input contract**, so an all-registered-eligible denominator sensitivity variant is outside the scope of B1 v1.0.

For each candidate \(c\), and each explicitly reported integer score \(v\), define

\[
 n_{c,v}(t) = |\{r\in R_t : r\text{ explicitly reports }v\text{ for }c\}|.
\]

The score \(v\) is accepted for candidate \(c\) precisely when

\[
 100\, n_{c,v}(t) \ge 70\,N_t,\qquad N_t>0.
\]

The threshold is inclusive: seven matching reports out of ten pass; six do not. The implementation uses exact integer arithmetic, with a required support of \(\lceil 0.70N_t\rceil\), to avoid floating-point boundary errors. At a 70% threshold, no two distinct scores for the same candidate can both satisfy the condition when \(N_t>0\).

**Missing values are not zero.** If an eligible report omits candidate `C`, it remains in \(N_t\), but contributes to no \(n_{C,v}(t)\). An explicitly reported `0` counts as an observed score. Optional aggregate fields (`claimed_valid_votes`, `claimed_invalid_ballots`, `claimed_ballots_cast`) do not substitute for missing candidate scores, and B1 does not impute values from them.

## Decision semantics

B1 evaluates each candidate separately, in public contest order:

1. If \(N_t=0\), return `UNRESOLVED / NO_ELIGIBLE_REPORTS`.
2. For every candidate, count observations of each explicitly reported score. Accept the score meeting the inclusive 70% threshold, if any.
3. If at least one candidate has no accepted score, return `UNRESOLVED / CANDIDATE_THRESHOLD_NOT_MET`. Preserve accepted scores for the other candidates in the candidate diagnostics, but do **not** emit a validated full vector.
4. If all candidates have accepted scores, compose their candidate-count vector. If its total exceeds the public registered-voter count, return `UNRESOLVED / INFEASIBLE_COMPOSED_VECTOR`. Do **not** adjust individual counts, substitute a runner-up or silently validate the inconsistent composition.
5. Otherwise, return `VALIDATED / ALL_CANDIDATES_AT_THRESHOLD` with the composed candidate vector.

The registered-voter check is a **necessary**, not sufficient, arithmetic feasibility condition. It does not establish the authentic turnout, the truth of optional aggregate claims, source independence or document authenticity. The common `inconsistent_summary_reports` counter records inconsistencies between complete candidate vectors and *explicit aggregate claims*, and is distinct from the `vector_feasible` flag for the composed result.

## B0/B1 comparison and incomplete reporting

B0 counts the most common **complete** reported candidate vector without a fixed minimum percentage. B1 counts candidate-score agreement over **all eligible received reports**, including partially observed reports. Candidate-level and whole-vector agreement therefore need not coincide.

For example, at the end of the S3 engineering fixture for `ST-0001`, eight eligible reports have arrived. Candidate `A=0` is reported by seven, `B=150` by five (two reports omit `B`), and `C=326` by eight. B1 requires six supporters per candidate and therefore returns `UNRESOLVED / CANDIDATE_THRESHOLD_NOT_MET`, although B0 selects the leading complete vector `(0,150,326)` from five of six eligible complete reports. This fixture illustrates baseline behavior; it is not evidence of empirical performance.

### Composed-vector inconsistency

Candidate-wise acceptance can construct a vote vector that does not appear in any complete report. With four candidates, ten individually feasible partial reports can each contain three candidate scores of `50` (or only two); a carefully distributed pattern may provide seven supporters per candidate but produce a combined vector `(50,50,50,50)` whose sum of `200` exceeds a registered-voter count of `150`. B1 reports this case as `INFEASIBLE_COMPOSED_VECTOR` rather than a successful validation. This case is covered by an explicit regression test.

## Public decision record

The common `ConsensusDecision.to_dict()` fields remain unchanged for B0. B1 additionally emits:

- `threshold`: `minimum_percent` (`70`), `required_support` (integer), `denominator_policy` (`ELIGIBLE_RECEIVED`), and `denominator` (eligible received report count);
- `candidate_consensus`: one record per candidate in contest order, with `candidate_id`, `accepted_score` (integer or `null`), `supporting_report_ids` for an accepted score, `observed_reports`, `missing_reports`, and `score_frequencies` (score/count pairs in ascending score order).

The common `supporting_report_ids` field for a composed result is the intersection of the candidate-level supporting report IDs, and can be **empty even for a validated B1 decision**. It must not be read as the number of candidate-level confirmations. The common `distinct_complete_vectors`, `leading_support`, and `leading_tie_count` are descriptive **whole-vector statistics**, retained for consistent diagnostics, not part of the B1 acceptance rule.

`VALIDATED` denotes a baseline decision, **not** a claim that the composed vector matches hidden authentic results. Later restricted, post-decision evaluation will assess correctness. No experimental hypothesis H1–H5 is tested by this engineering fixture.

## Reproducible command

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b1 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
```

The S3 world must first be generated using the versioned scenario plan. Vary `--cutoff` to inspect earlier information states. The runner reads only `contest.json`, `stations.json` and `events.jsonl` from the public directory. This is an application-level information contract, not an operating-system sandbox.

## Implementation boundaries

- The primary fixed threshold is 70%; an all-registered-eligible denominator and other thresholds require separately specified sensitivity methods and public contributor-registration information.
- Disclosed documentary-origin groups are retained in the input but **do not** reweight B1 support. Dependence-aware treatment belongs to B3.
- No persistent decision history or post-decision evaluator is introduced in this patch.
- The returned decision is traceable to the observable event-prefix IDs. Later information can revoke candidate-level agreement without modifying earlier snapshots.
