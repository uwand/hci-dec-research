from copy import deepcopy
from pathlib import Path
import pytest
from hci_dec.experiment import repeated_adaptation as a, enriched_model_risk as risk
from hci_dec.experiment.artifacts import digest, parse
from hci_dec.experiment import enriched_qualification as eq

CONFIG=Path(__file__).resolve().parents[1]/'configs'/'step5_5_adaptive_trajectories.json'

@pytest.fixture(scope='module')
def design():
    return a.compute_plan(CONFIG)

@pytest.fixture
def policy():
    return parse(CONFIG.read_bytes())

@pytest.fixture
def model():
    x=[[0.0]*16,[1.0]*16,[0.2]*16,[0.8]*16]
    pre=risk.preprocessor(x,'ENRICHED_FUSION')
    return {'revision':0,'alert_threshold':0.5,'model':{'method':'ENRICHED_FUSION','preprocessor':pre,'coefficients':[0.0]*36,'ridge':0.1,'positive_weight':1.0,'calibrator':{'mean':0.,'scale':1.,'intercept':0.,'slope':1.}}}


def test_allocation_unique(design):
    plan,d,*_=design; ts=d['trajectories']; assert len(ts)==16
    worlds=[w for t in ts for b in t['batches'] for w in b['worlds']]; assert len(worlds)==288
    assert len({w['world_id'] for w in worlds})==288
    seeds=[s for w in worlds for s in [w['seed'],*w['station_seeds']]]; assert len(set(seeds))==len(seeds)
    assert plan['design_sha256']==digest(d)

@pytest.mark.parametrize('pattern',['NO_DRIFT','ABRUPT','GRADUAL','RECURRENT'])
def test_schedule(pattern,design,policy):
    _,d,*_=design; ts=[t for t in d['trajectories'] if t['pattern']==pattern]; assert len(ts)==4
    for t in ts:
        bs=t['batches']; assert [b['level'] for b in bs]==policy['levels'][pattern]
        assert [b['phase'] for b in bs]==['pre_shift']*2+['post_shift']*4
        assert all(x['predict_tick']<x['release_tick']<y['predict_tick'] for x,y in zip(bs,bs[1:]))
        assert all([w['role'] for w in b['worlds']]==policy['roles'] for b in bs)

@pytest.mark.parametrize('level',[0,1,2,3])
def test_drift_only_two_rates(level,design,policy):
    _,_,base,_=design; rep=a.representation(base,policy,level); orig=base['representation']['rates_percent']['MIXED']; now=rep['rates_percent']['MIXED']; assert now['intentional_report_error']==3+5*level and now['coordinated_station']==5+8*level
    assert all(now[k]==v for k,v in orig.items() if k not in ('intentional_report_error','coordinated_station'))
    assert sum(rep['profiles']['MIXED'])==10


def test_initial_prediction_no_mutation(model):
    before=deepcopy(model); pred=a.predict(model,[{'values':[0.]*16}]); assert pred==[{'score':0.,'probability':.5,'alert':True}]; assert model==before


def test_loss_and_empty_class():
    z=a.metrics([0,0],[{'probability':.2,'alert':False},{'probability':.4,'alert':False}]); assert z['brier']==.1 and z['missed'] is None


def test_nullable_features():
    ref=a.feature_summary([{'values':[None]*16}]); assert ref['means']==[None]*16 and ref['missing']==[1.]*16

@pytest.mark.parametrize('shift,loss,expected',[(0.09,0.02,False),(0.1,0.,True),(0.,0.03,True)])
def test_drift_boundary(shift,loss,expected,policy):
    ref={'means':[0.],'missing':[0.]}; now={'means':[shift],'missing':[0.]}; assert a.monitor(ref,now,0.,loss,policy)['triggered']==expected


def test_guard_no_change(model,policy):
    rows=[{'values':[0.]*16,'label':0},{'values':[1.]*16,'label':1}]; check=a.guard(model,model,rows,policy); assert not check['accepted'] and not check['checks']['brier_gain']


def test_guard_single_class(model,policy):
    rows=[{'values':[0.]*16,'label':0}]; assert not a.guard(model,model,rows,policy)['checks']['both_classes']


def test_candidate_preserves_contract(model,policy):
    rows=[{'values':[i]*16,'label':i} for i in (0,1)]*5; old=deepcopy(model); new=a.fit_candidate(model,rows,rows,policy); assert model==old
    assert new['model']['preprocessor']==model['model']['preprocessor'] and new['alert_threshold']==model['alert_threshold']


def test_candidate_one_class_rejected(model,policy):
    rows=[{'values':[0.]*16,'label':0}];
    with pytest.raises(ValueError,match='Both classes'): a.fit_candidate(model,rows,rows,policy)

@pytest.fixture
def feedback_case(tmp_path):
    rows=[{'world_id':'W','station_id':'S','report_id':'R','role':'TRAIN_FEEDBACK','values':[0.]*16}]; batch={'predict_tick':1100,'release_tick':1101,'worlds':[{'world_id':'W','role':'TRAIN_FEEDBACK'}]}; secret={'W':{'stations':[{'station_id':'S','reports':[{'id':'R','intentional':True}]}]}}; c={'rows':rows,'predict_tick':1100}; path=tmp_path/'p.json'; eq.write(path,c); return path,digest(c),rows,batch,secret


def test_feedback_bound(feedback_case):
    path,h,rows,b,secret=feedback_case; f=a.release(*feedback_case); assert f==[{'feature_sha256':digest(rows[0]),'label':1,'role':'TRAIN_FEEDBACK','commit_sha256':h,'release_tick':1101}]

@pytest.mark.parametrize('fault',['early','digest','row','role','incomplete'])
def test_feedback_rejects(feedback_case,fault):
    path,h,rows,b,secret=feedback_case
    if fault=='early': b['release_tick']=1100
    if fault=='digest': h='0'*64
    if fault=='row': rows[0]['values'][0]=1
    if fault=='role': b['worlds'][0]['role']='GUARD_FEEDBACK'
    if fault=='incomplete': secret['W']['stations'][0]['reports'].append({'id':'R2','intentional':False})
    with pytest.raises(ValueError): a.release(path,h,rows,b,secret)


def test_plan_and_wrong_hash(tmp_path):
    out=tmp_path/'plan'; v=a.plan(CONFIG,out); assert v['scientific_qualification'] is False
    assert a.route(CONFIG,out,v['plan_sha256'])[0]['initial_fit_sha256']==a.FIT_SHA
    with pytest.raises(ValueError): a.route(CONFIG,out,'0'*64)


def test_audit_bad_digest(tmp_path,design):
    path=tmp_path/'bad.zip'; path.write_bytes(b'not archive')
    with pytest.raises(ValueError,match='archive digest'): a.initial(path,*design[2:])
