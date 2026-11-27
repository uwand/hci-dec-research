"""Write distinct public and evaluation-only artifacts with file digests."""

import hashlib
import json
import platform
from pathlib import Path
from importlib.metadata import version

import yaml

from .config import ScenarioConfig
from .generate import STREAM_TAGS
from .models import GeneratedWorld


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _jsonl_bytes(values: list[dict]) -> bytes:
    return b"".join((json.dumps(v, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8") for v in values)


def write_world(world: GeneratedWorld, config: ScenarioConfig, root: str | Path) -> dict:
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise FileExistsError(f"Output folder is not empty: {root} (choose a fresh folder)")
    (root / "public").mkdir(parents=True, exist_ok=True)
    (root / "restricted").mkdir(parents=True, exist_ok=True)
    content = {
        "public/contest.json": _json_bytes(world.public_contest),
        "public/stations.json": _json_bytes(world.public_stations),
        "public/events.jsonl": _jsonl_bytes(world.events),
        "restricted/ground_truth.json": _json_bytes(world.truth),
        "restricted/hidden_labels.json": _json_bytes(world.hidden_labels),
        "scenario.yaml": yaml.safe_dump(config.raw, sort_keys=True, allow_unicode=True).encode("utf-8"),
    }
    hashes = {}
    for relative, data in content.items():
        (root / relative).write_bytes(data)
        hashes[relative] = hashlib.sha256(data).hexdigest()
    manifest = {
        "scenario_id": world.scenario_id,
        "schema_version": config.raw["schema_version"],
        "seed": world.seed,
        "rng": {"algorithm": "PCG64", "stream_tags": STREAM_TAGS},
        "runtime": {
            "python": platform.python_version(),
            "numpy": version("numpy"),
            "pyyaml": version("PyYAML"),
            "simulator": "0.1.0",
        },
        "counts": {
            "stations": len(world.truth),
            "reports": len(world.hidden_labels),
            "events": len(world.events),
            "manipulated_reports": sum(row["is_manipulated"] for row in world.hidden_labels),
        },
        "sha256": hashes,
        "access_boundary": "Public prefix replay only; restricted records for post-decision evaluation.",
        "status": "Synthetic generation / implementation verification only; not H1-H5 experimental results.",
    }
    (root / "run_manifest.json").write_bytes(_json_bytes(manifest))
    return manifest


def read_jsonl(path: str | Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def verify_run(root: str | Path) -> dict:
    """Evaluation-only integrity check, never called by a consensus method."""
    root = Path(root)
    manifest = json.loads((root / "run_manifest.json").read_text(encoding="utf-8"))
    for filename, expected in manifest["sha256"].items():
        actual = hashlib.sha256((root / filename).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"File failed checksum: {filename}")
    truth = json.loads((root / "restricted/ground_truth.json").read_text(encoding="utf-8"))
    labels = json.loads((root / "restricted/hidden_labels.json").read_text(encoding="utf-8"))
    for rec in truth:
        assert rec["ballots_cast"] <= rec["registered_voters"]
        assert rec["ballots_cast"] == rec["valid_votes"] + rec["invalid_ballots"]
        assert sum(rec["candidate_votes"].values()) == rec["valid_votes"]
        assert all(v >= 0 for v in rec["candidate_votes"].values())
    assert len({r["station_id"] for r in truth}) == len(truth)
    assert len({r["report_id"] for r in labels}) == len(labels)
    assert len(labels) == manifest["counts"]["reports"]
    return {"result": "PASS", "stations": len(truth), "reports": len(labels), "verified_files": len(manifest["sha256"])}
