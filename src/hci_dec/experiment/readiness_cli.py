"""Readiness verification of the audited engineering record; never unlocks access."""
from . import readiness as r

COMMANDS=('experiment-readiness-check','experiment-readiness-verify')


def register(subparsers):
    for name in COMMANDS:
        c=subparsers.add_parser(name,help='Historical engineering readiness; no held-out authorization')
        for key in ('registry','evidence','design','candidate-config','reference'):
            c.add_argument('--'+key,required=True)
        if name.endswith('verify'):
            c.add_argument('--run',required=True); c.add_argument('--expected-manifest',required=True)
        else:
            c.add_argument('--out',required=True)


def execute(a):
    args=(a.registry,a.evidence,a.design,a.candidate_config,a.reference)
    if a.command.endswith('verify'):
        return r.verify(*args,run=a.run,expected=a.expected_manifest)
    return r.build(*args,out=a.out)
