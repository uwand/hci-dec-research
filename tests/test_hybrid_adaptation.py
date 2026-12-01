"""Step 3.6 engineering invariants; no H5 performance evaluation."""
import json
from math import log, sqrt
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from hci_dec.hybrid.adaptation import (AdaptiveParameters, AdaptationPolicy, ParameterState,
    AdaptiveSession, score, drift_statistic, candidates, dominates, classification_metrics, search)
from hci_dec.hybrid.adaptation_runner import create_demo, load_plan, run_adaptation, verify_adaptation
from hci_dec.hybrid import explain_hybrid_snapshot
from hci_dec.hybrid.explanation import canonical_bytes, digest
from test_hybrid_consensus import state, doc_state, A, B
from test_hybrid_risk import report, origin


def features(integrity=0, patterns=0, documentary=0):
    return {"INTEGRITY": integrity, "PATTERNS": patterns, "DOCUMENTARY": documentary}


def write(path, value):
    Path(path).write_bytes(canonical_bytes(value))


def read(path):
    return json.loads(Path(path).read_bytes())


@pytest.mark.parametrize('kw', [dict(integrity_weight=0), dict(integrity_weight=True),
    dict(pattern_weight=float('nan')), dict(documentary_weight=float('inf')),
    dict(alert_threshold=0), dict(alert_threshold=1), dict(integrity_weight=.5),
    dict(integrity_weight=.81, pattern_weight=.1, documentary_weight=.09)])
def test_parameter_domain(kw):
    with pytest.raises(ValueError): AdaptiveParameters(**kw)


@pytest.mark.parametrize('kw', [dict(window_size=0), dict(window_size=True), dict(alpha=1),
    dict(grid_step=-.05), dict(max_coordinate_change=0), dict(min_per_class=0),
    dict(max_candidates=0), dict(max_sample_evaluations=0), dict(loss_trigger=float('nan')),
    dict(minimum_development_improvement=0)])
def test_policy_domain(kw):
    with pytest.raises(ValueError): AdaptationPolicy(**kw)


def test_state_digest_and_missingness():
    p = AdaptiveParameters()
    x = ParameterState()
    s = x.to_dict()
    assert s['state_sha256'] == digest({k:v for k,v in s.items() if k!='state_sha256'})
    assert ParameterState(1, p).to_dict()['state_sha256'] != s['state_sha256']
    assert score(features(patterns=1/3, documentary=None), p) == pytest.approx(.35*(1/3)/.75)
    assert score(features(patterns=1/3, documentary=0), p) == pytest.approx(.35*(1/3))
    assert score(features(integrity=None, patterns=1, documentary=None), p) == 1


@pytest.mark.parametrize('bad', [features(patterns=None), features(integrity=-1), features(documentary=2),
    features(patterns=True), {'PATTERNS':.1}, {**features(), 'hidden_label':1}])
def test_reject_invalid_features(bad):
    with pytest.raises(ValueError): score(bad, AdaptiveParameters())


def test_disjoint_hoeffding_windows():
    n = 20
    x = drift_statistic([.7]*3+[0]*n+[1]*n, n, .05)
    assert x['reference'] == [0]*n and x['recent'] == [1]*n
    assert x['absolute_shift'] == 1 and x['signal'] is True
    assert x['critical_value'] == pytest.approx(2*sqrt(log(4/.05)/(2*n)))
    assert drift_statistic([.5]*(2*n), n, .05)['signal'] is False
    assert drift_statistic([0]*(2*n-1), n, .05)['signal'] is None
    assert 'DEPENDENCE' in x['interpretation']
    with pytest.raises(ValueError): drift_statistic([1.1], n, .05)


def test_pareto_and_metrics():
    assert dominates((0,.4), (.1,.4))
    assert not dominates((0,.4), (.1,.3))
    assert not dominates((.1,.1), (.1,.1))
    with pytest.raises(ValueError): dominates((None,.4), (.1,.3))
    p = AdaptiveParameters()
    assert classification_metrics([], p)['balanced_error'] is None
    assert classification_metrics([(features(), 0)], p)['false_negative_rate'] is None
    assert classification_metrics([(features(patterns=.9),1),(features(),0)],p)['balanced_error'] == 0
    with pytest.raises(ValueError): classification_metrics([(features(),2)],p)


