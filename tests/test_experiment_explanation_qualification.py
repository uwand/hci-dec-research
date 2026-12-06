"""Step 5.4 independent checks and falsification, no archived data required."""
from copy import deepcopy
from itertools import product
from math import nextafter, inf, fsum
import pytest
from hci_dec.experiment import explanation_checker as c, explanation_qualification as q
from hci_dec.experiment import enriched_model_likelihood as lk, enriched_model_risk as r
from test_experiment_enriched_documentary import fixture, station, report, media, claim, snap, POL
from test_experiment_enriched_models import POLICY

@pytest.fixture(scope='module')
def fitted():
    # Pure constructed fixture, not a refit of the study models.
    rows=[{'stratum':g,'label':i%2,'values':[float(i%2)]*16} for g in ('MIXED','SAME_HEAVY','DERIVED_HEAVY') for i in range(6)]
    return {'risk':r.fit(rows,rows,rows),'likelihood':{'selected_grid_points':{k:[.7,.05] for k in lk.FAMILIES}}}

def make(s,fitted,t=75,arm='RICH'):
    sn=snap(s,t,arm); binding={'world_id':'FIXTURE','stratum':'MIXED','fit_sha256':'a'*64,'plan_sha256':'b'*64,'explanation_version':q.VERSION,'source_role':'QUALIFICATION'}
    case={'world_id':'FIXTURE','stratum':'MIXED','station':s,'snapshot':sn,'risk':r.vectors(s,sn)}
    pr,cert=q.certificate(case,fitted,POLICY,binding); expected=c.expected(s,t,arm,POL,POLICY,fitted,binding)
    return pr,cert,expected

@pytest.mark.parametrize('t',[39,40,41,69,70,71,75])
def test_temporal_facts(t):
    s=fixture(); got=c.facts(s,t,'RICH',POL); actual=snap(s,t)
    assert got['scope']['snapshot_sha256']==actual['snapshot_sha256']
    assert got['hypotheses']==actual['hypotheses'] and c.approx(got['documents'],actual['features'])

@pytest.mark.parametrize('kind',['intermediate','contradiction','unreadable','late','partial','wrong_scope','derived','same'])
def test_independent_document_semantics(kind):
    s=fixture(); m=s['media'][2]
    if kind=='intermediate': m['stage']='INTERMEDIATE'
    if kind=='contradiction': m['values']=[100,105,45]
    if kind=='unreadable': m['quality']=10
    if kind=='late':
        m['delivery_minute']=m['interpretation_minute']=85
        for arm in ('RICH','NOISY'):
            for cl in s['comparisons'][arm]:
                if 'M3' in (cl['a'],cl['b']): cl['visible_minute']=85
    if kind=='partial': m['values']=[120,None,45]; m['confidence']=[95,0,95]
    if kind=='wrong_scope': m['context']='WRONG'
    if kind=='derived': s['comparisons']['RICH'][1]['lineage']='DERIVED'
    if kind=='same':
        for cl in s['comparisons']['RICH']: cl['relation']='SAME'
    f=c.facts(s,75,'RICH',POL); a=snap(s)
    assert c.approx(f['documents'],a['features']) and f['hypotheses']==a['hypotheses']
    assert f['conditional_status']==a['conditional_status']

@pytest.mark.parametrize('point',lk.GRID)
def test_independent_likelihood_rational(point):
    n=3; v=[[1,1,1],[0,0,0]]; fields=[(1,-1,1),(0,-1,-1)]; groups=[[fields]]
    expected_groups=tuple(tuple(tuple(tuple((i,x) for i,x in enumerate(w) if x!=-1) for w in ob) for ob in g) for g in groups)
    space=[x for x in product(range(n+1),repeat=3) if sum(x)<=n]; masses=[float(lk.rational(n,3,expected_groups,x,point)) for x in space]; z=fsum(masses)
    expected=[masses[space.index(tuple(x))]/z for x in v]+[fsum(m for x,m in zip(space,masses) if list(x) not in v)/z]
    assert c.distribution(n,v,c.poly(n,groups,*point)[0])==pytest.approx(expected,abs=1e-12)

def test_no_future_influence():
    s=fixture(); f=c.facts(s,50,'RICH',POL); s['media'][2]['values']=[1,2,3]; s['reports'][2]['values']=[1,2,3]; assert c.facts(s,50,'RICH',POL)==f

def test_full_minimal_and_mutations(fitted):
    s=fixture(); s['reports'][0]['media_ids'].append('MID'); s['media'].append(media('MID','R1',stage='INTERMEDIATE'))
    pr,cert,expected=make(s,fitted); assert set(c.checklist(cert,expected).values())=={'CORRECT'}
    mini=q.seal({k:cert['items'][k] for k in ('scope','decision')}); assert list(c.checklist(mini,expected).values()).count('CORRECT')==2
    for name,item in q.MUTATIONS.items():
        bad=q.mutate(cert,name); assert bad is not None and c.checklist(bad,expected)[item]!='CORRECT',name

def test_certificate_digest_tamper(fitted):
    _,cert,e=make(fixture(),fitted); bad=deepcopy(cert); bad['items']['scope']['cutoff']+=1; assert c.checklist(bad,e)['scope']=='INCORRECT'

@pytest.mark.parametrize('field,t',[('lower',.5),('lower',.7),('lower',.9),('margin',0.),('margin',.05),('margin',.1),('margin',.2)])
def test_boundary_tolerance_never_crosses(field,t,fitted):
    pr,_,_=make(fixture(),fitted); a=deepcopy(pr); b=deepcopy(pr); a['bounds'][0][field]=t; b['bounds'][0][field]=nextafter(t,inf); assert q.compare([a],[b])['comparison_status']=='NOT_EQUIVALENT'

def test_allowed_margin_small_delta(fitted):
    pr,_,_=make(fixture(),fitted); a=deepcopy(pr); a['bounds'][0]['margin']=nextafter(pr['bounds'][0]['margin'],inf); assert q.compare([pr],[a])['comparison_status']=='ENGINEERING_NUMERIC_EQUIVALENCE'

def test_ulp_budget_and_risk_no_tolerance(fitted):
    pr,_,_=make(fixture(),fitted); a=deepcopy(pr); x=a['bounds'][0]['margin']
    for _ in range(8): x=nextafter(x,inf)
    a['bounds'][0]['margin']=x; assert q.compare([pr],[a])['comparison_status']=='NOT_EQUIVALENT'
    a=deepcopy(pr); k=next(iter(a['risk'][0]['scores'])); a['risk'][0]['scores'][k]=nextafter(a['risk'][0]['scores'][k],inf); assert q.compare([pr],[a])['comparison_status']=='NOT_EQUIVALENT'

def test_posterior_tie_rejected(fitted):
    pr,_,_=make(fixture(),fitted); a=deepcopy(pr); b=deepcopy(pr); a['central']['COMMON_UPSTREAM']=[.33,.33,.34]; b['central']['COMMON_UPSTREAM']=[.33,nextafter(.33,inf),.34]; assert q.compare([a],[b])['comparison_status']=='NOT_EQUIVALENT'

def test_archive_pin_and_no_output(tmp_path):
    bad=tmp_path/'wrong.zip'; bad.write_bytes(b'bad')
    with pytest.raises(ValueError,match='archive digest'): q.read_archive(bad,'b')
    out=tmp_path/'out'
    with pytest.raises(ValueError,match='archive digest'): q.qualify(bad,{k:bad for k in q.SOURCE_PINS},out)
    assert not out.exists()
