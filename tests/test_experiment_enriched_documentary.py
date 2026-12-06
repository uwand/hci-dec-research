"""Step 5.3.A: temporal, content, provenance and causal generation tests."""
from copy import deepcopy
from pathlib import Path
import json
import pytest
from hci_dec.experiment import enriched_documents as gen, enriched_assessment as a, enriched_qualification as q
from hci_dec.experiment.artifacts import digest

ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'configs/step5_3a_enriched_documents.json'
POL=json.loads(CONFIG.read_text())
V=[120,85,45]


def report(i,t=40,vals=None,media=None,eligible=True):
    return {'id':f'R{i}','contributor':f'C{i}','revision':1,'visible_minute':t,'values':V.copy() if vals is None else vals,'media_ids':[] if media is None else media,'eligible':eligible}


def media(i,r,t=40,vals=None,stage='FINAL',typ='TALLY_BOARD',**kw):
    x={'id':i,'report_id':r,'modality':'PHOTO','duration_seconds':None,'claimed_type':typ,'stage':stage,'context':'MATCH','claimed_version_minute':t-2,'capture_minute':t-1,'delivery_minute':t,'interpretation_minute':t,'quality':95,'values':V.copy() if vals is None else vals,'confidence':[95,95,95]}; x.update(kw); return x


def claim(x,y,rel='DISTINCT',t=70,**kw):
    x,y=sorted((x,y)); c={'id':f'P-{x}-{y}','a':x,'b':y,'relation':rel,'lineage':'UNKNOWN','visible_minute':t,'retracted_minute':None}; c.update(kw); return c


def station(rs,ms,cs=()):
    return {'station_id':'ST-0001','registered_voters':600,'reports':rs,'media':ms,'comparisons':{'SPARSE':[],'RICH':list(cs),'NOISY':list(cs),'LATE':[]}}


def fixture():
    return station([report(1,media=['M1']),report(2,media=['M2']),report(3,70,media=['M3'])],[media('M1','R1'),media('M2','R2'),media('M3','R3',70,typ='PAPER_MINUTES')],[claim('M1','M2','SAME',40),claim('M1','M3'),claim('M2','M3')])


def snap(s,t=75,arm='RICH'): return a.snapshot(s,t,arm,POL)


def bound(p): return next((x['distinct_document_lower_bound_capped_2'] for x in p['hypotheses'] if x['vector']==V),0)


@pytest.mark.parametrize('t,expected',[(39,0),(40,1),(41,1),(50,1),(69,1),(70,2),(71,2),(75,2)])
def test_temporal_board_minutes(t,expected):
    p=snap(fixture(),t); assert bound(p)==expected
    assert p['operational_status']!='VALIDATED'
    assert p['upstream_common_error_admissible']
    assert (p['conditional_status']=='CONDITIONAL_DOCUMENTARY_PASS')==(expected==2)


def test_delayed_media():
    s=fixture(); m=s['media'][2]; m.update(delivery_minute=85,interpretation_minute=85)
    for arm in ('RICH','NOISY'):
        for c in s['comparisons'][arm]:
            if 'M3' in (c['a'],c['b']): c['visible_minute']=85
    assert bound(snap(s,84))==1; assert bound(snap(s,85))==2


def test_delayed_interpretation():
    s=fixture(); s['media'][2]['interpretation_minute']=85
    for arm in ('RICH','NOISY'):
        for c in s['comparisons'][arm]:
            if 'M3' in (c['a'],c['b']): c['visible_minute']=85
    assert bound(snap(s,84))==1; assert bound(snap(s,85))==2


def test_delayed_distinction():
    s=fixture(); s['comparisons']['RICH']=[claim('M1','M2','SAME',40),claim('M1','M3',t=80)]
    assert bound(snap(s,79))==1; assert bound(snap(s,80))==2


def test_copy_does_not_exclude_upstream_common():
    s=fixture(); s['comparisons']['RICH'][1]['lineage']='DERIVED'
    p=snap(s); assert bound(p)==2 and p['upstream_common_error_admissible']; assert p['operational_status']=='ABSTAIN'


def test_same_board_new_version():
    s=fixture(); s['media'][2]['claimed_type']='TALLY_BOARD'; s['comparisons']['RICH']=[claim('M1','M2','SAME',40),claim('M1','M3','SAME')]
    assert bound(snap(s))==1


def test_unknown_relations_no_distinction(): assert bound(snap(fixture(),arm='SPARSE'))==1


def test_noisy_conflict_review():
    s=fixture(); s['comparisons']['RICH'].append(claim('M1','M2','DISTINCT',75,id='P-conflict'))
    p=snap(s); assert p['provenance_conflict'] and p['conditional_status']=='REVIEW' and bound(p) is None


def test_retraction_temporal():
    s=fixture(); s['comparisons']['RICH']=[claim('M1','M2','SAME',40),claim('M1','M3',retracted_minute=80)]
    assert bound(snap(s,79))==2; assert bound(snap(s,80))==1