def training_samples():
    # With fixed threshold and weights both cases are misclassified; threshold
    # movement alone cannot separate them. Weight transfer can reverse ordering.
    return [(features(patterns=.5),1)]*2+[(features(integrity=.5),0)]*2


def test_search_can_adapt_actual_weights():
    p = AdaptiveParameters(); rows = training_samples()
    r = search(p, AdaptationPolicy(), rows, rows)
    assert r['status'] == 'PROPOSAL_QUALIFIED'
    assert r['development_incumbent']['balanced_error'] == 1
    q = AdaptiveParameters(**r['proposed_parameters'])
    assert q.weights != p.weights
    assert classification_metrics(rows,q)['balanced_error'] == 0
    assert r['proposed_candidate_id'] in r['pareto_candidate_ids']
    assert r['candidate_count'] == 21
    assert r['candidate_sample_evaluations'] == 168


def test_admissible_grid_and_trust_region():
    p = AdaptiveParameters()
    assert len(candidates(p, AdaptationPolicy())) == 21
    assert candidates(p, AdaptationPolicy(max_coordinate_change=.01)) == [p]
    q = AdaptiveParameters(.1,.1,.8,.05)
    for r in candidates(q, AdaptationPolicy()):
        assert max(abs(a-b) for a,b in zip(q.coordinates,r.coordinates)) <= .10+1e-12
        assert sum(r.weights) == pytest.approx(1)


@pytest.mark.parametrize('policy,status', [
    (AdaptationPolicy(min_per_class=3),'INSUFFICIENT_DISJOINT_CLASS_COUNTS'),
    (AdaptationPolicy(max_candidates=1),'SEARCH_BUDGET_EXCEEDED'),
    (AdaptationPolicy(max_sample_evaluations=100),'SEARCH_BUDGET_EXCEEDED'),
    (AdaptationPolicy(max_coordinate_change=.01),'NO_QUALIFIED_IMPROVEMENT')])
def test_search_guard_returns_no_qualification(policy,status):
    rows = training_samples()
    assert search(AdaptiveParameters(), policy, rows, rows)['status'] == status


def test_training_guard_does_not_select_development_only_gain():
    train = [(x,1-y) for x,y in training_samples()]
    r = search(AdaptiveParameters(), AdaptationPolicy(), train, training_samples())
    assert r['status'] == 'NO_QUALIFIED_IMPROVEMENT'
    assert any(not row['train_guard_pass'] for row in r['candidates'])


def test_default_features_match_fixed_pipeline_and_review_unchanged():
    s = AdaptiveSession({'W':'TRAIN'})
    h = doc_state(('R1',A),('R2',B),origins=(origin('R1','R2'),))
    r = s.predict('W',1,h)
    assert r['fixed_consensus_certificate'] == explain_hybrid_snapshot(h)
    assert r['fixed_consensus_certificate']['decision_trace']['status'] == 'REVIEW'
    assert all(p['score']==p['fixed_score'] and p['manipulation_probability'] is None for p in r['report_predictions'])
    u = s.update([])
    assert u['reason']=='NO_NEW_RELEASED_FEEDBACK' and u['approved_state']==u['previous_state']
    assert u['monitoring']['mean_train_prequential_loss'] is None


def test_session_rejects_out_of_order_calls():
    s=AdaptiveSession({'W':'TRAIN'})
    with pytest.raises(ValueError): s.update([])
    s.predict('W',1,state())
    with pytest.raises(ValueError): s.predict('W',2,state(cutoff=31))
    s.update([])
    with pytest.raises(ValueError): s.predict('W',1,state(cutoff=31))
    with pytest.raises(ValueError): s.predict('W',2,state())


