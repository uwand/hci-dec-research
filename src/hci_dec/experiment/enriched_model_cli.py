"""Role-bound enriched-model qualification commands."""
from . import enriched_model_qualification as q
from .protocol import require
PREFIX='experiment-enriched-model-'
COMMANDS=tuple(PREFIX+x for x in ('plan','prepare','fit','fit-verify','commit','commit-verify','score','score-verify'))


def pair(cmd,name):
    cmd.add_argument('--'+name,required=True); cmd.add_argument('--expected-'+name,required=True)


def register(sub):
    for name in COMMANDS:
        step=name.removeprefix(PREFIX); base=step.removesuffix('-verify'); cmd=sub.add_parser(name); cmd.add_argument('--config',required=True)
        if base!='plan': pair(cmd,'plan')
        if base=='prepare': cmd.add_argument('--role',required=True,choices=q.ROLES)
        if base=='fit':
            for role in ('train','development','calibration'):
                cmd.add_argument('--'+role,required=True); cmd.add_argument('--expected-'+role+'-public',required=True); cmd.add_argument('--expected-'+role+'-restricted',required=True)
        if base in ('commit','score'):
            pair(cmd,'fit'); cmd.add_argument('--qualification',required=True); cmd.add_argument('--expected-public',required=True)
        if base=='score': pair(cmd,'commit'); cmd.add_argument('--expected-restricted',required=True)
        if base in ('fit','score'): cmd.add_argument('--release',required=True,type=int)
        if step.endswith('-verify'): pair(cmd,'artifact')
        else: cmd.add_argument('--out',required=True)


def execute(a):
    step=a.command.removeprefix(PREFIX); base=step.removesuffix('-verify')
    if base=='plan': return q.plan(a.config,a.out)
    args=(a.config,a.plan,a.expected_plan)
    if base=='prepare': return q.prepare(*args,a.role,a.out)
    kind='report' if base=='score' else base
    if step.endswith('-verify'): old=q.read_artifact(a.artifact,kind,a.expected_artifact,a.expected_plan)
    if base=='fit':
        sources={role.upper():(getattr(a,role),getattr(a,'expected_'+role+'_public'),getattr(a,'expected_'+role+'_restricted')) for role in ('train','development','calibration')}; v=q.fit(*args,sources,a.release); inputs=tuple(x[0] for x in sources.values())
    elif base=='commit': v=q.commit(*args,a.fit,a.expected_fit,a.qualification,a.expected_public); inputs=(a.fit,a.qualification)
    else: v=q.score(*args,a.fit,a.expected_fit,a.qualification,a.expected_public,a.commit,a.expected_commit,a.expected_restricted,a.release); inputs=(a.fit,a.qualification,a.commit)
    if step.endswith('-verify'):
        require(old==v,'Enriched model replay mismatch'); return q.summary(v,True)
    return q.save(a.out,v,(a.config,a.plan,*inputs))