def test_future_claim_and_media_do_not_change_prefix():
    s=fixture(); old=snap(s,50); s['media'][2]['values']=[111,94,45]; s['comparisons']['RICH'][1]['relation']='SAME'; assert snap(s,50)==old


def test_pending_document_no_content():
    s=fixture(); p=snap(s,69); assert all(f['report_id']!='R3' for f in p['features'])
    s['media'][2]['interpretation_minute']=80; s['comparisons']['RICH']=[claim('M1','M2','SAME',40),claim('M1','M3',t=80)]; s['comparisons']['NOISY']=deepcopy(s['comparisons']['RICH'])
    p=snap(s,75); d=p['features'][2]['assessments'][0]; assert d['status']=='PENDING' and d['values'] is None and 'observed_metadata' not in d


@pytest.mark.parametrize('changes,status',[
    ({},'FULL_SUPPORT'),({'stage':'INTERMEDIATE','values':[80,60,30]},'INTERMEDIATE_COUNT'),({'stage':'UNKNOWN'},'UNDETERMINED'),({'context':'WRONG'},'OUT_OF_SCOPE'),({'context':'UNKNOWN'},'UNDETERMINED'),({'quality':49},'UNDETERMINED'),({'values':[120,None,45],'confidence':[95,0,95]},'PARTIAL_SUPPORT'),({'values':[100,105,45]},'CONTRADICTORY'),({'values':[None,None,None],'confidence':[0,0,0]},'NO_NUMERIC_EVIDENCE'),({'values':[100,105,45],'confidence':[70,70,70]},'NO_NUMERIC_EVIDENCE'),({'values':[600,600,0]},'INFEASIBLE_DOCUMENT')])
def test_document_classes(changes,status):
    r=report(1,media=['M1']); m=media('M1','R1'); m.update(changes); p=snap(station([r],[m])); f=p['features'][0]; d=f['assessments'][0]; assert d['status']==status
    if status not in ('FULL_SUPPORT','PARTIAL_SUPPORT','CONTRADICTORY'): assert d['discrepancy'] is None


def test_one_final_two_intermediate():
    r=report(1,media=['M1','M2','M3']); s=station([r],[media('M1','R1'),media('M2','R1',stage='INTERMEDIATE',vals=[80,60,30]),media('M3','R1',stage='INTERMEDIATE',vals=[90,70,35])]); p=snap(s); f=p['features'][0]
    assert f['full_support_count']==1 and f['contradictory_document_count']==0 and not p['numeric_conflict'] and p['eligible_report_ids']==['R1']


def test_one_final_two_conflicting():
    r=report(1,media=['M1','M2','M3']); s=station([r],[media('M1','R1'),media('M2','R1',vals=[100,105,45]),media('M3','R1',vals=[100,105,45])]); p=snap(s); f=p['features'][0]
    assert f['full_support_count']==1 and f['contradictory_document_count']==2 and p['numeric_conflict'] and p['conditional_status']=='REVIEW' and p['eligible_report_ids']==['R1']; assert [100,105,45] in [h['vector'] for h in p['hypotheses']]
    assert f['document_discrepancy_max']==.16


def test_one_final_two_unknown():
    r=report(1,media=['M1','M2','M3']); s=station([r],[media('M1','R1'),media('M2','R1',quality=20),media('M3','R1',context='UNKNOWN')]); p=snap(s); assert p['features'][0]['full_support_count']==1 and not p['numeric_conflict']


def test_no_media_stays_eligible():
    p=snap(station([report(1)],[])); assert p['eligible_report_ids']==['R1'] and p['features'][0]['document_discrepancy_max'] is None and bound(p)==0


def test_one_contributor_two_sources_not_sufficient():
    s=station([report(1,media=['M1','M2'])],[media('M1','R1'),media('M2','R1',typ='PAPER_MINUTES')],[claim('M1','M2',t=40)]); p=snap(s); assert bound(p)==2 and p['conditional_status']=='INSUFFICIENT_DOCUMENTARY_SUPPORT'


def test_ten_images_same_board():
    ids=[f'M{i:02}' for i in range(10)]; s=station([report(1,media=ids)],[media(x,'R1') for x in ids],[claim(ids[0],x,'SAME',40) for x in ids[1:]])
    assert bound(snap(s))==1


def test_partial_fields_not_promoted_to_full():
    s=station([report(1,media=['M1','M2'])],[media('M1','R1',vals=[120,85,None],confidence=[95,95,0]),media('M2','R1',vals=[None,None,45],confidence=[0,0,95])],[claim('M1','M2',t=40)]); p=snap(s); assert bound(p)==0 and p['features'][0]['numeric_support_coverage']==1 and p['features'][0]['partial_support_count']==2


