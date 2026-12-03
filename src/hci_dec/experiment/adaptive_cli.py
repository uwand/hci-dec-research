"""Step 4.5 operator-only engineering stream CLI."""
from . import adaptive_training as t

COMMANDS=('experiment-adaptive-run','experiment-adaptive-verify')


def register(subparsers):
    for name in COMMANDS:
        cmd=subparsers.add_parser(name,help='Step 4.5: matched engineering prequential stream')
        for key in ('design','stream-design','train','calibration','selection','calibrated','consensus','stream-train','stream-development','stream-calibration'):
            cmd.add_argument('--'+key,required=True)
            cmd.add_argument('--expected-'+key,required=True)
        if name.endswith('run'):
            cmd.add_argument('--out',required=True)
        else:
            cmd.add_argument('--run',required=True); cmd.add_argument('--expected-manifest',required=True)


def execute(a):
    args=(a.design,a.expected_design,a.stream_design,a.expected_stream_design,a.train,a.expected_train,a.calibration,a.expected_calibration,a.selection,a.expected_selection,a.calibrated,a.expected_calibrated,a.consensus,a.expected_consensus,
          {'TRAIN':a.stream_train,'DEVELOPMENT':a.stream_development,'CALIBRATION':a.stream_calibration},
          {'TRAIN':a.expected_stream_train,'DEVELOPMENT':a.expected_stream_development,'CALIBRATION':a.expected_stream_calibration})
    return t.run(*args,out=a.out) if a.command.endswith('run') else t.verify(*args,run_dir=a.run,expected=a.expected_manifest)
