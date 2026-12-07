from copy import deepcopy
from pathlib import Path
from math import isclose
import pytest
from hci_dec.experiment import statistical_pilot as q, repeated_adaptation as ad
from hci_dec.experiment import risk_models as r
from hci_dec.experiment.artifacts import digest, parse

CONFIG=Path(__file__).resolve().parents[1]/'configs'/'step5_6_statistical_pilot.json'

@pytest.fixture(scope='module')
def design(): return q.compute_plan(CONFIG)

@pytest.fixture
def policy(): return parse(CONFIG.read_bytes())

def test_new_world_and_trajectory_allocation(design):
    v,d,*_=design; worlds=d['worlds']+[x for t in d['trajectories'] for b in t['batches'] for x in b['worlds']]; assert len(worlds)==428 and len(d['trajectories'])==16
    assert len({w['world_id'] for w in worlds})==428
    seeds=[s for w in worlds for s in [w['seed'],*w['station_seeds']]]; assert len(set(seeds))==len(seeds)==4708
    assert v['design_sha256']==digest(d) and not v['scientific_qualification']
    old=ad.compute_plan(CONFIG.parent/'step5_5_adaptive_trajectories.json')[1]; oldseeds={s for t in old['trajectories'] for b in t['batches'] for w in b['worlds'] for s in [w['seed'],*w['station_seeds']]}; assert not oldseeds.intersection(seeds)

@pytest.mark.parametrize('g',[f'S{i}' for i in range(7)])
def test_representation_mapping(g,design):
    v,d,b,_=design; rep=q.representation(b,v['policy'],g); assert sum(rep['profiles']['MIXED'])==10 and rep['stations_per_world']==10
    assert all(rep['rates_percent']['MIXED'][k]==x for k,x in v['policy']['regimes'][g]['rates'].items()); assert len([x for x in d['worlds'] if x['regime']==g])==20
    assert b['representation']['stations_per_world']==30

@pytest.mark.parametrize('y,s,w,expected',[([1,0],[1,1],[1,1],.5),([1,0,1],[3,2,1],[2,1,1],(2/3)+(1/3)*(3/4)),([0,0],[1,0],[1,1],None),([1,0],[None,1],[1,1],None),([1,0,1],[2,3,None],[1,1,0],.5),([1,1],[0,0],[1,2],1.)])
def test_weighted_ap(y,s,w,expected):
    result=q.weighted_ap(y,s,w)
    if expected is None: assert result is None
    else: assert isclose(result,expected,abs_tol=1e-12)

def test_weighted_ap_matches_literal_replication():
    y=[0,1,0,1]; s=[.5,.5,.1,.9]; w=[3,2,1,2]; assert abs(q.weighted_ap(y,s,w)-r.average_precision([x for x,n in zip(y,w) for _ in range(n)],[x for x,n in zip(s,w) for _ in range(n)]))<1e-12

def test_bootstrap_constant(policy):
    z=q.bootstrap([[.2]*4,[.4]*4],q.mean_sample,policy,'constant'); assert z['estimate']==.3 and z['half_width']==0 and z['zero_spread']

def test_bootstrap_undefined_not_zero(policy):
    z=q.bootstrap([[None]*4],q.mean_sample,policy,'empty'); assert z['estimate'] is None and z['undefined_draws']==1000 and z['half_width'] is None

def test_bootstrap_reproducible(policy):
    x=[[.1,.2,.3,.4],[.2,.5,.6,.7]]; assert q.bootstrap(x,q.mean_sample,policy,'paired')==q.bootstrap(x,q.mean_sample,policy,'paired')

def test_bootstrap_class_empty_world_kept(policy):
    def row(y,a,b): return {'label':y,'scores':{'ENRICHED_FUSION':a,'ENRICHED_LOGIT':b}}
    group=[{'risk_rows':[row(0,0,1)]},{'risk_rows':[row(1,1,0)]}]; z=q.bootstrap([group],lambda g,i:q.ap_pair(g,i,'ENRICHED_LOGIT'),policy,'class_empty'); assert z['estimate']==.5 and z['undefined_draws']>10 and z['half_width'] is None

def test_size_minimum_and_scaling(policy):
    stat={'units_per_group':[20,20],'half_width':.04,'zero_spread':False}; assert q.size_proposal(stat,policy,'H1')['recommended_per_group']==80
    stat['half_width']=.001; assert q.size_proposal(stat,policy,'H1')['recommended_per_group']==20

def test_size_sign_independent(policy):
    stat={'units_per_group':[20,20],'half_width':.04,'zero_spread':False,'estimate':-.1}; x=q.size_proposal(stat,policy,'H1'); stat['estimate']=.1; assert q.size_proposal(stat,policy,'H1')==x

def test_size_zero_spread_not_zero(policy):
    stat={'units_per_group':[20],'half_width':0,'zero_spread':True}; x=q.size_proposal(stat,policy,'H4',2); assert x['diagnostic_per_group']==2952 and x['recommended_per_group'] is None

def test_size_blocked(policy):
    stat={'units_per_group':[20,20],'half_width':.05,'zero_spread':False}; assert q.size_proposal(stat,policy,'H2',blocked=True)['recommended_per_group'] is None

def test_size_undefined(policy):
    assert q.size_proposal({'units_per_group':[20],'half_width':None},policy,'H1')['recommended_per_group'] is None

def test_holm_fixed_family():
    z=q.holm({'H1':.009,'H2':None,'H3':None,'H4':.02,'H5':.04}); assert z['H1']['reject'] and not z['H4']['reject'] and z['H2']['adjusted_p'] is None and z['H4']['adjusted_p']==.08

def test_holm_monotone():
    z=q.holm(dict(zip(q.ENDPOINTS,[.01,.011,.012,.013,.014]))); assert [v['adjusted_p'] for v in z.values()]==[.05]*5

@pytest.mark.parametrize('x',[float('nan'),-1,1.1])
def test_holm_invalid(x):
    with pytest.raises(ValueError): q.holm(dict(zip(q.ENDPOINTS,[x,None,None,None,None])))

def test_missing_hypothesis_rejected():
    with pytest.raises(ValueError): q.holm({'H1':.05})

def test_plan_digest_and_refusal(tmp_path):
    out=tmp_path/'plan'; z=q.plan(CONFIG,out); assert q.route(CONFIG,out,z['plan_sha256'])[0]['initial_fit_sha256']==ad.FIT_SHA
    with pytest.raises(ValueError): q.route(CONFIG,out,'0'*64)

def test_policy_mutation_rejected(tmp_path,policy):
    policy['worlds_per_regime']=21; path=tmp_path/'config.json'; path.write_bytes(q.eq.canonical_bytes(policy) if hasattr(q.eq,'canonical_bytes') else __import__('json').dumps(policy).encode())
    with pytest.raises(ValueError,match='Frozen statistical pilot policy'): q.compute_plan(path)

def test_source_refusal(tmp_path,design):
    path=tmp_path/'bad.zip'; path.write_bytes(b'bad');
    with pytest.raises(ValueError,match='Historical fitting archive digest mismatch'): ad.initial(path,*design[2:])