def test_revision_preserves_past():
    s=station([report(1,media=['M1'])],[media('M1','R1')]); old=snap(s,50)
    r=report(2,70,vals=[100,105,45],media=['M2']); r.update(contributor='C1',revision=2); s['reports'].append(r); s['media'].append(media('M2','R2',70,vals=[100,105,45])); assert snap(s,50)==old and snap(s,75)['eligible_report_ids']==['R2']


def test_ineligible_and_infeasible_reports():
    p=snap(station([report(1,eligible=False),report(2,vals=[600,600,0])],[])); assert p['visible_report_count']==2 and p['eligible_report_ids']==[]


@pytest.mark.parametrize('mutation', ['hidden','duplicate','bad_ref','future_version','early_media','early_claim','bad_retraction','negative','video_limit','bad_revision'])
def test_invalid_public_contract(mutation):
    s=fixture()
    if mutation=='hidden': s['media'][0]['true_origin_group']='hidden'
    if mutation=='duplicate': s['reports'].append(deepcopy(s['reports'][0]))
    if mutation=='bad_ref': s['media'][0]['report_id']='bad'
    if mutation=='future_version': s['media'][0]['claimed_version_minute']=100
    if mutation=='early_media': s['media'][0]['delivery_minute']=30
    if mutation=='early_claim': s['comparisons']['RICH'][1]['visible_minute']=50
    if mutation=='bad_retraction': s['comparisons']['RICH'][1]['retracted_minute']=60
    if mutation=='negative': s['reports'][0]['values'][0]=-1
    if mutation=='video_limit': s['media'][0].update(modality='VIDEO',duration_seconds=31)
    if mutation=='bad_revision': s['reports'][0]['revision']=2
    with pytest.raises(ValueError): snap(s)


def test_causal_nominal_no_accidental_divergence():
    rates={**POL['rates_percent']['MIXED'],'source_error':0,'coordinated_station':0,'ordinary_report_error':0,'intentional_report_error':0,'primary_media':100,'missing_field':0,'wrong_read':0,'unknown_context':0,'late_media':0}
    for seed in range(10):
        s,z=gen.generate_station(seed,'ST-0001',2,rates,POL); assert all(r['values']==z['truth'] for r in s['reports']); assert all(q.intrinsic(s,z).values()); assert all(f['full_support_count']>0 for f in snap(s,1000)['features'])


def test_random_stream_isolation():
    r=POL['rates_percent']['MIXED']; a1,b1=gen.generate_station(123,'ST-0001',3,r,POL)
    a2,b2=gen.generate_station(123,'ST-0001',3,{**r,'primary_media':0,'extra_media':100,'wrong_read':100},POL)
    assert b1['truth']==b2['truth'] and b1['sources']==b2['sources'] and b1['reports']==b2['reports']; assert [r['values'] for r in a1['reports']]==[r['values'] for r in a2['reports']]


def test_coherent_manipulation_not_authenticity():
    rates={**POL['rates_percent']['MIXED'],'coordinated_station':100,'ordinary_report_error':0,'intentional_report_error':0,'primary_media':100,'source_error':0}
    s,z=gen.generate_station(123,'ST-0001',1,rates,POL); assert all(q.intrinsic(s,z).values()); assert all(r['values']!=z['truth'] for r in s['reports']); assert any(r['intentional'] for r in z['reports'])


def test_public_measurement_arms_share_reports_and_media():
    s,z=gen.generate_station(123,'ST-0001',3,POL['rates_percent']['MIXED'],POL); assert a.validate(s); p=snap(s,1000,'SPARSE'); l=snap(s,1000,'LATE'); assert p['snapshot_sha256']==l['snapshot_sha256']; assert p['features']==l['features']; assert p['hypotheses']==l['hypotheses']


def test_stable_keyed_draw_and_profile():
    assert gen.draw(5,'electoral_truth','x')==gen.draw(5,'electoral_truth','x')
    alloc={'world_id':'W','seed':123,'stratum':'MIXED'}; s,z=gen.generate_world(alloc,POL); assert [sum(len(x['sources'])==i for x in z['stations']) for i in (1,2,3)]==[6,15,9]; assert (s,z)==gen.generate_world(alloc,POL)


def test_frozen_plan_and_role(tmp_path):
    v,d=q.compute_plan(CONFIG); assert len(d['allocation'])==12 and len({s for w in d['allocation'] for s in w['station_seeds']})==360
    r=q.plan(CONFIG,tmp_path/'plan'); assert r['plan_sha256']==digest(v)
    with pytest.raises(ValueError,match='Role locked'): q.prepare(CONFIG,tmp_path/'plan',r['plan_sha256'],'EVALUATION',tmp_path/'bad')
    assert not (tmp_path/'bad').exists()


def test_frozen_policy_reject(tmp_path):
    path=tmp_path/'policy.json'; path.write_text(json.dumps({**POL,'master_seed':1}))
    with pytest.raises(ValueError,match='Frozen'): q.compute_plan(path)


def test_release_guard_before_io():
    with pytest.raises(ValueError,match='release'): q.score(None,None,None,None,None,None,None,None,1000)
