"""Step 5.2 explicit stages and digest-checked replay."""
from . import dependence_qualification as q
from .artifacts import canonical_bytes
from .protocol import require
PREFIX='experiment-consensus-qualification-'
COMMANDS=tuple(PREFIX+x for x in ('plan','prepare','fit','fit-verify','commit','commit-verify','score','score-verify'))

def pair(cmd,name):
    cmd.add_argument('--'+name,required=True); cmd.add_argument('--expected-'+name,required=True)

def register(sub):
    for name in COMMANDS:
        step=name.removeprefix(PREFIX); base=step.removesuffix('-verify'); cmd=sub.add_parser(name)
        cmd.add_argument('--config',required=True)
        if base!='plan': pair(cmd,'plan')
        if base=='prepare': cmd.add_argument('--role',required=True,choices=q.ROLES)
        if base=='fit': pair(cmd,'train')
        if base in ('commit','score'): pair(cmd,'fit'); cmd.add_argument('--qualification',required=True)
        if base=='score': pair(cmd,'commit'); cmd.add_argument('--expected-partition',required=True); cmd.add_argument('--release',type=int,required=True)
        if step.endswith('-verify'): pair(cmd,'artifact')
        else: cmd.add_argument('--out',required=True)

def execute(a):
    step=a.command.removeprefix(PREFIX); base=step.removesuffix('-verify')
    if base=='plan': return q.plan(a.config,a.out)
    args=(a.config,a.plan,a.expected_plan)
    if base=='prepare': return q.prepare(*args,a.role,a.out)
    kind={'fit':'fit','commit':'commit','score':'report'}[base]
    if step.endswith('-verify'): old=q.read_artifact(a.artifact,kind,a.expected_artifact,a.expected_plan)
    if base=='fit': v=q.fit(*args,a.train,a.expected_train); inputs=(a.train,)
    elif base=='commit': v=q.commit(*args,a.fit,a.expected_fit,a.qualification); inputs=(a.fit,a.qualification)
    else: v=q.score(*args,a.fit,a.expected_fit,a.qualification,a.commit,a.expected_commit,a.expected_partition,a.release); inputs=(a.fit,a.qualification,a.commit)
    if step.endswith('-verify'):
        require(canonical_bytes(old)==canonical_bytes(v),'Consensus qualification replay mismatch')
        return q.summary(v,True)
    return q.save(a.out,v,(a.config,a.plan,*inputs))
