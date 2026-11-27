# Step 1.2.4 — Coordinated Manipulations (Package 0.2.4)

## Research purpose

This increment models **deliberate, station-level coordination among eligible
contributors**, separately from independent intentional alteration, accidental
transcription errors, and shared documentary origins. A group of contributors
may submit the same plausible but incorrect **complete latent vote vector**,
even when their underlying documentary origin groups are independent.

The label *manipulated* identifies an **artificial generation mechanism**. It
is neither a legal allegation of electoral fraud nor a claim about real-world
prevalence. The demonstration is a software-verification fixture, **not a test
of H2 or any other dissertation hypothesis**.

## Configuration schema 0.5

The new strict schema `0.5` extends schema `0.4` with four reporting options:

| Option | Semantics |
|---|---|
| `coordinated_station_probability` | Probability that a station is selected to attempt coordinated falsification. A station can host an attack only if there are enough eligible contributors and a permissible vote transfer is possible. |
| `coordinated_participant_fraction` | Target fraction of **eligible** contributors joining the station's coordinating group. |
| `coordinated_min_participants` | Minimum eligible members of a coordinating group, at least two. |
| `coordinated_vote_transfer_range` | Inclusive `[minimum, maximum]` number of votes transferred from one candidate to a different candidate, conserving the total valid votes. Both bounds are positive integers. |

When a station is eligible for the attack, its group size is:

```text
min(eligible_count,
    max(coordinated_min_participants,
        ceil(coordinated_participant_fraction * eligible_count)))
```

A station with fewer than `coordinated_min_participants` eligible contributors
or no candidate with enough votes for the minimum transfer is not attacked.
The new configuration fields are mandatory in v0.5, even when the attack
probability is zero. With a nonzero attack probability, the participant fraction
must be positive.

**Interpretation:** `coordinated_station_probability` is a generator parameter,
not the realized fraction of attacked stations and not a real-election estimate.
The realized number of attacked stations is reported in the manifest.

## Generation and precedence

1. Generate synthetic ground truth and documentary information origins, as in
   schema `0.4`.
2. Generate contributors, eligible statuses, ordinary errors, independent
   intentional manipulations, omissions, evidence surrogates and latent
   documentary-origin groups exactly as in the pre-existing pipeline.
3. Using a **dedicated coordination pseudorandom stream**, sample attack
   eligibility per station and, where feasible, a subset of eligible
   contributors.
4. Generate **one complete incorrect target vector per coordinated station**.
   A positive vote transfer changes two candidate counts while preserving the
   authentic total valid votes. Reuse this target for every group participant.
5. For a participant, replace only the candidate counts actually observed in
   its report; omitted candidate counts remain omitted. Set observed summary
   fields to the authentic totals, leaving `null` fields as `null`.
6. An intentional coordinated alteration overrides any earlier individual
   error or independent manipulation for the selected contributor. Unselected
   reports retain their original generation mechanism.
7. Emit events using the unchanged public event protocol. Coordination
   membership and target vectors stay only in the sealed hidden-label store.

The generator currently supports **at most one coordinating group per station**.
This is a deliberate restriction of Step 1.2.4, not a general assumption about
real-world collusion or a claim that provenance disclosure detects coordination.

## Coordination is not documentary provenance

`true_origin_group` identifies a contributor's latent **documentary origin**.
`coordination_group_id` identifies participation in the same intentionally
coordinated alteration. The two relations are sampled independently.

`ORIGIN_DISCLOSED` still discloses only sampled *documentary source* relations.
It must never be read as a revelation of a coordination group. In particular,
reports with different origin IDs may deliberately submit the same false
vector. Conversely, multiple nonmanipulated reports can share the same
accidentally incorrect documentary source (Step 1.2.3).

## Hidden-label extension

Each v0.5 hidden label includes these **sealed, evaluator-only** fields:

| Field | Description |
|---|---|
| `is_coordinated_manipulation` | Boolean: this report was intentionally modified by a coordinating group. |
| `coordination_group_id` | Stable group identifier, or `null` for nonparticipants. |
| `coordination_target_candidate_votes` | Complete common latent target vector, or `null` for nonparticipants. |

For participating reports, `is_manipulated=true`,
`generation_mechanism="COORDINATED_VECTOR_REPLACEMENT"`,
`is_ordinary_error=false`, and `requested_error_mechanism="NONE"`.
The reported candidate scores may be partial: the *target* is complete,
but each contributor's observation mask is retained.

The validator additionally verifies that each coordination group has at least
two members, all are eligible, their target is identical and nonnegative,
the target differs from truth while preserving the station's valid-vote total,
and each visible candidate count agrees with that target. It verifies that
nonmissing summary fields agree with authentic totals for coordinated reports.

The `run_manifest.json` counts for v0.5 include `coordinated_reports`,
`coordination_groups`, and `coordinated_stations`. This manifest is for the
experiment operator, not an inference-method input.

## Observable interface and limitations

There are **no new public event types or report fields**. Inference methods
receive only event-prefix projections produced by `replay()`.
No actual group membership, coordination target label, generation intent,
or ground-truth score is available in the method-facing API.

The chosen intervention mechanism is intentionally compact: one shared
sum-preserving false vector per selected station, at most one coordination
group per station, and only eligible contributors selected for that group.
More sophisticated adversarial document forgery, time-dependent strategies,
identity attacks and adaptive collusion are beyond this increment.

This is a **software-level information-flow contract**, not operating-system
access control. Merely putting files under `restricted/` does not prevent a
malicious local user from reading them. The evaluation runner must explicitly
isolate method inputs in later steps.

## Quick start (Windows PowerShell)

Run from `C:\dev\hci-dec-research` after applying this patch:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m hci_dec.cli generate --config configs\step1_coordinated.yaml --out outputs\step1-coordinated
.\.venv\Scripts\python.exe -m hci_dec.cli validate --run outputs\step1-coordinated
.\.venv\Scripts\python.exe -m hci_dec.cli replay --events outputs\step1-coordinated\public\events.jsonl --station ST-0001 --cutoff 1000
```

Use a **new output directory**; the generator refuses to overwrite nonempty
runs. With the included configuration and tested package versions, the
fixture produces 12 stations, 53 reports, 49 coordinated reports and 12
coordination groups (with one group per station). Exact reproduction also
depends on compatible Python, NumPy and PyYAML versions.

Example at `ST-0001`: the authentic vector `(A=88, B=103, C=170)` is changed to
`(A=86, B=105, C=170)`. Its three generated reports agree, have **distinct
documentary origin IDs**, and share one hidden coordination group. The public
`replay()` output contains only their claims, not either hidden relation.

## Compatibility and reproducibility

The original schemas `0.1`–`0.4` retain their respective generation paths.
An additional RNG stream with tag `1111` is used only for v0.5 coordination.
Tests assert that earlier deterministic public event streams are unchanged;
changing the simulator version updates run metadata, not historical output
fixtures. Any change to the ground-truth or event-generation contracts must be
covered by regression tests before the research experiment protocol is frozen.
