"""Step 5.6 precision-only commands."""
from . import statistical_pilot as q
COMMANDS=tuple('experiment-statistical-pilot-'+x for x in ('plan','run','verify'))
def register(sub):
    for name in COMMANDS:
        c=sub.add_parser(name); c.add_argument('--config',required=True)
        if name.endswith('-plan'): c.add_argument('--out',required=True); continue
        c.add_argument('--plan',required=True); c.add_argument('--expected-plan',required=True); c.add_argument('--audit-b',required=True)
        if name.endswith('-verify'):
            c.add_argument('--run',required=True); c.add_argument('--expected-report',required=True); c.add_argument('--expected-resources',required=True)
        else: c.add_argument('--out',required=True)
def execute(a):
    if a.command.endswith('-plan'): return q.plan(a.config,a.out)
    args=(a.config,a.plan,a.expected_plan,a.audit_b)
    return q.verify(*args,a.run,a.expected_report,a.expected_resources) if a.command.endswith('-verify') else q.run(*args,a.out)
