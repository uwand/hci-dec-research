"""Step 5.3.B: mathematical, public-only and frozen-role invariants."""
from copy import deepcopy
from itertools import product
from math import exp, fsum
from pathlib import Path
import json
import pytest
import numpy as np
from hci_dec.experiment import enriched_model_likelihood as l, enriched_model_risk as risk, enriched_model_qualification as q
from hci_dec.experiment import enriched_assessment as assess, consensus_models as cm
from hci_dec.experiment.artifacts import digest
from test_experiment_enriched_documentary import fixture, snap, station, report, media, claim, POL, V

ROOT=Path(__file__).resolve().parents[1]
CFG=ROOT/'configs/step5_3b_enriched_models.json'
POLICY=json.loads(CFG.read_text())
POINT=(.7,.05)


def test_oracle():
    a=l.oracle_audit(); assert a['cases']==216 and a['max_absolute_difference']<=1e-12


@pytest.mark.parametrize('point',l.GRID)
def test_positive_complement_matches_full_enumeration(point):
    a=((0,1),(1,1)); b=((2,1),); c=((0,0),)
    g=(((a,b),(c,)),)
    poly=l.hierarchical(3,3,g,point)
    vectors=((1,1,1),(0,0,0)); space=[x for x in product(range(4),repeat=3) if sum(x)<=3]
    mass={y:float(l.rational(3,3,g,y,point)) for y in space}; z=fsum(mass.values())
    expected=[mass[x]/z for x in vectors]+[fsum(v for x,v in mass.items() if x not in vectors)/z]
    assert l.posterior({'n':3,'vectors':vectors},poly)==pytest.approx(expected,abs=1e-12)


def test_mixture_is_joint_likelihood_not_average_posteriors():
    a=((0,1),); b=((0,2),); ga=(((a,b),),); gb=(((a,),(b,)),)
    p=l.mixture(l.hierarchical(2,1,ga,POINT),l.hierarchical(2,1,gb,POINT))
    for y in [(0,),(1,),(2,)]:
        assert exp(l.log_likelihood(p,y))==pytest.approx(float((l.rational(2,1,ga,y,POINT)+l.rational(2,1,gb,y,POINT))/2),abs=1e-14)


def test_normalized_geometric_tail_single_measurement():
    n=2; e=POINT[1]; p=1/(n+2); y=(1,)
    mass=fsum(exp(l.log_likelihood(l.hierarchical(n,1,(((((0,x),),),),),POINT),y)) for x in range(40))
    # Beyond n only the geometric branch remains.
    assert mass+e*(1-p)**40==pytest.approx(1.,abs=1e-12)


def test_empty_evidence_outside_only():
    p=l.hierarchical(3,3,(),POINT); assert l.posterior({'n':3,'vectors':()},p)==[1.]
    assert l.log_likelihood(p,(1,1,1))==0.


def test_known_same_and_report_link():
    s=fixture(); p=l.prepare(s,snap(s)); o=p['measurement_objects']
    assert o['M:M1']==o['M:M2']==o['R:R1']==o['R:R2']; assert o['M:M3']==o['R:R3']!=o['M:M1']; assert len(p['common'])==1; assert len(p['linked'])==2


def test_derived_link_keeps_distinct_objects_same_upstream():
    s=fixture(); s['comparisons']['RICH'][1]['lineage']='DERIVED'; p=l.prepare(s,snap(s))
    assert len(p['common'][0])==2 and len(p['linked'])==1


def test_common_retained_even_if_distinct():
    s=fixture(); p=l.prepare(s,snap(s)); assert len(p['common'])==1 and len(p['common'][0])==2
    assert set(l.models(p,POINT))==set(l.FAMILIES)


def test_attachment_selection_does_not_choose_concordant_media():
    s=station([report(1,media=['A','B'])],[media('A','R1',vals=[100,105,45]),media('B','R1')]); p=l.prepare(s,snap(s)); assert p['report_assignment']['R1']=='A'; assert p['fields']['M:A']==((0,100),(1,105),(2,45))


def test_temporal_no_future_media_or_values():
    s=fixture(); a=l.prepare(s,snap(s,50)); b=deepcopy(s); b['media'][2]['values']=[1,2,3]; b['reports'][2]['values']=[1,2,3]
    assert a==l.prepare(b,snap(b,50)); assert 'M:M3' not in a['fields']


def test_partial_mask_and_intermediate():
    s=station([report(1,media=['A','B'])],[media('A','R1',vals=[120,None,45],confidence=[95,0,95]),media('B','R1',stage='INTERMEDIATE')]); p=l.prepare(s,snap(s)); assert p['fields']['M:A']==((0,120),(2,45)); assert 'M:B' not in p['fields']


def test_budget_fail_closed():
    with pytest.raises(ValueError,match='budget exceeded'): l.hierarchical(600,3,((tuple([((0,1),)]*33),),),POINT)


def test_risk_null_is_not_zero():
    s=station([report(1)],[]); v=risk.vectors(s,snap(s))[0]['values']; assert len(v)==len(risk.FEATURES); assert v[4] is None and v[7]==1 and v[8]==1
    expanded=risk.expand(v,[.25]*len(v),'ENRICHED_LOGIT'); assert expanded[4]==.25 and expanded[len(v)+4]==1


