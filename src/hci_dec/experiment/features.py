"""Public-only fixed-cutoff feature extraction. No restricted store reader.

The design is an operator routing input, not a predictor feature. Only
ConsensusContext enters the feature calculation. Public bytes are hashed;
the release authority separately authenticates their partition assignment.
"""
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from hci_dec.consensus.contracts import build_consensus_context, ConsensusContext
from hci_dec.hybrid.contracts import build_hybrid_input
from hci_dec.hybrid.risk import screen_report_risk, RISK_VERSION, ScreeningRule, INTEGRITY_VERSION, PATTERN_VERSION
from hci_dec.hybrid.evidence import EVIDENCE_RULE_VERSION, PROVENANCE_RULE_VERSION
from hci_dec.simulation.event_emulator import replay, EVENT_KEYS, EVENT_SCHEMAS
from .protocol import load_frozen, require, _allowed
from .artifacts import (FEATURE_IDS, parse, safe_file, sha, identity, missing_counts,
                        make_manifest, write_bundle, read_bundle, compare_replay, summary, digest, minute)

PUBLIC_FILES = ('contest.json', 'stations.json', 'events.jsonl')
FEATURE_VERSION = 'fixed-cutoff-features-0.1'


def producer():
    # Normalize line endings across platforms. Changes to the feature pipeline
    # are detectable even if a developer forgets to bump its version.
    root = Path(__file__).resolve().parents[1]
    names = ('experiment/features.py', 'experiment/artifacts.py', 'consensus/contracts.py',
             'hybrid/contracts.py', 'hybrid/risk.py', 'hybrid/evidence.py',
             'simulation/event_emulator.py', 'simulation/report_schema.py')
    return {'feature_version': FEATURE_VERSION, 'screening_rule': ScreeningRule().to_dict(),
            'integrity_version': INTEGRITY_VERSION, 'pattern_version': PATTERN_VERSION,
            'evidence_version': EVIDENCE_RULE_VERSION, 'provenance_version': PROVENANCE_RULE_VERSION,
            'source_sha256': {n: sha((root/n).read_text(encoding='utf-8').encode('utf-8')) for n in names}}


def extract_context(context: ConsensusContext):
    """Feature calculation accepts only the public snapshot, never a world path."""
    state = build_hybrid_input(context, model_version=RISK_VERSION)
    reports = {r.report_id: r for r in context.reports}
    for assessed in screen_report_risk(state).reports:
        report = reports[assessed.report_id]
        if not report.eligible_for_consensus:
            continue
        values = {f.feature_id: f.value for f in assessed.features}
        require(set(values) == set(FEATURE_IDS), 'Unexpected screening feature set')
        yield {'station_id': context.station_id, 'contest_id': context.contest_id,
               'report_id': report.report_id, 'cutoff_minute': context.cutoff_minute,
               'report_sha256': digest(asdict(report)), 'snapshot_sha256': state.snapshot_sha256,
               'values': values}


def _world(root, relative, count):
    # Only these three files are opened. In particular, run_manifest.json
    # includes latent counts and must not be read by the feature extractor.
    files = {n: safe_file(root, f'{relative}/public/{n}').read_bytes() for n in PUBLIC_FILES}
    contest = parse(files['contest.json'])
    stations = parse(files['stations.json'])
    require(type(stations) is list and len(stations) == count, 'Public station count mismatch')
    station_ids = [s['station_id'] for s in stations]
    require(all(type(x) is str and x for x in station_ids) and len(set(station_ids)) == len(station_ids), 'Duplicate or invalid public station identity')
    station_ids = set(station_ids)
    events = defaultdict(list)
    previous = (-1, -1)
    event_ids = set()
    for line in files['events.jsonl'].splitlines():
        event = parse(line)
        require(type(event) is dict and set(event) == EVENT_KEYS, 'Unexpected event fields')
        require(event['type'] in EVENT_SCHEMAS and type(event['payload']) is dict and set(event['payload']) == EVENT_SCHEMAS[event['type']], 'Unexpected event payload')
        require(type(event['event_id']) is str and event['event_id'], 'Invalid event ID')
        if event['type'] == 'REPORT_CORRECTED':
            corrected = event['payload']['corrected_report']
            require(type(corrected) is dict and set(corrected) == EVENT_SCHEMAS['REPORT_DELIVERED'], 'Unexpected corrected report fields')
        minute(event['visible_minute'], 'visibility')
        require(type(event['seq']) is int and event['seq'] > 0, 'Invalid event sequence')
        key = (event['visible_minute'], event['seq'])
        require(key > previous and event['event_id'] not in event_ids, 'Duplicate or unordered event')
        require(event['station_id'] in station_ids, 'Unknown event station')
        previous = key
        event_ids.add(event['event_id'])
        events[event['station_id']].append(event)
    return contest, stations, events, {n: sha(b) for n,b in files.items()}


def compute_features(design_path, expected_design, partition, run):
    _allowed(partition)
    design = load_frozen(design_path, expected_design)
    root = Path(run).absolute()
    cutoff = design['protocol']['fixed_cutoff']
    rows, sources = [], []
    snapshots = visible = excluded = 0
    for allocation in design['allocation']:
        if allocation['partition'] != partition:
            continue
        relative = allocation['relative_path'].split('/', 1)[1]
        contest, stations, events, hashes = _world(root, relative, allocation['station_count'])
        world_id = allocation['world_id']
        sources.append({'world_id': world_id, 'public_sha256': hashes})
        for station in stations:
            context = build_consensus_context(public_contest=contest, public_station=station,
                observable_snapshot=replay(events[station['station_id']], station['station_id'], cutoff))
            snapshots += 1
            visible += len(context.reports)
            excluded += sum(not r.eligible_for_consensus for r in context.reports)
            for row in extract_context(context):
                rows.append({'design_sha256': expected_design, 'world_id': world_id, 'partition': partition, **row})
    rows.sort(key=identity)
    return make_manifest('FEATURES', expected_design, partition, cutoff, rows,
        feature_ids=list(FEATURE_IDS), producer=producer(), public_sources=sources,
        snapshot_count=snapshots, visible_report_count=visible, excluded_ineligible_count=excluded,
        missing_counts=missing_counts(rows))


def build_features(design_path, expected_design, partition, run, out):
    manifest, data = compute_features(design_path, expected_design, partition, run)
    return write_bundle(out, manifest, data, inputs=(design_path, run))


def verify_features(design_path, expected_design, partition, run, features, expected_features):
    _allowed(partition)
    manifest, rows = read_bundle(features, 'FEATURES', expected_features)
    expected, data = compute_features(design_path, expected_design, partition, run)
    compare_replay(manifest, rows, expected, data)
    return summary(manifest, 'PUBLIC_FEATURE_REPLAY_MATCH')
