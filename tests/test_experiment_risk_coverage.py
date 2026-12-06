"""Step 5.3 decision grid, structural abstention and restricted audit contracts."""
from pathlib import Path
from copy import deepcopy
import pytest
from hci_dec.experiment import coverage_models as cm, coverage_qualification as q
from hci_dec.experiment import dependence_qualification as dq, consensus_models as m
from hci_dec.experiment.artifacts import digest, canonical_bytes
from hci_dec.hybrid.consensus import ConsensusPolicy, decide_hybrid_consensus, ConditionalModel, ConditionalModelFamily
from test_hybrid_risk import context, report, ev, origin
from test_hybrid_consensus import doc_state, A, B

CFG=Path(__file__).resolve().parents[1]/'configs/step5_3_risk_coverage.json'
POINTS={'REFERENCE':[.7,.05],'SHARED_CONTAMINATION':[.7,.05]}


def fixture_assessment(lower=.7, margin=.1, gate='PASS', review=False):
    return {'mandatory_review':review,'hypotheses':[{'vector':A,'gates':{'evidence':gate},'lower':lower,'margin':margin}], 'fallback_status':'PROVISIONAL','fallback_vector':A}


@pytest.mark.parametrize('lower,margin,expected',[(.7,.1,'VALIDATED'),(.7-1e-10,.1,'PROVISIONAL'),(.7,.1-1e-10,'PROVISIONAL'),(.7+1e-10,.1+1e-10,'VALIDATED'),(.7-1e-13,.1-1e-13,'VALIDATED'),(.7,0.,'PROVISIONAL')])
def test_grid_boundary(lower,margin,expected):
    assert cm.grid_decision(fixture_assessment(lower,margin),.7,.1)['status']==expected

@pytest.mark.parametrize('gate,review,expected',[('FAIL',False,'PROVISIONAL'),('UNKNOWN',False,'PROVISIONAL'),('PASS',True,'REVIEW'),('FAIL',True,'REVIEW')])
def test_gate_precedes_probability(gate,review,expected):
    assert cm.grid_decision(fixture_assessment(.99,.9,gate,review),.5,.05)['status']==expected


def test_unique_acceptance_guard():
    a=fixture_assessment(.99,.9); a['hypotheses'].append(deepcopy(a['hypotheses'][0]))
    with pytest.raises(ValueError,match='Unique robust acceptance'): cm.grid_decision(a,.7,.1)


@pytest.mark.parametrize('count',[2,3,4,5])
def test_common_origin_blocks_all_thresholds(count):
    h=doc_state(*[(f'R{i}',A) for i in range(count)])
    v=cm.public_prediction(h.observable,POINTS)
    assert v['operational']['status']!='VALIDATED'
    assert v['operational_validation_ceiling']==0
    assert all(a['status']!='VALIDATED' for a in v['diagnostics']['EXTREMES']['grid'].values())
    a=v['diagnostics']['ALL_COARSENINGS']
    if count>4:
        assert a['skip_reason']=='COARSENING_BUDGET_EXCEEDED'
        assert all(d['failure']==a['skip_reason'] and d['status'] is None for d in a['grid'].values())
    else:
        assert a['model_count']=={2:2,3:5,4:15}[count]*18
        assert all(x['status']!='VALIDATED' for x in a['grid'].values())


@pytest.mark.parametrize('c',[context(),context(report('R1',{'A':1})),context(report('R1',{'A':100,'B':100,'C':100}))])
def test_no_feasible_vector(c):
    v=cm.public_prediction(c,POINTS)
    assert not v['vectors'] and v['central']['REFERENCE']==[1.]
    assert v['FORCED']['status']=='ABSTAIN' and v['forced_confidence'] is None
    assert all(d['status']=='ABSTAIN' for d in v['diagnostics']['DISCLOSED']['grid'].values())


def test_oracle_cannot_split_disclosed_link():
    c=doc_state(('R1',A),('R2',A),origins=[origin('R1','R2')]).observable
    v=cm.oracle_prediction(c,(('R1',),('R2',)))
    assert v['skip_reason']=='ORACLE_CONTRADICTS_PUBLIC_LINK'


def test_documented_review_preserved():
    c=doc_state(('R1',A),('R2',B),origins=[origin('R1','R2')]).observable
    v=cm.public_prediction(c,POINTS)
    assert v['operational']['status']=='REVIEW'
    assert all(x['status']=='REVIEW' for x in v['diagnostics']['EXTREMES']['grid'].values())


