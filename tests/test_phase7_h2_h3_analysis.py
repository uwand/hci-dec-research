"""Historical status assessment: denominator, source and no-inference guards."""
from copy import deepcopy
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phase7_h2_h3_analysis as h


def m(n=10,c=0,w=0):
    return {'stations':n,'validated':c,'wrong_validated':w,'coverage':h.fraction(c,n),'wrong_validation_incidence':h.fraction(w,n),'conditional_error':h.fraction(w,c),'failure_counts':{},'status_counts':{k:v for k,v in [('ABSTAIN',n-c),('CONDITIONAL_ACCEPT',c)] if v}}


def test_schema():
    assert h.schema()['no_new_tests'] is True
    assert len(h.GRID)==9 and h.GROUPS['S5']=='RICH:1000'


def test_zero_coverage():
    x=h.metric(m(),10); h.zero(x); assert x['conditional_error'] is None


def test_aggregate_keeps_abstentions():
    assert h.aggregate([m(10,4,1),m()])==m(20,4,1)


@pytest.mark.parametrize('key,value', [('stations',9),('validated',11),('wrong_validated',1),('coverage',.1),('wrong_validation_incidence',.1),('conditional_error',0),('failure_counts',{'TIMEOUT':1}),('status_counts',{'ABSTAIN':9}),('status_counts',{'CONDITIONAL_ACCEPT':10}),('stations',True)])
def test_invalid_metric(key,value):
    x=m();x[key]=value
    with pytest.raises(ValueError): h.metric(x,10)


def test_zero_not_equivalence():
    with pytest.raises(ValueError): h.zero(m(10,1,0))


@pytest.mark.parametrize('x',[{'difference':0,'reason':'ZERO_COVERAGE_OR_EMPTY_POPULATION'},{'difference':None,'reason':'COVERAGE_NOT_MATCHED'}])
def test_match_preserves_null(x):
    with pytest.raises(ValueError): h.null_match(x)


def test_historical_windows_path(tmp_path):
    # A raw Windows-style archive entry must be supported, not extracted.
    p=tmp_path/'a.zip'
    with ZipFile(p,'w') as z:
        raw='run\\report.json'; info=ZipInfo(raw); info.filename=raw
        z.writestr(info,b'{"a":1}\n')
    with ZipFile(p) as z:
        assert z.infolist()[0].orig_filename=='run\\report.json'
        mm=h.L.members(z,1,windows=True); assert h.historical(z,mm,'run/report.json',h.L.sha(b'{"a":1}\n'))=={'a':1}
        with pytest.raises(ValueError,match='SHA-256'): h.historical(z,mm,'run/report.json','0'*64)


def test_pinned_archive_rejects_tampering(tmp_path):
    p=tmp_path/'x.zip';p.write_bytes(b'not original')
    with pytest.raises(ValueError,match='SHA-256'):
        with h.L.pinned_zip(p,'0'*64): pass


def test_flags():
    with pytest.raises(ValueError): h.historical_flags({'scientific_qualification':True,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False})


def pilot_fixture():
    flags={'scientific_qualification':False,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False}
    ws=[];scores={};decisions={}
    for g in ('S0','S1','S2','S3','S4','S5','S6'):
        for i in range(20):
            w=f'{g}-{i:02d}'; ws.append({'world_id':w,'regime':g,'score_sha256':'s','commit_sha256':'c'})
            if g not in h.GROUPS: continue
            d={k:m() for k in h.METHODS};d['B1']=m(10,8,2); d['SELECTIVE_0.50']=m(10,9,1);d['SELECTIVE_0.70']=m(10,9,1)
            scores['run/worlds/'+w+'-score.json']={'world_id':w,'regime':g,'commit_sha256':'c','metrics':{h.GROUPS[g]:d}}
        if g in h.GROUPS: decisions[g]={h.GROUPS[g]:{k:h.aggregate([d[k]]*20) for k in d}}
    a={'H2':{'interpretation':'DESCRIPTIVE_INCIDENCE_ONLY_ZERO_OPERATIONAL_COVERAGE','units_per_group':[20,20],'bootstrap_draws':1000,'undefined_draws':0,'estimate':.2,'interval_95_conditional_defined_draws':[.1,.3]},'H3':{'interpretation':'NO_POSITIVE_MATCHED_COVERAGE','matched_grid':{k:{'difference':None,'reason':'ZERO_COVERAGE_OR_EMPTY_POPULATION'} for k in h.GRID}},'decisions':decisions,'multiplicity_policy':{'pilot_pvalues':{k:{'raw_p':None,'adjusted_p':None,'reject':False} for k in ('H1','H2','H3','H4','H5')}}}
    return {**flags,'scope':'INDEPENDENT_PRECISION_PILOT_ONLY_NOT_CONFIRMATORY_S0_S7','qualification_status':'PRECISION_PILOT_COMPLETED_NO_CONFIRMATORY_AUTHORIZATION','world_count':140,'worlds':ws,'analysis':a,'limitations':[]},scores


