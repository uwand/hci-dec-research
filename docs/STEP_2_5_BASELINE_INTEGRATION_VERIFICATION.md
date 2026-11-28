# Step 2.5 — Baseline Integration and Verification

**Research package:** `0.3.4`  
**Observable consensus contract:** `1.0`  
**Paired baseline-batch schema:** `0.1`  
**Methods:** B0, B1, B2 and B3, each with method version `1.0`

## Purpose and scope

Step 2.5 implements **paired, public-only engineering execution** of the four fixed consensus comparators. It fixes the inputs to a common station-contest and synthetic-minute cutoff, runs B0–B3 on the **same immutable `ConsensusContext`**, records every method decision and its observed event-prefix identifiers, and produces repeatable decision and comparison logs with content hashes.

The phase is **not a post-decision evaluator**, an H1–H5 experiment, a finding about electoral authenticity, or an implementation of the HCI-DEC hybrid inference architecture. The words `VALIDATED` and `PASS` have different scopes: `VALIDATED` is a baseline's own deterministic rule outcome; `PASS` is verification that integration artifacts reproduce from the specified public inputs. Neither establishes that a proposed result matches the authentic vote vector.

## Shared information boundary

The batch orchestrator reads an operator-level **`plan_manifest.json`** to enumerate independently generated worlds (regime, S7 phase, replicate number and world-relative path). It does **not** pass the plan index, generator parameters or seed to any method. The only method inputs originate from:

- `public/contest.json` (contest rule and candidates)
- `public/stations.json` (public station metadata and registered-voter limit)
- `public/events.jsonl` (time-visible reports, evidence, revisions and origin disclosures)

For each station and cutoff, the existing `load_public_context` adapter validates the public schemas and replays the authorized event prefix. It produces a frozen `ConsensusContext` containing reports and effective corrections, evidence, disclosed origin relations and event IDs. Each method is called against the **same context object**. Hidden labels, source-generation groups, manipulation truth, authentic vote counts, future disclosures and the contents of `restricted/` are not consumed. A negative test regenerates the entire batch from a **public-only copy** of the plan directory that contains no `restricted/` directories at all.

The boundary is contractual and application-level, **not a hostile-code or operating-system sandbox**. Downstream experimental infrastructure should isolate the evaluator's privileged data and access rights separately.

## Commands

From the project root directory (Windows PowerShell):

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli --help
```

Compare four methods on one frozen station/cutoff snapshot:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli consensus-all --public-dir outputs\step1-scenarios\S3\replicate-0001\public --station ST-0001 --cutoff 1000
```

