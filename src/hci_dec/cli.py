"""Command-line interface for the simulator and research consensus baselines."""

import argparse
import json
from pathlib import Path

from .simulation.config import ScenarioConfig
from .simulation.event_emulator import replay
from .simulation.generate import generate_world
from .simulation.stores import read_jsonl, verify_run, write_world
from .simulation.scenario_plan import ScenarioPlan, generate_plan, verify_plan
from .simulation.functional_audit import audit_plan, write_audit
from .consensus.runner import load_public_context
from .consensus.b0 import decide_b0
from .consensus.b1 import decide_b1
from .consensus.b2 import decide_b2
from .consensus.b3 import decide_b3
from .consensus.integration import run_baselines, run_baseline_batch, verify_baseline_batch
from .hybrid.runner import inspect_hybrid_snapshot
from .hybrid.evidence_runner import inspect_evidence_snapshot
from .hybrid.risk_runner import inspect_risk_snapshot
from .hybrid.consensus_runner import inspect_consensus_snapshot
from .hybrid.audit import inspect_explanation_snapshot, verify_explanation_file, create_history, append_history, verify_history

from .hybrid.adaptation_runner import run_adaptation, verify_adaptation, create_demo

from .hybrid.integration import (compare_public_snapshot, run_integration, verify_integration,
                                 verify_integration_adaptation)


from .experiment.protocol import (inspect_protocol, freeze_protocol, verify_design,
                                  generate_partition, verify_partition)

from .experiment import data_cli, risk_cli, consensus_cli, adaptive_cli, evaluation_cli, readiness_cli, qualification_cli, dependence_cli, coverage_cli, enriched_cli, enriched_model_cli, explanation_cli, repeated_adaptation_cli, statistical_pilot_cli, final_lock_cli

