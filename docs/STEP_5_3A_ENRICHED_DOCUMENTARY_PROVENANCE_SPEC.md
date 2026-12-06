# Step 5.3.A — Enriched Documentary Provenance Specification

**Status:** Revised specification; bounded engineering implementation in v0.6.2.1, scientific qualification remains open.  
**Target:** Revised Step 5.3.A, prior to Step 5.4.  
**Baseline:** HCI-DEC 0.6.2. The revised patch supersedes the earlier, not-installed abstract-attestation proposal. No reserved partition may be opened.

## 1. Motivation and traceability

The original generator (`simulation/shared_documentary_origins.py`) samples latent report-origin groups and source-level content errors. Each report has one evidence ID and every evidence object has the type `SYNTHETIC_RESULTS_SHEET_SURROGATE`; capture times are 10–18 minutes and submission follows within 0–3 minutes. `simulation/event_emulator.py` supports report delivery, evidence delivery, positive common-origin disclosure, redelivery and correction. Its evidence payload does not identify a source document, a document version, a capture activity or a derivation path. The delivered Step 5.3.A uses a stochastic pair-review sidecar referencing the first delivered evidence per eligible report. Its RICH condition assumes correct comparisons of latent group tokens; it does not establish an observable image-verification process. Its SINGLE and MULTIPLE extremes are intentionally controlled conditions, not a model of the prevalence of documentary diversity in an election.

The audited Step 5.2 population contains 386 of 432 stations with at least two true origins, 411 with at least two disclosed components and zero with publicly established distinct origins. It contains 859 same-origin pairs, of which 368 are disclosed and 491 missed, and 298 distinct-origin but coordinated pairs. The limitation is not an absence of generated latent origins; it is a combination of coarse documentary representation, incomplete observations and the admissible-dependence policy.

The specification follows Chapter 5 §5.5.1 (attributed provenance graph and uncertain dependencies), Chapter 7 (feasibility, competing models, contextual sufficiency and temporal revision), Chapter 9 (restricted truth and time-visible public observations), and Chapter 10 (common evidence prefixes, independent worlds and qualified inference). TFASOFT Whitepaper [18], §§3, 4.1, 4.5, envisages photos/videos of count boards, signed minutes and other counting evidence, capture metadata, signed submissions and citizen review. It does not specify a certified document-distinction service. This experimental extension is consistent with those information categories but does not claim such a service is deployed. No empirical frequencies, authenticity guarantees or independence guarantees are inferred from the Whitepaper.

## 2. Separate identity, evidence and dependence

The following are different entities or relations, not interchangeable identifiers:

| Entity | Meaning |
|---|---|
| Station-contest | Electoral scope and counting rules |
| Source object | Physical or recorded information-bearing object (e.g., board or paper minutes) |
| Source version | State/content of a source object at a specified time |
| Observation activity | Direct tallying, transcription, or another acquisition process |
| Capture | Photo, video segment or surrogate of a particular object/version/activity |
| Media asset | Bytes or synthetic analogue, potentially copied/transformed |
| Report revision | Structured numerical assertion linked to one or more evidence items |
| Contributor / reviewer | Pseudonymous actor with a specified role |
| Provenance claim | Time-visible assertion about relationships, with evidence, method and uncertainty |
| Error mechanism | Latent causal source of error or coordination; may affect several different objects |

A source object may have several versions. Two photos of one board, including photos at different times, do not establish two documentary objects. A board and paper minutes can be two objects even if the minutes transcribe the board. Different bytes, devices, users, types and timestamps are not proof of distinct informational origins or conditional independence. A video showing a board is a capture of that board; a video of counting is evidence of an observation activity. A short segment need not support a complete vector.

## 3. Source and capture model

Versioned, extensible source/evidence categories:

- `TALLY_BOARD`: temporary board displaying partial or final counting totals.
- `PAPER_MINUTES`: paper record, including visible signature/official-form descriptors without asserting authenticity.
- `OBSERVER_TALLY_SHEET`: separate observer record; proposed experimental category of other counting evidence.
- `COUNTING_OBSERVATION`: direct observation activity that may be documented by a video segment or an observer's record. A video is a capture modality, not automatically a separate source object.
- `UNRESOLVED_SOURCE`: unidentified or unreadable source; no diversity credit solely from this label.

