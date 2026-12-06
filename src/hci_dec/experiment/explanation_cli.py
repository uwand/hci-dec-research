"""Public-only Step 5.4 qualification commands."""
from . import explanation_qualification as q
COMMANDS=('experiment-explanation-qualify','experiment-explanation-verify')

def register(sub):
    for name in COMMANDS:
        c=sub.add_parser(name); c.add_argument('--config',required=True)
        for k in q.SOURCE_PINS: c.add_argument('--audit-'+k,required=True)
        if name.endswith('verify'):
            c.add_argument('--run',required=True); c.add_argument('--expected-report',required=True)
        else: c.add_argument('--out',required=True)

def execute(a):
    paths={k:getattr(a,'audit_'+k) for k in q.SOURCE_PINS}
    if a.command.endswith('verify'): return q.verify(a.config,paths,a.run,a.expected_report)
    return q.qualify(a.config,paths,a.out)