def test_monitoring_unlabeled_shift_never_commits():
    # Use distinct public scope via declared worlds in an API engineering fixture.
    s=AdaptiveSession({f'W{i}':'TRAIN' for i in range(40)},AdaptationPolicy(window_size=20))
    for i in range(40):
        h=state(report('R1', A if i<20 else {'A':10}))
        s.predict(f'W{i}',i,h)
        u=s.update([])
    assert u['monitoring']['feature_shift']['signal'] is True
    assert u['reason']=='NO_NEW_RELEASED_FEEDBACK' and s.state.revision==0


@pytest.fixture
def fixture(tmp_path):
    root=tmp_path/'fixture'; create_demo(root)
    return root


def test_demo_commits_after_prediction_and_replays(fixture,tmp_path):
    out=tmp_path/'run'; plan=fixture/'plan.json'
    r=run_adaptation(plan,out)
    assert r['record_count']==22 and r['committed_update_count']==1 and r['released_feedback_count']==8
    assert r['prediction_parameter_revisions']==[0]*9+[1,1]
    assert r['final_parameter_state']['parameters']=={'integrity_weight':.4,'pattern_weight':.35,'documentary_weight':.25,'alert_threshold':.15}
    update=read(out/'00000018.json')['payload']
    assert update['training_sample_count']==update['development_sample_count']==4
    assert update['paired_released_training_loss']['adaptive']==update['paired_released_training_loss']['fixed']==.5
    assert update['search']['development_incumbent']['balanced_error']==.5
    chosen=next(c for c in update['search']['candidates'] if c['candidate_id']==update['search']['proposed_candidate_id'])
    assert chosen['development']['balanced_error']==0
    assert all(f['prediction_tick']<f['release_minute']==9 for f in update['released_feedback'])
    assert read(out/'00000017.json')['payload']['report_predictions'][0]['alert'] is False
    assert read(out/'00000019.json')['payload']['report_predictions'][0]['alert'] is True
    assert read(out/'00000019.json')['payload']['first_prediction_report_ids']==[]
    assert read(out/'00000022.json')['payload']['reason']=='EVALUATION_CONFIGURATION_LOCKED'
    assert verify_adaptation(plan,out,expected_head=r['head_sha256'])['verification_status']=='AUTHORIZED_FEEDBACK_REPLAY_MATCH'
    previous=None
    for p in sorted(out.iterdir()):
        item=read(p)
        assert item['previous_record_sha256']==previous
        assert item['record_sha256']==digest({k:v for k,v in item.items() if k!='record_sha256'})
        previous=item['record_sha256']
    with pytest.raises(FileExistsError): run_adaptation(plan,out)


def test_prediction_committed_before_opening_release(fixture,tmp_path,monkeypatch):
    from hci_dec.hybrid import adaptation_runner as ar
    original=ar._release
    out=tmp_path/'run'; seen=[]
    def check(base,file):
        if file is not None:
            assert (out/'00000017.json').exists()
            assert not (out/'00000018.json').exists()
            seen.append(file)
        return original(base,file)
    monkeypatch.setattr(ar,'_release',check)
    run_adaptation(fixture/'plan.json',out)
    assert seen==['release-0009.json']


@pytest.mark.parametrize('bad', ['future','past','wrong_hash','partition','evaluation','unknown_report',
    'extra_hidden_field','duplicate_label','duplicate_release_id','bad_label','bad_envelope'])
def test_invalid_releases_fail_closed(fixture,tmp_path,bad):
    path=fixture/'release-0009.json'; f=read(path); labels=f['labels']; r=labels[0]
    if bad=='future': r['release_minute']=10
    elif bad=='past': r['release_minute']=8
    elif bad=='wrong_hash': r['report_sha256']='0'*64
    elif bad=='partition': r['partition']='DEVELOPMENT'
    elif bad=='evaluation': r['partition']='EVALUATION'; r['world_id']='evaluation-fixture'
    elif bad=='unknown_report': r['report_id']='UNKNOWN'
    elif bad=='extra_hidden_field': r['true_origin_group']='HIDDEN'
    elif bad=='duplicate_label': labels.append({**r,'release_id':'NEW-ID'})
    elif bad=='duplicate_release_id': labels[1]['release_id']=r['release_id']
    elif bad=='bad_label': r['label']='UNKNOWN'
    else: f['release_version']='wrong'
    write(path,f)
    out=tmp_path/'run'
    with pytest.raises(ValueError): run_adaptation(fixture/'plan.json',out)
    assert (out/'00000017.json').exists() and not (out/'00000018.json').exists()
    with pytest.raises(ValueError): verify_adaptation(fixture/'plan.json',out)


