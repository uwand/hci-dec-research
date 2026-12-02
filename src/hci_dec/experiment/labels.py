"""Trusted operator-side label release. Never import into a prediction method.

The existing partition verifier is restricted and reads both sealed stores.
Only the binary generating-mechanism label is released. The release is bound
 to the exact committed public feature row, not to a naked local report ID.
"""
from pathlib import Path
from collections import defaultdict

from .protocol import load_frozen, verify_partition, require, _allowed
from .artifacts import (minute, hash_value, read_bundle, make_manifest, write_bundle,
                        compare_replay, summary, safe_file, parse, digest, identity, class_counts)
from .features import compute_features


def compute_release(design_path, expected_design, partition, run, expected_partition,
                    features, expected_features, release_minute, as_of_minute):
    # All policy and clock guards precede restricted reads.
    _allowed(partition)
    design = load_frozen(design_path, expected_design)
    cutoff = design['protocol']['fixed_cutoff']
    minute(release_minute, 'release minute')
    minute(as_of_minute, 'authorization cutoff')
    require(cutoff < release_minute <= as_of_minute, 'Feedback must be released after observation and not in the future')
    hash_value(expected_partition, 'expected partition manifest')
    manifest, rows = read_bundle(features, 'FEATURES', expected_features)
    require(manifest['partition'] == partition and manifest['design_sha256'] == expected_design and manifest['cutoff_minute'] == cutoff,
            'Feature partition/design/cutoff mismatch')
    # Recompute the committed public features before opening restricted data.
    expected, data = compute_features(design_path, expected_design, partition, run)
    compare_replay(manifest, rows, expected, data)
    # This is the ONLY restricted authority in Step 4.2. The verifier anchors
    # all generated files to the operator's existing partition manifest.
    verify_partition(design_path, expected_design, partition, run, expected_manifest=expected_partition)
    root = Path(run).absolute()
    by_world = defaultdict(list)
    for row in rows:
        by_world[row['world_id']].append(row)
    result = []
    for a in design['allocation']:
        if a['partition'] != partition:
            continue
        rel = a['relative_path'].split('/', 1)[1]
        labels = parse(safe_file(root, f'{rel}/restricted/hidden_labels.json').read_bytes())
        require(type(labels) is list, 'Invalid hidden label inventory')
        index = {}
        for label in labels:
            rid = label['report_id']
            require(type(rid) is str and rid and rid not in index, 'Duplicate hidden report identity')
            require(type(label['is_manipulated']) is bool, 'Invalid synthetic manipulation flag')
            index[rid] = label
        for feature in by_world[a['world_id']]:
            label = index.get(feature['report_id'])
            require(label is not None and label['station_id'] == feature['station_id'], 'Missing or mismatched hidden label')
            # Mechanism label is report-level; the current simulator only
            # permits corrections of non-manipulated reports. Do not use
            # matches_authentic_vector, ordinary-error flags or true origins.
            result.append({k: feature[k] for k in ('design_sha256', 'world_id', 'report_id', 'partition')} |
                {'feature_sha256': digest(feature), 'label': int(label['is_manipulated']), 'release_minute': release_minute})
    result.sort(key=identity)
    require(len(result) == len(rows), 'Incomplete authorized release')
    return make_manifest('LABELS', expected_design, partition, cutoff, result,
        feature_manifest_sha256=expected_features, partition_manifest_sha256=expected_partition,
        release_minute=release_minute, authorized_as_of_minute=as_of_minute, class_counts=class_counts(result))


def release_labels(design_path, expected_design, partition, run, expected_partition,
                   features, expected_features, release_minute, as_of_minute, out):
    manifest, data = compute_release(design_path, expected_design, partition, run, expected_partition,
                                      features, expected_features, release_minute, as_of_minute)
    return write_bundle(out, manifest, data, inputs=(design_path, run, features))


def verify_release(design_path, expected_design, partition, run, expected_partition,
                   features, expected_features, release_minute, as_of_minute, labels, expected_labels):
    _allowed(partition)
    manifest, rows = read_bundle(labels, 'LABELS', expected_labels)
    expected, data = compute_release(design_path, expected_design, partition, run, expected_partition,
                                      features, expected_features, release_minute, as_of_minute)
    compare_replay(manifest, rows, expected, data)
    return summary(manifest, 'AUTHORIZED_LABEL_RELEASE_REPLAY_MATCH')
