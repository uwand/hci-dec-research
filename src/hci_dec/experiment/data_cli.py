"""Step 4.2 CLI adapters; the three data pathways have separate arguments."""
from .features import build_features, verify_features
from .labels import release_labels, verify_release
from .dataset import build_dataset, verify_dataset

COMMANDS = ('experiment-features-build', 'experiment-features-verify',
            'experiment-labels-release', 'experiment-labels-verify',
            'experiment-dataset-build', 'experiment-dataset-verify')


def register(subparsers):
    for name in COMMANDS:
        cmd = subparsers.add_parser(name, help='Step 4.2: ' + name.removeprefix('experiment-'))
        cmd.add_argument('--design', required=True)
        cmd.add_argument('--expected-design', required=True)
        cmd.add_argument('--partition', required=True, choices=['TRAIN', 'DEVELOPMENT', 'CALIBRATION', 'EVALUATION', 'ROBUSTNESS'])
        if 'features' in name or 'labels' in name:
            cmd.add_argument('--run', required=True, help='Allocated partition directory')
        if 'labels' in name:
            cmd.add_argument('--expected-partition', required=True, help='Trusted partition plan manifest SHA-256')
            cmd.add_argument('--release-minute', required=True, type=int)
        if name != 'experiment-features-build':
            cmd.add_argument('--features', required=True)
            cmd.add_argument('--expected-features', required=True)
        if 'labels' in name or 'dataset' in name:
            cmd.add_argument('--as-of', required=True, type=int)
        if name == 'experiment-labels-verify' or 'dataset' in name:
            cmd.add_argument('--labels', required=True)
            cmd.add_argument('--expected-labels', required=True)
        if name == 'experiment-dataset-verify':
            cmd.add_argument('--dataset', required=True)
            cmd.add_argument('--expected-dataset', required=True)
        if not name.endswith('verify'):
            cmd.add_argument('--out', required=True)


def execute(args):
    common = (args.design, args.expected_design, args.partition)
    if args.command == 'experiment-features-build':
        return build_features(*common, args.run, args.out)
    features = (args.features, args.expected_features)
    if args.command == 'experiment-features-verify':
        return verify_features(*common, args.run, *features)
    if 'labels' in args.command:
        release = (*common, args.run, args.expected_partition, *features, args.release_minute, args.as_of)
        if args.command == 'experiment-labels-release':
            return release_labels(*release, args.out)
        return verify_release(*release, args.labels, args.expected_labels)
    dataset = (*common, *features, args.labels, args.expected_labels, args.as_of)
    if args.command == 'experiment-dataset-build':
        return build_dataset(*dataset, args.out)
    return verify_dataset(*dataset, args.dataset, args.expected_dataset)
