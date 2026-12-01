"""Step 3.5 engineering verification, not H4 evaluation."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from hci_dec.hybrid import (explain_hybrid_snapshot, verify_explanation, inspect_consensus_snapshot,
                            inspect_evidence_snapshot, inspect_explanation_snapshot,
                            create_history, append_history, verify_history)
from hci_dec.hybrid.explanation import canonical_bytes, digest
from hci_dec.hybrid.audit import _record, _transition, _summary
from hci_dec.hybrid.consensus import decide_hybrid_consensus
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.generate import generate_world
from hci_dec.simulation.stores import write_world
from test_hybrid_consensus import state, doc_state, family, A, B
from test_hybrid_risk import report, origin

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize('kind', ['empty', 'partial', 'infeasible', 'tie', 'provisional', 'review', 'validated', 'conditional_withheld'])
def test_reason_path(kind):
    f = None
    if kind == 'empty':
        h, status, reason = state(), 'ABSTAIN', 'NO_ELIGIBLE_REPORTS'
    elif kind == 'partial':
        h, status, reason = state(report('R1', {'A': 10})), 'ABSTAIN', 'NO_COMPLETE_ELIGIBLE_VECTOR'
    elif kind == 'infeasible':
        h, status, reason = state(report('R1', {'A': 100, 'B': 100, 'C': 100})), 'ABSTAIN', 'NO_FEASIBLE_COMPLETE_VECTOR'
    elif kind == 'tie':
        h, status, reason = state(report('R1', A), report('R2', B)), 'ABSTAIN', 'NO_DEFENSIBLE_DESCRIPTIVE_LEADER'
    elif kind == 'review':
        h = doc_state(('R1', A), ('R2', B), origins=(origin('R1', 'R2'),))
        status, reason = 'REVIEW', 'DOCUMENTED_SHARED_ORIGIN_CONFLICT'
    else:
        h = doc_state(('R1', A), ('R2', A))
        if kind == 'validated':
            f = family(h, (.9, .1))
            status, reason = 'VALIDATED', 'ROBUST_ACCEPTANCE_CONDITIONAL_ON_MODEL_FAMILY'
        elif kind == 'conditional_withheld':
            f = family(h, (.65, .35))
            status, reason = 'PROVISIONAL', 'ROBUST_ACCEPTANCE_NOT_MET'
        else:
            status, reason = 'PROVISIONAL', 'PROBABILISTIC_INFERENCE_UNAVAILABLE'
    c = explain_hybrid_snapshot(h, family=f)
    t = c['decision_trace']
    assert (t['status'], t['reason']) == (status, reason)
    assert [b['branch'] for b in t['precedence'] if b['evaluation'] == 'SELECTED'] == [status]
    assert t['candidate_votes'] == (A if status in ('VALIDATED', 'PROVISIONAL') else None)
    assert c['consensus'] == json.loads(canonical_bytes(decide_hybrid_consensus(h, family=f)))
    assert c['consensus_sha256'] == digest(c['consensus'])
    assert c['certificate_sha256'] == digest({k: v for k, v in c.items() if k != 'certificate_sha256'})
    verify_explanation(h, c, family=f)
    if f is None:
        assert t['acceptance_set'] is None
        assert all(p['lower_probability_test'] == p['robust_margin_test'] == 'UNAVAILABLE' for p in t['hypothesis_predicates'])
    if kind == 'validated':
        assert t['hypothesis_predicates'][0]['lower_probability_test'] == 'TRUE'
    if kind == 'conditional_withheld':
        assert t['hypothesis_predicates'][0]['lower_probability_test'] == 'FALSE'
        assert t['hypothesis_predicates'][0]['robust_margin_test'] == 'TRUE'
    if kind == 'review':
        assert len(t['mandatory_review_conflicts']) == 1
        assert all(b['evaluation'] == 'SKIPPED_BY_PRECEDENCE' for b in t['precedence'][1:])


@pytest.mark.parametrize('change', ['reason', 'version', 'evidence', 'origin', 'digest', 'remove', 'score', 'summary'])
def test_tampered_explanation_rejected_even_rehashed(change):
    h = doc_state(('R1', A), ('R2', A))
    c = explain_hybrid_snapshot(h)
    if change == 'reason': c['decision_trace']['reason'] = 'MADE_UP'
    elif change == 'version': c['versions']['EVIDENCE'] = 'risk-screen-0.1'
    elif change == 'evidence': c['consensus']['decision']['explanation']['evidence_ids'].append('FUTURE')
    elif change == 'origin': c['observation_manifest']['disclosed_origin_pairs'].append(['R1', 'R2'])
    elif change == 'digest': c['consensus_sha256'] = '0' * 64
    elif change == 'remove': del c['decision_trace']['precedence']
    elif change == 'score': c['consensus']['hypotheses'][0]['descriptive_support_lower'] = .99
    else: c['human_readable_summary'] = 'Invented truth.'
    c['certificate_sha256'] = digest({k: v for k, v in c.items() if k != 'certificate_sha256'})
    with pytest.raises(ValueError, match='replay mismatch'):
        verify_explanation(h, c)


def test_stale_snapshot_and_conditional_family_rejected():
    h = doc_state(('R1', A), ('R2', A))
    f = family(h, (.9, .1))
    c = explain_hybrid_snapshot(h, family=f)
    with pytest.raises(ValueError): verify_explanation(h, c)
    with pytest.raises(ValueError): verify_explanation(state(), c)


@pytest.fixture(scope='module')
def public(tmp_path_factory):
    root = tmp_path_factory.mktemp('explain')
    cfg = ScenarioConfig.load(ROOT / 'configs' / 'step1_shared_origins.yaml')
    write_world(generate_world(cfg), cfg, root / 'world')
    shutil.copytree(root / 'world' / 'public', root / 'public-only')
    shutil.rmtree(root / 'world')
    return root / 'public-only'


@pytest.mark.parametrize('cutoff', [0, 52, 53, 1000])
def test_version_fix_and_original_consensus_preserved(public, cutoff):
    c = inspect_explanation_snapshot(public, 'ST-0006', cutoff)
    original = inspect_consensus_snapshot(public, 'ST-0006', cutoff)
    evidence = inspect_evidence_snapshot(public, 'ST-0006', cutoff)
    assert c['consensus'] == json.loads(canonical_bytes(original))
    assert c['consensus']['documentary_assessment'] == json.loads(canonical_bytes(evidence))
    assert c['versions']['EVIDENCE'] == 'evidence-0.1'
    assert c['versions']['RISK_SCREENING'] == 'risk-screen-0.1'
    assert c['snapshot_sha256'] == evidence['snapshot_sha256'] == original['snapshot_sha256']


def test_history_append_immutable_and_delayed_provenance(public, tmp_path):
    run = tmp_path / 'run'
    a = create_history(public, 'ST-0006', [0, 52], run)
    before = {p.name: p.read_bytes() for p in run.iterdir()}
    b = append_history(public, run, [53, 1000, 1001], expected_head=a['head_sha256'])
    assert all((run / k).read_bytes() == v for k, v in before.items())
    assert b['cutoffs'] == [0, 52, 53, 1000, 1001]
    assert verify_history(public, run, expected_head=b['head_sha256'])['verification_status'] == 'PUBLIC_REPLAY_MATCH'
    records = [json.loads(p.read_bytes()) for p in sorted(run.iterdir())]
    t = records[2]['transition']
    assert len(t['new_disclosed_origin_pairs']) == 2
    assert t['new_event_ids'] and t['trigger'] == 'NEW_VISIBLE_EVENTS'
    assert records[4]['transition']['trigger'] == 'NO_NEW_VISIBLE_EVENTS'
    assert records[4]['transition']['decision_revised'] is False
    assert b['status_revision_count'] == sum(x != y for x, y in zip(b['statuses'], b['statuses'][1:]))
    assert b['status_revision_rate'] == b['status_revision_count'] / 4
    with pytest.raises(ValueError): append_history(public, run, [1001])
    with pytest.raises(ValueError): create_history(public, 'ST-0006', [0], run)


@pytest.mark.parametrize('cutoffs', [[], [1, 0], [0, 0], [-1], [True], [1.5]])
def test_invalid_cutoffs_no_artifact(public, tmp_path, cutoffs):
    run = tmp_path / 'run'
    with pytest.raises(ValueError): create_history(public, 'ST-0006', cutoffs, run)
    assert not run.exists()


@pytest.mark.parametrize('tamper', ['reason', 'rehash', 'gap', 'extra', 'truncated', 'noncanonical', 'chain'])
def test_history_verifier_detects_tamper(public, tmp_path, tamper):
    run = tmp_path / 'run'
    result = create_history(public, 'ST-0006', [0, 52, 53], run)
    path = run / '00000002.json'
    item = json.loads(path.read_bytes())
    if tamper == 'gap': path.unlink()
    elif tamper == 'extra': (run / 'extra.json').write_text('{}')
    elif tamper == 'truncated': (run / '00000003.json').unlink()
    elif tamper == 'noncanonical': path.write_text(json.dumps(item, indent=2))
    else:
        if tamper == 'chain': item['previous_record_sha256'] = '0' * 64
        else: item['transition']['current_reason'] = 'FABRICATED'
        if tamper == 'rehash': item['record_sha256'] = digest({k:v for k,v in item.items() if k != 'record_sha256'})
        path.write_bytes(canonical_bytes(item))
    with pytest.raises(ValueError): verify_history(public, run, expected_head=result['head_sha256'])


def test_single_record_rates_are_undefined(public, tmp_path):
    x = create_history(public, 'ST-0006', [0], tmp_path / 'run')
    assert x['revision_rate'] is x['status_revision_rate'] is None


def test_history_replays_cli(public, tmp_path):
    run = tmp_path / 'run'
    def cli(*args):
        return json.loads(subprocess.run([sys.executable, '-m', 'hci_dec.cli', *args], check=True, capture_output=True, text=True).stdout)
    c = cli('hybrid-explain', '--public-dir', str(public), '--station', 'ST-0006', '--cutoff', '53')
    assert c == inspect_explanation_snapshot(public, 'ST-0006', 53)
    a = cli('hybrid-history', '--public-dir', str(public), '--station', 'ST-0006', '--cutoffs', '0', '52', '--out', str(run))
    b = cli('hybrid-history-append', '--public-dir', str(public), '--run', str(run), '--cutoffs', '53', '--expected-head', a['head_sha256'])
    assert cli('hybrid-history-verify', '--public-dir', str(public), '--run', str(run), '--expected-head', b['head_sha256'])['external_head_checked']


def test_report_correction_detected_as_changed_not_new():
    a = state(report('R1', A), cutoff=5, event_ids=('EV1',))
    b = state(report('R1', B), cutoff=6, event_ids=('EV1','EV2'))
    r = _record(None, explain_hybrid_snapshot(a))
    t = _transition(r, explain_hybrid_snapshot(b))
    assert t['reports'] == {'added': [], 'removed': [], 'changed': ['R1']}
    assert t['status_changed'] is False and t['vector_changed'] is True
    assert len(t['hypothesis_changes']) == 2


def test_validation_withdrawal_conditional_fixture():
    # Transition helper only; the default fixed-policy CLI does not validate.
    h1 = state(*[report('R1', A, evidence=('E1',)), report('R2', A, evidence=('E2',))],
               cutoff=5, event_ids=('EV1','EV2','EV3','EV4'), evidence=[{'evidence_id': 'E1', 'report_id': 'R1', 'document_type':'SURROGATE','legibility':.9,'completeness':.9},{'evidence_id': 'E2', 'report_id': 'R2','document_type':'SURROGATE','legibility':.9,'completeness':.9}])
    from test_hybrid_risk import ev
    h2 = state(report('R1', A, evidence=('E1',)), report('R2', A, evidence=('E2',)),
               cutoff=6, event_ids=('EV1','EV2','EV3','EV4','EV5'), evidence=(ev('E1','R1',q=.9),ev('E2','R2',q=.9)), origins=(origin('R1','R2'),))
    c1 = explain_hybrid_snapshot(h1, family=family(h1,(.9,.1)))
    c2 = explain_hybrid_snapshot(h2, family=family(h2,(.9,.1),groups=(('R1','R2'),)))
    r1 = _record(None,c1); r2 = _record(r1,c2)
    assert c1['decision_trace']['status'] == 'VALIDATED'
    assert c2['decision_trace']['status'] == 'PROVISIONAL'
    assert r2['transition']['validation_withdrawn'] is True
    assert _summary([r1,r2])['status_revision_rate'] == 1


def test_saved_certificate_powershell_bom_and_scope(public, tmp_path):
    from hci_dec.hybrid.audit import verify_explanation_file
    cert = inspect_explanation_snapshot(public, 'ST-0006', 53)
    path = tmp_path / 'certificate.json'
    path.write_text(json.dumps(cert, indent=2), encoding='utf-8-sig')
    assert verify_explanation_file(public, 'ST-0006', 53, path)['verification_status'] == 'PUBLIC_REPLAY_MATCH'
    p = subprocess.run([sys.executable, '-m', 'hci_dec.cli', 'hybrid-explain-verify', '--public-dir', str(public),
                        '--station', 'ST-0006', '--cutoff', '53', '--certificate', str(path)], check=True, capture_output=True, text=True)
    assert json.loads(p.stdout)['certificate_sha256'] == cert['certificate_sha256']
    with pytest.raises(ValueError): verify_explanation_file(public, 'ST-0006', 52, path)
    with pytest.raises(ValueError): verify_explanation_file(public, 'ST-0001', 53, path)
    path.write_text('{"method_id":"HCI-DEC",' + json.dumps(cert)[1:], encoding='utf-8')
    with pytest.raises(ValueError, match='Duplicate JSON'): verify_explanation_file(public, 'ST-0006', 53, path)


def test_real_correction_replay(tmp_path):
    cfg = ScenarioConfig.load(ROOT / 'configs' / 'step1_corrections.yaml')
    world = generate_world(cfg)
    e = next(e for e in world.events if e['type'] == 'REPORT_CORRECTED')
    write_world(world, cfg, tmp_path / 'world')
    public = tmp_path / 'world' / 'public'
    cutoff = e['visible_minute']
    station = e['station_id']
    result = create_history(public, station, [cutoff - 1, cutoff], tmp_path / 'run')
    second = json.loads((tmp_path / 'run' / '00000002.json').read_bytes())
    assert e['payload']['report_id'] in second['transition']['reports']['changed']
    assert e['event_id'] in second['transition']['new_event_ids']
    assert verify_history(public, tmp_path / 'run', expected_head=result['head_sha256'])['verification_status'] == 'PUBLIC_REPLAY_MATCH'


def test_stage_metadata_uses_producer_not_caller_context():
    from hci_dec.hybrid import build_hybrid_input, assess_evidence_and_provenance, screen_report_risk
    h = state(report('R1', A))
    shared = build_hybrid_input(h.observable, model_version='architecture-0.1')
    ev = assess_evidence_and_provenance(shared)
    risk = screen_report_risk(shared, evidence=ev)
    assert ev.state == risk.state == shared
    assert ev.to_dict()['model_version'] == ev.quality_rule.version == 'evidence-0.1'
    assert risk.to_dict()['model_version'] == risk.rule.version == 'risk-screen-0.1'
    assert ev.to_dict()['snapshot_sha256'] == risk.to_dict()['snapshot_sha256'] == shared.snapshot_sha256
