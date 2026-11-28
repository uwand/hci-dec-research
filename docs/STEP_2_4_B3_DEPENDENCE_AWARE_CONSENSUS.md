# Step 2.4 — B3: Disclosed-Origin-Aware Nonhybrid Consensus

**Research package version:** 0.3.3  
**Method identifier:** `B3`  
**Method version:** `1.0`  
**Input contract version:** `1.0`  
**Scope:** single-choice, station-contest baseline consensus with time-bounded public observations

## Purpose and comparator status

B3 is a deliberately simple **dependence-aware, nonhybrid comparator**. It adjusts the counting unit of B2's fixed whole-vector threshold using publicly disclosed shared-documentary-origin relations. Unlike B0, B1 and B2, it does not automatically treat every eligible report as a separate information-support unit when a documented relation links reports. Unlike HCI-DEC, it performs no uncertainty inference, learned source-reliability estimation, evidential-quality weighting, anomaly detection or adaptation.

The Chapter 10 specification identifies B3 as a disclosed-origin-aware nonhybrid comparator but does not prescribe a complete mathematical decision rule. The rule below is an **explicit, fixed implementation convention** for experimental reproducibility; it is not a claim that linked reports are malicious or that distinct unlinked components are genuinely independent.

## Information-Access Boundaries

Only `public/contest.json`, `public/stations.json` and the authorized prefix of `public/events.jsonl` are passed through `load_public_context`. The resulting immutable `ConsensusContext` contains effective eligible/ineligible reports, delivered evidence descriptors, **disclosed** origin edges and public metadata. B3 does not access `restricted/ground_truth.json`, `restricted/hidden_labels.json`, true documentary-origin membership, deliberate-coordination groups, scenario generation settings, future disclosure events, or evaluation labels.

The input contract rejects unexpected fields in report and disclosed-relation payloads. The restricted-data separation is at the application/API level; it is not a sandbox for adversarial code. Evidence descriptors remain available in the common contract, but B3 does **not** read their quality values to make decisions.

## Rule: observable origin components

At a station-contest cutoff `t`, denote the set of **effective, received, eligible reports** by `R_t`. Each contributor may have at most one effective report. Corrections replace the report's effective values at their event visibility time without creating a new voting unit.

Construct an undirected graph whose vertices are **all received report identifiers**, including ineligible reports. An edge is present only for a `SHARED_DOCUMENTARY_ORIGIN` relation that has been disclosed by cutoff `t`. Form connected components by transitive closure. This construction is deterministic and independent of edge order or report order. Ineligible reports can connect eligible ones but never contribute a score or an additional denominator unit.

Call a component **eligible-observed** when it contains at least one eligible report. Its classification is:

| Component classification | Deterministic condition | Complete-vector support |
|---|---|---|
| `NO_ELIGIBLE_REPORTS` | No eligible report belongs to the component | None; excluded from denominator |
| `CONFLICTING_ELIGIBLE_CLAIMS` | Two eligible reports disagree on any candidate that both explicitly report | None; included in denominator |
| `PARTIAL_ONLY` | Eligible claims are mutually compatible but no eligible report contains every candidate score | None; included in denominator |
| `SUPPORTS_COMPLETE_VECTOR` | At least one eligible report is complete and every eligible report is compatible with that complete vector | **Exactly one unit** for that vector |

An omitted candidate field is **missing**, never zero. Compatible incomplete reports do not create extra support, and incompatible partial reports can make a component conflicted. A component with several matching complete reports still supplies **one** support unit. Public evidence-score values and optional ballot-summary fields are diagnostic only and cannot change a component's class.

Let `N_t` be the number of eligible-observed components (including partial-only and conflicting ones). For each complete vector `v`, let `s_t(v)` be the number of components supporting `v`. The fixed threshold is

\[
  q_t = \left\lceil \frac{70 N_t}{100} \right\rceil.
\]

A vector can be validated only when it is the **unique leader** in component support, has `s_t(v) >= q_t`, and its sum of candidate votes does not exceed the publicly registered-voter count. The comparison uses exact integer arithmetic. No fallback vector is selected when the leading vector is arithmetically infeasible. At zero eligible-observed components the result is `UNRESOLVED`, never vacuous validation.

This preserves B2's fixed 70% policy while changing its denominator and numerator from reports to **observed provenance components**. It does not enforce a minimum number of distinct components: **one observed eligible component can reach 100%**. That is an intentional limitation of this baseline and must be made visible in downstream evaluations. Additional independence or source-confirmation guarantees belong to explicitly defined alternative policies, not silently to B3.

## Decision reasons

| Status | Reason | Meaning |
|---|---|---|
| `UNRESOLVED` | `NO_ELIGIBLE_REPORTS` | No eligible received report |
| `UNRESOLVED` | `NO_COMPLETE_ELIGIBLE_VECTOR` | Eligible reports exist, but all are incomplete |
| `UNRESOLVED` | `NO_UNCONTESTED_COMPLETE_COMPONENT` | Complete claims exist, but each resides in a conflicting component |
| `UNRESOLVED` | `TIED_LEADING_COMPONENT_VECTORS` | Multiple vectors share the greatest component support |
| `UNRESOLVED` | `ORIGIN_COMPONENT_THRESHOLD_NOT_MET` | Unique leader has fewer supporting components than the required threshold |
| `UNRESOLVED` | `INFEASIBLE_THRESHOLD_VECTOR` | Threshold leader exceeds registered voters |
| `VALIDATED` | `ORIGIN_COMPONENTS_AT_THRESHOLD` | Unique, feasible vector reaches the component threshold |

