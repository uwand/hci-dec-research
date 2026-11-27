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
from .report_schema import validate_report_payload, candidate_vector_match, complete_report_match, missing_observation_fields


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
            "simulator": "0.2.2",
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

    # Restricted evaluator only: validate observable types, then check labels
    # against authentic results without exposing that truth to replay methods.
    contest = json.loads((root / "public/contest.json").read_text(encoding="utf-8"))
    candidates = tuple(contest["candidates"])
    events = read_jsonl(root / "public/events.jsonl")
    delivered = [e["payload"] for e in events if e["type"] == "REPORT_DELIVERED"]
    report_lookup = {r["report_id"]: r for r in delivered}
    truth_lookup = {t["station_id"]: t for t in truth}
    assert len(report_lookup) == len(delivered) == len(labels)
    for report in delivered:
        validate_report_payload(report, candidates)
    for label in labels:
        report = report_lookup[label["report_id"]]
        true_record = truth_lookup[label["station_id"]]
        expected_match = candidate_vector_match(
            report["claimed_candidate_votes"],
            tuple(true_record["candidate_votes"][c] for c in candidates),
            candidates,
        )
        assert label["matches_authentic_vector"] is expected_match
        if manifest["schema_version"] in ("0.2", "0.3"):
            observed_totals = {k: report[k] for k in (
                "claimed_valid_votes", "claimed_invalid_ballots", "claimed_ballots_cast"
            )}
            missing = missing_observation_fields(report["claimed_candidate_votes"], observed_totals, candidates)
            assert label["is_partial_observation"] is bool(missing)
            assert label["omitted_observation_fields"] == missing
        if manifest["schema_version"] == "0.3":
            authentic_totals = {
                "claimed_valid_votes": true_record["valid_votes"],
                "claimed_invalid_ballots": true_record["invalid_ballots"],
                "claimed_ballots_cast": true_record["ballots_cast"],
            }
            reported_totals = {key: report[key] for key in authentic_totals}
            assert label["matches_authentic_report"] is complete_report_match(
                report["claimed_candidate_votes"], reported_totals,
                tuple(true_record["candidate_votes"][c] for c in candidates),
                authentic_totals, candidates,
            )
            from .diverse_errors import ERROR_FAMILIES
            if label["is_manipulated"]:
                assert label["is_ordinary_error"] is False
                assert label["requested_error_mechanism"] == "NONE"
            elif label["is_ordinary_error"]:
                assert label["generation_mechanism"] in ERROR_FAMILIES
                assert label["requested_error_mechanism"] in ERROR_FAMILIES
            else:
                assert label["requested_error_mechanism"] == "NONE"
                assert label["generation_mechanism"] == "NONE"
    return {"result": "PASS", "stations": len(truth), "reports": len(labels), "verified_files": len(manifest["sha256"])}
