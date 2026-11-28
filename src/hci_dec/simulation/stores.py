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
            "simulator": "0.2.6",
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
    if config.raw["schema_version"] in ("0.5", "0.6"):
        coordinated = [x for x in world.hidden_labels if x["is_coordinated_manipulation"]]
        manifest["counts"].update({
            "coordinated_reports": len(coordinated),
            "coordination_groups": len({x["coordination_group_id"] for x in coordinated}),
            "coordinated_stations": len({x["station_id"] for x in coordinated}),
        })
    if config.raw["schema_version"] == "0.6":
        manifest["counts"]["corrected_reports"] = sum(bool(label["correction_labels"]) for label in world.hidden_labels)
        manifest["counts"]["correction_events"] = sum(e["type"] == "REPORT_CORRECTED" for e in world.events)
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
        if manifest["schema_version"] in ("0.2", "0.3", "0.4", "0.5", "0.6"):
            observed_totals = {k: report[k] for k in (
                "claimed_valid_votes", "claimed_invalid_ballots", "claimed_ballots_cast"
            )}
            missing = missing_observation_fields(report["claimed_candidate_votes"], observed_totals, candidates)
            assert label["is_partial_observation"] is bool(missing)
            assert label["omitted_observation_fields"] == missing
        if manifest["schema_version"] in ("0.3", "0.4", "0.5", "0.6"):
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
    if manifest["schema_version"] in ("0.4", "0.5", "0.6"):
        from .diverse_errors import ERROR_FAMILIES
        origin_metadata: dict[tuple[str, str], tuple] = {}
        for label in labels:
            group = label["true_origin_group"]
            station = label["station_id"]
            true_record = truth_lookup[station]
            authentic_totals = {
                "claimed_valid_votes": true_record["valid_votes"],
                "claimed_invalid_ballots": true_record["invalid_ballots"],
                "claimed_ballots_cast": true_record["ballots_cast"],
            }
            source_votes = label["document_source_claimed_candidate_votes"]
            source_totals = label["document_source_claimed_totals"]
            assert set(source_votes) == set(candidates)
            assert set(source_totals) == set(authentic_totals)
            assert all(type(v) is int and v >= 0 for v in source_votes.values())
            assert all(type(v) is int and v >= 0 for v in source_totals.values())
            expected_source_match = complete_report_match(
                source_votes, source_totals,
                tuple(true_record["candidate_votes"][c] for c in candidates),
                authentic_totals, candidates,
            )
            assert label["document_source_matches_authentic_report"] is expected_source_match
            metadata = (
                label["document_source_has_error"],
                label["document_source_error_mechanism"],
                label["requested_document_source_error_mechanism"],
                label["document_source_matches_authentic_report"],
                tuple(source_votes[c] for c in candidates),
                tuple(source_totals[c] for c in authentic_totals),
            )
            assert type(metadata[0]) is bool
            assert type(metadata[3]) is bool
            if metadata[0]:
                assert metadata[1] in ERROR_FAMILIES and metadata[2] in ERROR_FAMILIES
                assert metadata[3] is False
            else:
                assert metadata[:4] == (False, "NONE", "NONE", True)
            key = (station, group)
            if key in origin_metadata:
                assert metadata == origin_metadata[key]
            else:
                origin_metadata[key] = metadata
        label_lookup = {label["report_id"]: label for label in labels}
        for event in events:
            if event["type"] != "ORIGIN_DISCLOSED":
                continue
            a = label_lookup[event["payload"]["report_a"]]
            b = label_lookup[event["payload"]["report_b"]]
            assert a["station_id"] == b["station_id"] == event["station_id"]
            assert a["true_origin_group"] == b["true_origin_group"]
            assert event["payload"]["relation"] == "SHARED_DOCUMENTARY_ORIGIN"
    if manifest["schema_version"] in ("0.5", "0.6"):
        from collections import defaultdict
        group_labels: dict[str, list[dict]] = defaultdict(list)
        group_targets: dict[str, tuple] = {}
        for label in labels:
            report = report_lookup[label["report_id"]]
            coordinated = label["is_coordinated_manipulation"]
            assert type(coordinated) is bool
            if coordinated:
                assert label["is_manipulated"] is True
                assert label["is_ordinary_error"] is False
                assert label["generation_mechanism"] == "COORDINATED_VECTOR_REPLACEMENT"
                assert label["requested_error_mechanism"] == "NONE"
                assert report["eligible_for_consensus"] is True
                group = label["coordination_group_id"]
                assert type(group) is str and group
                assert group.startswith(f"COORD-{label['station_id']}-")
                target = label["coordination_target_candidate_votes"]
                assert isinstance(target, dict) and set(target) == set(candidates)
                assert all(type(v) is int and v >= 0 for v in target.values())
                true_record = truth_lookup[label["station_id"]]
                assert sum(target.values()) == true_record["valid_votes"]
                assert target != true_record["candidate_votes"]
                for key, value in report["claimed_candidate_votes"].items():
                    assert value == target[key]
                for key, true_key in (
                    ("claimed_valid_votes", "valid_votes"),
                    ("claimed_invalid_ballots", "invalid_ballots"),
                    ("claimed_ballots_cast", "ballots_cast"),
                ):
                    assert report[key] is None or report[key] == true_record[true_key]
                group_labels[group].append(label)
                signature = (label["station_id"], tuple(target[k] for k in candidates))
                if group in group_targets:
                    assert group_targets[group] == signature
                else:
                    group_targets[group] = signature
            else:
                assert label["coordination_group_id"] is None
                assert label["coordination_target_candidate_votes"] is None
                assert label["generation_mechanism"] != "COORDINATED_VECTOR_REPLACEMENT"
        assert all(len(members) >= 2 for members in group_labels.values())
        assert len(group_labels) == manifest["counts"]["coordination_groups"]
        assert sum(map(len, group_labels.values())) == manifest["counts"]["coordinated_reports"]
        assert len({members[0]["station_id"] for members in group_labels.values()}) == manifest["counts"]["coordinated_stations"]
        assert len({members[0]["station_id"] for members in group_labels.values()}) == len(group_labels)
    if manifest["schema_version"] == "0.6":
        from .event_emulator import replay
        from .report_corrections import validate_generated_corrections
        validate_generated_corrections(events, labels, truth_lookup, candidates, manifest["counts"])
        for station_id in truth_lookup:
            replay(events, station_id, cutoff_minute=max((e["visible_minute"] for e in events), default=0))
    return {"result": "PASS", "stations": len(truth), "reports": len(labels), "verified_files": len(manifest["sha256"])}