def main() -> None:
    parser = argparse.ArgumentParser(prog="hci-dec", description="HCI-DEC research simulator and consensus baselines")
    command = parser.add_subparsers(dest="command", required=True)
    gen = command.add_parser("generate", help="Generate one independent synthetic world")
    gen.add_argument("--config", required=True)
    gen.add_argument("--out", required=True)
    rep = command.add_parser("replay", help="Inspect the observable prefix of one station")
    rep.add_argument("--events", required=True)
    rep.add_argument("--station", required=True)
    rep.add_argument("--cutoff", required=True, type=int, help="Visibility cutoff in synthetic minutes")
    val = command.add_parser("validate", help="Restricted evaluator: check hashes and truth feasibility")
    val.add_argument("--run", required=True)
    plan_check = command.add_parser("plan-inspect", help="Validate and summarize an S0--S7 scenario plan")
    plan_check.add_argument("--plan", required=True)
    gen_plan = command.add_parser("generate-plan", help="Generate every world in a scenario plan")
    gen_plan.add_argument("--plan", required=True)
    gen_plan.add_argument("--out", required=True)
    val_plan = command.add_parser("validate-plan", help="Validate plan provenance and every generated world")
    val_plan.add_argument("--run", required=True)
    audit = command.add_parser("audit-step1", help="Run operator-side functional audit of a generated scenario plan")
    audit.add_argument("--run", required=True, help="Existing generated scenario-plan directory")
    audit.add_argument("--out", required=True, help="Fresh folder for audit reports")
    b0 = command.add_parser("consensus-b0", help="Evaluate B0 on a public station event prefix")
    b0.add_argument("--public-dir", required=True, help="Directory with contest.json, stations.json and events.jsonl")
    b0.add_argument("--station", required=True)
    b0.add_argument("--cutoff", required=True, type=int)
    b1 = command.add_parser("consensus-b1", help="Evaluate B1 fixed 70%% candidate-level consensus")
    b1.add_argument("--public-dir", required=True, help="Public contest, stations and events directory")
    b1.add_argument("--station", required=True)
    b1.add_argument("--cutoff", required=True, type=int)
    b2 = command.add_parser("consensus-b2", help="Evaluate B2 fixed 70%% whole-vector consensus")
    b2.add_argument("--public-dir", required=True, help="Public contest, stations and events directory")
    b2.add_argument("--station", required=True)
    b2.add_argument("--cutoff", required=True, type=int)
    b3 = command.add_parser("consensus-b3", help="Evaluate B3 disclosed-origin-aware 70%% component consensus")
    b3.add_argument("--public-dir", required=True, help="Public contest, stations and events directory")
    b3.add_argument("--station", required=True)
    b3.add_argument("--cutoff", required=True, type=int)
    all_methods = command.add_parser("consensus-all", help="Compare B0--B3 on one public event prefix")
    all_methods.add_argument("--public-dir", required=True)
    all_methods.add_argument("--station", required=True)
    all_methods.add_argument("--cutoff", required=True, type=int)
    batch = command.add_parser("baseline-batch", help="Commit B0--B3 paired public-only decision logs")
    batch.add_argument("--plan-dir", required=True, help="Generated S0--S7 plan directory")
    batch.add_argument("--out", required=True, help="Fresh directory for deterministic batch artifacts")
    batch.add_argument("--cutoffs", required=True, type=int, nargs="+", help="Nonnegative synthetic-minute cutoffs")
    batch_check = command.add_parser("baseline-verify", help="Verify stored B0--B3 logs by public-only replay")
    batch_check.add_argument("--run", required=True, help="Existing baseline-batch output directory")
    batch_check.add_argument("--plan-dir", required=True, help="The original generated scenario plan")
    hybrid_inspect = command.add_parser("hybrid-inspect", help="Validate the observable HCI-DEC architecture input (no inference)")
    hybrid_inspect.add_argument("--public-dir", required=True, help="Public contest, stations and events directory")
    hybrid_inspect.add_argument("--station", required=True)
    hybrid_inspect.add_argument("--cutoff", required=True, type=int)
    hybrid_inspect.add_argument("--model-version", default="architecture-0.1")
    hybrid_evidence = command.add_parser("hybrid-evidence", help="Assess visible documentary evidence and disclosed provenance (no risk inference)")
    hybrid_evidence.add_argument("--public-dir", required=True, help="Public contest, stations and events directory")
    hybrid_evidence.add_argument("--station", required=True)
    hybrid_evidence.add_argument("--cutoff", required=True, type=int)
    hybrid_risk = command.add_parser("hybrid-risk", help="Inspect uncalibrated report-level screening (no probabilities or consensus)")
    hybrid_risk.add_argument("--public-dir", required=True, help="Public contest, stations and events directory")
    hybrid_risk.add_argument("--station", required=True)
    hybrid_risk.add_argument("--cutoff", required=True, type=int)
    hybrid_consensus = command.add_parser("hybrid-consensus", help="Execute Chapter 7 descriptive decision support (no default probabilistic model)")
    hybrid_consensus.add_argument("--public-dir", required=True)
    hybrid_consensus.add_argument("--station", required=True)
    hybrid_consensus.add_argument("--cutoff", required=True, type=int)
    explain = command.add_parser("hybrid-explain", help="Generate a replay-verifiable explanation certificate")
    explain.add_argument("--public-dir", required=True)
    explain.add_argument("--station", required=True)
    explain.add_argument("--cutoff", required=True, type=int)
    explain_verify = command.add_parser("hybrid-explain-verify", help="Check a saved certificate against public replay")
    explain_verify.add_argument("--public-dir", required=True)
    explain_verify.add_argument("--station", required=True)
    explain_verify.add_argument("--cutoff", required=True, type=int)
    explain_verify.add_argument("--certificate", required=True)
    history = command.add_parser("hybrid-history", help="Create a fresh fixed-policy public decision history")
    history.add_argument("--public-dir", required=True)
    history.add_argument("--station", required=True)
    history.add_argument("--cutoffs", required=True, type=int, nargs="+")
    history.add_argument("--out", required=True)
    append = command.add_parser("hybrid-history-append", help="Verify and extend a decision history without overwriting records")
    append.add_argument("--public-dir", required=True)
    append.add_argument("--run", required=True)
    append.add_argument("--cutoffs", required=True, type=int, nargs="+")
    append.add_argument("--expected-head")
    verify = command.add_parser("hybrid-history-verify", help="Verify a history against public replay")
    verify.add_argument("--public-dir", required=True)
    verify.add_argument("--run", required=True)
    verify.add_argument("--expected-head")
    adaptive = command.add_parser("hybrid-adaptation-run", help="Run guarded report-level adaptation on an explicit partition/release plan")
    adaptive.add_argument("--plan", required=True)
    adaptive.add_argument("--out", required=True)
    adaptive_verify = command.add_parser("hybrid-adaptation-verify", help="Replay an adaptive history with authorized releases")
    adaptive_verify.add_argument("--plan", required=True)
    adaptive_verify.add_argument("--run", required=True)
    adaptive_verify.add_argument("--expected-head")
    adaptive_demo = command.add_parser("hybrid-adaptation-demo", help="Create constructed public-only adaptation engineering fixtures")
    adaptive_demo.add_argument("--out", required=True)
    compare = command.add_parser("hybrid-compare", help="Pair B0--B3 and fixed HCI-DEC on one public snapshot")
    compare.add_argument("--public-dir", required=True)
    compare.add_argument("--station", required=True)
    compare.add_argument("--cutoff", required=True, type=int)
    integrated = command.add_parser("hybrid-integration-run", help="Execute paired public-only engineering verification")
    integrated.add_argument("--plan-dir", required=True)
    integrated.add_argument("--out", required=True)
    integrated.add_argument("--cutoffs", required=True, type=int, nargs="+")
    integrated_verify = command.add_parser("hybrid-integration-verify", help="Replay and verify paired engineering outputs")
    integrated_verify.add_argument("--plan-dir", required=True)
    integrated_verify.add_argument("--run", required=True)
    integrated_verify.add_argument("--expected-manifest")
    integrated_adaptive = command.add_parser("hybrid-integration-verify-adaptation", help="Cross-check fixed certificates in an authorized-feedback history")
    integrated_adaptive.add_argument("--plan", required=True)
    integrated_adaptive.add_argument("--run", required=True)
    integrated_adaptive.add_argument("--expected-head")
    protocol_inspect = command.add_parser("experiment-design-inspect", help="Inspect a candidate experimental allocation without generating worlds")
    protocol_inspect.add_argument("--protocol", required=True)
    protocol_freeze = command.add_parser("experiment-design-freeze", help="Commit an operator-side design lock (not final model qualification)")
    protocol_freeze.add_argument("--protocol", required=True)
    protocol_freeze.add_argument("--out", required=True)
    protocol_verify = command.add_parser("experiment-design-verify", help="Verify a frozen design against its external digest")
    protocol_verify.add_argument("--design", required=True)
    protocol_verify.add_argument("--expected-design", required=True)
    for name, help_text in [("experiment-partition-generate", "Generate one permitted development partition"),
                            ("experiment-partition-verify", "Operator-side partition allocation and integrity check")]:
        partition_cmd = command.add_parser(name, help=help_text)
        partition_cmd.add_argument("--design", required=True)
        partition_cmd.add_argument("--expected-design", required=True)
        partition_cmd.add_argument("--partition", required=True, choices=["TRAIN", "DEVELOPMENT", "CALIBRATION", "EVALUATION", "ROBUSTNESS"])
        partition_cmd.add_argument("--out" if name.endswith("generate") else "--run", required=True)
        if name.endswith("verify"):
            partition_cmd.add_argument("--expected-manifest", required=True)
    data_cli.register(command)
    risk_cli.register(command)
    consensus_cli.register(command)
    adaptive_cli.register(command)
    evaluation_cli.register(command)
    readiness_cli.register(command)
    qualification_cli.register(command)
    dependence_cli.register(command)
    coverage_cli.register(command)
    enriched_cli.register(command)
    enriched_model_cli.register(command)
    explanation_cli.register(command)
    repeated_adaptation_cli.register(command)
    statistical_pilot_cli.register(command)
    final_lock_cli.register(command)
    args = parser.parse_args()
    if args.command in final_lock_cli.COMMANDS:
        print(json.dumps(final_lock_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in statistical_pilot_cli.COMMANDS:
        print(json.dumps(statistical_pilot_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in repeated_adaptation_cli.COMMANDS:
        print(json.dumps(repeated_adaptation_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in explanation_cli.COMMANDS:
        print(json.dumps(explanation_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in enriched_model_cli.COMMANDS:
        print(json.dumps(enriched_model_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in enriched_cli.COMMANDS:
        print(json.dumps(enriched_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in coverage_cli.COMMANDS:
        print(json.dumps(coverage_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in dependence_cli.COMMANDS:
        print(json.dumps(dependence_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in qualification_cli.COMMANDS:
        print(json.dumps(qualification_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in readiness_cli.COMMANDS:
        print(json.dumps(readiness_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in evaluation_cli.COMMANDS:
        print(json.dumps(evaluation_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in adaptive_cli.COMMANDS:
        print(json.dumps(adaptive_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in consensus_cli.COMMANDS:
        print(json.dumps(consensus_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in risk_cli.COMMANDS:
        print(json.dumps(risk_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command in data_cli.COMMANDS:
        print(json.dumps(data_cli.execute(args), ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command.startswith("experiment-"):
        if args.command == "experiment-design-inspect":
            result = inspect_protocol(args.protocol)
        elif args.command == "experiment-design-freeze":
            result = freeze_protocol(args.protocol, args.out)
        elif args.command == "experiment-design-verify":
            result = verify_design(args.design, args.expected_design)
        elif args.command == "experiment-partition-generate":
            result = generate_partition(args.design, args.expected_design, args.partition, args.out)
        else:
            result = verify_partition(args.design, args.expected_design, args.partition, args.run,
                                      expected_manifest=args.expected_manifest)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command == "generate":
        config = ScenarioConfig.load(args.config)
        world = generate_world(config)
        manifest = write_world(world, config, args.out)
        print("Generated synthetic world:", manifest["scenario_id"])
        print("Seed:", manifest["seed"])
        print("Counts:", json.dumps(manifest["counts"], sort_keys=True))
        print("Files written to:", Path(args.out).resolve())
        print("NOTE: Synthetic implementation check, not evidence for H1-H5.")
    elif args.command == "replay":
        events = read_jsonl(args.events)
        visible = replay(events, station_id=args.station, cutoff_minute=args.cutoff)
        print(json.dumps(visible, ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "validate":
        print(json.dumps(verify_run(args.run), indent=2, sort_keys=True))
    elif args.command == "plan-inspect":
        print(json.dumps(ScenarioPlan.load(args.plan).summary(), indent=2, sort_keys=True))
    elif args.command == "generate-plan":
        manifest = generate_plan(ScenarioPlan.load(args.plan), args.out)
        print(json.dumps({"plan_id": manifest["plan_id"], "worlds": len(manifest["worlds"]),
                          "output": str(Path(args.out).resolve())}, indent=2, sort_keys=True))
        print("NOTE: Scenario-generation verification only; not H1-H5 findings.")
    elif args.command == "validate-plan":
        print(json.dumps(verify_plan(args.run), indent=2, sort_keys=True))
    elif args.command == "consensus-b0":
        context = load_public_context(args.public_dir, args.station, args.cutoff)
        print(json.dumps(decide_b0(context).to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "consensus-b1":
        context = load_public_context(args.public_dir, args.station, args.cutoff)
        print(json.dumps(decide_b1(context).to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "consensus-b2":
        context = load_public_context(args.public_dir, args.station, args.cutoff)
        print(json.dumps(decide_b2(context).to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "consensus-b3":
        context = load_public_context(args.public_dir, args.station, args.cutoff)
        print(json.dumps(decide_b3(context).to_dict(), ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "consensus-all":
        context = load_public_context(args.public_dir, args.station, args.cutoff)
        print(json.dumps(run_baselines(context), ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "hybrid-inspect":
        result = inspect_hybrid_snapshot(args.public_dir, args.station, args.cutoff,
                                         model_version=args.model_version)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "hybrid-evidence":
        result = inspect_evidence_snapshot(args.public_dir, args.station, args.cutoff)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "hybrid-risk":
        result = inspect_risk_snapshot(args.public_dir, args.station, args.cutoff)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    elif args.command == "hybrid-consensus":
        result = inspect_consensus_snapshot(args.public_dir, args.station, args.cutoff)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command == "hybrid-explain":
        result = inspect_explanation_snapshot(args.public_dir, args.station, args.cutoff)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
    elif args.command == "hybrid-explain-verify":
        print(json.dumps(verify_explanation_file(args.public_dir, args.station, args.cutoff, args.certificate), indent=2, sort_keys=True))
    elif args.command == "hybrid-history":
        print(json.dumps(create_history(args.public_dir, args.station, args.cutoffs, args.out), indent=2, sort_keys=True))
    elif args.command == "hybrid-history-append":
        print(json.dumps(append_history(args.public_dir, args.run, args.cutoffs, expected_head=args.expected_head), indent=2, sort_keys=True))
    elif args.command == "hybrid-history-verify":
        print(json.dumps(verify_history(args.public_dir, args.run, expected_head=args.expected_head), indent=2, sort_keys=True))
    elif args.command == "hybrid-adaptation-run":
        print(json.dumps(run_adaptation(args.plan, args.out), indent=2, sort_keys=True, allow_nan=False))
    elif args.command == "hybrid-adaptation-verify":
        print(json.dumps(verify_adaptation(args.plan, args.run, expected_head=args.expected_head), indent=2, sort_keys=True, allow_nan=False))
    elif args.command == "hybrid-adaptation-demo":
        print(json.dumps(create_demo(args.out), indent=2, sort_keys=True))
    elif args.command in {"hybrid-compare", "hybrid-integration-run", "hybrid-integration-verify", "hybrid-integration-verify-adaptation"}:
        if args.command == "hybrid-compare":
            result = compare_public_snapshot(args.public_dir, args.station, args.cutoff)
        elif args.command == "hybrid-integration-run":
            result = run_integration(args.plan_dir, args.out, args.cutoffs)
        elif args.command == "hybrid-integration-verify":
            result = verify_integration(args.plan_dir, args.run, expected_manifest=args.expected_manifest)
        else:
            result = verify_integration_adaptation(args.plan, args.run, expected_head=args.expected_head)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False))
        if result["result"] != "PASS":
            raise SystemExit(1)
    elif args.command == "baseline-batch":
        print(json.dumps(run_baseline_batch(args.plan_dir, args.out, args.cutoffs), indent=2, sort_keys=True))
    elif args.command == "baseline-verify":
        print(json.dumps(verify_baseline_batch(args.plan_dir, args.run), indent=2, sort_keys=True))
    elif args.command == "audit-step1":
        result = audit_plan(args.run)
        paths = write_audit(result, args.out)
        print(json.dumps({"result": result["result"], "axes": {c["axis"]: c["status"] for c in result["axes"]},
                          "worlds": result["validated_plan"]["worlds"], "reports": paths}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
