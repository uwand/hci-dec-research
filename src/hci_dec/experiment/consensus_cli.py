"""Step 4.4 operator and public prediction commands."""
from . import consensus_training as t

COMMANDS=('experiment-consensus-fit','experiment-consensus-fit-verify','experiment-consensus-predict','experiment-consensus-diagnose')


def register(subparsers):
    for name in COMMANDS:
        p=subparsers.add_parser(name,help='Step 4.4 conditional consensus development')
        for arg in ('design','expected-design','run'):
            p.add_argument('--'+arg,required=True)
        p.add_argument('--as-of',type=int,required=True)
        if name!='experiment-consensus-predict': p.add_argument('--expected-partition',required=True)
        if name=='experiment-consensus-fit': p.add_argument('--out',required=True)
        else:
            p.add_argument('--model',required=True); p.add_argument('--expected-model',required=True)
        if name=='experiment-consensus-predict':
            p.add_argument('--partition',required=True,choices=('TRAIN','DEVELOPMENT','CALIBRATION','EVALUATION','ROBUSTNESS'))
            p.add_argument('--world',required=True); p.add_argument('--station',required=True)


def execute(a):
    common=(a.design,a.expected_design)
    if a.command=='experiment-consensus-fit': return t.fit(*common,a.run,a.expected_partition,a.as_of,a.out)
    if a.command=='experiment-consensus-fit-verify': return t.verify_fit(*common,a.run,a.expected_partition,a.as_of,a.model,a.expected_model)
    if a.command=='experiment-consensus-predict': return t.predict(*common,a.partition,a.run,a.world,a.station,a.model,a.expected_model,a.as_of)
    return t.diagnostics(*common,a.run,a.expected_partition,a.model,a.expected_model,a.as_of)