@pytest.mark.parametrize('bad',['duplicate_world_path','duplicate_world_content','duplicate_id','late_training',
    'future_evaluation_release','repeated_tick','repeated_cutoff','extra_policy','release_reuse','rollback_with_release'])
def test_plan_guards(fixture,tmp_path,bad):
    path=fixture/'plan.json'; p=read(path)
    if bad=='duplicate_world_path': p['worlds'][1]['public_dir']=p['worlds'][0]['public_dir']
    elif bad=='duplicate_world_content':
        src=fixture/p['worlds'][0]['public_dir']; dst=fixture/'copy'/'public'; shutil.copytree(src,dst)
        # Whitespace-only reformatting cannot evade the canonical world identity check.
        (dst/'contest.json').write_text(json.dumps(read(dst/'contest.json'),indent=3))
        p['worlds'][1]['public_dir']='copy/public'
    elif bad=='duplicate_id': p['worlds'][1]['world_id']=p['worlds'][0]['world_id']
    elif bad=='late_training': p['steps'].append({**p['steps'][9],'tick':12,'cutoff_minute':13})
    elif bad=='future_evaluation_release': p['steps'][-1]['release_file']='unknown.json'
    elif bad=='repeated_tick': p['steps'][1]['tick']=1
    elif bad=='repeated_cutoff': p['steps'][8]['cutoff_minute']=10
    elif bad=='extra_policy': p['policy']['minimum_lower_probability']=.01
    elif bad=='release_reuse': p['steps'][9]['release_file']='release-0009.json'
    else: p['steps'][8]['rollback_revision']=0
    write(path,p)
    out=tmp_path/'run'
    with pytest.raises(ValueError): run_adaptation(path,out)
    assert not out.exists()


@pytest.mark.parametrize('tamper',['rehash','missing','extra','head','release','plan'])
def test_replay_detects_tampering(fixture,tmp_path,tamper):
    plan=fixture/'plan.json'; out=tmp_path/'run'; r=run_adaptation(plan,out); head=r['head_sha256']
    if tamper=='rehash':
        p=out/'00000018.json'; obj=read(p); obj['payload']['reason']='INVENTED'; obj['payload']['update_sha256']=digest({k:v for k,v in obj['payload'].items() if k!='update_sha256'}); obj['record_sha256']=digest({k:v for k,v in obj.items() if k!='record_sha256'}); write(p,obj)
    elif tamper=='missing': (out/'00000022.json').unlink()
    elif tamper=='extra': write(out/'extra.json',{})
    elif tamper=='head': head='0'*64
    elif tamper=='release':
        p=fixture/'release-0009.json'; obj=read(p); obj['labels'][0]['label']='NOT_MANIPULATED'; write(p,obj)
    else:
        obj=read(plan); obj['policy']['loss_trigger']=.1; write(plan,obj)
    with pytest.raises(ValueError): verify_adaptation(plan,out,expected_head=head)


@pytest.mark.parametrize('target,expected,revision', [(0,'ROLLED_BACK',2),(99,'RETAINED',1),(1,'RETAINED',1)])
def test_explicit_rollback(fixture,tmp_path,target,expected,revision):
    plan=fixture/'plan.json'; p=read(plan); p['steps'][9]['rollback_revision']=target; write(plan,p)
    out=tmp_path/'run'; s=run_adaptation(plan,out)
    r=read(out/'00000020.json')['payload']
    assert r['update_status']==expected and r['approved_state']['revision']==revision
    assert read(out/'00000019.json')['payload']['parameter_state']['revision']==1
    assert read(out/'00000021.json')['payload']['parameter_state']['revision']==revision
    if target==0:
        assert r['approved_state']['parameters']==r['rollback_source_state']['parameters']
        assert r['approved_state']['state_sha256']!=r['rollback_source_state']['state_sha256']
        assert s['rollback_count']==1
    assert verify_adaptation(plan,out)['verification_status']=='AUTHORIZED_FEEDBACK_REPLAY_MATCH'