def test_pilot_reconciles_scores(monkeypatch):
    j,s=pilot_fixture();monkeypatch.setattr(h,'historical',lambda z,m,n,pin:s[n]); r=h.pilot(None,None,j)
    assert r['H2']['historical_summary']['estimate']==.2 and r['H2']['raw_p'] is None
    assert r['H3']['estimate'] is None and r['H3']['interval'] is None and len(r['pilot_score_lineage'])==60
    assert all(x['matched']['difference'] is None for x in r['H3']['grid'])


@pytest.mark.parametrize('change',['duplicate','wrong_aggregate','wrong_contrast','fabricated_p','matched_zero'])
def test_pilot_rejects_inconsistent_report(monkeypatch,change):
    j,s=pilot_fixture();monkeypatch.setattr(h,'historical',lambda z,m,n,pin:s[n]);a=j['analysis']
    if change=='duplicate': j['worlds'][1]['world_id']=j['worlds'][0]['world_id']
    if change=='wrong_aggregate': a['decisions']['S3']['RICH:1000']['B1']=m(200,160,50)
    if change=='wrong_contrast': a['H2']['estimate']=.4
    if change=='fabricated_p': a['multiplicity_policy']['pilot_pvalues']['H2']['raw_p']=.01
    if change=='matched_zero': a['H3']['matched_grid'][h.GRID[0]]['difference']=0
    with pytest.raises(ValueError): h.pilot(None,None,j)


def test_replay(tmp_path):
    a=tmp_path/'a';b=tmp_path/'b';a.mkdir();b.mkdir()
    for p in (a,b):
        (p/h.REPORT).write_bytes(b'report'); (p/h.MANIFEST).write_bytes(b'manifest')
    h.compare(a,b,h.L.sha(b'manifest'))
    (b/h.REPORT).write_bytes(b'different')
    with pytest.raises(ValueError,match='replay mismatch'): h.compare(a,b,h.L.sha(b'manifest'))


def test_replay_wrong_pin(tmp_path):
    for n in (h.REPORT,h.MANIFEST): (tmp_path/n).write_bytes(b'x')
    with pytest.raises(ValueError,match='manifest mismatch'): h.compare(tmp_path,tmp_path,'0'*64)


def context_fixture():
    flags={'scientific_qualification':False,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False}
    scope='SYNTHETIC_ENRICHED_MODEL_DIAGNOSTICS_NOT_FINAL_H1_H2_H3'; p=[]; by={}
    matched={'difference':None,'reason':'ZERO_COVERAGE_OR_EMPTY_POPULATION'}
    abstain={'vector':None,'failure':None,'status':'ABSTAIN'}
    for a in h.ARMS:
        by[a]={}
        for s in h.STRATA:
            by[a][s]={'decision_metrics':{k:m(240) for k in h.METHODS},'operational_matched_reference':matched.copy(),'conditional_matched_grid':{k:matched.copy() for k in h.GRID},'provenance':{'stations':240,'operational_coverage':0,'operational_conditional_error':None,'counts':{'max_supporting_object_bound_1':240}}}
            for i in range(240): p.append({'arm':a,'stratum':s,'world_id':f'{s}-{i//30}','station_id':str(i%30),'upstream_common_admissible':True,'model_count':27,'failure':None,'grid':{k:abstain.copy() for k in h.GRID},'OPERATIONAL':abstain.copy(),'bounds':[{'lower':.39}]})
    cb={'snapshot_count':2160,'predictions':p,'predictions_sha256':h.L.sha(h.L.canonical(p)),'fit_sha256':'fit','public_manifest_sha256':'public'}
    c={**flags,'scope':scope,'kind':'commit','plan_sha256':'plan','body':cb}
    j={**flags,'scope':scope,'plan_sha256':'plan','body':{'snapshot_count':2160,'qualification_status':'SYNTHETIC_MODEL_DIAGNOSTICS_COMPLETED_OPERATIONAL_QUALIFICATION_BLOCKED','by_arm_stratum':by,'commit_sha256':'commit','fit_sha256':'fit','public_manifest_sha256':'public','limitations':[],'gates':{}}}
    return j,c


def test_context_ceiling(monkeypatch):
    j,c=context_fixture();monkeypatch.setattr(h,'historical',lambda *args:c); r=h.context(None,None,j)
    assert r['snapshots']==2160 and r['robust_grid_comparisons']==81
    assert r['structural_ceiling']['observed_maximum_robust_lower']==.39
    assert r['structural_ceiling']['theoretical_ceiling']==0.4000000165011505


@pytest.mark.parametrize('change',['ceiling','family','duplicate','acceptance','robust_status'])
def test_context_guard(monkeypatch,change):
    j,c=context_fixture(); p=c['body']['predictions'];monkeypatch.setattr(h,'historical',lambda *args:c)
    if change=='ceiling': p[0]['bounds'][0]['lower']=.6
    if change=='family': p[0]['upstream_common_admissible']=False
    if change=='duplicate': p[1]=deepcopy(p[0])
    if change=='acceptance': p[0]['OPERATIONAL']['vector']=[1,2,3]
    if change=='robust_status': p[0]['grid'][h.GRID[0]]['status']='REVIEW'
    c['body']['predictions_sha256']=h.L.sha(h.L.canonical(p))
    with pytest.raises(ValueError): h.context(None,None,j)