@pytest.mark.parametrize('lower,margin',cm.GRID)
def test_compact_grid_matches_native_operator(lower,margin):
    c=doc_state(('R1',A),('R2',A),('R3',B)).observable
    prep=m.prepare(c); state,_,fields,vectors,ids,sc=prep; groups=sc[0][1]
    cache={}; a=cm.scenario(c,prep,(groups,),cache)
    models=tuple(ConditionalModel(f'M-{i:04d}',g,pr,lik,'test conditional','test complement') for i,((family,g,point),(pr,lik)) in enumerate(cache.items(),1))
    actual=decide_hybrid_consensus(state,policy=ConsensusPolicy(minimum_lower_probability=lower,minimum_robust_margin=margin),family=ConditionalModelFamily(cm.VERSION,state.snapshot_sha256,models))
    assert a['grid'][cm.point_name(lower,margin)]==cm.outcome(actual['decision_status'],actual['decision']['candidate_votes'])


def stat(n,v,w,fail=None):
    return {'stations':n,'validated':v,'wrong_validated':w,'failure_counts':fail or {}}


@pytest.mark.parametrize('a,b,reason,difference',[(stat(20,0,0),stat(20,1,0),'ZERO_COVERAGE_OR_EMPTY_POPULATION',None),(stat(20,5,1),stat(20,6,3),'MATCHED_WITHIN_FROZEN_0_05_TOLERANCE',.3),(stat(20,5,1),stat(20,7,3),'COVERAGE_NOT_MATCHED',None),(stat(12,5,1),stat(12,6,1),'COVERAGE_NOT_MATCHED',None),(stat(20,0,0,{'COARSENING_BUDGET_EXCEEDED':1}),stat(20,0,0),'INCOMPLETE_EXECUTION_OR_BUDGET',None)])
def test_match_exact_count_rule(a,b,reason,difference):
    assert q.match(a,b)=={'reason':reason,'difference':difference}


def test_matched_population_mismatch():
    with pytest.raises(ValueError,match='population mismatch'): q.match(stat(20,5,1),stat(21,5,1))


@pytest.fixture(scope='module')
def plan(tmp_path_factory):
    root=tmp_path_factory.mktemp('coverage53'); fit=root/'fitted'; fit.mkdir()
    old,_=dq.compute_plan(CFG.parent/'step5_2_consensus_qualification.json')
    grid={f:[{'point':list(pt),'mean_negative_log_likelihood':0 if list(pt)==POINTS[f] else 1} for pt in m.GRID] for f in cm.dm.FAMILIES}
    v=dq.envelope('fit',digest(old),{'design_sha256':old['designs']['fit'],'oracle_audit':{'status':'PASS'},'grid':grid,'selected_grid_points':POINTS})
    (fit/'fit.json').write_bytes(canonical_bytes(v)); p=q.plan(CFG,fit,digest(v),root/'plan')
    return (CFG,fit,digest(v),root/'plan',p['plan_sha256'])


def test_plan_disjoint_and_frozen(plan):
    v,_,_,d=q.route(*plan)
    assert d['world_counts']['DEVELOPMENT']==36 and d['station_counts']['DEVELOPMENT']==432
    assert v['selected_grid_points']==POINTS and not v['held_out_generation_allowed']


@pytest.mark.parametrize('role',['TRAIN','DEVELOPMENT','CALIBRATION','PRECISION_PILOT','EVALUATION','ROBUSTNESS'])
def test_role_refused(plan,tmp_path,role):
    with pytest.raises(ValueError,match='role locked'): q.prepare(*plan,role,tmp_path/'forbidden')
    assert not (tmp_path/'forbidden').exists()


def test_predecessor_digest(plan):
    with pytest.raises(ValueError,match='digest mismatch'): q.route(plan[0],plan[1],'0'*64,*plan[3:])


def test_early_release():
    with pytest.raises(ValueError,match='frozen tick'): q.score(None,None,None,None,None,None,None,None,None,1000)


def test_bad_commit_digest(tmp_path):
    v=q.envelope('commit','1'*64,{}); (tmp_path/'commit.json').write_bytes(canonical_bytes(v))
    with pytest.raises(ValueError,match='digest mismatch'): q.read_artifact(tmp_path,'commit','0'*64,'1'*64)


def test_scored_budget_not_abstention():
    a=cm.skipped('COARSENING_BUDGET_EXCEEDED')['grid'][cm.PRIMARY]
    v=q.station_metrics([(a,A),(cm.outcome(),A),(cm.outcome('VALIDATED',A),A)])
    assert v['stations']==3 and v['validated']==1 and v['status_counts']=={'ABSTAIN':1,'VALIDATED':1}
    assert v['failure_counts']=={'COARSENING_BUDGET_EXCEEDED':1}
