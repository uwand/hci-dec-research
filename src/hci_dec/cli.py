"""Command-line interface for the Step 1 smoke-test simulator."""

import argparse
import json
from pathlib import Path

from .simulation.config import ScenarioConfig
from .simulation.event_emulator import replay
from .simulation.generate import generate_world
from .simulation.stores import read_jsonl, verify_run, write_world


def main() -> None:
    parser = argparse.ArgumentParser(prog="hci-dec", description="HCI-DEC Step 1 synthetic simulator v0.1")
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


if __name__ == "__main__":
    main()