Model source creation and versioning before capture. Generate contents according to distinct mechanisms: direct observation errors, document transcription errors, inherited source errors, partial counting, and coordinated changes. Separate source content error, capture/recognition error, report transcription error, intentional report manipulation and network timing. The same error can affect a board and derived minutes. A later document is not necessarily more accurate; a partially recorded count is not automatically a contradiction of a later complete count. Use separate, versioned random streams so observation-arm changes do not alter the underlying world.

Allow multiple captures per source and zero, one or multiple media items per report. The synthetic media policy should respect the Whitepaper's proposed upper bounds (10 media files including at most two videos of at most 30 seconds each) where that policy is modeled. Relative simulation minutes are not assertions about actual counting schedules; absolute polling-day metadata, when modeled, must be consistent with the stated capture window. Source availability, citizen access, capture choice and upload success must be distinct random mechanisms. No requirement that every available document is photographed or delivered.

## 4. Public/restricted boundary and event contract

Restricted store: true object/version and activity IDs, actual lineage, actual source content and errors, actual manipulation/coordination, actual capture attribution, truth labels. Public store: only observable claims and records with explicit uncertainty and visibility time. Never expose true source IDs, hidden group IDs, labels, or truth-derived tokens disguised as public identifiers. Opaque public handles identify claims or observed artifacts, not guaranteed physical identity.

A new versioned contract (not a silent modification of historical schemas) should support:

| Public event | Required semantics |
|---|---|
| `REPORT_DELIVERED` / `REPORT_CORRECTED` | Station-contest, contributor, revision, observed numerical fields, media references, capture/submission timestamps, visibility |
| `MEDIA_DELIVERED` | Media ID, report revision, modality, claimed object type and version/stage if observed, observable features, legibility/completeness, integrity information, visibility |
| `PROVENANCE_ASSERTED` | Assertion ID, subject/object references, relation and scope, reviewer or acquisition method, supporting evidence, uncertainty/decision state, visibility |
| `PROVENANCE_REVISED` / `PROVENANCE_RETRACTED` | Prior assertion reference, reason and replacement if any, visibility; append-only |
| `REPORT_REDELIVERED` | Same report identity; no extra observation credit |

Proposed claim vocabulary: `SAME_SOURCE_OBJECT`, `DISTINCT_SOURCE_OBJECTS`, `CAPTURED_FROM`, `DERIVED_FROM`, `TRANSCRIBED_FROM`, `SHARED_INFORMATION_ORIGIN`, `UNKNOWN`, `CONTESTED`. These are typed, defeasible claims. Distinguish source-object identity from source-version identity and upstream dependence. Use only evidence-linked, station-contest-compatible relations with a specified validation policy. A claim of derivation does not equate two physical objects; it constrains their dependence model. Missing claims do not establish independence. A contested relation triggers a review or expands uncertainty according to a prespecified rule; an inconsistent hard-constraint family must never be treated as vacuously satisfying sufficiency.

Capture, submission, delivery, and verification times are distinct. At cutoff t, only records delivered and claims available at or before t may influence the snapshot. A later retraction changes later snapshots, not the historical snapshot. Preserve stable event ordering, scope checks and immutable commitments. Reject unsupported references, future references at decision time, cross-station links, invalid derivation cycles and unexpected restricted fields.

## 5. Observation channels and uncertainty

Compare paired public observation arms on the same reports/media/world: LEGACY (generic evidence, historical positive disclosures), TYPED (document descriptions and acquisition metadata, uncertain identity), REVIEWED (additional evidence-linked comparison claims), DEGRADED (missing, delayed, wrong and correlated claims). Retain the narrow perfect-comparison scenario only as a conditional sensitivity bound; the sealed true provenance remains an evaluator-only diagnostic.

