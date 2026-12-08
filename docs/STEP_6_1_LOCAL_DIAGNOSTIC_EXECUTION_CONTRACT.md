# Step 6.1 — Local Diagnostic Execution Contract

**Version 0.7.0. Decision: Option B, final prespecified local diagnostic study.** This amendment records the researcher's choice before any new outcomes are generated. It is not an independent approval. It does not supersede the Step 5.7 NO-GO for confirmatory experiments or open EVALUATION/ROBUSTNESS. All twelve gate statuses remain unchanged, including G12 BLOCKED. The original general framework, H1–H5, model fit, generator, likelihood and risk operators, thresholds, adaptive policy and documentary gates remain unchanged. CDOP and Step 5.3.C remain deferred, not part of the new experimental implementation.

## Scope and planned allocations

| Population | Count | Purpose |
|---|---:|---|
| S0 | 20 worlds | False-alert control |
| S1 | 201 worlds | H1 rare synthetic intentional manipulation |
| S2 | 201 worlds | H1 plausible incorrect reports |
| S6 | 447 worlds | H4 structural fidelity, 40 snapshots/world |
| S7 | 80 reset trajectories | H5 relative predictive loss, 20 per drift pattern including NO_DRIFT |

Ten stations per world; 869 fixed worlds plus 1,440 adaptive worlds (six batches of three worlds per trajectory), 2,309 worlds, 23,090 stations and 17,880 S6 snapshots. No new H2/H3 or ROBUSTNESS allocation. H2 is assessed diagnostically using the retained historical coverage and error incidence; H3 remains non-estimable. Counts carry forward the Step 5.7 precision proposals, including the H4 bounded contrast under the sealed subset contract. They are not power guarantees or independently approved sample sizes. Do not pool earlier pilot data or extend on the basis of outcomes.

## Data custody and allocation

The original Step 5.7 audit archive and its thirteen original evidence ZIPs are pinned, verified and replayed. A separate planning tool outside `src/` and `configs/` preserves the exact frozen source inventory and historical CLI. Both the parent protocol and report must match their canonical digests. Allocation uses public local master seed `20261208110001`, analysis seed `20261208110002`, and a new `HCI61-DIAGNOSTIC` namespace. These seeds were fixed before generating any new outcomes; they are not independently escrowed, secret, or evidence of blinding. The tool checks disjointness from reconstructed historical allocations (including reserved legacy allocations and the abandoned proposal), known smoke world seeds, and explicit enriched station seeds. Legacy internal random streams and unrecorded external experiments are not exhaustively verified. Collision is a failure, not a reason to silently select new seeds.

The design is a plan only. No new worlds, observations, truth or labels have been generated. The current tool exposes only `plan` and `verify`. Both held-out flags and both diagnostic execution/scoring flags remain false. A subsequent versioned diagnostic runner must check the exact plan digests, enforce separation of public observations from truth until commitments, and record all units and status. This is a trusted local operator protocol, not a security boundary. Public seeds permit reconstruction; no independent custody or evaluator is claimed. No model fitting on diagnostic labels except the frozen prequential adaptation policy after scheduled feedback.

## Endpoints and reporting

H1 uses equal S1/S2 pooled raw-score tie-group AP difference (ENRICHED_FUSION minus ENRICHED_LOGIT); retain class-empty worlds and require both classes in each pooled regime. H4 uses paired full-minus-sealed-minimal completeness, nine categories, 40 snapshots/world, shared grades equal, and all fidelity/mutation vetoes. The bounded contrast is [0,7/9]; the 447-world marginal Hoeffding precision rule is unchanged. It measures structural explanation only, not human comprehension. H5 uses STATIC minus GUARDED_CUMULATIVE post-change TRAIN_FEEDBACK Brier, averaged by trajectory and equally across three drift patterns. NO_DRIFT and scheduled/sliding policies remain companion comparisons. No operational probability calibration or improved consensus claim is made.

Retain the Step 5.7 analysis rules: 9,999 paired stratified bootstrap draws for H1/H5, no replacement of undefined draws, no inferential output when required inputs are absent, undefined fraction above 1% or bootstrap degeneracy; marginal conditional-defined intervals, Hoeffding for H4, fixed five-slot Holm if approximate p-values are later reported. Any such p-values and adjusted values are descriptive inferential references only, not confirmatory decisions. No formal SUPPORTED/CONTRADICTED verdict based on this campaign; report observed favorable, unfavorable or inconclusive evidence and H3 non-estimability. Report all failures and denominators, no selective deletion, replacement or rerun based on effects. S0/S1 retain strict >80% intrinsic and observable coherence; S2 is explicitly a stress exception, with observed rates reported. No new S3–S5 campaign. All limitations of the enriched regime proxies remain.

## Reproducibility and resources

Reference execution will be the researcher's local Windows environment with recorded Python, NumPy, PyYAML, thread settings and same-environment replay. This restricts the claim, not the historical numerical criteria: the 4 ULP and 1e-15 policy and eight-ULP reservation are preserved, as are all earlier reservations. No universal cross-platform numerical qualification. Proposed budgets remain 24 hours and 10 GiB. The projected 1,017 seconds and 423,941,954 bytes are estimates only. Before generation the execution runner must implement runtime/storage controls, failure ledger, atomic commits, actual resource measurement and same-allocation restart rules; Phase 7 inference must be implemented separately. A local plan check cannot certify a runner that does not exist yet.

## Roadmap

- 6.1: local diagnostic amendment, deterministic allocations, replay and audit (this patch).
- 6.2: implement fixed-world prediction/commit/scoring and adaptive trajectory execution under the diagnostic-only contract; test resource/failure controls and access order on non-final fixtures; audit before opening the planned population.
- 6.3: execute the fixed allocation once, archive commitments, scores, released feedback and resources, and audit the complete inventory (same seeds for documented technical restart only).
- Phase 7: independently coded statistical aggregation/checks where feasible, diagnostic interpretation and final evidence synthesis. No claim of external independent evaluation.

The chapter contract remains unchanged: 11 results maximum 16 pages, 12 discussion 9, 13 contributions/future directions 12 (CDOP 13.4 six), 14 conclusion 4; target 41 and maximum total 45. The CDOP requires final tally board and official polling-station record corroboration in its particular context and is not implemented here.
