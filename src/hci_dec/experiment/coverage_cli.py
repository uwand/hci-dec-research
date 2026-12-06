"""Step 5.3 explicit digest-bound stages."""
from . import coverage_qualification as q
from .artifacts import canonical_bytes
from .protocol import require
PREFIX='experiment-risk-coverage-'
COMMANDS=tuple(PREFIX+x for x in ('plan','prepare','commit','commit-verify','score','score-verify'))

def pair(cmd,name):
    cmd.add_argument('--'+name,required=True); cmd.add_argument('--expected-'+name,required=True)

def register(sub):
    for name in COMMANDS:
        step=name.removeprefix(PREFIX); base=step.removesuffix('-verify'); cmd=sub.add_parser(name)
        cmd.add_argument('--config',required=True); pair(cmd,'fit')
        if base!='plan': pair(cmd,'plan')
        if base=='prepare': cmd.add_argument('--role',required=True,choices=['QUALIFICATION'])
        if base in ('commit','score'): cmd.add_argument('--qualification',required=True)
        if base=='score': pair(cmd,'commit'); cmd.add_argument('--expected-partition',required=True); cmd.add_argument('--release',type=int,required=True)
        if step.endswith('-verify'): pair(cmd,'artifact')
        else: cmd.add_argument('--out',required=True)

def execute(a):
    step=a.command.removeprefix(PREFIX); base=step.removesuffix('-verify'); args=(a.config,a.fit,a.expected_fit)
    if base=='plan': return q.plan(*args,a.out)
    args+=a.plan,a.expected_plan
    if base=='prepare': return q.prepare(*args,a.role,a.out)
    kind='commit' if base=='commit' else 'report'
    if step.endswith('-verify'): old=q.read_artifact(a.artifact,kind,a.expected_artifact,a.expected_plan)
    if base=='commit': v=q.commit(*args,a.qualification); inputs=(a.qualification,)
    else: v=q.score(*args,a.qualification,a.commit,a.expected_commit,a.expected_partition,a.release); inputs=(a.qualification,a.commit)
    if step.endswith('-verify'):
        require(canonical_bytes(old)==canonical_bytes(v),'Risk coverage replay mismatch'); return q.summary(v,True)
    return q.save(a.out,v,(a.config,a.fit,a.plan,*inputs))
