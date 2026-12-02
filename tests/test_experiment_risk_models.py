"""Step 4.3: numerical, temporal, role and deterministic replay contracts."""
from copy import deepcopy
from pathlib import Path
import json
import math
import shutil
import subprocess
import sys

import numpy as np
import pytest

from hci_dec.experiment import risk_models as r, risk_training as t, artifacts as a, protocol as p
from test_experiment_supervised_data import design, bundles


@pytest.mark.parametrize('y,s,expected', [([1,0,1],[.9,.8,.7],5/6),([1,0],[.5,.5],.5),([0,0],[.1,.2],None),([1,1],[0,1],1),([],[],None),([1,0],[None,1],None),([0,1,1,0],[.1,.9,.9,.1],1)])
def test_average_precision(y,s,expected):
    result=r.average_precision(y,s)
    assert result is None if expected is None else result==pytest.approx(expected,abs=1e-12)


@pytest.mark.parametrize('values', [[0,0,0], [0,0,0,0,0], [True,0,0,0], [-.1,0,0,0],[0,0,float('nan'),0],[0,0,0,1.1],{'label':1},[0,0,'0',0]])
def test_invalid_predictors(values):
    with pytest.raises(ValueError): r.vector(values)


@pytest.mark.parametrize('method,values,expected', [('INTEGRITY',[None,0,0,0],None),('INTEGRITY',[.1,0,0,0],1),('INTEGRITY',[0,0,0,0],0),('PATTERN',[0,None,None,0],None),('PATTERN',[0,None,.6,0],.6),('PATTERN',[0,.2,.6,0],.4),('FUZZY',[0,0,0,None],None),('FUZZY',[0,0,0,.2],.2)])
def test_individual_scores(method,values,expected):
    assert r.score(method,values)==expected


X=[(0.,0.,0.,.1),(0.,0.,None,.3),(.8,.5,.7,.9),(.7,.2,.6,.8)]
Y=[0,0,1,1]


@pytest.mark.parametrize('method',r.SUPERVISED)
@pytest.mark.parametrize('ridge,weight',r.GRID)
def test_fit_and_determinism(method,ridge,weight):
    m=r.fit_candidate(X,Y,method,ridge,weight)
    assert m==r.fit_candidate(X,Y,method,ridge,weight)
    scores=r.scores(method,X,m)
    assert scores==[r.score(method,x,m) for x in X]
    assert min(scores[2:])>max(scores[:2])
    assert len(m['coefficients'])==(12 if method=='HCI-DEC' else 9)
    assert r.average_precision(Y,scores)==1


def test_train_missingness_and_interactions():
    pre=r.fit_preprocessor([(0,None,None,.2),(1,None,.8,.6)],'HCI-DEC')
    assert pre['medians']==[.5,.5,.8,.4]
    assert pre['observed_train_counts']==[2,0,1,2]
    a=r.expanded((0,None,0,.2),pre['medians'],'HCI-DEC')
    b=r.expanded((0,.5,0,.2),pre['medians'],'HCI-DEC')
    assert a[:4]==b[:4] and a[5]==1 and b[5]==0
    assert a[8:]==[0,0,.05]
    assert all(s>0 for s in pre['scale'])


def test_single_class_fit_rejected():
    with pytest.raises(ValueError,match='both classes'): r.fit_candidate(X,[0]*4,'LOGISTIC',.1,1.)


def test_threshold_tie_conservative():
    assert r.operating_point([1,0],[.1,.1])['threshold'] is None
    pt=r.operating_point([1,0,1,0],[.9,.8,.7,.6])
    assert pt['threshold']==.9 and pt['balanced_error']==.25


def test_metrics_missing_and_single_class():
    m=r.metrics([0,0],[.9,.1],{'threshold':.5})
    assert m['pr_auc_ap'] is None and m['recall'] is None and m['false_positive_rate']==.5
    m=r.metrics([0,1],[None,.8],{'threshold':.5})
    assert m['missing_scores']==1 and m['recall'] is None and m['false_positive_rate'] is None
    assert m['tn']==0


@pytest.mark.parametrize('ranks,labels', [([-2,-1,1,2],[0,0,1,1]),([2,1,-1,-2],[0,0,1,1]),([0,0,0,0],[0,0,1,1])])
def test_calibration_monotonic(ranks,labels):
    cal=r.fit_calibrator(ranks,labels)
    probs=[r.calibrated_probability(s,cal) for s in sorted(ranks)]
    assert probs==sorted(probs) and all(0<=p<=1 for p in probs)
    if ranks[0]>=ranks[-1]: assert cal['slope']==0


def test_calibration_diagnostics():
    m=r.calibration_metrics([0,1],[.25,.75]); assert m['brier']==.0625 and m['log_loss']==pytest.approx(-math.log(.75))
    assert sum(b['count'] for b in m['reliability_bins'])==2
    assert m['ece_10_bins']==.25
    assert r.calibration_metrics([],[])['brier'] is None
    with pytest.raises(ValueError,match='both classes'): r.fit_calibrator([0,1],[0,0])


