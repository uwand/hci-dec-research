# Step 2.3 — B2 Fixed Whole-Vector Threshold Consensus

**Research package:** `0.3.2`  
**Public consensus input/output contract:** `1.0` (additive fixed-threshold output metadata)  
**Baseline B2 version:** `1.0`

## Purpose and scientific status

B2 is the **fixed 70% whole-vector threshold** baseline defined in the HCI-DEC Chapter 10 comparator set. It tests agreement on the *complete electoral result vector* rather than independently confirming candidate scores, as B1 does. B2 is an engineering research comparator, not an implementation of an operational election certification system. It neither infers source independence nor accesses hidden electoral ground truth. Post-decision correctness evaluation is not yet implemented.

## Authorized information

B2 uses the existing immutable `ConsensusContext` contract (`1.0`). The runner loads only `public/contest.json`, `public/stations.json`, and `public/events.jsonl`; time-bounded event replay reconstructs the effective reports received at the requested decision cutoff. Subsequent corrections do not alter earlier decisions. A retransmission is not a new independent report.

Let \(R_t\) denote the set of **effective, eligible reports received** by station and cutoff \(t\), with \(N_t = |R_t|\). For every complete candidate vector \(v\), define

\[
 n_v(t) = |\{r \in R_t : r\text{ reports an explicit score for every candidate, and its vector equals }v\}|.
\]

B2 accepts a vector precisely when \(N_t>0\), it is the unique leading vector, and

\[
 100\,n_v(t) \ge 70\,N_t.
\]

The threshold is **inclusive** and computed using exact integer arithmetic as `ceil(70 * N_t / 100)`. A single matching report out of one satisfies 70%; B2 imposes no additional sample-size floor. Eight eligible reports require at least six matching complete vectors. The denominator does **not** consist only of reports with complete candidate data: partial eligible reports remain in \(N_t\) and contribute no support to any complete vector. Ineligible and not-yet-received reports are excluded. A registered-contributor denominator is not supported by the current public contract.

A complete vector contains an explicit nonnegative integer score for **every candidate in the contest**. Explicit zero is a score; a missing candidate is not zero. Missing optional aggregates are not inferred from candidate counts. Distinct complete vectors are compared without using claimed totals as tie-breakers. The candidate order is standardized by the observable-input contract.

## Decision outcomes

| Status | Reason | Condition |
|---|---|---|
| `UNRESOLVED` | `NO_ELIGIBLE_REPORTS` | No effective eligible report is visible |
| `UNRESOLVED` | `NO_COMPLETE_ELIGIBLE_VECTOR` | Reports are eligible but all omit at least one candidate |
| `UNRESOLVED` | `TIED_LEADING_VECTORS` | Multiple complete vectors share the greatest observed support |
| `UNRESOLVED` | `WHOLE_VECTOR_THRESHOLD_NOT_MET` | A unique leading complete vector has fewer than `ceil(0.70 N_t)` supporters |
| `UNRESOLVED` | `INFEASIBLE_THRESHOLD_VECTOR` | The unique threshold-passing vector exceeds the publicly registered voter count |
| `VALIDATED` | `WHOLE_VECTOR_AT_THRESHOLD` | The unique leading vector reaches the threshold and passes the voter-count check |

An infeasible threshold winner is **not** replaced by a lower-ranked vector, and no score is silently modified. Feasibility here means that the sum of the selected candidate counts does not exceed the station's registered-voter count. It is a *necessary condition*, not proof of authentic turnout, document authenticity, or electoral truth. Where explicitly reported aggregates disagree with a complete vector, `inconsistent_summary_reports` records the inconsistency without altering vote selection. A report's documentary evidence and disclosed origin may be present in the context but do **not** affect B2 support weights; provenance-aware adjustment is reserved for B3.

## Public decision output

The `ConsensusDecision` schema retains its common fields: `method_id`, `method_version`, `status`, `reason`, `selected_candidate_votes`, `supporting_report_ids`, `event_prefix_ids`, and the existing `diagnostics` section (including `leading_support`, `leading_tie_count`, complete/partial report counts, distinct full vectors, and `vector_feasible`). B2 additionally emits:

```json
{
  "threshold": {
    "minimum_percent": 70,
    "required_support": 6,
    "denominator_policy": "ELIGIBLE_RECEIVED",
    "denominator": 8
  }
}
```

This is an excerpt, not an entire decision. Unlike B1, B2 does **not** emit `candidate_consensus`. Unlike B2/B1, B0 does **not** emit a `threshold` section. For a unique leading vector, `supporting_report_ids` remains a diagnostic even if the vector does not reach 70% or fails feasibility; a tied leading set has no arbitrarily selected supporters. No hidden labels or authentic-result fields occur in a method-facing decision.

## Engineering comparison on the S3 demonstration fixture

For the generated S3 `replicate-0001`, station `ST-0001`, cutoff `1000`, the fixture contains eight eligible received reports, six complete candidate vectors and two partial reports. The most common complete vector `(A=0, B=150, C=326)` is supported by five reports. B0 therefore validates its unique feasible plurality (five of six *complete* reports). B1 is unresolved because candidate `B=150` receives only five of eight eligible reports. B2 is unresolved because five complete-vector matches are below the required six of eight.

This deterministic fixture checks algorithm semantics, **not** fraud-detection accuracy, H1–H5 outcomes, independent report corroboration, or the correctness of the accepted B0 vector. B2 cannot detect multiple coordinated contributors submitting the same false vector merely by counting exact matches.

A separate unit fixture shows that B1 may accept candidate-wise 70% scores when no single complete vector reaches 70% under B2. This is the central architectural difference being tested.

## Reproducibility

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli --help
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b2 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b2 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 0
```

The example requires the S3 world to have been generated from the versioned scenario plan. The zero-minute cutoff returns `UNRESOLVED / NO_ELIGIBLE_REPORTS`. The CLI help test includes a regression for `argparse` percent-sign formatting: literal percent signs in help descriptions are escaped as `%%` in source so that Python 3.14 accepts them.

## Information-access boundaries and remaining limitations

B2 is a deterministic fixed-rule comparator; it does not train, calibrate posterior probabilities, authenticate evidence, infer undisclosed provenance, prevent identical false coordinated submissions, or assess true electoral outcomes. Input validation rejects fields outside the public schema, but the Python runner is not a hardened operating-system process sandbox. The baseline accepts effective reports as provided by the time-visible replay; a separate post-decision evaluator will need restricted truth and hidden labels for performance measures, and a decision log will be required for full longitudinal experimental evaluation.
