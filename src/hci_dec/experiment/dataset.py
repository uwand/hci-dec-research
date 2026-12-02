"""Learner-side dataset assembly: committed features + released labels only.

No partition directory or restricted-store path is an argument. The caller
must keep trusted expected digests from the independent operator. A digest
by itself does not establish label authenticity or authorization.
"""
from .protocol import load_frozen, require, _allowed
from .artifacts import (FEATURE_IDS, minute, read_bundle, make_manifest, write_bundle,
                        compare_replay, summary, digest, identity, class_counts, missing_counts,
                        predictor_values)
from .features import producer


def compute_dataset(design_path, expected_design, partition, features, expected_features,
                    labels, expected_labels, as_of_minute):
    _allowed(partition)
    minute(as_of_minute, 'dataset cutoff')
    design = load_frozen(design_path, expected_design)
    cutoff = design['protocol']['fixed_cutoff']
    fm, fr = read_bundle(features, 'FEATURES', expected_features)
    lm, lr = read_bundle(labels, 'LABELS', expected_labels)
    for m in (fm, lm):
        require(m['design_sha256'] == expected_design and m['partition'] == partition and m['cutoff_minute'] == cutoff,
                'Bundle partition/design/cutoff mismatch')
    require(lm['feature_manifest_sha256'] == expected_features, 'Release belongs to a different feature bundle')
    require(as_of_minute >= lm['authorized_as_of_minute'], 'Release not yet authorized at dataset cutoff')
    require(fm['producer'] == producer(), 'Feature producer differs from current version')
    allocated = [a['world_id'] for a in design['allocation'] if a['partition'] == partition]
    require([s['world_id'] for s in fm['public_sources']] == allocated and
            fm['snapshot_count'] == design['station_counts'][partition], 'Feature allocation mismatch')
    set_allocated = set(allocated)
    require(all(r['world_id'] in set_allocated for r in fr), 'Unallocated feature world')
    require([identity(r) for r in fr] == [identity(r) for r in lr], 'Feature/label population mismatch')
    result = []
    for f, label in zip(fr, lr):
        require(label['feature_sha256'] == digest(f), 'Label does not bind to exact feature row')
        require(label['release_minute'] <= as_of_minute, 'Future label')
        result.append({**f, 'label': label['label'], 'release_minute': label['release_minute'],
                       'release_sha256': digest(label)})
    return make_manifest('DATASET', expected_design, partition, cutoff, result,
        feature_manifest_sha256=expected_features, label_manifest_sha256=expected_labels,
        feature_ids=list(FEATURE_IDS), as_of_minute=as_of_minute,
        missing_counts=missing_counts(result), class_counts=class_counts(result))


def build_dataset(design_path, expected_design, partition, features, expected_features,
                  labels, expected_labels, as_of_minute, out):
    manifest, data = compute_dataset(design_path, expected_design, partition, features, expected_features,
                                     labels, expected_labels, as_of_minute)
    return write_bundle(out, manifest, data, inputs=(design_path, features, labels))


def verify_dataset(design_path, expected_design, partition, features, expected_features,
                   labels, expected_labels, as_of_minute, dataset, expected_dataset):
    _allowed(partition)
    manifest, rows = read_bundle(dataset, 'DATASET', expected_dataset)
    expected, data = compute_dataset(design_path, expected_design, partition, features, expected_features,
                                     labels, expected_labels, as_of_minute)
    compare_replay(manifest, rows, expected, data)
    return summary(manifest, 'SUPERVISED_DATASET_REPLAY_MATCH')


def load_dataset(design_path, expected_design, partition, dataset, expected_dataset, *, purpose, as_of_minute):
    """Role-specific consumer interface for future Step 4.3, no world access.

    Returns immutable tuples (identity, ordered nullable predictors, label).
    Metadata is not part of the predictor vector. Role checks are application
    guards, not protection against malicious Python code with filesystem access.
    """
    from .protocol import ROLES
    _allowed(partition)
    require(purpose == ROLES[partition], 'Dataset use not permitted for partition')
    minute(as_of_minute, 'consumer cutoff')
    design = load_frozen(design_path, expected_design)
    manifest, rows = read_bundle(dataset, 'DATASET', expected_dataset)
    require(manifest['design_sha256'] == expected_design and manifest['partition'] == partition and
            manifest['cutoff_minute'] == design['protocol']['fixed_cutoff'], 'Dataset design/partition/cutoff mismatch')
    require(manifest['as_of_minute'] <= as_of_minute, 'Dataset not yet available at consumer cutoff')
    allowed = {a['world_id'] for a in design['allocation'] if a['partition'] == partition}
    require(all(r['world_id'] in allowed for r in rows), 'Unallocated dataset world')
    return tuple((identity(r), predictor_values(r), r['label']) for r in rows)