@pytest.fixture(scope='module')
def inputs(design):
    # Explicit constructed development data for role/replay tests. No empirical claim.
    root,lock,h=design
    design_obj=p.load_frozen(lock,h)
    paths={}
    for part in p.OPEN_PARTITIONS:
        rows=[]
        worlds=[w for w in design_obj['allocation'] if w['partition']==part]
        for w in worlds:
            for i,(x,y) in enumerate(zip(X,Y)):
                rows.append({'design_sha256':h,'world_id':w['world_id'],'report_id':f'R-{i:06d}','station_id':'ST-0001','contest_id':'DEMO-PRESIDENTIAL','partition':part,'cutoff_minute':1000,'report_sha256':'a'*64,'snapshot_sha256':'b'*64,'values':dict(zip(a.FEATURE_IDS,x)),'label':y,'release_minute':1001,'release_sha256':'c'*64})
        rows.sort(key=a.identity)
        m,data=a.make_manifest('DATASET',h,part,1000,rows,feature_manifest_sha256='d'*64,label_manifest_sha256='e'*64,feature_ids=list(a.FEATURE_IDS),as_of_minute=1001,missing_counts=a.missing_counts(rows),class_counts=a.class_counts(rows))
        path=root/f'risk-{part}'
        out=a.write_bundle(path,m,data)
        paths[part]=(path,out['manifest_sha256'])
    return root,lock,h,paths


@pytest.fixture(scope='module')
def fitted(inputs):
    root,lock,h,paths=inputs
    sel=root/'risk-selection'; mod=root/'risk-calibrated'
    s=t.build_selection(lock,h,*paths['TRAIN'],*paths['DEVELOPMENT'],1001,sel)
    sh=s['artifact_sha256']
    c=t.build_calibration(lock,h,sel,sh,*paths['CALIBRATION'],1001,mod)
    return sel,sh,mod,c['artifact_sha256']


def test_selection_replay(inputs,fitted):
    _,lock,h,paths=inputs; sel,sh,_,_=fitted
    assert t.verify_selection(lock,h,*paths['TRAIN'],*paths['DEVELOPMENT'],1001,sel,sh)['verification_status']=='RISK_SELECTION_REPLAY_MATCH'
    m=json.loads((sel/'selection.json').read_bytes())
    assert set(m['sources'])=={'TRAIN','DEVELOPMENT'}
    assert all(len(m['models'][k]['candidate_search'])==4 for k in r.SUPERVISED)
    assert m['strongest_individual'] in r.INDIVIDUAL
    for k in r.SUPERVISED:
        assert m['models'][k]['fitted_model']['preprocessor']==r.fit_preprocessor(X*9,k)


def test_calibration_replay(inputs,fitted):
    _,lock,h,paths=inputs; sel,sh,mod,mh=fitted
    before=(sel/'selection.json').read_bytes()
    assert t.verify_calibration(lock,h,sel,sh,*paths['CALIBRATION'],1001,mod,mh)['verification_status']=='RISK_CALIBRATION_REPLAY_MATCH'
    assert before==(sel/'selection.json').read_bytes()


def test_predict_numeric_only(fitted):
    sel,sh,mod,mh=fitted
    out=t.predict_risk(sel,sh,mod,mh,[0,0,None,.3])
    assert set(out['predictions'])==set(r.METHODS)
    for k in r.SUPERVISED: assert 0<=out['predictions'][k]['manipulation_probability']<=1
    for k in ('INTEGRITY','PATTERN','FUZZY'): assert out['predictions'][k]['manipulation_probability'] is None


@pytest.mark.parametrize('role', ['TRAIN','DEVELOPMENT'])
def test_selection_role_swap(inputs,role):
    _,lock,h,paths=inputs
    args=[paths['TRAIN'],paths['DEVELOPMENT']]
    args[0 if role=='TRAIN' else 1]=paths['CALIBRATION']
    with pytest.raises(ValueError,match='partition'): t.compute_selection(lock,h,*args[0],*args[1],1001)


def test_calibration_role_swap(inputs,fitted):
    _,lock,h,paths=inputs; sel,sh,_,_=fitted
    with pytest.raises(ValueError,match='partition'): t.compute_calibration(lock,h,sel,sh,*paths['TRAIN'],1001)


def test_pre_release_refused(inputs):
    _,lock,h,paths=inputs
    with pytest.raises(ValueError,match='not yet available'): t.compute_selection(lock,h,*paths['TRAIN'],*paths['DEVELOPMENT'],1000)