def test_risk_contradiction_retained():
    s=station([report(1,media=['A','B'])],[media('A','R1'),media('B','R1',vals=[100,105,45])]); v=risk.vectors(s,snap(s))[0]['values']; assert v[4]>0 and v[10]==1 and v[8]==0


def test_legacy_ablation_has_no_content_features():
    v=[0.]*len(risk.FEATURES); z=v.copy(); z[4]=1.
    assert risk.expand(v,v,'LEGACY_PROXY_LOGIT')==risk.expand(z,v,'LEGACY_PROXY_LOGIT'); assert risk.expand(v,v,'ENRICHED_LOGIT')!=risk.expand(z,v,'ENRICHED_LOGIT')


def test_risk_fit_predict_small():
    rows=[]
    for g in ('MIXED','SAME_HEAVY','DERIVED_HEAVY'):
        for i in range(8):
            v=[0.]*len(risk.FEATURES); v[4]=float(i%2); rows.append({'values':v,'label':i%2,'stratum':g,'report_id':str(i)})
    f=risk.fit(rows,rows,rows); assert set(f['models'])==set(risk.METHODS); assert all(len(x)==4 for x in f['search'].values()); assert f['selected_individual'] in risk.INDIVIDUAL
    p=risk.predict([{k:x[k] for k in ('values','report_id')} for x in rows],f); assert all('label' not in x for x in p); assert p[1]['probabilities']['ENRICHED_LOGIT']>p[0]['probabilities']['ENRICHED_LOGIT']


def test_calibration_insufficient():
    rows=[{'label':i%2,'probabilities':{'X':.5},'world_id':'w'} for i in range(20)]
    assert risk.calibration(rows,'X',.5,POLICY['calibration_limits'])['status']=='INSUFFICIENT_POPULATION'


def test_plan_role_disjointness():
    v,d=q.compute_plan(CFG); assert len(d['allocation'])==60
    assert len({x['seed'] for x in d['allocation']})==60; assert len({s for x in d['allocation'] for s in x['station_seeds']})==1800
    assert [len(q.subset(d,x)['allocation']) for x in q.ROLES]==[12,12,12,24]; assert all(v[k] is False for k in q.FLAGS)


@pytest.mark.parametrize('role',['EVALUATION','ROBUSTNESS','UNKNOWN'])
def test_reserved_roles(role):
    with pytest.raises(ValueError,match='Role locked'): q.subset({'allocation':[]},role)


def test_policy_mutation_rejected(tmp_path):
    p=tmp_path/'config.json'; v=deepcopy(POLICY); v['master_seed']+=1;p.write_text(json.dumps(v))
    with pytest.raises(ValueError,match='Frozen enriched model policy mismatch'): q.compute_plan(p)


def test_fit_and_score_early_release_before_input_access():
    with pytest.raises(ValueError,match='release'): q.fit(None,None,None,None,1000)
    with pytest.raises(ValueError,match='release'): q.score(None,None,None,None,None,None,None,None,None,None,1000)


def test_document_gate_and_probability_both_required():
    s=fixture(); sn=snap(s); bounds=[{'vector':V,'lower':.8,'margin':.2}]
    assert q.grid_outcomes(bounds,sn,POLICY)['L0.70_M0.10']['status']=='CONDITIONAL_ACCEPT'
    assert q.grid_outcomes(bounds,snap(s,50),POLICY)['L0.70_M0.10']['status']=='ABSTAIN'
    bounds[0]['lower']=.69; assert q.grid_outcomes(bounds,sn,POLICY)['L0.70_M0.10']['status']=='ABSTAIN'


def test_review_overrides_posterior():
    s=fixture(); s['media'][2]['values']=[100,105,45]; sn=snap(s); b=[{'vector':V,'lower':.99,'margin':.99}]; assert q.grid_outcomes(b,sn,POLICY)['L0.70_M0.10']['status']=='REVIEW'


def test_zero_coverage_not_zero_risk():
    a=q.station_metrics([(q.outcome('ABSTAIN'),V)]); assert a['conditional_error'] is None and a['wrong_validation_incidence']==0
    assert q.matched(a,a)['reason']=='ZERO_COVERAGE_OR_EMPTY_POPULATION'


def test_failure_is_not_abstention_or_match():
    a=q.station_metrics([(q.outcome('FAILURE',failure='budget'),V)]); assert a['failure_counts']=={'budget':1}; assert q.matched(a,a)['reason']=='INCOMPLETE_EXECUTION_OR_BUDGET'


def test_matched_coverage_exact_tolerance():
    aa={'stations':20,'validated':10,'conditional_error':.1,'failure_counts':{}}; bb={**aa,'validated':11,'conditional_error':.2}; assert q.matched(aa,bb)['difference']==.1
    bb['validated']=12; assert q.matched(aa,bb)['reason']=='COVERAGE_NOT_MATCHED'


def test_b1_threshold_and_no_document_requirement():
    s=station([report(i) for i in range(1,4)],[]); assert q.baseline(s,snap(s))['vector']==V