`VALIDATED` denotes **a decision under the specified rule**, not verified correspondence with the authentic electoral vector. The latter is available only to a separate post-decision evaluator.

## JSON and provenance traceability

B3 retains the shared `ConsensusDecision` structure. The `threshold` object has `minimum_percent: 70`, `denominator_policy: ELIGIBLE_OBSERVED_ORIGIN_COMPONENTS`, and a `denominator` equal to the number of eligible-observed components, **not** the number of reports. The standard `diagnostics.eligible_received_reports`, `complete_eligible_reports`, `partial_eligible_reports` and `ineligible_received_reports` still count reports. In B3, `diagnostics.leading_support` counts **components**.

B3 additionally publishes `provenance_consensus` with:

- `component_policy: DISCLOSED_SHARED_ORIGIN_TRANSITIVE_CLOSURE`
- `disclosed_relation_count`, `observed_component_count`, `eligible_component_count`, `linked_component_count`, `unlinked_eligible_component_count`, `conflicting_component_count`, `partial_only_component_count`
- `supporting_component_ids`: deterministic minimum-report-ID identifiers of the components supporting the unique leading vector (empty for ties)
- `components`: the observable report IDs, eligible report IDs, complete eligible report IDs, classification and supported full vector (if any) of each component
- `independence_caveat`: a reminder that the absence of disclosed links is not proof of independence

The common `supporting_report_ids` lists **complete eligible reports** belonging to leading supporting components. This remains a report-level trace, while `supporting_component_ids` is the information-unit trace. Neither list includes hidden group membership. B0/B1/B2 JSON outputs remain unchanged by the additive, optional B3 fields.

## Illustrative comparison

Consider seven matching reports that share one disclosed documentary origin, and three other complete reports supporting a different vector with no links disclosed among them. With ten eligible reports, B2 sees a 7/10 majority for the copied vector. B3 sees four eligible-observed components: one for the seven copies, plus three singletons. Its threshold is `ceil(0.7 * 4) = 3`, so the three unlinked reports' vector reaches the B3 threshold. This is a *property of the selected comparator*, not evidence that these singleton reports are actually independent or correct.

When no edges are disclosed, every received report is a singleton component and B3's whole-vector decision matches B2's decision at the same cutoff (with B3-specific reason codes and diagnostics). New disclosures can change a decision. A report correction can likewise change component compatibility without adding a new component.

## Executing the comparator

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli --help
```

Using the default S0–S7 engineering plan, the following commands expose both a low-disclosure scenario and a provenance-rich scenario:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b3 --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b3 --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 1000
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-b3 --public-dir outputs\step1-scenarios\S4\replicate-0001\public --station ST-0001 --cutoff 0
```

The CLI parses and displays an observable-only decision; no comparison against authentic truth is performed by this command.

For the shipped deterministic plan in a compatible environment, S3/ST-0001 at cutoff 1000 has no disclosed edges, eight eligible reports, eight observed eligible components, and B3 returns `UNRESOLVED / ORIGIN_COMPONENT_THRESHOLD_NOT_MET` with 5 supporting components and 6 required. In S4/ST-0001, three disclosed edges reduce six eligible reports to three eligible-observed components; one is internally conflicting and B3 returns `UNRESOLVED / ORIGIN_COMPONENT_THRESHOLD_NOT_MET` with 2 supporting components and 3 required. These are **engineering reference examples only**; no H1–H5 finding is implied.

## Integration and methodological limitations

- The graph contains disclosed documentary-origin links only. Undisclosed real dependence and latent coordination are intentionally invisible; distinct observed components must **not** be described as proven independent.
- Transitive closure is conservative. A report that is ineligible to vote can still expose a disclosed path between eligible reports; a mixed component can withhold support even when one of its reports is accurate.
- The 70% cutoff is an explicit, fixed comparator policy adopted for comparability with B2; it is **not** a posterior probability, a learned weight, or a universally optimal threshold.
- Components of different size have equal weight. This prevents repetition within an observed source from multiplying support, but also deliberately ignores information that a richer method might use.
- Incomplete reports and conflicting components remain in the denominator. As with other fixed-threshold comparators, more information can revoke a prior validation.
- A singleton component does not establish source independence. B3 can validate based on one observed component, a limitation to be measured rather than concealed.
- Scenario-plan profiles are generation fixtures, not experimental efficacy findings. Post-decision evaluation must use restricted authentic vectors and hidden generation labels without leaking them into the method.

B3 is now suitable for baseline integration testing in Step 2.5. Concluding H2, or any other hypothesis, requires a prespecified experiment, multiple independent generated worlds, an evaluator and appropriate statistical analysis.
