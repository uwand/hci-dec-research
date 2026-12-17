# HCI-DEC Research — Implementation and Evaluation Roadmap

Distribution version 0.8.8. The seven phases below describe the actual research-software development, qualification investigations, local diagnostic execution and scientific analysis. A completed engineering step is not a scientific qualification verdict. The historical step documents retain their original scope and conditions; follow the instructions appropriate to the checked-out version. See [README.md](README.md) for installation and [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for archived-input requirements.

## Phase 1 — Synthetic electoral environment (v0.1.0–v0.2.7)

Establish reproducible electoral worlds, time-visible observations and evaluation-only ground truth.

| Step | Version | Scope and specification |
|---|---|---|
| 1.1 | 0.1.0 | Initial synthetic simulator; generation, validation and replay |
| 1.2.1 | 0.2.1 | [Partial reports](docs/STEP_1_2_1_PARTIAL_REPORTS.md) |
| 1.2.2 | 0.2.2 | [Ordinary reporting errors](docs/STEP_1_2_2_ORDINARY_ERRORS.md) |
| 1.2.3 | 0.2.3 | [Shared documentary origins](docs/STEP_1_2_3_SHARED_DOCUMENTARY_ORIGINS.md) |
| 1.2.4 | 0.2.4 | [Coordinated manipulation](docs/STEP_1_2_4_COORDINATED_MANIPULATIONS.md) |
| 1.2.5 | 0.2.5 | [Report corrections](docs/STEP_1_2_5_REPORT_CORRECTIONS.md) |
| 1.2.6 | 0.2.6 | [Configurable S0–S7 scenarios](docs/STEP_1_2_6_CONFIGURABLE_SCENARIOS.md) |
| Functional audit | 0.2.7 | [Replay, information access and engineering checks](docs/STEP_1_FUNCTIONAL_AUDIT.md) |

The `step1_scenarios.yaml` plan is an engineering fixture, not the final experimental design. Use fresh output directories:

```bash
python -m hci_dec.cli plan-inspect --plan configs/step1_scenarios.yaml
python -m hci_dec.cli generate-plan --plan configs/step1_scenarios.yaml --out outputs/step1-scenarios
python -m hci_dec.cli validate-plan --run outputs/step1-scenarios
python -m hci_dec.cli audit-step1 --run outputs/step1-scenarios --out outputs/step1-audit
```

## Phase 2 — Reference consensus algorithms (v0.3.0–v0.3.4)

Implement four reference methods sharing immutable, time-visible public inputs.

| Step | Version | Scope and specification |
|---|---|---|
| 2.1 | 0.3.0 | [B0: whole-vector plurality](docs/STEP_2_1_CONSENSUS_INTERFACES_B0.md) |
| 2.2 | 0.3.1 | [B1: candidate-wise 70% agreement](docs/STEP_2_2_B1_CANDIDATE_THRESHOLD.md) |
| 2.3 | 0.3.2 | [B2: whole-vector 70% agreement](docs/STEP_2_3_B2_WHOLE_VECTOR_THRESHOLD.md) |
| 2.4 | 0.3.3 | [B3: disclosed-origin-aware consensus](docs/STEP_2_4_B3_DEPENDENCE_AWARE_CONSENSUS.md) |
| 2.5 | 0.3.4 | [Paired baseline integration and verification](docs/STEP_2_5_BASELINE_INTEGRATION_VERIFICATION.md) |

Example after generating the scenario plan above:

```bash
python -m hci_dec.cli consensus-b1 --public-dir outputs/step1-scenarios/S3/replicate-0001/public --station ST-0001 --cutoff 1000
```

## Phase 3 — Hybrid intelligence prototype (v0.4.0–v0.4.6)

| Step | Version | Scope and specification |
|---|---|---|
| 3.1 | 0.4.0 | [Observable-only hybrid architecture](docs/STEP_3_1_HYBRID_ARCHITECTURE_CONTRACTS.md) |
| 3.2 | 0.4.1 | [Evidence and provenance reasoning](docs/STEP_3_2_EVIDENCE_PROVENANCE_REASONING.md) |
| 3.3 | 0.4.2 | [Integrity and uncalibrated risk screening](docs/STEP_3_3_FRAUD_RISK_INFERENCE.md) |
| 3.4 | 0.4.3 | [Intelligent consensus and abstention](docs/STEP_3_4_INTELLIGENT_CONSENSUS.md) |
| 3.5 | 0.4.4 | [Explainability and auditability](docs/STEP_3_5_EXPLAINABILITY_AUDITABILITY.md) |
| 3.6 | 0.4.5 | [Guarded adaptive optimization](docs/STEP_3_6_ADAPTIVE_OPTIMIZATION.md) |
| 3.7 | 0.4.6 | [Integration and verification](docs/STEP_3_7_INTEGRATION_VERIFICATION.md) |

These components distinguish anomaly descriptors, evidence quality, manipulation-risk estimates and electoral posterior support. Method-facing replay does not access evaluation-only labels or future events. The public/restricted interface is an application contract, not a security sandbox.

## Phase 4 — Experimental infrastructure and readiness (v0.5.0–v0.5.6)

| Step | Version | Scope and specification |
|---|---|---|
| 4.1 | 0.5.0 | [Protocol and disjoint partitions](docs/STEP_4_1_EXPERIMENTAL_PROTOCOL_PARTITIONING.md) |
| 4.2 | 0.5.1 | [Controlled label release and feature extraction](docs/STEP_4_2_CONTROLLED_LABEL_RELEASE_FEATURE_EXTRACTION.md) |
| 4.3 | 0.5.2 | [Supervised risk models and calibration](docs/STEP_4_3_SUPERVISED_RISK_MODELS_CALIBRATION.md) |
| 4.4 | 0.5.3 | [Probabilistic consensus and OUTSIDE](docs/STEP_4_4_PROBABILISTIC_CONSENSUS_MODEL_INSTANTIATION.md) |
| 4.5 | 0.5.4 | [Controlled prequential learning](docs/STEP_4_5_QUALIFIED_ADAPTIVE_LEARNING.md) |
| 4.6 | 0.5.5 | [Restricted evaluation infrastructure](docs/STEP_4_6_RESTRICTED_SCIENTIFIC_EVALUATION.md) |
| 4.7 | 0.5.6 | [Experimental readiness verification](docs/STEP_4_7_EXPERIMENTAL_READINESS_VERIFICATION.md) |

Readiness remains NO_GO. Passing tests or readiness checks does not release held-out populations.

## Phase 5 — Scientific qualification investigations (v0.6.1–v0.6.6)

The [revised qualification roadmap](docs/PHASE_5_SCIENTIFIC_QUALIFICATION_ROADMAP.md) records the staged scientific investigations and their limitations.

| Step | Version available in Git | Scope and specification |
|---|---|---|
| 5.1 | 0.6.1* | [Risk model qualification](docs/STEP_5_1_RISK_MODEL_QUALIFICATION.md) |
| 5.2 | 0.6.1 | [Consensus and dependence qualification](docs/STEP_5_2_CONSENSUS_AND_DEPENDENCE_QUALIFICATION.md) |
| 5.3 | 0.6.2 | [Risk–coverage qualification](docs/STEP_5_3_RISK_COVERAGE_QUALIFICATION.md) |
| 5.3.A revised | 0.6.2.1 | [Documentary provenance](docs/STEP_5_3A_DOCUMENTARY_PROVENANCE_REPRESENTATION.md), [enriched specification](docs/STEP_5_3A_ENRICHED_DOCUMENTARY_PROVENANCE_SPEC.md) |
| 5.3.B | 0.6.2.2 | [Enriched risk and consensus qualification](docs/STEP_5_3B_ENRICHED_RISK_AND_CONSENSUS_MODEL_QUALIFICATION.md) |
| 5.3.C | Not implemented | Deferred CDOP analytical specialization and future empirical qualification |
| 5.4 | 0.6.3 | [Explanation and reproducibility qualification](docs/STEP_5_4_EXPLANATION_AND_REPRODUCIBILITY_QUALIFICATION.md) |
| 5.5 | 0.6.4 | [Repeated adaptive trajectories](docs/STEP_5_5_REPEATED_ADAPTIVE_TRAJECTORIES.md) |
| 5.6 | 0.6.5 | [Statistical and computational pilot](docs/STEP_5_6_STATISTICAL_AND_COMPUTATIONAL_PILOT.md) |
| 5.7 | 0.6.6 | [Final protocol and authorization dossier](docs/STEP_5_7_FINAL_EXPERIMENTAL_PROTOCOL_AND_SCIENTIFIC_AUTHORIZATION_DOSSIER.md) |

*Step 5.1 is described as v0.6.0 in the development documents. No separate `0.6.0` package snapshot exists in the preserved Git history; the missing Step 5.1 files were integrated in the v0.6.1 history. No synthetic tag is created for a nonexistent source state. Scientific qualification remains NO_GO; the four blocked gates and numerical reservations are retained.

## Phase 6 — Final local diagnostic campaign (v0.7.0–v0.7.2)

| Step | Version | Scope and specification |
|---|---|---|
| 6.1 | 0.7.0 | [Local diagnostic execution contract](docs/STEP_6_1_LOCAL_DIAGNOSTIC_EXECUTION_CONTRACT.md) |
| 6.2 | 0.7.1 | [Smoke execution pipeline](docs/STEP_6_2_EXPERIMENTAL_EXECUTION_PIPELINE.md) |
| 6.3 | 0.7.2 | [Final diagnostic campaign](docs/STEP_6_3_FINAL_DIAGNOSTIC_EXPERIMENTAL_CAMPAIGN.md) |

The historical campaign comprises 2,309 worlds, 23,090 station-contests, 949 execution units, including 80 reset trajectories. Primary and replay are the same allocation, not two independent populations. 939 units completed without recorded failures and ten completed with recorded H4 failures. All remain in the evidence. Historical execution used a specific Windows environment; do not weaken its checks. No confirmatory authorization was issued.

## Phase 7 — Scientific analysis and evidence consolidation (v0.8.0–v0.8.7)

| Step | Version | Scope and specification |
|---|---|---|
| 7.1 | 0.8.0 | [Scientific analysis contract](docs/STEP_7_1_SCIENTIFIC_ANALYSIS_CONTRACT.md) |
| 7.2 | 0.8.1 | [Experimental data extraction](docs/STEP_7_2_EXPERIMENTAL_DATA_EXTRACTION.md) |
| 7.3 | 0.8.2 | [H1 relative predictive performance](docs/STEP_7_3_H1_RELATIVE_PREDICTIVE_PERFORMANCE.md) |
| 7.4 | 0.8.3 | [H2/H3 diagnostic status](docs/STEP_7_4_H2_H3_DIAGNOSTIC_STATUS_ASSESSMENT.md) |
| 7.5 | 0.8.4 | [H4 structural explanation fidelity](docs/STEP_7_5_H4_STRUCTURAL_EXPLANATION_FIDELITY.md) |
| 7.6 | 0.8.5 | [H5 adaptive predictive performance](docs/STEP_7_6_H5_ADAPTIVE_PREDICTIVE_PERFORMANCE.md) |
| 7.7 | 0.8.6 | [Statistical synthesis and sensitivity analysis](docs/STEP_7_7_STATISTICAL_SYNTHESIS_AND_SENSITIVITY_ANALYSIS.md) |
| 7.8 | 0.8.7 | [Final scientific evidence package](docs/STEP_7_8_FINAL_SCIENTIFIC_EVIDENCE_PACKAGE.md) |

Phase 7 is closed in its technical and diagnostic scope. H1 inconclusive; H2 historical only; H3 not estimable; H4 veto, no test or interval; H5 favorable diagnostic evidence after the fixed-family Holm adjustment. The numerical reservations and scientific restrictions remain in force.

## Distribution maintenance (v0.8.8)

This maintenance release is not an eighth research phase. The distribution preserves the scientific code and historical artifact versions of the sanitized v0.8.7 snapshot, updates the roadmap and installation metadata, and provides historical version tags. Archived research artifacts and original source identities are distinct from the sanitized distribution. Full historical reproduction requires the original inputs and, for environment-locked execution, the recorded environment.
