"""H1 numerical contract, guards, and historical equivalence."""
import io
from pathlib import Path
import sys
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phase7_h1_analysis as h
from hci_dec.experiment import statistical_pilot as pilot, final_lock, enriched_documents, risk_models


def test_schema():
    assert h.schema()['draws']==9999
    assert h.seed()==enriched_documents.seed(h.SEED,'H1')

@pytest.mark.parametrize('y,s,w,m', [
    ([1,0,1,0],[.8,.8,.2,.1],[0,0,1,1],[1,1]),
    ([1,0,1,0],[.8,.8,.2,.1],[0,0,1,1],[2,3]),
    ([1,0,1,0],[.8,.8,.2,.1],[0,0,1,1],[0,1]),
    ([1,0,0,1],[.5,.5,.5,.5],[0,1,0,1],[3,2]),
    ([1,0,1,0],[.4,.4000000000000001,.5,-1],[0,1,1,0],[2,3]),
])
def test_ap_historical_exact(y,s,w,m):
    assert h.Ranked(y,s,w).ap(np.array(m))==pilot.weighted_ap(y,s,[m[i] for i in w])

@pytest.mark.parametrize('y',[[0,0],[1,1]])
def test_single_class_undefined(y):
    r=h.Ranked(y,[.1,.2],[0,1]); assert r.ap(np.ones(2,dtype=int)) is None; assert r.curve(np.ones(2,dtype=int))==[]


def test_empty_world_retained():
    r=h.Ranked([0,1],[1.,0.],[0,1]); assert r.ap(np.array([2,0])) is None; assert r.ap(np.array([1,1]))==.5


def test_curve_ties():
    r=h.Ranked([1,0,1],[.5,.5,.1],[0,0,1]); c=r.curve(np.ones(2,dtype=int))
    assert len(c)==3 and c[1]['precision']==.5 and c[1]['recall']==.5
    assert sum((b['recall']-a['recall'])*b['precision'] for a,b in zip(c,c[1:]))==pytest.approx(r.ap(np.ones(2,dtype=int)))

@pytest.mark.parametrize('n,valid',[(0,True),(99,True),(100,False)])
def test_undefined_limit(n,valid):
    draws=[None]*n+[i/9999 for i in range(9999-n)]; s=h.infer(.3,draws)
    assert (s['approximate_centered_p'] is not None)==valid
    assert (s['interval_95_conditional_defined_draws'] is not None)==valid
    assert s['approximate_centered_p']==final_lock.centered_bootstrap_p(.3,draws)

@pytest.mark.parametrize('estimate,draws',[(None,[0.,1.]),(.1,[.2,.2]),(.1,[None,None])])
def test_no_inference(estimate,draws):
    s=h.infer(estimate,draws); assert s['approximate_centered_p'] is None and s['interval_95_conditional_defined_draws'] is None


def test_no_secondary_p():
    assert h.infer(.1,[.1,.2],False)['approximate_centered_p'] is None


def test_exact_quantiles():
    s=h.infer(.5,[i/100 for i in range(101)])
    assert s['interval_95_conditional_defined_draws']==[.02,.98]


def test_calibration_historical():
    y=[0,1,1,0]; p=[0.,1.,.3,.7]; ref=risk_models.calibration_metrics(y,p)
    assert h.calibration(y,p)=={k:v for k,v in ref.items() if k not in ('rows','positive')}


def test_pairing_draw_order(monkeypatch):
    monkeypatch.setattr(h,'B',5)
    class R:
        def __init__(self): self.calls=[]
        def ap(self,m): self.calls.append(m.copy()); return float(m[0])/10
    groups={'S1':[None]*3,'S2':[None]*4}; prepared={g:(None,None,{m:R() for m in h.METHODS}) for g in h.STRATA}
    f=io.BytesIO(); draws=h.bootstrap(prepared,groups,f); rng=np.random.Generator(np.random.PCG64(h.seed()))
    for b,line in enumerate(f.getvalue().splitlines()):
        row=h.L.parse(line); assert row['draw']==b
        for g,n in [('S1',3),('S2',4)]:
            ix=rng.integers(0,n,size=n); assert row['sample_indices_sha256'][g]==h.sha(h.canonical(ix.tolist()))
            for m in h.METHODS: np.testing.assert_array_equal(prepared[g][2][m].calls[b],np.bincount(ix,minlength=n))
    assert all(v==[0.]*5 for v in draws.values())


def test_equal_strata():
    assert h.equal_group([0.,.4])==.2 and h.equal_group([None,.4]) is None


def fixture(monkeypatch):
    monkeypatch.setattr(h,'WORLDS',dict.fromkeys(h.GROUPS,1)); monkeypatch.setattr(h,'ROWS',dict.fromkeys(h.GROUPS,1))
    worlds=[{'group':g,'world_id':g,'unit_id':g,'role':'FINAL_DIAGNOSTIC_LOCAL','batch':None,'report_count':1} for g in h.GROUPS]
    units=[{'group':g,'unit_id':g,'kind':'FIXED','status':'COMPLETED','prediction_failures':0,'fit_failures':0} for g in h.GROUPS]
    rows=[{'world_id':g,'station_id':'s','report_id':'r','group':g,'label':0,'primary_H1':g!='S0','scores':dict.fromkeys(h.METHODS,0.),'probabilities':dict.fromkeys(h.METHODS,.5),'alerts':dict.fromkeys(h.METHODS,False)} for g in h.GROUPS]
    return rows,worlds,units


def test_population(monkeypatch):
    assert set(h.population(*fixture(monkeypatch)))==set(h.GROUPS)

@pytest.mark.parametrize('failure',['duplicate','missing','eligibility','method','label','invocation','role'])
def test_population_rejects(monkeypatch,failure):
    r,w,u=fixture(monkeypatch)
    if failure=='duplicate': r.append(r[0])
    elif failure=='missing': r.pop()
    elif failure=='eligibility': r[0]['primary_H1']=True
    elif failure=='method': r[1]['scores'].pop(h.METHODS[0])
    elif failure=='label': r[2]['label']=True
    elif failure=='invocation': u[1]['prediction_failures']=1
    elif failure=='role': w[1]['role']='TRAIN'
    with pytest.raises(ValueError): h.population(r,w,u)


def test_replay_rejects_mismatch(tmp_path):
    a=tmp_path/'a'; b=tmp_path/'b'; a.mkdir(); b.mkdir()
    for name in h.FILES|{'h1-manifest.json'}:
        (a/name).write_bytes(b'x'); (b/name).write_bytes(b'x')
    h.compare(a,b,h.sha(b'x')); (b/'h1-report.json').write_bytes(b'y')
    with pytest.raises(ValueError,match='replay mismatch'): h.compare(a,b,h.sha(b'x'))
