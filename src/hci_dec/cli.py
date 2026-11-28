"""Command-line interface for the Step 1 smoke-test simulator."""

import argparse
import json
from pathlib import Path

from .simulation.config import ScenarioConfig
from .simulation.event_emulator import replay
from .simulation.generate import generate_world
from .simulation.stores import read_jsonl, verify_run, write_world
from .simulation.scenario_plan import ScenarioPlan, generate_plan, verify_plan


def main() -> None:
    parser = argparse.ArgumentParser(prog="hci-dec", description="HCI-DEC Step 1 synthetic simulator")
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
    args = parser.parse_args()
    if args.command == "generate":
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


if __name__ == "__main__":
    main()
