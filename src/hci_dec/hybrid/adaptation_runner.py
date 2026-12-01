"""Controlled release driver and hash-linked adaptation audit artifacts.

The runner commits a prediction record before opening that step's explicitly
provided release file. It has no API for a restricted truth or label store.
World identity checks are driver-only; the learner never receives full-world
hashes or a future feedback schedule. Records may contain synthetic training
labels and belong in a protected local output directory.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from hci_dec.consensus.runner import load_public_context
from .adaptation import (AdaptationPolicy, AdaptiveSession, PARTITIONS, VERSION,
                         identifier, require, strict)
from .consensus import VERSION as CONSENSUS_VERSION
from .contracts import build_hybrid_input
from .explanation import canonical_bytes, digest, explain_hybrid_snapshot

PLAN_VERSION = "adaptive-plan-0.1"
RELEASE_VERSION = "explicit-training-release-0.1"
AUDIT_VERSION = "adaptation-history-0.1"


def _unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def _invalid_constant(value):
    raise ValueError(f"Nonfinite JSON constant: {value}")


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=_unique,
                      parse_constant=_invalid_constant)


def _resolve(base, path):
    require(identifier(path), "Expected nonempty input path")
    return (base / path).resolve()


def _world_digest(root):
    # Only the three public artifacts. Used only to reject duplicated worlds;
    # this identity is never a predictor feature or a training selection input.
    contest = _load(root / "contest.json")
    stations = _load(root / "stations.json")
    require(type(stations) is list and all(type(s) is dict and identifier(s.get("station_id")) for s in stations),
            "Invalid public station list")
    events_hash = sha256()
    with (root / "events.jsonl").open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                event = json.loads(line, object_pairs_hook=_unique, parse_constant=_invalid_constant)
                events_hash.update(canonical_bytes(event))
    return digest({"contest": contest, "stations": sorted(stations, key=lambda s: s["station_id"]),
                   "events_sha256": events_hash.hexdigest()})


def load_plan(path):
    path = Path(path).resolve()
    plan = strict(_load(path), ("plan_version", "worlds", "steps", "policy"), "adaptation plan")
    require(plan["plan_version"] == PLAN_VERSION, "Unsupported adaptation plan version")
    require(type(plan["policy"]) is dict and set(plan["policy"]) <= set(AdaptationPolicy.__dataclass_fields__), "Invalid policy fields")
    policy = AdaptationPolicy(**plan["policy"])
    worlds, roots, identities = {}, set(), set()
    require(type(plan["worlds"]) is list and bool(plan["worlds"]), "No declared worlds")
    for w in plan["worlds"]:
        strict(w, ("world_id", "partition", "public_dir"), "world declaration")
        wid = w["world_id"]
        require(identifier(wid) and wid not in worlds and w["partition"] in PARTITIONS, "Invalid/duplicate world declaration")
        root = _resolve(path.parent, w["public_dir"])
        require(root not in roots, "Public world path reused across partitions or IDs")
        identity = _world_digest(root)
        require(identity not in identities, "Identical public world reused across partitions or IDs")
        roots.add(root)
        identities.add(identity)
        worlds[wid] = (w["partition"], root)
    require(type(plan["steps"]) is list and bool(plan["steps"]), "No adaptation steps")
    last_tick, cutoffs, evaluation, release_paths = -1, {}, False, set()
    for step in plan["steps"]:
        strict(step, ("tick", "world_id", "station_id", "cutoff_minute", "release_file", "rollback_revision"), "scheduled step")
        tick, wid, station, cutoff = (step[k] for k in ("tick", "world_id", "station_id", "cutoff_minute"))
        require(type(tick) is int and tick > last_tick and identifier(wid) and wid in worlds and identifier(station),
                "Invalid scheduled tick or scope")
        require(type(cutoff) is int and cutoff > cutoffs.get((wid, station), -1), "Nonincreasing station cutoff")
        evaluation |= worlds[wid][0] == "EVALUATION"
        require(not evaluation or (worlds[wid][0] == "EVALUATION" and step["release_file"] is None and step["rollback_revision"] is None),
                "Evaluation must be a final locked phase without feedback or rollback")
        rollback = step["rollback_revision"]
        require(rollback is None or (type(rollback) is int and rollback >= 0 and step["release_file"] is None), "Invalid rollback schedule")
        if step["release_file"] is not None:
            release_path = _resolve(path.parent, step["release_file"])
            require(release_path not in release_paths, "Release file reused across steps")
            # Do not open future release files here, even to validate contents.
            release_paths.add(release_path)
        last_tick, cutoffs[(wid, station)] = tick, cutoff
    return plan, policy, worlds, path.parent


def _release(base, release_file):
    if release_file is None:
        return []
    obj = strict(_load(_resolve(base, release_file)), ("release_version", "labels"), "explicit training release file")
    require(obj["release_version"] == RELEASE_VERSION and type(obj["labels"]) is list, "Invalid training release envelope")
    return obj["labels"]


def _record(previous, plan_sha256, record_type, payload):
    content = {"history_version": AUDIT_VERSION, "plan_sha256": plan_sha256,
               "sequence": 1 if previous is None else previous["sequence"] + 1,
               "previous_record_sha256": None if previous is None else previous["record_sha256"],
               "record_type": record_type, "payload": payload}
    return {**content, "record_sha256": digest(content)}


def _summary(records, plan_hash, policy):
    predictions = [r["payload"] for r in records if r["record_type"] == "PREDICTION"]
    updates = [r["payload"] for r in records if r["record_type"] == "UPDATE"]
    return {"history_version": AUDIT_VERSION, "plan_sha256": plan_hash, "policy_sha256": digest(policy.__dict__),
            "record_count": len(records), "prediction_count": len(predictions), "update_count": len(updates),
            "committed_update_count": sum(u["update_status"] == "COMMITTED" for u in updates),
            "rollback_count": sum(u["update_status"] == "ROLLED_BACK" for u in updates),
            "retained_count": sum(u["update_status"] == "RETAINED" for u in updates),
            "released_feedback_count": sum(len(u["released_feedback"]) for u in updates),
            "fixed_station_transition_count": sum(p["fixed_consensus_transition"]["decision_revised"] is not None for p in predictions),
            "fixed_station_revision_count": sum(p["fixed_consensus_transition"]["decision_revised"] is True for p in predictions),
            "ticks": [p["tick"] for p in predictions],
            "prediction_parameter_revisions": [p["parameter_state"]["revision"] for p in predictions],
            "decision_statuses": [p["fixed_consensus_certificate"]["decision_trace"]["status"] for p in predictions],
            "update_reasons": [u["reason"] for u in updates],
            "final_parameter_state": updates[-1]["approved_state"],
            "head_sha256": records[-1]["record_sha256"],
            "scope": "GUARDED_REPORT_LEVEL_DEVELOPMENT_REPLAY_NOT_H1_H5_EVALUATION"}


def _execute(plan_path, handle, *, loaded=None):
    plan, policy, worlds, base = loaded if loaded is not None else load_plan(plan_path)
    plan_hash = digest(plan)
    session = AdaptiveSession({wid: p for wid, (p, _) in worlds.items()}, policy)
    records = []
    def commit(kind, payload):
        record = _record(records[-1] if records else None, plan_hash, kind, payload)
        handle(record)
        records.append(record)
    for step in plan["steps"]:
        _, root = worlds[step["world_id"]]
        context = load_public_context(root, step["station_id"], step["cutoff_minute"])
        state = build_hybrid_input(context, model_version=CONSENSUS_VERSION)
        prediction = session.predict(step["world_id"], step["tick"], state)
        commit("PREDICTION", prediction)
        # This is the only release-file read, AFTER the prediction has been
        # committed. The learner receives only the batch scheduled for this tick.
        releases = _release(base, step["release_file"])
        update = session.update(releases, rollback_revision=step["rollback_revision"])
        commit("UPDATE", update)
    return _summary(records, plan_hash, policy)


def run_adaptation(plan_path: str | Path, out: str | Path):
    """Fresh single-writer run; exclusive records, no overwrites or retrofits."""
    loaded = load_plan(plan_path)
    root = Path(out)
    root.mkdir(parents=True, exist_ok=False)
    def write(record):
        path = root / f'{record["sequence"]:08d}.json'
        with path.open("xb") as stream:
            stream.write(canonical_bytes(record))
    # An interrupted/invalid run remains a partial chain; verification will
    # reject it. Do not silently recode a failed run as an abstention.
    return _execute(plan_path, write, loaded=loaded)


def verify_adaptation(plan_path: str | Path, run: str | Path, *, expected_head: str | None = None):
    """Replay public snapshots AND explicitly authorized release batches.

    This is not public-only verification of the protected labels' correctness;
    it requires the same separate release files and plan supplied by operator.
    """
    root = Path(run)
    loaded = load_plan(plan_path)
    expected_files = {f'{i:08d}.json' for i in range(1, 2*len(loaded[0]["steps"]) + 1)}
    require({p.name for p in root.iterdir()} == expected_files, "Incomplete or unexpected adaptation record set")
    def compare(record):
        path = root / f'{record["sequence"]:08d}.json'
        require(path.read_bytes() == canonical_bytes(record), f"Adaptation replay mismatch at sequence {record['sequence']}")
    result = _execute(plan_path, compare, loaded=loaded)
    require(expected_head is None or expected_head == result["head_sha256"], "External adaptation head mismatch")
    return {**result, "external_head_checked": expected_head is not None,
            "verification_status": "AUTHORIZED_FEEDBACK_REPLAY_MATCH"}


def create_demo(out: str | Path):
    """Write deliberately constructed, separate public engineering worlds.

    Labels are stipulated for a positive/negative test pattern; NOT simulator
    ground truth or a claim that partial reports imply manipulation. No sealed
    stores are generated or read. The example exercises a real guarded update.
    """
    from hci_dec.simulation.event_emulator import order_events
    root = Path(out)
    root.mkdir(parents=True, exist_ok=False)
    def write(path, data):
        with path.open("xb") as f:
            f.write(canonical_bytes(data))
    worlds, steps, releases = [], [], []
    tick = 0
    for index, partition in enumerate(PARTITIONS):
        wid = partition.lower() + "-fixture"
        public = root / wid / "public"
        public.mkdir(parents=True)
        contest = {"contest_id": f"CON-FIXTURE-{index+1}", "rule_set": "single_choice", "candidates": ["A", "B", "C"]}
        stations, events = [], []
        for i in range(1, 5):
            station, report_id = f"ST-{i:04d}", f"R-{i:06d}"
            positive = i <= 2
            votes = {"A": 10+index, "B": 20} if positive else {"A": 10+index, "B": 20, "C": 30}
            stations.append({"station_id": station, "contest_id": contest["contest_id"], "region_id": "R",
                             "department_id": "D", "constituency_id": "C", "polling_center_id": "P",
                             "registered_voters": 100})
            report = {"report_id": report_id, "station_id": station, "contest_id": contest["contest_id"],
                      "contributor_id": f"C-{i}", "eligible_for_consensus": True,
                      "claimed_candidate_votes": votes, "claimed_valid_votes": 60+index,
                      "claimed_invalid_ballots": 2, "claimed_ballots_cast": 62+index,
                      "capture_minute": 1, "submission_minute": 2, "evidence_ids": []}
            events.append({"visible_minute": 3, "station_id": station, "type": "REPORT_DELIVERED", "payload": report})
        write(public / "contest.json", contest)
        write(public / "stations.json", stations)
        (public / "events.jsonl").write_bytes(b"".join(canonical_bytes(e) for e in order_events(events)))
        worlds.append({"world_id": wid, "partition": partition, "public_dir": f"{wid}/public"})
        if partition != "EVALUATION":
            for i in range(1, 5):
                tick += 1
                station, rid = f"ST-{i:04d}", f"R-{i:06d}"
                steps.append({"tick": tick, "world_id": wid, "station_id": station, "cutoff_minute": 10,
                              "release_file": None, "rollback_revision": None})
                ctx = load_public_context(public, station, 10)
                cert = explain_hybrid_snapshot(build_hybrid_input(ctx, model_version=CONSENSUS_VERSION))
                releases.append({"world_id": wid, "report_id": rid, "partition": partition,
                                 "label": "MANIPULATED" if i <= 2 else "NOT_MANIPULATED", "release_minute": 9,
                                 "release_id": f"REL-{wid}-{i}", "report_sha256": cert["observation_manifest"]["report_sha256"][rid]})
    steps.extend([
        {"tick": 9, "world_id": "train-fixture", "station_id": "ST-0001", "cutoff_minute": 11,
         "release_file": "release-0009.json", "rollback_revision": None},
        {"tick": 10, "world_id": "train-fixture", "station_id": "ST-0001", "cutoff_minute": 12,
         "release_file": None, "rollback_revision": None},
        {"tick": 11, "world_id": "evaluation-fixture", "station_id": "ST-0001", "cutoff_minute": 10,
         "release_file": None, "rollback_revision": None},
    ])
    write(root / "release-0009.json", {"release_version": RELEASE_VERSION, "labels": releases})
    write(root / "plan.json", {"plan_version": PLAN_VERSION, "worlds": worlds, "steps": steps, "policy": {}})
    return {"plan": str(root / "plan.json"), "world_count": len(worlds), "released_label_count": len(releases),
            "scope": "CONSTRUCTED_ENGINEERING_FIXTURE_NOT_EMPIRICAL_LABELS_OR_H5_EVALUATION"}
