"""Step 5.1 explicit stages and replay adapters."""
from . import qualification as q
PREFIX='experiment-risk-qualification-'
COMMANDS=tuple(PREFIX+x for x in ('plan','prepare','select','select-verify','calibrate','calibrate-verify','commit','commit-verify','score','score-verify'))


def pair(parser,name):
    parser.add_argument('--'+name,required=True); parser.add_argument('--expected-'+name,required=True)


def register(sub):
    for name in COMMANDS:
        step=name.removeprefix(PREFIX); base=step.removesuffix('-verify'); cmd=sub.add_parser(name)
        cmd.add_argument('--config',required=True)
        if base!='plan': pair(cmd,'plan')
        if base=='prepare': cmd.add_argument('--role',required=True,choices=q.ROLES)
        if base=='select': pair(cmd,'train'); pair(cmd,'development')
        if base=='calibrate': pair(cmd,'selection'); pair(cmd,'calibration-data')
        if base in ('commit','score'):
            pair(cmd,'selection'); pair(cmd,'calibration'); cmd.add_argument('--qualification',required=True); cmd.add_argument('--expected-features',required=True)
        if base=='score':
            pair(cmd,'commit'); cmd.add_argument('--expected-partition',required=True); cmd.add_argument('--release',type=int,required=True)
        if step.endswith('-verify'): pair(cmd,'artifact')
        else: cmd.add_argument('--out',required=True)


def execute(a):
    step=a.command.removeprefix(PREFIX); base=step.removesuffix('-verify')
    if base=='plan': return q.build_plan(a.config,a.out)
    args=(a.config,a.plan,a.expected_plan)
    if step.endswith('-verify'):
        q.read_artifact(a.artifact,{'select':'selection','calibrate':'calibration','commit':'commit','score':'report'}[base],a.expected_artifact,a.expected_plan)
    if base=='prepare': return q.prepare_data(*args,a.role,a.out)
    if base=='select': kind='selection'; inputs=(a.train,a.development); v=q.select(*args,a.train,a.expected_train,a.development,a.expected_development)
    elif base=='calibrate': kind='calibration'; inputs=(a.selection,a.calibration_data); v=q.calibrate(*args,a.selection,a.expected_selection,a.calibration_data,a.expected_calibration_data)
    else:
        extra=(a.selection,a.expected_selection,a.calibration,a.expected_calibration,a.qualification,a.expected_features)
        inputs=(a.selection,a.calibration,a.qualification)
        if base=='commit': kind='commit'; v=q.commit(*args,*extra)
        else: kind='report'; inputs=(*inputs,a.commit); v=q.score(*args,*extra,a.commit,a.expected_commit,a.expected_partition,a.release)
    if step.endswith('-verify'): return q.verify_artifact(kind,a.expected_artifact,a.artifact,v,a.expected_plan)
    return q.write_artifact(a.out,kind,v,(a.config,a.plan,*inputs))
