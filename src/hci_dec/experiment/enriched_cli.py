"""Only the new engineering qualification role is reachable."""
from . import enriched_qualification as q
from .protocol import require
PREFIX='experiment-enriched-documentary-'
COMMANDS=tuple(PREFIX+x for x in ('plan','prepare','commit','commit-verify','score','score-verify'))


def pair(cmd,name):
    cmd.add_argument('--'+name,required=True); cmd.add_argument('--expected-'+name,required=True)


def register(sub):
    for name in COMMANDS:
        step=name.removeprefix(PREFIX); base=step.removesuffix('-verify'); cmd=sub.add_parser(name)
        cmd.add_argument('--config',required=True)
        if base!='plan': pair(cmd,'plan')
        if base=='prepare': cmd.add_argument('--role',required=True,choices=['QUALIFICATION'])
        if base in ('commit','score'):
            cmd.add_argument('--qualification',required=True); cmd.add_argument('--expected-public',required=True)
        if base=='score':
            pair(cmd,'commit'); cmd.add_argument('--expected-restricted',required=True); cmd.add_argument('--release',required=True,type=int)
        if step.endswith('-verify'): pair(cmd,'artifact')
        else: cmd.add_argument('--out',required=True)


def execute(a):
    step=a.command.removeprefix(PREFIX); base=step.removesuffix('-verify')
    if base=='plan': return q.plan(a.config,a.out)
    args=(a.config,a.plan,a.expected_plan)
    if base=='prepare': return q.prepare(*args,a.role,a.out)
    kind='commit' if base=='commit' else 'report'
    if step.endswith('-verify'): old=q.read_artifact(a.artifact,kind,a.expected_artifact,a.expected_plan)
    args+=a.qualification,a.expected_public
    if base=='commit': v=q.commit(*args); inputs=(a.qualification,)
    else: v=q.score(*args,a.commit,a.expected_commit,a.expected_restricted,a.release); inputs=(a.qualification,a.commit)
    if step.endswith('-verify'):
        require(old==v,'Enriched documentary replay mismatch'); return q.summary(v,True)
    return q.save(a.out,v,(a.config,a.plan,*inputs))