A synthetic measurement proxy may sample observations conditional on true objects, but must model false merges, false splits, unknown readings, misclassification, correlated reviewer mistakes, incorrect filiation and delayed/retracted claims. It must identify its assumptions and record an error matrix evaluated after commitment. Two agreeing readers of a misattributed image are not independent verification. Integrity hashes and signatures authenticate bytes/association with a key under the modeled trust contract, not the photographed content or the source relationship. No real-media recognition or operational source certification is implied.

## 6. Decision semantics: two distinct uncertainty layers

For each candidate result h and cutoff t, construct the admissible source-object assignments from the visible provenance graph. Compute a documentary diversity diagnostic D_doc(h,t): the minimum number of distinct, sufficiently legible, relevant source objects supporting h over admissible object assignments. Count an object once even if it has multiple captures, versions, transmissions, or contributing reports. Partial documents can support only observed fields; do not claim full-vector support unless justified by the chosen completeness policy. If there is an unresolved required object attribution, preserve uncertainty rather than invent a second source. Empty/inconsistent families yield REVIEW; unprocessed cases are recorded failures.

Separately define admissible upstream dependence structures (copying, shared count error, coordination, source-object and transcription effects). Two known distinct objects may still share a latent error mechanism. Do not remove an all-common *information-error* scenario merely because object-level COMMON is excluded. A board-to-minutes copy is a direct counterexample. Distinct source objects alone never justify multiplying independent likelihoods.

Maintain the historical two-documented-group requirement and thresholds (lower probability 0.70, margin 0.10, documentary grade 0.50) for historical comparisons. Expose D_doc >= 2 as a separate candidate documentary-diversity gate, not a silent redefinition of the existing two-information-group rule. A future policy adopting this gate must explicitly specify the corresponding dependence family, calibrate/qualify likelihoods on independent data, and be approved before any operational validation is authorized. Use existing REFERENCE and SHARED_CONTAMINATION only for well-defined single-primary-source report projections under stated assumptions. Multiple-source reports require a justified attribution/likelihood extension or an explicit unsupported diagnostic status; do not multiply one report for each attached item. OUTSIDE and electoral feasibility remain mandatory. The existing candidate-vector scope does not become complete-result validation through richer provenance.

## 7. Required deterministic temporal fixtures

Primary fixture: same station/contest, final board A, two eligible reports R1/R2 with photos delivered at minute 40, paper minutes B and report R3 at minute 70. Assume the associated media and sufficiently reliable object distinctions are visible by their indicated times. Use identical feasible complete vectors and sufficient documentary quality in the positive fixture. The table describes object diversity, not an unconditional validation decision.

| Cutoff | Reports visible | Source objects established | Expected documentary gate |
|---|---:|---:|---|
| 39 | 0 | 0 | FAIL |
| 50 | 2 | 1 | FAIL |
| 69 | 2 | 1 | FAIL |
| 75 | 3 | 2 | PASS under the stated distinction/quality assumption |

Variants (all must be tested):

1. R3 arrives at 70, its media at 85: at 75 documentary diversity is still insufficient; reassess at 85.
2. Both media are available at 70, the decisive distinction claim arrives at 80: do not establish two sources at 75; reassess at 80.
3. Paper minutes copy the board: two documentary objects, shared upstream error admissible. Documentary gate may pass, information-independence gate is not established.
4. R3 supplies a third photo of the board, or a screenshot/recapture of a photo: no second source credit.
5. A later version of the same board: one object, distinct versions. Partial-to-final update must not be counted as a second source.
6. Distinct minutes contradict the board on a decisive field: qualified conflict -> REVIEW, not automatic validation.
7. A distinct object supports a different candidate vector or is unreadable/incomplete: diversity of available objects does not establish two supporting objects for h.
8. False split, false merge, correlated agreeing reviewer errors, contested/retracted relationship, coordinated distinct sources: preserve uncertainty, do not treat as independence proof.
9. Video of a board vs. video of actual counting; independent observer tally vs. copy of board; incomplete counting segment; multiple media on one report and no media on another.
10. Duplicate delivery, delayed sync, future assertion, wrong station, restricted-field injection, impossible lineage, inconsistent constraints. Preserve exact public replay and failure reason.

