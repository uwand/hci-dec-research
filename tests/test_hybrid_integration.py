"""Paired engineering verification, including failure and information boundaries."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml

from hci_dec.consensus import integration as baseline
from hci_dec.consensus.runner import load_public_context
from hci_dec.hybrid import integration as integrated
from hci_dec.hybrid.adaptation_runner import create_demo, run_adaptation
from hci_dec.hybrid.explanation import canonical_bytes, digest, explain_hybrid_snapshot
from hci_dec.hybrid.contracts import build_hybrid_input, fingerprint
from hci_dec.simulation.scenario_plan import ScenarioPlan, generate_plan
from test_hybrid_risk import context, report, origin
from test_hybrid_consensus import doc_state, A, B

ROOT = Path(__file__).parents[1]


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def write(path, obj):
    path.write_bytes(canonical_bytes(obj))


def method(group, name):
    return next(r for r in group['decisions'] if r['method_id'] == name)


@pytest.fixture(scope='module')
def generated(tmp_path_factory):
    folder = tmp_path_factory.mktemp('hybrid-pair-worlds')
    plan = ScenarioPlan.load(ROOT / 'configs' / 'step1_scenarios.yaml')
    raw = deepcopy(plan.data)
    raw['regimes'] = [r for r in raw['regimes'] if r['id'] in ('S4', 'S5', 'S7')]
    raw['replicates_per_regime'] = 1
    raw['base_config'] = 'base.yaml'
    (folder/'plan.yaml').write_text(yaml.safe_dump(raw), encoding='utf-8')
    (folder/'base.yaml').write_bytes(plan.base_file.read_bytes())
    path = folder/'worlds'
    assert len(generate_plan(ScenarioPlan.load(folder/'plan.yaml'), path)['worlds']) == 4
    # Physically remove all nonpublic data. The plan index remains necessary.
    for world in read(path/'plan_manifest.json')['worlds']:
        root = path / world['relative_path']
        for p in root.iterdir():
            if p.name != 'public':
                if p.is_dir(): shutil.rmtree(p)
                else: p.unlink()
    return path


@pytest.fixture(scope='module')
def public(generated):
    return generated/'S4'/'replicate-0001'/'public'


@pytest.fixture(scope='module')
def batch(generated, tmp_path_factory):
    path = tmp_path_factory.mktemp('hybrid-pair-output')/'run'
    result = integrated.run_integration(generated, path, [1000, 0, 20])
    return path, result


@pytest.fixture(scope='module')
def demo(tmp_path_factory):
    folder = tmp_path_factory.mktemp('hybrid-cross')
    create_demo(folder/'input')
    path = folder/'input'/'plan.json'
    run = folder/'run'
    return path, run, run_adaptation(path, run)


def test_same_context_identity_and_native_results(monkeypatch):
    ctx = context(*[report(f'R{i}') for i in range(1, 6)])
    expected = baseline.run_baselines(ctx)
    original = baseline.METHODS
    actual_explain = integrated.explain_hybrid_snapshot
    seen = []
    def observe(f):
        def wrapped(c):
            seen.append(c)
            return f(c)
        return wrapped
    def explain(state):
        seen.append(state.observable)
        return actual_explain(state)
    monkeypatch.setattr(baseline, 'METHODS', tuple((m, observe(f)) for m, f in original))
    monkeypatch.setattr(integrated, 'explain_hybrid_snapshot', explain)
    x = integrated.compare_methods(ctx)
    assert len(seen) == 5 and all(c is ctx for c in seen)
    assert x['snapshot_sha256'] == fingerprint(ctx) == expected['snapshot_sha256']
    assert [r['method_id'] for r in x['decisions']] == list(integrated.METHOD_IDS)
    assert [r['native_decision'] for r in x['decisions'][:4]] == expected['decisions']
    assert x['decisions'][-1]['explanation_certificate'] == actual_explain(build_hybrid_input(ctx, model_version='consensus-0.1'))
    assert x['result'] == 'PASS'


def test_provisional_is_not_automatic_validation():
    x = integrated.compare_methods(context(report('R1')))
    h = method(x, 'HCI-DEC')
    assert h['decision_status'] == 'PROVISIONAL' and h['candidate_votes'] == A
    assert h['execution_status'] == 'VALID_DECISION' and h['automatic_validation'] is False
    assert 'HCI-DEC' in x['comparison']['withheld_method_ids']
    assert 'HCI-DEC' not in x['comparison']['validated_method_ids']


def test_empty_snapshot_is_not_failure():
    x = integrated.compare_methods(context())
    assert x['comparison']['class'] == 'NO_AUTOMATIC_VALIDATION'
    assert [d['decision_status'] for d in x['decisions']] == ['UNRESOLVED']*4+['ABSTAIN']
    assert all(d['execution_status'] == 'INTENTIONAL_WITHHOLDING' and d['automatic_validation'] is False for d in x['decisions'])


def test_review_keeps_evidence_and_no_selected_vector():
    ctx = doc_state(('R1', A), ('R2', B), origins=(origin('R1','R2'),)).observable
    x = integrated.compare_methods(ctx)
    h = method(x, 'HCI-DEC')
    assert h['decision_status'] == 'REVIEW' and h['candidate_votes'] is None
    assert h['explanation_certificate']['decision_trace']['mandatory_review_conflicts']
    assert h['explanation_certificate']['consensus']['acceptance_set'] is None


def test_infeasible_unanimity_not_validated():
    x = integrated.compare_methods(context(*[report(f'R{i}', {'A':100,'B':100,'C':100}) for i in range(1,6)]))
    assert x['result'] == 'PASS'
    assert not x['comparison']['validated_method_ids']
    assert all(d['candidate_votes'] is None for d in x['decisions'])


@pytest.mark.parametrize('error,kind', [(TimeoutError, 'TIMEOUT'), (ZeroDivisionError, 'NUMERICAL_ERROR'),
                                       (RuntimeError, 'EXECUTION_ERROR'), (ValueError, 'EXECUTION_ERROR'),
                                       (None, 'MISSING_OUTPUT')])
def test_failed_method_is_not_abstention_and_others_execute(monkeypatch, error, kind):
    def broken(_):
        if error is not None: raise error('private exception text')
    monkeypatch.setattr(baseline, 'METHODS', (('B0', broken), *baseline.METHODS[1:]))
    x = integrated.compare_methods(context(report('R1')))
    r = method(x, 'B0')
    assert x['result'] == 'FAIL' and x['comparison']['class'] == 'INCOMPLETE_EXECUTION'
    assert x['comparison']['failed_method_ids'] == ['B0']
    assert r['execution_status'] == kind and r['decision_status'] is None
    assert r['candidate_votes'] is None and r['automatic_validation'] is None
    assert r['native_decision'] is None and 'private exception text' not in json.dumps(x)
    assert all(d['execution_status'] in integrated.SUCCESS for d in x['decisions'][1:])


@pytest.mark.parametrize('change,outcome', [({'station_id':'BAD'},'INVALID_OUTPUT'),
    ({'event_prefix_ids':('FUTURE',)},'INVALID_OUTPUT'),
    ({'method_version':'BAD'},'INVALID_OUTPUT'), ({'reason':['not-a-string']},'INVALID_OUTPUT'),
    ({'selected_candidate_votes':(('A',1000),('B',0),('C',0))},'INVALID_VECTOR'),
    ({'selected_candidate_votes':(('A',True),('B',0),('C',0))},'INVALID_VECTOR'),
    ({'selected_candidate_votes':(('A',10),('B',20))},'INVALID_VECTOR'),
    ({'selected_candidate_votes':None},'INVALID_VECTOR')])
def test_baseline_invalid_native_result(monkeypatch, change, outcome):
    original = baseline.METHODS[0][1]
    monkeypatch.setattr(baseline, 'METHODS', (('B0', lambda c: replace(original(c), **change)), *baseline.METHODS[1:]))
    x = integrated.compare_methods(context(report('R1')))
    assert x['decisions'][0]['execution_status'] == outcome
    assert x['decisions'][0]['decision_status'] is None
    assert x['decisions'][-1]['execution_status'] in integrated.SUCCESS


@pytest.mark.parametrize('change', ['scope', 'prefix', 'version', 'probability', 'trace', 'digest', 'policy', 'vector', 'future_origin', 'future_report', 'screening_probability', 'trace_path', 'nested_scope', 'hypothesis', 'screening_rule', 'quality_rule'])
def test_hybrid_invalid_native_certificate(monkeypatch, change):
    original = integrated.explain_hybrid_snapshot
    def altered(s):
        c = original(s)
        if change == 'scope': c['snapshot_sha256'] = 'wrong'
        if change == 'prefix': c['observation_manifest']['event_prefix_ids'] = ['FUTURE']
        if change == 'version': c['versions']['EVIDENCE'] = 'bad'
        if change == 'probability': c['consensus']['vector_authenticity_probabilities'] = {'H-0001':.9}
        if change == 'trace': c['decision_trace']['reason'] = 'MADE_UP'
        if change == 'policy': c['consensus']['decision_rule']['minimum_lower_probability'] = 0.1
        if change == 'vector': c['consensus']['decision']['candidate_votes'] = {'A':999,'B':0,'C':0}
        if change == 'future_origin': c['observation_manifest']['disclosed_origin_pairs'] = [['R1','FUTURE']]
        if change == 'future_report': c['observation_manifest']['report_sha256']['FUTURE'] = '0'*64
        if change == 'screening_probability': c['consensus']['screening']['report_manipulation_probabilities'] = {'R1':.9}
        if change == 'trace_path': c['decision_trace']['precedence'][0]['evaluation'] = 'SELECTED'
        if change == 'nested_scope': c['consensus']['screening']['snapshot_sha256'] = 'BAD'
        if change == 'hypothesis': c['consensus']['hypotheses'][0]['candidate_votes'] = {'A':2,'B':2,'C':2}
        if change == 'screening_rule': c['consensus']['screening']['screening_rule']['integrity_weight'] = .5
        if change == 'quality_rule': c['consensus']['documentary_assessment']['quality_rule']['low'] = .1
        c['consensus_sha256'] = digest(c['consensus'])
        c['certificate_sha256'] = digest({k:v for k,v in c.items() if k!='certificate_sha256'})
        if change == 'digest': c['certificate_sha256'] = 'bad'
        return c
    monkeypatch.setattr(integrated, 'explain_hybrid_snapshot', altered)
    x = integrated.compare_methods(context(report('R1')))
    assert x['decisions'][-1]['execution_status'] == ('INVALID_VECTOR' if change=='vector' else 'INVALID_OUTPUT')
    assert all(d['execution_status'] in integrated.SUCCESS for d in x['decisions'][:4])


def test_hybrid_exception_retains_baselines(monkeypatch):
    def broken(_): raise RuntimeError()
    monkeypatch.setattr(integrated, 'explain_hybrid_snapshot', broken)
    x = integrated.compare_methods(context(report('R1')))
    assert x['comparison']['failed_method_ids'] == ['HCI-DEC']
    assert x['decisions'][-1]['execution_status'] == 'EXECUTION_ERROR'
    assert x['decisions'][0]['decision_status'] == 'VALIDATED'


def test_conflicting_validations_remain_distinct(monkeypatch):
    original = baseline.METHODS[1][1]
    def conflict(c): return replace(original(c), status='VALIDATED', selected_candidate_votes=tuple(sorted(B.items())))
    monkeypatch.setattr(baseline, 'METHODS', (baseline.METHODS[0], ('B1', conflict), *baseline.METHODS[2:]))
    x = integrated.compare_methods(context(*[report(f'R{i}') for i in range(1,6)]))
    assert x['comparison']['class'] == 'CONFLICTING_VALIDATIONS'
    assert x['comparison']['distinct_validated_vectors'] == 2


def test_s4_public_only_reference(public):
    x = integrated.compare_public_snapshot(public, 'ST-0001', 1000)
    assert x['snapshot_sha256'] == '308dfb79bad8c56123707b288aa4985ac81b1b3b0136314688f722f42aa879b0'
    assert x['comparison']['native_statuses'] == dict(zip(integrated.METHOD_IDS, ['VALIDATED','UNRESOLVED','UNRESOLVED','UNRESOLVED','REVIEW']))
    assert x['decisions'][0]['candidate_votes'] == {'A':187,'B':66,'C':112}
    assert x['decisions'][-1]['explanation_certificate']['certificate_sha256'] == '73f7ef0e6f3a28bc2ee7a57f1e5da54369dff37c23c9d86c75d07f95afca2e8b'
    assert x == integrated.compare_public_snapshot(public, 'ST-0001', 1000)


def test_disclosure_only_after_visible_time(public):
    e = next(e for e in lines(public/'events.jsonl') if e['type']=='ORIGIN_DISCLOSED')
    old = integrated.compare_public_snapshot(public,e['station_id'],e['visible_minute']-1)
    new = integrated.compare_public_snapshot(public,e['station_id'],e['visible_minute'])
    assert old['snapshot_sha256'] != new['snapshot_sha256']
    assert e['event_id'] not in old['event_prefix_ids'] and e['event_id'] in new['event_prefix_ids']
    assert old['decisions'][-1]['explanation_certificate']['consensus']['observation_counts']['disclosed_origin_links'] < new['decisions'][-1]['explanation_certificate']['consensus']['observation_counts']['disclosed_origin_links']


def test_invalid_public_injection_not_a_decision(public, tmp_path):
    dest = tmp_path/'public'; shutil.copytree(public, dest)
    events = lines(dest/'events.jsonl')
    events[0]['payload']['hidden_label'] = True
    (dest/'events.jsonl').write_bytes(b''.join(canonical_bytes(e) for e in events))
    with pytest.raises(ValueError): integrated.compare_public_snapshot(dest,events[0]['station_id'],1000)


@pytest.mark.parametrize('value', [-1, True, 1.5])
def test_invalid_cutoff(public, value):
    with pytest.raises(ValueError): integrated.compare_public_snapshot(public,'ST-0001',value)


def test_single_snapshot_rejects_public_file_symlink_escape(public,tmp_path):
    dest = tmp_path/'public'; shutil.copytree(public,dest)
    hidden = tmp_path/'external.json'; hidden.write_bytes((dest/'contest.json').read_bytes())
    (dest/'contest.json').unlink()
    try: (dest/'contest.json').symlink_to(hidden)
    except OSError: pytest.skip('Symlinks unavailable')
    with pytest.raises(ValueError,match='unsafe public'): integrated.compare_public_snapshot(dest,'ST-0001',1000)


def test_batch_counts_and_every_native_result(batch):
    path, s = batch
    assert s['result']=='PASS' and s['worlds']==4 and s['stations']==48
    assert s['snapshots']==144 and s['decision_records']==720 and s['failed_method_executions']==0
    assert s['conditional_validation_risk'] is None and s['wrong_validation_incidence'] is None
    groups, rows = lines(path/'comparisons.jsonl'), lines(path/'decisions.jsonl')
    assert len(groups)==144 and len(rows)==720
    for i,g in enumerate(groups):
        paired = rows[5*i:5*i+5]
        assert [d['method_id'] for d in paired]==list(integrated.METHOD_IDS)
        for d in paired:
            assert all(d[k]==g[k] for k in ('world','contest_id','station_id','cutoff_minute','snapshot_sha256','event_prefix_ids'))
            assert d['decision_status']==g['comparison']['native_statuses'][d['method_id']]
        assert paired[-1]['explanation_certificate']['snapshot_sha256']==g['snapshot_sha256']
    for n in s['by_method'].values():
        assert n['attempted']==n['validated']+n['withheld']+n['failed']==144
        assert sum(n['execution_statuses'].values())==144
    assert s['by_method']['HCI-DEC']['validated']==0
    assert sum(s['comparison_classes'].values())==144


def test_batch_replay_matches(generated,batch):
    path, s = batch
    x = integrated.verify_integration(generated,path,expected_manifest=s['manifest_sha256'])
    assert x['verification_status']=='PUBLIC_REPLAY_MATCH' and x['external_manifest_checked']
    assert x['by_method']==s['by_method']


def test_bad_expected_manifest(generated,batch):
    with pytest.raises(ValueError,match='External integration manifest'): integrated.verify_integration(generated,batch[0],expected_manifest='0'*64)


def test_batch_refuses_overwrite_or_input_tree(generated,batch):
    with pytest.raises(FileExistsError): integrated.run_integration(generated,batch[0],[0])
    with pytest.raises(ValueError,match='outside'): integrated.run_integration(generated,generated/'new-run',[0])


@pytest.mark.parametrize('cutoffs',[[],[0,0],[-1],[True]])
def test_batch_rejects_invalid_cutoffs(generated,tmp_path,cutoffs):
    with pytest.raises(ValueError): integrated.run_integration(generated,tmp_path/'run',cutoffs)
    assert not (tmp_path/'run').exists()


def test_tamper_output_and_rehash_manifest(generated,batch,tmp_path):
    path=tmp_path/'copy'; shutil.copytree(batch[0],path)
    s=read(path/'summary.json');s['by_method']['HCI-DEC']['validated']=999;write(path/'summary.json',s)
    with pytest.raises(ValueError,match='output hash mismatch'): integrated.verify_integration(generated,path)
    m=read(path/integrated.MANIFEST);m['output_sha256']['summary.json']=baseline._sha_file(path/'summary.json');write(path/integrated.MANIFEST,m)
    with pytest.raises(ValueError,match='deterministic public replay'): integrated.verify_integration(generated,path)


def test_unexpected_output_inventory(generated,batch,tmp_path):
    path=tmp_path/'copy'; shutil.copytree(batch[0],path);(path/'extra').touch()
    with pytest.raises(ValueError,match='inventory'): integrated.verify_integration(generated,path)


def test_source_change_and_input_failure(generated,batch,tmp_path):
    path=tmp_path/'worlds';shutil.copytree(generated,path)
    public=path/'S4'/'replicate-0001'/'public'
    with (public/'events.jsonl').open('ab') as f:f.write(b'\n')
    with pytest.raises(ValueError,match='Frozen public sources'): integrated.verify_integration(path,batch[0])
    e=lines(generated/'S4'/'replicate-0001'/'public'/'events.jsonl');e[0]['payload']['hidden_label']=True
    (public/'events.jsonl').write_bytes(b''.join(canonical_bytes(x) for x in e))
    with pytest.raises(ValueError): integrated.run_integration(path,tmp_path/'bad-run',[1000])
    assert not (tmp_path/'bad-run').exists()


def test_failed_batch_still_has_full_denominators_and_replay_not_pass(generated,tmp_path,monkeypatch):
    monkeypatch.setattr(baseline,'METHODS',(('B0',lambda _:None),*baseline.METHODS[1:]))
    path=tmp_path/'failed'; s=integrated.run_integration(generated,path,[0])
    assert s['result']=='FAIL' and s['decision_records']==240 and s['failed_method_executions']==48
    n=s['by_method']['B0']; assert n['attempted']==n['failed']==48 and n['withheld']==0
    assert n['execution_statuses']['MISSING_OUTPUT']==48 and sum(n['native_statuses'].values())==0
    assert s['comparison_classes']=={'INCOMPLETE_EXECUTION':48}
    v=integrated.verify_integration(generated,path,expected_manifest=s['manifest_sha256'])
    assert v['result']=='FAIL' and v['verification_status']=='PUBLIC_REPLAY_MATCH_WITH_FAILURES'


def test_adaptation_cross_replay(demo):
    plan,run,s=demo
    v=integrated.verify_integration_adaptation(plan,run,expected_head=s['head_sha256'])
    assert v['verification_status']=='AUTHORIZED_FEEDBACK_CROSS_REPLAY_MATCH'
    assert v['verified_predictions']==v['matched_fixed_certificates']==11
    assert v['checked_report_predictions']==11 and v['failed_method_executions']==0
    assert v['adaptation_replay']['committed_update_count']==1
    assert v['adaptation_replay']['prediction_parameter_revisions']==[0]*9+[1,1]


def test_adaptation_cross_rejects_falsification(demo,tmp_path):
    plan,run,s=demo
    folder=tmp_path/'copy';shutil.copytree(run,folder)
    r=read(folder/'00000019.json');r['payload']['report_predictions'][0]['fixed_alert']=True
    r['record_sha256']=digest({k:v for k,v in r.items() if k!='record_sha256'});write(folder/'00000019.json',r)
    with pytest.raises(ValueError,match='replay mismatch'): integrated.verify_integration_adaptation(plan,folder)


def test_adaptation_cross_rejects_mismatched_certificate(demo,monkeypatch):
    plan,run,s=demo
    original=integrated.compare_public_snapshot
    def wrong(*args):
        x=original(*args);x['decisions'][-1]['explanation_certificate']['certificate_sha256']='bad';return x
    monkeypatch.setattr(integrated,'compare_public_snapshot',wrong)
    with pytest.raises(ValueError,match='Fixed consensus cross-replay mismatch'): integrated.verify_integration_adaptation(plan,run)


def test_cli_compare_and_cross_replay(public,demo):
    def cli(*args):
        return json.loads(subprocess.run([sys.executable,'-m','hci_dec.cli',*map(str,args)],capture_output=True,text=True,check=True).stdout)
    x=cli('hybrid-compare','--public-dir',public,'--station','ST-0001','--cutoff',1000)
    assert x['result']=='PASS'
    plan,run,s=demo
    x=cli('hybrid-integration-verify-adaptation','--plan',plan,'--run',run,'--expected-head',s['head_sha256'])
    assert x['matched_fixed_certificates']==11


def test_redelivery_does_not_multiply_support(demo, tmp_path):
    original = demo[0].parent/'train-fixture'/'public'
    public = tmp_path/'public'; shutil.copytree(original, public)
    before = integrated.compare_public_snapshot(public,'ST-0003',10)
    events = lines(public/'events.jsonl')
    seq = events[-1]['seq']+1
    redelivery = {'seq':seq,'event_id':f'EV-{seq:07d}','visible_minute':11,'station_id':'ST-0003',
                  'type':'REPORT_REDELIVERED','payload':{'report_id':'R-000003'}}
    with (public/'events.jsonl').open('ab') as f: f.write(canonical_bytes(redelivery))
    after = integrated.compare_public_snapshot(public,'ST-0003',11)
    assert after['event_prefix_ids'] == before['event_prefix_ids']+[redelivery['event_id']]
    assert before['snapshot_sha256'] != after['snapshot_sha256']
    for a,b in zip(before['decisions'],after['decisions']):
        assert (a['decision_status'],a['candidate_votes'],a['reason'])==(b['decision_status'],b['candidate_votes'],b['reason'])
    for a,b in zip(before['decisions'][:4],after['decisions'][:4]):
        assert a['native_decision']['diagnostics']==b['native_decision']['diagnostics']
    a,b=(x['decisions'][-1]['explanation_certificate'] for x in (before,after))
    assert a['observation_manifest']['report_sha256']==b['observation_manifest']['report_sha256']
    assert a['consensus']['hypotheses']==b['consensus']['hypotheses']


def test_future_or_absent_origin_reference_rejected(demo,tmp_path):
    public=tmp_path/'public';shutil.copytree(demo[0].parent/'train-fixture'/'public',public)
    events=lines(public/'events.jsonl');seq=events[-1]['seq']+1
    illegal={'seq':seq,'event_id':f'EV-{seq:07d}','visible_minute':11,'station_id':'ST-0001',
             'type':'ORIGIN_DISCLOSED','payload':origin('R-000001','R-FUTURE')}
    with (public/'events.jsonl').open('ab') as f:f.write(canonical_bytes(illegal))
    assert integrated.compare_public_snapshot(public,'ST-0001',10)['result']=='PASS'
    with pytest.raises(ValueError,match='future or absent'):integrated.compare_public_snapshot(public,'ST-0001',11)


def test_cli_batch_and_verify(generated,tmp_path):
    def cli(*args):
        return json.loads(subprocess.run([sys.executable,'-m','hci_dec.cli',*map(str,args)],capture_output=True,text=True,check=True).stdout)
    path=tmp_path/'cli-run'
    result=cli('hybrid-integration-run','--plan-dir',generated,'--out',path,'--cutoffs',0,1000)
    assert result['decision_records']==480
    verified=cli('hybrid-integration-verify','--plan-dir',generated,'--run',path,'--expected-manifest',result['manifest_sha256'])
    assert verified['verification_status']=='PUBLIC_REPLAY_MATCH'