def test_no_calibration_access_during_selection(inputs,monkeypatch):
    _,lock,h,paths=inputs; old=Path.read_bytes
    def read(path):
        assert not path.is_relative_to(paths['CALIBRATION'][0])
        return old(path)
    monkeypatch.setattr(Path,'read_bytes',read)
    t.compute_selection(lock,h,*paths['TRAIN'],*paths['DEVELOPMENT'],1001)


def test_no_train_dev_access_during_calibration(inputs,fitted,monkeypatch):
    _,lock,h,paths=inputs; sel,sh,_,_=fitted; old=Path.read_bytes
    def read(path):
        assert all(not path.is_relative_to(paths[k][0]) for k in ('TRAIN','DEVELOPMENT'))
        return old(path)
    monkeypatch.setattr(Path,'read_bytes',read)
    t.compute_calibration(lock,h,sel,sh,*paths['CALIBRATION'],1001)


def test_falsified_selection_replay(inputs,fitted,tmp_path):
    _,lock,h,paths=inputs; sel,sh,_,_=fitted
    dest=tmp_path/'selection'; shutil.copytree(sel,dest)
    m=json.loads((dest/'selection.json').read_bytes()); m['models']['LOGISTIC']['fitted_model']['coefficients'][0]+=1
    (dest/'selection.json').write_bytes(a.canonical_bytes(m))
    with pytest.raises(ValueError,match='digest mismatch'): t.verify_selection(lock,h,*paths['TRAIN'],*paths['DEVELOPMENT'],1001,dest,sh)
    with pytest.raises(ValueError,match='deterministic replay'): t.verify_selection(lock,h,*paths['TRAIN'],*paths['DEVELOPMENT'],1001,dest,a.digest(m))


def test_falsified_calibration_replay(inputs,fitted,tmp_path):
    _,lock,h,paths=inputs; sel,sh,mod,mh=fitted
    dest=tmp_path/'cal'; shutil.copytree(mod,dest)
    m=json.loads((dest/'calibration.json').read_bytes()); m['mappings']['HCI-DEC']['mapping']['intercept']+=1
    (dest/'calibration.json').write_bytes(a.canonical_bytes(m))
    with pytest.raises(ValueError,match='deterministic replay'): t.verify_calibration(lock,h,sel,sh,*paths['CALIBRATION'],1001,dest,a.digest(m))


def test_calibration_binding(fitted,tmp_path):
    sel,sh,mod,mh=fitted; dest=tmp_path/'cal'; shutil.copytree(mod,dest)
    m=json.loads((dest/'calibration.json').read_bytes()); m['selection_sha256']='a'*64
    (dest/'calibration.json').write_bytes(a.canonical_bytes(m))
    with pytest.raises(ValueError,match='bind to selection'): t.predict_risk(sel,sh,dest,a.digest(m),X[0])


def test_no_overwrite(inputs,fitted):
    _,lock,h,paths=inputs; sel,sh,_,_=fitted
    with pytest.raises(ValueError,match='fresh bundle'): t.build_selection(lock,h,*paths['TRAIN'],*paths['DEVELOPMENT'],1001,sel)


def test_no_output_on_failed_selection(inputs,tmp_path):
    _,lock,h,paths=inputs; out=tmp_path/'fail'
    with pytest.raises(ValueError): t.build_selection(lock,h,*paths['CALIBRATION'],*paths['DEVELOPMENT'],1001,out)
    assert not out.exists()


def test_cli_prediction(fitted):
    sel,sh,mod,mh=fitted
    result=subprocess.run([sys.executable,'-m','hci_dec.cli','experiment-risk-predict','--selection',str(sel),'--expected-selection',sh,'--model',str(mod),'--expected-model',mh,'--values','[0,0,null,0.3]'],capture_output=True,text=True,check=True)
    assert json.loads(result.stdout)==t.predict_risk(sel,sh,mod,mh,[0,0,None,.3])

@pytest.mark.parametrize('key,value', [('slope',-1),('scale',0),('ridge',0),('kind','FAKE')])
def test_invalid_calibration_params(fitted,tmp_path,key,value):
    sel,sh,mod,mh=fitted; dest=tmp_path/'cal'; shutil.copytree(mod,dest)
    m=json.loads((dest/'calibration.json').read_bytes()); m['mappings']['HCI-DEC']['mapping'][key]=value
    (dest/'calibration.json').write_bytes(a.canonical_bytes(m))
    with pytest.raises(ValueError,match='Invalid calibration mapping'): t.predict_risk(sel,sh,dest,a.digest(m),X[0])


def test_selection_feature_order_tamper(fitted,tmp_path):
    sel,sh,mod,mh=fitted; dest=tmp_path/'sel'; shutil.copytree(sel,dest)
    m=json.loads((dest/'selection.json').read_bytes()); m['feature_ids'].reverse()
    (dest/'selection.json').write_bytes(a.canonical_bytes(m))
    with pytest.raises(ValueError,match='Feature order'): t.predict_risk(dest,a.digest(m),mod,mh,X[0])
