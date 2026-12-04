"""Qualification contracts; never assert that HCI-DEC wins."""
from copy import deepcopy
from pathlib import Path
import math
import numpy as np
import pytest
from hci_dec.experiment import qualification as q, qualification_models as m, risk_models as r
from hci_dec.experiment.artifacts import digest, canonical_bytes

CFG=Path(__file__).resolve().parents[1]/'configs/step5_1_risk_qualification.json'

@pytest.fixture(scope='module')
def plan(tmp_path_factory):
    root=tmp_path_factory.mktemp('qualification')/'plan'; summary=q.build_plan(CFG,root)
    return root,summary['plan_sha256']


def test_plan_disjoint(plan):
    root,h=plan; meta,designs=q.read_plan(CFG,root,h)
    assert len(meta['historical_design_sha256'])==3
    seen=set()
    for design in designs.values():
        seeds={a['seed'] for a in design['allocation']}; assert not seeds & seen; seen |= seeds
    assert len([a for a in designs['fit']['allocation'] if a['partition']=='TRAIN'])==36
    assert len([a for a in designs['qualification']['allocation'] if a['partition']=='DEVELOPMENT'])==72
    assert len([a for a in designs['pilot']['allocation'] if a['partition']=='DEVELOPMENT'])==180
    assert not meta['held_out_generation_allowed'] and not meta['logical_roles']['PRECISION_PILOT']['generation_allowed']

@pytest.mark.parametrize('role',['EVALUATION','ROBUSTNESS','PRECISION_PILOT','UNKNOWN'])
def test_forbidden_role(plan,role,tmp_path):
    root,h=plan; out=tmp_path/'forbidden'
    with pytest.raises(ValueError,match='Role not authorized'): q.prepare_data(CFG,root,h,role,out)
    assert not out.exists()


def test_plan_wrong_digest(plan):
    with pytest.raises(ValueError,match='digest mismatch'): q.read_plan(CFG,plan[0],'0'*64)


def test_policy_budget_immutable(tmp_path):
    import json
    obj=json.loads(CFG.read_text()); obj['fit_replicates_per_regime']+=1
    cfg=tmp_path/CFG.name; cfg.write_bytes(canonical_bytes(obj))
    with pytest.raises(ValueError,match='frozen budget'): q.compute_plan(cfg)


def test_qualification_cannot_be_fit(plan):
    with pytest.raises(ValueError,match='cannot enter fitting'): q.load_population(CFG,*plan,'QUALIFICATION','missing','0'*64)

@pytest.mark.parametrize('method,n',[('LOGISTIC',8),('SVM',8),('HCI-DEC',11),('PAIRWISE',14),('QUADRATIC',18),('NO_INTERACTIONS',8),('NO_INTEGRITY',11),('NO_PATTERN',11),('NO_FUZZY',11)])
def test_expansion(method,n):
    names,v=m.expanded([.2,None,.3,.4],[.1,.5,.6,.7],method)
    assert len(names)==len(v)==n and len(set(names))==n and all(math.isfinite(x) for x in v)

@pytest.mark.parametrize('method', ['NO_INTEGRITY','NO_PATTERN','NO_FUZZY'])
def test_ablations_remove_information(method):
    a=[.2,.3,.4,.5]; b=a.copy()
    for j in m.ABLATIONS[method]: b[j]=None
    pre=m.fit_pre([a,b,[.1,.2,.3,.4]],method)
    assert np.array_equal(m.matrix([a],pre),m.matrix([b],pre))
    for j in m.ABLATIONS[method]: assert pre['medians'][j]==0


def test_reference_expansion_matches_phase4():
    v=[.2,None,.3,.4]; med=[.1,.2,.3,.4]
    assert m.expanded(v,med,'HCI-DEC')[1]==pytest.approx(r.expanded(v,med,'HCI-DEC'))

@pytest.mark.parametrize('method',m.SUPERVISED)
def test_optimizer_and_rank_replay(method):
    vectors=[[0,0,None,.2],[0,.1,.2,.3],[1,.2,.3,.5],[1,.5,None,.9]]; y=[0,0,1,1]
    pre=m.fit_pre(vectors,method); x=m.matrix(vectors,pre)
    fit=m.fit(x,y,pre,.1,1.0)
    assert fit==m.fit(x,y,pre,.1,1.0)
    ranks=m.ranks(method,vectors,fit); assert all(math.isfinite(s) for s in ranks)
    assert ranks==m.ranks(method,vectors,fit)


def test_grid_guard():
    with pytest.raises(ValueError,match='frozen search grid'): m.fit(np.ones((2,1)),[0,1],{'method':'LOGISTIC'},.001,1.)

@pytest.mark.parametrize('y,s,result',[([0,1],[0,1],1.),([0,1],[1,0],0.),([0,1],[1,1],.5),([0,0],[1,0],None),([1,1],[1,0],None),([0,1],[None,1],None)])
def test_auc(y,s,result): assert m.auc(y,s)==result


