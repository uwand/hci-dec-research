"""Canonical local bundles for Step 4.2. Integrity, not authentication.

No world-store access here. Consumers must supply trusted expected digests.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
from contextlib import contextmanager

from hci_dec.hybrid.explanation import canonical_bytes, digest
from .protocol import require, _unique, _allowed, _keys, ROLES

VERSION = 'supervised-data-0.1'
FEATURE_IDS = ('integrity_violation_fraction', 'candidate_missing_fraction',
               'cross_component_disagreement', 'documentary_quality_deficit')
IDENTITY = ('design_sha256', 'world_id', 'report_id')
FEATURE_FIELDS = set(IDENTITY) | {'partition', 'station_id', 'contest_id', 'cutoff_minute',
                                 'report_sha256', 'snapshot_sha256', 'values'}
LABEL_FIELDS = set(IDENTITY) | {'partition', 'feature_sha256', 'label', 'release_minute'}
DATASET_FIELDS = FEATURE_FIELDS | {'label', 'release_minute', 'release_sha256'}
FILES = {'FEATURES': 'features.jsonl', 'LABELS': 'labels.jsonl', 'DATASET': 'dataset.jsonl'}
SCOPES = {'FEATURES': 'PUBLIC_FIXED_CUTOFF_FEATURES_ONLY',
          'LABELS': 'OPERATOR_AUTHORIZED_SYNTHETIC_MANIPULATION_LABELS',
          'DATASET': 'SUPERVISED_DEVELOPMENT_DATA_NOT_H1_H5_EVALUATION'}
COMMON = {'version', 'kind', 'scope', 'design_sha256', 'partition', 'permitted_use',
          'cutoff_minute', 'row_count', 'rows_sha256'}
EXTRA = {'FEATURES': {'feature_ids', 'producer', 'public_sources', 'snapshot_count',
                      'visible_report_count', 'excluded_ineligible_count', 'missing_counts'},
         'LABELS': {'feature_manifest_sha256', 'partition_manifest_sha256', 'release_minute',
                    'authorized_as_of_minute', 'class_counts'},
         'DATASET': {'feature_manifest_sha256', 'label_manifest_sha256', 'feature_ids',
                     'as_of_minute', 'class_counts', 'missing_counts'}}


def sha(data):
    return sha256(data).hexdigest()


def hash_value(value, label):
    require(type(value) is str and re.fullmatch(r'[0-9a-f]{64}', value), f'Invalid {label} SHA-256')


def minute(value, label):
    require(type(value) is int and 0 <= value <= 10**9, f'Invalid {label}')


def parse(data):
    def invalid(value):
        raise ValueError(f'Nonfinite JSON constant: {value}')
    obj = json.loads(data, object_pairs_hook=_unique, parse_constant=invalid)
    canonical_bytes(obj)  # reject overflow to infinity too
    return obj


def safe_file(root, relative):
    """Reject symlinks/junctions along a relative path; trusted single writer."""
    root = Path(root)
    rel = Path(relative)
    require(not rel.is_absolute() and '..' not in rel.parts, 'Unsafe relative path')
    require(root.is_dir() and not root.is_symlink() and root.resolve() == root.absolute(), 'Unsafe input root')
    current = root
    for part in rel.parts:
        current = current / part
        require(not current.is_symlink() and current.resolve() == current.absolute(), 'Unsafe input path')
    require(current.is_file(), f'Missing input file: {rel.as_posix()}')
    return current


def identity(row):
    return tuple(row[k] for k in IDENTITY)


def predictor_values(row):
    """Ordered nullable vector. No IDs, partition, label, or scenario inputs."""
    _keys(row['values'], FEATURE_IDS, 'predictor')
    values = tuple(row['values'][k] for k in FEATURE_IDS)
    require(all(v is None or (type(v) in (int, float) and 0 <= v <= 1) for v in values), 'Invalid feature value')
    return values


def missing_counts(rows):
    return {k: sum(r['values'][k] is None for r in rows) for k in FEATURE_IDS}


def class_counts(rows):
    return {'positive': sum(r['label'] == 1 for r in rows),
            'negative': sum(r['label'] == 0 for r in rows)}


def validate_rows(kind, manifest, rows):
    _allowed(manifest['partition'])
    hash_value(manifest['design_sha256'], 'design')
    minute(manifest['cutoff_minute'], 'cutoff')
    require(manifest['permitted_use'] == ROLES[manifest['partition']], 'Partition role mismatch')
    require(type(manifest['row_count']) is int and manifest['row_count'] == len(rows), 'Row count mismatch')
    keys = []
    for row in rows:
        _keys(row, {'FEATURES': FEATURE_FIELDS, 'LABELS': LABEL_FIELDS, 'DATASET': DATASET_FIELDS}[kind], 'row')
        require(row['design_sha256'] == manifest['design_sha256'] and row['partition'] == manifest['partition'], 'Row design or partition mismatch')
        require(all(type(row[k]) is str and row[k] for k in IDENTITY), 'Invalid scoped report identity')
        keys.append(identity(row))
        if kind != 'LABELS':
            require(all(type(row[k]) is str and row[k] for k in ('station_id', 'contest_id')), 'Invalid context identity')
            minute(row['cutoff_minute'], 'row cutoff')
            require(row['cutoff_minute'] == manifest['cutoff_minute'], 'Row cutoff mismatch')
            for key in ('report_sha256', 'snapshot_sha256'):
                hash_value(row[key], key)
            predictor_values(row)
        if kind != 'FEATURES':
            require(type(row['label']) is int and row['label'] in (0, 1), 'Invalid binary manipulation label')
            minute(row['release_minute'], 'release minute')
            require(row['release_minute'] > manifest['cutoff_minute'], 'Release must follow observation cutoff')
            hash_value(row['feature_sha256' if kind == 'LABELS' else 'release_sha256'], 'row binding')
            if kind == 'LABELS':
                require(row['release_minute'] == manifest['release_minute'], 'Release schedule mismatch')
            else:
                require(row['release_minute'] <= manifest['as_of_minute'], 'Future label in dataset')
    require(keys == sorted(set(keys)), 'Duplicate or unordered scoped report identity')
    if kind != 'LABELS':
        require(manifest['feature_ids'] == list(FEATURE_IDS), 'Feature order mismatch')
        _keys(manifest['missing_counts'], FEATURE_IDS, 'missingness counts')
        require(all(type(v) is int for v in manifest['missing_counts'].values()) and manifest['missing_counts'] == missing_counts(rows), 'Missingness count mismatch')
    if kind != 'FEATURES':
        _keys(manifest['class_counts'], ('positive', 'negative'), 'class counts')
        require(all(type(v) is int for v in manifest['class_counts'].values()) and manifest['class_counts'] == class_counts(rows), 'Class count mismatch')
        hash_value(manifest['feature_manifest_sha256'], 'feature manifest')
    if kind == 'FEATURES':
        for k in ('snapshot_count', 'visible_report_count', 'excluded_ineligible_count'):
            require(type(manifest[k]) is int and manifest[k] >= 0, 'Invalid population count')
        require(manifest['visible_report_count'] == len(rows) + manifest['excluded_ineligible_count'], 'Population count mismatch')
        require(type(manifest['public_sources']) is list, 'Invalid public source inventory')
        worlds = set()
        for source in manifest['public_sources']:
            _keys(source, ('world_id', 'public_sha256'), 'public source')
            require(type(source['world_id']) is str and source['world_id'] and source['world_id'] not in worlds, 'Duplicate or invalid source world')
            worlds.add(source['world_id'])
            _keys(source['public_sha256'], ('contest.json', 'stations.json', 'events.jsonl'), 'public source hashes')
            for h in source['public_sha256'].values():
                hash_value(h, 'public source')
        require(all(r['world_id'] in worlds for r in rows), 'Feature row without source world')
    elif kind == 'LABELS':
        minute(manifest['release_minute'], 'release minute')
        minute(manifest['authorized_as_of_minute'], 'authorization cutoff')
        require(manifest['cutoff_minute'] < manifest['release_minute'] <= manifest['authorized_as_of_minute'], 'Invalid release authorization time')
        hash_value(manifest['partition_manifest_sha256'], 'partition manifest')
    else:
        minute(manifest['as_of_minute'], 'dataset cutoff')
        require(manifest['as_of_minute'] > manifest['cutoff_minute'], 'Dataset cutoff must follow observation')
        hash_value(manifest['label_manifest_sha256'], 'label manifest')


def make_manifest(kind, design_sha256, partition, cutoff, rows, **extra):
    data = b''.join(canonical_bytes(row) for row in rows)
    manifest = {'version': VERSION, 'kind': kind, 'scope': SCOPES[kind],
                'design_sha256': design_sha256, 'partition': partition, 'permitted_use': ROLES[partition],
                'cutoff_minute': cutoff, 'row_count': len(rows), 'rows_sha256': sha(data), **extra}
    _keys(manifest, COMMON | EXTRA[kind], 'bundle manifest')
    validate_rows(kind, manifest, rows)
    return manifest, data


@contextmanager
def fresh_bundle(out, inputs=()):
    out = Path(out)
    require(not out.exists() and not out.is_symlink(), 'Choose a fresh bundle directory')
    resolved = out.resolve()
    for source in inputs:
        source = Path(source).resolve()
        require(not resolved.is_relative_to(source) and not source.is_relative_to(resolved), 'Bundle overlaps input')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.bundle-', dir=out.parent) as tmp:
        stage = Path(tmp)/'bundle'
        stage.mkdir()
        yield stage
        require(not out.exists() and not out.is_symlink(), 'Bundle destination appeared')
        stage.rename(out)


def summary(manifest, verification=None):
    result = {k: manifest[k] for k in ('kind', 'scope', 'partition', 'permitted_use', 'design_sha256', 'cutoff_minute', 'row_count', 'rows_sha256')}
    result.update({'result': 'PASS', 'manifest_sha256': digest(manifest)})
    for k in ('snapshot_count', 'visible_report_count', 'excluded_ineligible_count', 'missing_counts', 'class_counts', 'release_minute', 'as_of_minute'):
        if k in manifest:
            result[k] = manifest[k]
    if verification is not None:
        result.update(verification_status=verification, external_manifest_checked=True)
    return result


def write_bundle(out, manifest, data, *, inputs=()):
    with fresh_bundle(out, inputs) as stage:
        (stage/'manifest.json').write_bytes(canonical_bytes(manifest))
        (stage/FILES[manifest['kind']]).write_bytes(data)
    return summary(manifest)


def read_bundle(root, kind, expected_manifest):
    """Validate inventory, canonical bytes, manifest, strict row schema and counts."""
    hash_value(expected_manifest, 'expected manifest')
    root = Path(root).absolute()
    manifest_bytes = safe_file(root, 'manifest.json').read_bytes()
    require(sha(manifest_bytes) == expected_manifest, 'Bundle manifest digest mismatch')
    manifest = parse(manifest_bytes)
    _keys(manifest, COMMON | EXTRA[kind], 'bundle manifest')
    require(manifest_bytes == canonical_bytes(manifest), 'Noncanonical manifest')
    require(manifest['kind'] == kind and manifest['version'] == VERSION and manifest['scope'] == SCOPES[kind], 'Bundle kind/version/scope mismatch')
    require({p.name for p in root.iterdir()} == {'manifest.json', FILES[kind]}, 'Unexpected bundle inventory')
    data = safe_file(root, FILES[kind]).read_bytes()
    require(sha(data) == manifest['rows_sha256'], 'Bundle rows digest mismatch')
    rows = [parse(line) for line in data.splitlines()]
    require(data == b''.join(canonical_bytes(r) for r in rows), 'Noncanonical bundle rows')
    validate_rows(kind, manifest, rows)
    return manifest, rows


def compare_replay(manifest, rows, expected_manifest, expected_data):
    require(canonical_bytes(manifest) == canonical_bytes(expected_manifest) and
            b''.join(canonical_bytes(r) for r in rows) == expected_data, 'Bundle differs from deterministic replay')