def test_no_feedback_and_frozen_evaluation(fixture,tmp_path):
    p=read(fixture/'plan.json')
    p['steps']=[{**p['steps'][-1],'tick':0,'cutoff_minute':0},{**p['steps'][-1],'tick':1,'cutoff_minute':10}]
    write(fixture/'plan.json',p)
    out=tmp_path/'run'; r=run_adaptation(fixture/'plan.json',out)
    assert r['prediction_parameter_revisions']==[0,0]
    assert r['committed_update_count']==0 and r['released_feedback_count']==0
    assert r['decision_statuses']==['ABSTAIN','ABSTAIN']
    assert all(reason=='EVALUATION_CONFIGURATION_LOCKED' for reason in r['update_reasons'])


def test_cli_round_trip(tmp_path):
    root=tmp_path/'demo'; out=tmp_path/'history'
    def cli(*args):
        return json.loads(subprocess.run([sys.executable,'-m','hci_dec.cli',*args],check=True,capture_output=True,text=True).stdout)
    assert cli('hybrid-adaptation-demo','--out',str(root))['world_count']==3
    s=cli('hybrid-adaptation-run','--plan',str(root/'plan.json'),'--out',str(out))
    assert cli('hybrid-adaptation-verify','--plan',str(root/'plan.json'),'--run',str(out),'--expected-head',s['head_sha256'])['external_head_checked'] is True


@pytest.mark.parametrize('policy,reason', [({'max_candidates':1},'SEARCH_BUDGET_EXCEEDED'),
    ({'min_per_class':3},'INSUFFICIENT_DISJOINT_CLASS_COUNTS'),
    ({'max_coordinate_change':.01},'NO_QUALIFIED_IMPROVEMENT'),
    ({'loss_trigger':.75},'NO_UPDATE_TRIGGER')])
def test_rejected_proposal_retains_actual_state(fixture,tmp_path,policy,reason):
    plan=fixture/'plan.json'; p=read(plan); p['policy']=policy; write(plan,p)
    out=tmp_path/'run'; summary=run_adaptation(plan,out)
    u=read(out/'00000018.json')['payload']
    assert summary['committed_update_count']==0 and summary['final_parameter_state']['revision']==0
    assert u['update_status']=='RETAINED' and u['reason']==reason
    assert u['previous_state']==u['approved_state'] and u['effective_after_tick'] is None
    assert len(u['released_feedback'])==8
    assert verify_adaptation(plan,out)['verification_status']=='AUTHORIZED_FEEDBACK_REPLAY_MATCH'


def test_repeated_feedback_and_invalid_batch_cannot_change_state():
    s=AdaptiveSession({'W':'TRAIN'})
    h=state(report('R1'),cutoff=30,event_ids=('EV1',))
    r=s.predict('W',1,h)['report_predictions'][0]
    release={'world_id':'W','report_id':'R1','partition':'TRAIN','label':'NOT_MANIPULATED',
             'release_minute':1,'release_id':'REL-1','report_sha256':r['report_sha256']}
    with pytest.raises(ValueError): s.update([release,{**release,'release_id':'BAD'}])
    assert s.update([release])['training_sample_count']==1
    s.predict('W',2,state(report('R1'),cutoff=31,event_ids=('EV1',)))
    with pytest.raises(ValueError): s.update([{**release,'release_minute':2,'release_id':'REL-2'}])
    u=s.update([])
    assert u['training_sample_count']==1 and u['released_feedback']==[]
    assert s.state.revision==0
