# Step 2.1 — Observable Consensus Contracts and B0 Plurality

**Research package:** `0.3.0`  
**Consensus input/output contract:** `1.0`  
**Baseline B0 version:** `1.0`

## Scope

Step 2.1 introduces an independently implementable input/output contract for station-contest consensus methods and the first baseline, **B0 (simple full-vector plurality)**. B0 is an engineering implementation used to prepare the controlled comparisons defined in the research protocol. It does not use model training, hidden authentic results, hidden manipulation labels, probabilistic posteriors, undocumented documentary origins, or inferred late evidence. No H1–H5 hypothesis test is performed here.

## Observable-only inputs

The public runner accepts a directory containing **exactly the named public files it reads**: `contest.json`, `stations.json`, and `events.jsonl`. It does not open a run manifest, scenario configuration or any restricted evaluator artifact. For one station and cutoff, the event stream is processed by `replay()` to obtain the time-visible prefix.

`build_consensus_context()` accepts only three explicit arguments:

- `public_contest`: `contest_id`, `rule_set`, and the ordered list of `candidates`;
- `public_station`: the public station identifiers and registered-voter count;
- `observable_snapshot`: station ID, cutoff, effective reports, delivered evidence, disclosed provenance and event prefix IDs.

Each mapping uses an exact field whitelist. Unexpected keys, including injected hidden-label fields, cause a `ValueError`. The builder validates candidate identities, report and station identities, distinct contributors and report IDs, report types, visible evidence references and disclosed origin relations. It creates **frozen, tuple-backed dataclasses** and does not retain mutable references to input dictionaries. This is a software-contract boundary and **not** an operating-system sandbox against an adversarial method implementation.

The input interface is intended for B0–B3. Future methods can read delivered evidence and disclosed documentary-origin relations, but never an undisclosed true origin group. B0 itself does not use evidence quality or provenance when ranking vote vectors.

## Exact B0 decision rule

1. Restrict the observable snapshot to reports with `eligible_for_consensus == true`.
2. A report has a *complete candidate vector* only if it explicitly contains an integer count for **every** candidate named in the public contest schema. An omitted candidate count is **missing**, not zero. An explicit zero is a reported value.
3. Each distinct eligible, complete report contributes **one vote** to its exact candidate-count tuple in contest order. Different transport deliveries of one report and successive corrections of the same report do not contribute additional votes: `replay()` exposes only one current report per ID.
4. Determine the most frequently occurring complete candidate vector. If no eligible complete vector exists, return `UNRESOLVED / NO_COMPLETE_ELIGIBLE_VECTOR`. If multiple vectors share the maximum frequency, return `UNRESOLVED / TIED_PLURALITY`; do **not** apply an arbitrary tie-breaker.
5. For a unique leading candidate vector, check that its nonnegative integer candidate counts sum to **at most** the publicly disclosed registered-voter count. If this necessary electoral feasibility check fails, return `UNRESOLVED / INFEASIBLE_LEADING_VECTOR`, without falling back to the runner-up. Otherwise return `VALIDATED / UNIQUE_FEASIBLE_PLURALITY` with the selected candidate vector and its supporting report IDs.

**Interpretation of the vector.** In Step 2.1, *complete vector* means that **all candidate vote counts are present**. Report-level aggregate claims (`claimed_valid_votes`, `claimed_invalid_ballots`, `claimed_ballots_cast`) are retained but are **not part of the B0 plurality key**, and missing aggregates are never imputed. Visible discrepancies between a complete report's candidate sum and its aggregate claims are counted in `inconsistent_summary_reports`; they do not silently rewrite candidate counts, select a different winner or act as a tie-breaker. Aggregate feasibility and more restrictive ballot-consistency policies must be prespecified as separate variants if tested later. The necessary registered-voter check is **not** a verification of actual turnout, document authenticity or correctness against hidden truth.

B0 has no 70% threshold. `VALIDATED` denotes a decision issued by this baseline under its documented rule; it does **not** imply agreement with the authentic result. Decision correctness can only be assessed later by the restricted post-decision evaluator.

## Output contract

`ConsensusDecision.to_dict()` returns:

- `contract_version`, `method_id`, `method_version`, `contest_id`, `station_id`, `cutoff_minute`;
- `status` (`VALIDATED` or `UNRESOLVED`) and a deterministic `reason`;
- `selected_candidate_votes`, a candidate-to-count map only for a validated decision, otherwise `null`;
- `supporting_report_ids`, a deterministic list for a unique leader (also when the unique leader is infeasible);
- `diagnostics`: received eligible/ineligible report counts, complete/partial counts, distinct vector count, leading support, number of tied leaders, observable summary-inconsistency count, and feasibility of a uniquely leading vector;
- `event_prefix_ids`, linking the decision to the visible information prefix.

These records contain no authentic vote vectors, synthetic manipulation labels or hidden source groups. The current output is a structured decision **value**, not yet a persistent, immutable decision-history artifact. Versioned decision logging and restricted post-decision scoring are later implementation steps.

## Reproducible invocation

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b0 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
```

The corresponding synthetic world must already have been generated using the Step 1 scenario plan. For an earlier event prefix, change `--cutoff`. This may produce a different result because reports and corrections become visible at different times.

## Important limitations

- B0 treats eligible reports as separate votes and **does not correct for documentary copying or coordination**; B3 will introduce an explicitly defined dependence-aware baseline.
- Complete candidate vectors may be reported with inconsistent optional aggregate fields. Those discrepancies are observable diagnostics, not an authentication check.
- The contract currently supports a single-choice contest with one effective report per contributor and one station-contest per decision. Multiple contests, differing eligibility denominators and explicit contributor-registration pools will require additional contract versions.
- The public runner prevents accidental privileged input via explicit file selection and schemas, but it does not provide process isolation from a malicious algorithm.
- The generator's existing Step 1 data and audit artifacts remain valid. No new generator schema is introduced by this baseline implementation.