Run fixtures at each visibility boundary (just before, equal, just after). A decision before a late event must be unchanged by that event. Validation is not an expected outcome unless *all* relevant gates and the specified conditional model policy are satisfied.

## 8. Mixed-population design (proposed, freeze before running)

Do not use SINGLE/MULTIPLE extremes as the sole representation of polling stations. Maintain them as targeted controls. The new main engineering population should contain a heterogeneous mix of source availability: one-source sparse access, board plus minutes, and board plus minutes plus an additional observation/observer record. As an explicit design proposal (not an empirical estimate), use available-source profile allocations 20% / 50% / 30%, so documentary diversity is prevalent in the generated availability profile. Do not force observed diversity: capture choice, overlap, eligibility, access and delays can reduce the number actually available to the consensus. The main design should allow 2–8 contributors per station, as proposed in Chapter 10. Include separate same-document-copying, distinct-but-derived, genuinely separate observation and coordination cases. The shared-origin and disclosure parameters must not be chosen to maximize HCI-DEC performance.

A bounded design proposal is 4 independent worlds of 30 stations in each of three predefined strata (mixed availability, same-origin-heavy stress, distinct-source-but-dependent stress), 12 worlds/360 stations total; the mixed stratum has 6/15/9 availability-profile stations per world. This is an engineering diagnostic, not a final precision calculation. Fix scenario timing, capture selection, error mechanisms, observation-channel rates, seeds and resource limits in a new manifest before generation; use fresh disjoint allocations. Compare observation arms on identical worlds, report paired world results, and retain the original controlled Step 5.3.A results as a reference if run. No data-dependent extension for favorable coverage. If source counts exceed the exact enumeration budget, report unresolved or resource failure and use a proven conservative bound only where justified (e.g., a verified cannot-link proves at least two distinct objects without enumerating all partitions). Do not equate that bound with a posterior bound or full gate. Keep the 2–8 contributor population; do not silently truncate it to four to avoid computational difficulties.

## 9. Required outputs and acceptance

At prespecified times (including 50, 75 and a final cutoff) report distributions of available true source objects, objects captured/delivered, distinct objects established, informational-origin groups (restricted), supporting source counts, provenance error/unknown/conflict rates, and decision transitions. Separate documentary and probabilistic failures. Report coverage C, wrong-validation incidence W, conditional risk R (undefined at zero coverage), review burden and time to documentary sufficiency; include the number of false documentary acceptances even when the numerical result is correct. Record ALL_COARSENINGS budget failures rather than silently treating them as normal abstentions. Use identical evidence for all comparable methods and clearly label oracle access. Do not infer H2/H3 from an engineering diagnostic.

Implementation acceptance: strict versioned schema, fresh manifest, deterministic fixtures all pass, paired arms preserve the same underlying world, public replay works with restricted stores removed, no future evidence, exact same-environment replays, independently recomputed metrics, all forbidden held-out operations rejected, historical tests unchanged. Archive public evidence commitments and provenance assumptions; keep truth/restricted labels out of public audit bundles. Record environment and cross-environment differences. Extend the Step 5.4 explanation checklist with source object/version, capture, supporting fields, lineage, assertion status, availability time, dependence assumptions and gate reasons.

Scientific disposition: G04, G05 and G08 remain open until channel adequacy and likelihood qualification are supported. Step 5.1 calibration and reproducibility findings remain open. The corrective investigation may establish that documentary representation can support a positive conditional diversity gate; it cannot certify real-world independent observations or grant final held-out authorization. The project must decide on the final contextual sufficiency definition and qualified model family before the experimental lock. The specification is delivered with a versioned engineering implementation. See the companion implementation report for the implemented subset and unresolved requirements.


## 10. Numerical qualification and causal generation (approved revision)