def fixture_pop():
    return {'vectors':[[0,.2,None,.2],[.1,.2,.3,.2],[0,.1,.5,.6],[.2,.1,.3,.4]]*4,
            'labels':[0,1,0,1]*4,'regimes':['S1']*8+['S2']*8,'worlds':['w'+str(i//2) for i in range(16)]}


def test_ap_regime_weighting_and_class_empty():
    pop=fixture_pop(); scores=pop['labels']; assert m.ap_contrast_input(pop,scores)['equal_regime_ap']==1
    pop['labels'][:8]=[0]*8
    assert m.ap_contrast_input(pop,scores)=={'by_regime':{'S1':None,'S2':1.},'equal_regime_ap':None}


def test_feature_audit_availability():
    result=m.feature_audit(fixture_pop())['all']['features']['cross_component_disagreement']
    assert result['0']['missing']==4 and result['1']['missing']==0


def test_selection_budget_and_no_qualification(monkeypatch):
    calls=[]
    def load(*args):
        role=args[3]; calls.append(role); return fixture_pop(),{'role':role}
    monkeypatch.setattr(q,'load_population',load)
    s=q.select('cfg','plan','1'*64,'train','2'*64,'dev','3'*64)['body']
    assert calls==['TRAIN','DEVELOPMENT'] and s['fit_attempts']==36
    assert s['selected_fusion'] in m.FUSIONS and s['strongest_individual'] in r.INDIVIDUAL
    assert all(len(s['models'][method]['search'])==4 for method in (*m.SUPERVISED,*m.ABLATIONS))


def test_calibration_only_uses_calibration(monkeypatch):
    monkeypatch.setattr(q,'load_population',lambda *args:(fixture_pop(),{'role':args[3]}))
    s=q.select('cfg','plan','1'*64,'train','2'*64,'dev','3'*64)
    seen=[]
    def load(*args): seen.append(args[3]); return fixture_pop(),{'role':args[3]}
    monkeypatch.setattr(q,'load_population',load); monkeypatch.setattr(q,'read_artifact',lambda *a:s)
    result=q.calibrate('cfg','plan','1'*64,'sel','2'*64,'cal','3'*64)['body']
    assert seen==['CALIBRATION'] and set(result['mappings'])=={'LOGISTIC','SVM',s['body']['selected_fusion']}


def limits():
    import json
    value=json.loads(CFG.read_text())['qualification_limits']; value.update(min_worlds=4,min_positive=2,min_negative=2,bootstrap_draws=100)
    return value

@pytest.mark.parametrize('prob,status',[(.5,'PASS'),(.99,'NOT_QUALIFIED'),(.01,'NOT_QUALIFIED')])
def test_calibration_bounds(prob,status):
    pop=fixture_pop(); result=m.calibration_check(pop,[prob]*16,{'S1':.5,'S2':.5},limits(),{'S1':['w'+str(i) for i in range(4)],'S2':['w'+str(i) for i in range(4,8)]})
    assert result['status']==status


def test_calibration_insufficient():
    pop=fixture_pop(); lim=limits(); lim['min_positive']=100
    result=m.calibration_check(pop,[.5]*16,{'S1':.5,'S2':.5},lim,{'S1':['w'+str(i) for i in range(4)],'S2':['w'+str(i) for i in range(4,8)]})
    assert result['status']=='NOT_QUALIFIED' and result['by_regime']['S1']['bounds'] is None


def test_release_before_commit_rejected(monkeypatch):
    monkeypatch.setattr(q.l,'compute_release',lambda *a:pytest.fail('Restricted access'))
    with pytest.raises(ValueError,match='frozen tick'): q.score(*(['missing']*12),1000)


def test_commit_mismatch_precedes_release(monkeypatch):
    monkeypatch.setattr(q,'read_artifact',lambda *a:{'a':1}); monkeypatch.setattr(q,'commit',lambda *a:{'a':2})
    monkeypatch.setattr(q.l,'compute_release',lambda *a:pytest.fail('Restricted access'))
    with pytest.raises(ValueError,match='public replay'): q.score(*(['missing']*12),1001)


def test_artifact_wrong_hash(tmp_path):
    out=tmp_path/'x'; v=q.envelope('commit','1'*64,{'predictions':[]}); q.write_artifact(out,'commit',v,())
    with pytest.raises(ValueError,match='digest mismatch'): q.read_artifact(out,'commit','0'*64,'1'*64)


def test_rehashed_authorization_rejected(tmp_path):
    out=tmp_path/'x'; out.mkdir(); v=q.envelope('commit','1'*64,{'predictions':[]}); v['held_out_generation_allowed']=True
    (out/'commit.json').write_bytes(canonical_bytes(v))
    with pytest.raises(ValueError,match='scope/producer'): q.read_artifact(out,'commit',digest(v),'1'*64)


def test_rehashed_body_rejected_by_replay(tmp_path):
    out=tmp_path/'x'; a=q.envelope('commit','1'*64,{'predictions':[]}); b=deepcopy(a); b['body']['predictions']=[{'forged':True}]
    q.write_artifact(out,'commit',b,())
    with pytest.raises(ValueError,match='differs from replay'): q.verify_artifact('commit',digest(b),out,a,'1'*64)
