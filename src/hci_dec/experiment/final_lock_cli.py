"""No approve, release, allocation or evaluation command exists at Step 5.7."""
from . import final_lock as q
COMMANDS=('experiment-final-lock','experiment-final-lock-verify')

def register(sub):
    for name in COMMANDS:
        c=sub.add_parser(name); c.add_argument('--config',required=True); c.add_argument('--evidence-dir',required=True)
        if name.endswith('-verify'):
            c.add_argument('--run',required=True); c.add_argument('--expected-report',required=True); c.add_argument('--expected-protocol',required=True)
        else: c.add_argument('--out',required=True)

def execute(a):
    if a.command.endswith('-verify'): return q.verify(a.config,a.evidence_dir,a.run,a.expected_report,a.expected_protocol)
    return q.lock(a.config,a.evidence_dir,a.out)