Chapter 6 §6.3.3 requires a transcript discrepancy measurement on aligned reliably readable fields, undefined where comparison is impossible. For a final report and an eligible same-scope final document, define the descriptive discrepancy as the sum of absolute field differences divided by max(1, the sum of readable comparable document values). Intermediate counts are never credited to a final-vector gate and their earlier values are not numerical contradictions. Unknown context, unavailable interpretation, illegibility, and infeasible document counts are not agreement. The classes are FULL_SUPPORT, PARTIAL_SUPPORT, CONTRADICTORY, INTERMEDIATE_COUNT, OUT_OF_SCOPE, UNDETERMINED, NO_NUMERIC_EVIDENCE, INFEASIBLE_DOCUMENT and PENDING. Partial support is field-specific. Two complementary partial documents do not create two complete supporting documents. A contradictory document can supply an alternative feasible candidate vector. The report remains observable and is not automatically excluded merely because documentation is absent or inconsistent. The engineering policy sends any qualified comparable numeric contradiction or inconsistent provenance constraints to REVIEW; this conservative policy must subsequently be qualified. The candidate documentary and contributor gates require two distinct supporting objects and two distinct eligible contributors respectively. This is a proposed sufficiency gate, not a replacement for the historical robust information-group requirement. All-common upstream error remains admissible. No posterior or manipulation probability is invented, and OUTSIDE remains unqualified in the new multi-document setting.

For each report preserve individual document assessments, fields and provenance, full/partial/conflicting counts, maximum discrepancy, component-relative mean of maximum discrepancies, readable-field mismatch fraction, numeric support coverage, extraction uncertainty, context mismatch, unresolved evidence, inter-document conflict and a capped lower bound on supporting source count. Raw counts are not independent votes; duplication must not dilute maximum discrepancy or remove an established contradiction. A component-relative mean is conditional on observed grouping and is not guaranteed invariant under undisclosed duplicates. These are candidate observable features for later independent risk qualification; do not feed them into historical fitted coefficients. The full-support object bound is exact for the two-object threshold using equality closure and a cannot-link among supporting components (all supporters can otherwise share one object, other components separate). It is not exact cardinality beyond two and is not a likelihood or posterior bound. No exhaustive partition enumeration is needed for this limited predicate.

Use a new master seed 202612051536 and keyed SHA-256 draws derived from world/station/stream/semantic indices with unbiased bounded integer rejection sampling. Independent random streams are not independent generated vectors: generate truth once, then source content conditional on truth and lineage, then report from the source actually consulted, with explicit ordinary/intentional errors, then captures of accessible objects, then extraction from captured fields. Correlated false content arises upstream before reporting. Do not generate a favorable document after seeing a report. Preserve intentional manipulation labels separately from numerical correctness. Short direct-counting video clips are incomplete even if their source has a final latent vector. The generator uses 2–8 contributors and up to three media per report; the assessment contract permits up to ten including at most two videos of at most 30 seconds. Separate timestamps govern creation, capture, report visibility, delivery and interpretation. Media and comparisons not yet available have no numeric/provenance credit. A report revision replaces the previous active revision without rewriting the prefix. Retraction removes the claim only from its visibility boundary.

The mixed stratum has a nominal intrinsic-consistency design target of 90%, not a guaranteed rate. Strict acceptance requires both intrinsic and observable consistency >80% over ALL generated mixed-stratum reports, including reports without media, with the observable measure at the final cutoff. Intrinsic full support requires a complete actual final capture whose source content agrees with the report. Observable full support requires reliable complete final extraction. Explicit errors, delayed media, short clips and wrong readings can reduce either measure; agreement does not establish authenticity. The fixed seed is not searched or replaced for favorable outcomes. Report stress strata separately; they intentionally need not meet the nominal target. Preserve the historical qualification and held-out allocations, including the superseded proposal; no new held-out partition is defined or opened.

The implementation uses separate public/restricted engineering world files and digest-bound plan/prepare/commit/score stages. Its RICH channel is explicitly a high-quality synthetic measurement assumption: comparisons are incomplete but correct where emitted; NOISY uses correlated misattribution, flips and retraction. Neither is a deployed recognition or authentication system. Claimed document type/stage/version timing and scope are simplified observations. Public lineage is an undirected DERIVED relation, while true directional lineage is restricted. This bounded implementation does not implement a complete general provenance DAG, real OCR, cryptographic reviewer authentication, full-result-vector modeling, learned anomaly scoring, new likelihoods, or final matched-coverage evaluation. Those remain scientific prerequisites, not silent successes.