Produce a paired engineering batch from **an existing generated** S0–S7 plan (the plan must be generated separately; no generation occurs in this command):

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli baseline-batch --plan-dir outputs\step1-scenarios --out outputs\step2-baselines --cutoffs 0 20 1000
```

`--out` must designate a **new, nonexistent directory**. This prevents accidental replacement of already committed outputs. Cutoffs must be distinct nonnegative integers; the runner sorts them numerically to obtain stable output order. This is a deliberately small **engineering verification** schedule, not a frozen experimental sampling schedule.

Independently reconstruct and verify the stored batch using the same original generated plan:

```powershell
.\.venv\Scripts\python.exe -m hci_dec.cli baseline-verify --plan-dir outputs\step1-scenarios --run outputs\step2-baselines
```

The `baseline-verify` command compares input-content SHA-256 digests, checks all committed output hashes and **recomputes the output byte-for-byte** from public data. The input plan and public files must remain unchanged. SHA-256 checksums provide integrity/reproducibility checks but are **not digital signatures** or an adversarial storage security guarantee.

## Output files and schema

The batch creates five files under the new output directory:

| File | Purpose |
|---|---|
| `decisions.jsonl` | One row for **each method × world × station × cutoff**, including the full existing `ConsensusDecision` dictionary and the shared public-snapshot SHA-256 digest |
| `comparisons.jsonl` | One row for **each world × station × cutoff**, listing all methods' statuses, reasons, validation agreements and abstentions |
| `summary.json` | Engineering-only decision/status/reason counts and paired comparison-class counts; it contains no labels or accuracy estimates |
| `batch_manifest.json` | Batch schema, method versions, input plan-index/public-file hashes, temporal schedule and output-file hashes |
| `integration_report.md` | Human-readable engineering report and explicit scientific limitations |

The `world` descriptor includes only `regime_id`, `phase_id`, `replicate` and `relative_path`. It is operator-side grouping metadata. Every decision row contains a shared `snapshot_sha256`, the *same* `event_prefix_ids` and the method's unmodified `decision` object. The effective decision time, method version, selected vote vector or unresolved status, supporting report identifiers, threshold diagnostics and B3 provenance trace remain available for later checking.

The SHA-256 snapshot digest is computed from a canonical JSON representation of the frozen observable context, including the evidence and provenance visible at the cutoff. This is **not** an estimate of the probability that the selected vector is correct. The batch manifest identifies versions of all four baselines and hashes every public input file used to construct these contexts. Neither raw hidden labels nor authentic counts are archived in the baseline output.

## Paired comparison classification

For each single snapshot, the deterministic comparison layer classifies the four methods as follows:

| Class | Meaning |
|---|---|
| `ALL_UNRESOLVED` | B0–B3 return `UNRESOLVED` |
| `ALL_VALIDATED_SAME_VECTOR` | B0–B3 validate exactly the same full candidate vector |
| `MIXED_VALIDATED_UNRESOLVED` | At least one method validates; others abstain; all validated vectors (if any) agree |
| `CONFLICTING_VALIDATIONS` | At least two methods validate different complete candidate vectors, whether or not other methods abstain |

The comparator does **not** infer truth from agreement. In particular, `ALL_VALIDATED_SAME_VECTOR` could still identify an incorrect result. Contradictions and method-specific decision reasons are retained, not silently converted into a majority decision.

The empty-cutoff diagnostic differences are preserved deliberately: B0 uses `NO_COMPLETE_ELIGIBLE_VECTOR` while B1–B3 use `NO_ELIGIBLE_REPORTS`. In all cases the decision status is `UNRESOLVED`; the integration runner does not rewrite individual baselines' reasons.

## Reproducibility and regression checks

The automated test suite verifies:

1. The four methods consume the same public context and event-prefix identifiers for each snapshot, with stable method order and versioned results.
2. All decision identifiers, eligible-report counts, candidate vectors and temporal metadata agree with the shared input contract.
3. Re-running the same plan and cutoffs (even with reordered CLI cutoff arguments) writes **byte-identical** files, including the final manifest.
4. The verification command rejects changed public sources, modified decision logs, altered comparison logs and malformed scenario indexes.
5. An injected hidden label in a public event fails before a new batch is committed; `restricted/` files are unnecessary for both generation and verification of baseline decisions.
6. S7 world phases remain separate, with no retroactive rewriting of earlier decisions; B3 cannot use an origin link until its event is visible.
7. The CLI help, individual snapshots and full batch/verification commands work as executable interfaces, including Python 3.14-compatible `argparse` help texts.

## Development reference fixture

For the shipped S0–S7 demonstration plan (18 generated worlds, 12 stations per world), running the three **engineering** cutoffs `0`, `20` and `1000` is expected to produce:

| Quantity | Value |
|---|---:|
| Independently generated synthetic worlds | 18 |
| Station-world objects | 216 |
| Paired station/cutoff snapshots | 648 |
| B0–B3 decision rows | 2,592 |

The counts above describe **repeated information states**, not 648 independent replicates or 2,592 independent electoral trials. The independent replication unit remains the **synthetic world**. Different stations within one world may share generating parameters, reports within a station are correlated, and repeated cutoffs form a single station trajectory. Therefore, decision counts and descriptive coverage in `summary.json` must never be presented as precision estimates, H1–H5 results or evidence of superiority.

At S3/ST-0001/cutoff 1000, the deterministic example yields `B0=VALIDATED` and `B1=B2=B3=UNRESOLVED`. The shared comparison class is `MIXED_VALIDATED_UNRESOLVED`. This is a rule-verification example, not a truth comparison.

## Requirements for the post-decision evaluator

A separate, privileged evaluator will be needed in a later step to compare the **already committed** `decisions.jsonl` to restricted ground truth. That evaluator must preserve the unmodified decision logs and associate each decision with its originating world/station/cutoff. It should distinguish station-level wrong validation, coverage, unresolved/review outcomes and (where a method defines them) probabilities and calibration. No artificial probability may be assigned to B0–B3 just to calculate probabilistic metrics.

Future experimental analysis must define frozen development/evaluation partitions, the required cutoffs, scenario regimes and precision targets in advance. Paired comparisons should aggregate appropriately **within independently generated worlds** before statistical inference; neither report count nor time-snapshot count substitutes for the number of independent worlds. S7 currently comprises changed *world batches*, not a continuous within-world adaptation engine or a label-release protocol.

Step 2.5 establishes integration and decision-log reproducibility. It does **not** complete the full information-security audit, the post-decision evaluator, the hybrid HCI-DEC implementation or the final experiments specified in Chapters 9 and 10.
