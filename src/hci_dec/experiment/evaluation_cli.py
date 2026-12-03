"""Engineering-only evaluation commands. No held-out enable switch."""
from . import evaluation_public as p, evaluation_restricted as e
COMMANDS=('experiment-evaluation-commit','experiment-evaluation-commit-verify','experiment-evaluation-score','experiment-evaluation-score-verify','experiment-evaluation-adaptive-audit')


def register(subparsers):
    for name in COMMANDS:
        c=subparsers.add_parser(name,help='Step 4.6 restricted evaluator engineering only')
        for key in ('design','expected-design','expected-selection','expected-calibrated','expected-consensus'):
            c.add_argument('--'+key,required=True)
        if name.endswith('adaptive-audit'):
            for key in ('stream-design','expected-stream-design','run','expected-adaptive'): c.add_argument('--'+key,required=True)
            continue
        for key in ('run','selection','calibrated','consensus'): c.add_argument('--'+key,required=True)
        c.add_argument('--partition',required=True,choices=['TRAIN','DEVELOPMENT','CALIBRATION','EVALUATION','ROBUSTNESS'])
        c.add_argument('--as-of',required=True,type=int); c.add_argument('--mode',choices=['fixed','sequential'],default='fixed')
        if name!='experiment-evaluation-commit':
            c.add_argument('--commit',required=True); c.add_argument('--expected-commit',required=True)
        if name.endswith('score') or name.endswith('score-verify'):
            c.add_argument('--expected-partition',required=True); c.add_argument('--release',type=int,required=True)
        if name.endswith('score-verify'):
            c.add_argument('--score',required=True); c.add_argument('--expected-score',required=True)
        elif not name.endswith('verify'): c.add_argument('--out',required=True)


def execute(a):
    if a.command.endswith('adaptive-audit'):
        return e.adaptive_audit(a.design,a.expected_design,a.stream_design,a.expected_stream_design,a.run,a.expected_adaptive,a.expected_selection,a.expected_calibrated,a.expected_consensus)
    args=(a.design,a.expected_design,a.partition,a.run,a.selection,a.expected_selection,a.calibrated,a.expected_calibrated,a.consensus,a.expected_consensus,a.as_of,a.mode)
    if a.command.endswith('commit'): return p.commit(*args,out=a.out)
    if a.command.endswith('score-verify'):
        return e.verify_score(*args,commit=a.commit,expected_commit=a.expected_commit,expected_partition=a.expected_partition,release=a.release,run_dir=a.score,expected_score=a.expected_score)
    if a.command.endswith('verify'):
        m,rows=p.verify_commit(*args,path=a.commit,expected=a.expected_commit)
        return {'result':'PASS','scope':p.SCOPE,'manifest_sha256':a.expected_commit,'predictions_sha256':m['predictions_sha256'],'snapshot_count':len(rows),'verification_status':'PUBLIC_EVALUATION_REPLAY_MATCH','scientific_qualification':False}
    return e.score(*args,commit=a.commit,expected_commit=a.expected_commit,expected_partition=a.expected_partition,release=a.release,out=a.out)
