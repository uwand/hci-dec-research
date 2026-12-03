"""Step 4.6: independent denominator checks and persistent commit gates."""
from copy import deepcopy
import shutil
import pytest
from hci_dec.experiment import evaluation_public as pub, evaluation_restricted as ev, evaluation_metrics as em
from hci_dec.experiment import consensus_models as cm, consensus_training as ct, protocol as p
from hci_dec.experiment.artifacts import canonical_bytes,digest,parse
from test_hybrid_risk import context,report,ev as evidence,origin
from test_experiment_supervised_data import design,bundles
from test_experiment_risk_models import inputs,fitted
from test_experiment_adaptive_learning import stream_inputs,executed


@pytest.mark.parametrize('partition',['TRAIN','CALIBRATION','EVALUATION','ROBUSTNESS'])
def test_role_guard(partition):
    with pytest.raises(ValueError,match='Held-out'): pub.engineering_design('missing','x',partition)


def test_candidate_locked(design,tmp_path):
    root,lock,h=design; v=p.load_frozen(lock,h)['protocol']; v['purpose']='CANDIDATE_STUDY'; config=tmp_path/'candidate.json'; config.write_bytes(canonical_bytes(v)); out=tmp_path/'lock.json'; nh=p.freeze_protocol(config,out)['design_sha256']
    with pytest.raises(ValueError,match='Engineering design required'): pub.engineering_design(out,nh,'DEVELOPMENT')


def test_all_case_denominator():
    t={'A':1}; d=em.station_metrics([(pub.outcome('VALIDATED',t),t),(pub.outcome('VALIDATED',{'A':2}),t),(pub.outcome('ABSTAIN'),t),(pub.outcome(failure='INVALID_VECTOR'),t)])
    assert (d['stations'],d['coverage'],d['conditional_error'],d['wrong_validation_incidence'],d['failure_rate'],d['infeasible_rate'])==(4,.5,.5,.25,.25,.25)


@pytest.mark.parametrize('status',['ABSTAIN','REVIEW','PROVISIONAL','UNRESOLVED'])
def test_zero_coverage(status):
    d=em.station_metrics([(pub.outcome(status),{'A':1})]); assert d['coverage']==0 and d['conditional_error'] is None and d['wrong_validation_incidence']==0
    assert em.matched_contrast(d,d)['difference'] is None


@pytest.mark.parametrize('a,b,expected',[(.7,.71,'MATCHED_WITHIN_ENGINEERING_TOLERANCE'),(.7,.9,'COVERAGE_NOT_MATCHED'),(0,.5,'ZERO_COVERAGE_OR_EMPTY_POPULATION')])
def test_coverage_comparison(a,b,expected):
    x={'coverage':a,'conditional_error':.1 if a else None,'failure_counts':{}};y={'coverage':b,'conditional_error':.3,'failure_counts':{}}
    assert em.matched_contrast(x,y)['reason']==expected


def test_failure_does_not_become_valid_contrast():
    x={'coverage':.5,'conditional_error':.2,'failure_counts':{'TIMEOUT':1}}; y={**x,'failure_counts':{}}
    assert em.matched_contrast(x,y)['reason']=='EXECUTION_FAILURE'


def test_undefined_pairs_and_stratified_mean():
    rows=[{'world_id':'a','regime':'S1','difference':None},{'world_id':'b','regime':'S1','difference':.4},{'world_id':'c','regime':'S2','difference':.1},{'world_id':'d','regime':'S2','difference':.3}]
    x=em.paired_summary(rows,['S1','S2']); assert x['equal_regime_mean']==.3 and x['descriptive_bootstrap_95'] is None and not x['complete_world_population']
    rows[0]['difference']=.2; x=em.paired_summary(rows,['S1','S2']); assert x['equal_regime_mean']==.25 and x['descriptive_bootstrap_95'] is not None and x==em.paired_summary(rows,['S1','S2'])
    assert em.paired_summary(rows,['S1','S3'])['equal_regime_mean'] is None
    with pytest.raises(ValueError,match='Duplicate'): em.paired_summary(rows+rows,['S1','S2'])


def test_holm_complete_family_only():
    assert em.holm(dict(zip(['H1','H2','H3','H4','H5'],[.01,.02,.03,.04,.9])))=={'H1':.05,'H2':.08,'H3':.09,'H4':.09,'H5':.9}
    with pytest.raises(ValueError): em.holm({'H1':.01})
    with pytest.raises(ValueError): em.holm(dict.fromkeys(['H1','H2','H3','H4','H5'],None))


@pytest.mark.parametrize('field,check', [('scope','scope'),('references','report_and_evidence_references'),('provenance','provenance'),('alternatives','alternatives'),('rule','decision_rule'),('versions','versions'),('feasibility','feasibility')])
def test_checklist_rejects_false_claims(field,check):
    c=context(report('r1',evidence=['e1']),report('r2',evidence=['e2']),evidence=[evidence('e1','r1',q=1),evidence('e2','r2',q=1)],origins=[origin('r1','r2')]); cert=cm.predict_context(c,[.7,.05])['explanation_certificate']; bad=deepcopy(cert)
    assert set(pub.checklist(c,cert,cert).values())=={'CORRECT'}
    if field=='scope': bad['station_id']='wrong'
    elif field=='references': bad['observation_manifest']['evidence_sha256']['invented']='x'
    elif field=='provenance': bad['observation_manifest']['disclosed_origin_pairs']=[]
    elif field=='alternatives': bad['consensus']['outside_hypothesis']['probability_defined']=False
    elif field=='rule': bad['decision_trace']['status']='VALIDATED'
    elif field=='versions': bad['versions']['CONSENSUS']='wrong'
    else: bad['consensus']['decision']['explanation']['constraint_checks']=[]
    assert pub.checklist(c,bad,cert)[check]=='INCORRECT'


def test_explanation_denominator():
    m=ev.explanation_metrics([dict.fromkeys(pub.CHECKLIST,'CORRECT'),None]); assert m['verified_completeness']==.5 and m['unavailable']==7


@pytest.fixture(scope='module')
def eval_args(bundles,fitted):
    lock,h,_,train,th,*_=bundles['TRAIN']; _,_,_,dev,dh,*_=bundles['DEVELOPMENT']; co=lock.parent/'eval-consensus'; coh=ct.fit(lock,h,train,th,1001,co)['artifact_sha256']; sel,sh,cal,mh=fitted
    return (lock,h,'DEVELOPMENT',dev,sel,sh,cal,mh,co,coh,1001,'fixed'),dh


@pytest.fixture(scope='module')
def committed(eval_args):
    args,_=eval_args; out=args[0].parent/'evaluation-public'; x=pub.commit(*args,out=out); return out,x['manifest_sha256']


def test_public_without_restricted_files(eval_args,committed,tmp_path):
    args,_=eval_args; path,h=committed; public=tmp_path/'public-only'; shutil.copytree(args[3],public,ignore=shutil.ignore_patterns('restricted','run_manifest.json','plan_manifest.json','scenario.yaml')); new=list(args); new[3]=public
    m,rows=pub.verify_commit(*new,path=path,expected=h); assert m['snapshot_count']==len(rows)==36
    assert all('truth' not in x and 'report_labels' not in x for x in rows)


def test_early_or_tampered_commit_before_truth(eval_args,committed,tmp_path,monkeypatch):
    args,dh=eval_args; path,h=committed
    def forbidden(*a,**k): pytest.fail('Restricted store accessed before commit verification')
    monkeypatch.setattr(ev,'verify_partition',forbidden)
    with pytest.raises(ValueError,match='Truth release'): ev.score(*args,commit=path,expected_commit=h,expected_partition=dh,release=1000,out=tmp_path/'early')
    with pytest.raises(ValueError,match='digest'): ev.score(*args,commit=path,expected_commit='0'*64,expected_partition=dh,release=1001,out=tmp_path/'invalid')
    assert not (tmp_path/'early').exists() and not (tmp_path/'invalid').exists()


def test_rehashed_prediction_rejected(eval_args,committed,tmp_path):
    args,_=eval_args; path,h=committed; dest=tmp_path/'tamper'; shutil.copytree(path,dest); m=parse((dest/'manifest.json').read_bytes()); rows=parse((dest/'predictions.json').read_bytes()); rows[0]['decisions']['HCI-DEC']['status']='VALIDATED'; (dest/'predictions.json').write_bytes(canonical_bytes(rows)); m['predictions_sha256']=digest(rows); (dest/'manifest.json').write_bytes(canonical_bytes(m))
    with pytest.raises(ValueError,match='replay'): pub.verify_commit(*args,path=dest,expected=digest(m))


def test_score_and_replay(eval_args,committed,tmp_path):
    args,dh=eval_args; path,h=committed; out=tmp_path/'score'; result=ev.score(*args,commit=path,expected_commit=h,expected_partition=dh,release=1001,out=out)
    assert result['snapshot_count']==36 and result['scientific_qualification'] is False
    assert result['endpoints']['H3']['equal_regime_mean'] is None
    assert ev.verify_score(*args,commit=path,expected_commit=h,expected_partition=dh,release=1001,run_dir=out,expected_score=result['manifest_sha256'])['verification_status']=='RESTRICTED_SCORE_REPLAY_MATCH'
    with pytest.raises(ValueError,match='digest'): ev.verify_score(*args,commit=path,expected_commit=h,expected_partition=dh,release=1001,run_dir=out,expected_score='0'*64)


def test_wrong_partition_manifest(eval_args,committed,tmp_path):
    args,dh=eval_args; path,h=committed
    with pytest.raises(ValueError,match='External partition'): ev.score(*args,commit=path,expected_commit=h,expected_partition='0'*64,release=1001,out=tmp_path/'wrong')
    assert not (tmp_path/'wrong').exists()


def test_trajectory_counts():
    truth={'A':1}; items=[]
    for t,d in [(0,pub.outcome('VALIDATED',{'A':2})),(20,pub.outcome('VALIDATED',truth)),(60,pub.outcome('ABSTAIN'))]: items.append(({'world_id':'a','station_id':'s','cutoff_minute':t,'decisions':{'B1':d}},{'truth':truth}))
    x=ev.trajectory(items)['B1']; assert x['incorrect_validation_grid_minutes']==20 and x['first_correct_validation_cutoffs']==[20] and x['validation_reversals']==2


def test_adaptive_rescore(stream_inputs,executed):
    a=stream_inputs; path,s=executed; result=ev.adaptive_audit(*a[:4],path,s['manifest_sha256'],a[9],a[11],a[13]); assert result['post_shift_report_weighted_static_minus_guarded']==s['post_shift_static_minus_guarded_brier'] and result['post_shift_world_count']==2
    with pytest.raises(ValueError,match='digest'): ev.adaptive_audit(*a[:4],path,'0'*64,a[9],a[11],a[13])


def test_sequential_commit_and_score(eval_args,tmp_path):
    args,dh=eval_args; args=(*args[:-1],'sequential'); public=tmp_path/'sequential'; m=pub.commit(*args,out=public)
    assert m['snapshot_count']==36*5
    out=tmp_path/'score'; result=ev.score(*args,commit=public,expected_commit=m['manifest_sha256'],expected_partition=dh,release=1001,out=out)
    s=parse((out/'summary.json').read_bytes()); assert s['sequential_diagnostics']['HCI-DEC']['stations']==36
    assert len(s['world_metrics'])==9*5 and result['snapshot_count']==180


@pytest.mark.parametrize('failure',['MISSING_OUTPUT','TIMEOUT','NUMERICAL_ERROR','EXECUTION_ERROR'])
def test_consensus_failure_separate(eval_args,monkeypatch,failure):
    args,_=eval_args; s,k,co=pub.models(args[0],args[1],*args[4:11]); c=context(report('r1'))
    def fail(*a):
        if failure=='MISSING_OUTPUT': return None
        if failure=='TIMEOUT': raise TimeoutError()
        if failure=='NUMERICAL_ERROR': raise ArithmeticError()
        raise RuntimeError()
    monkeypatch.setattr(cm,'predict_context',fail)
    x=pub.station_prediction(c,s,k,co)
    assert x['decisions']['HCI-DEC']==pub.outcome(failure=failure) and x['certificate'] is None
    assert em.station_metrics([(x['decisions']['HCI-DEC'],{'A':1,'B':2,'C':3})])['failure_rate']==1


def test_report_failure_is_missing_score(eval_args,monkeypatch):
    args,_=eval_args; s,k,co=pub.models(args[0],args[1],*args[4:11]); c=context(report('r1'))
    from hci_dec.experiment import risk_models as rm
    feature=next(pub.extract_context(c))
    monkeypatch.setattr(rm,'score',lambda *a: (_ for _ in ()).throw(TimeoutError()))
    pred=pub.risk_predictions(feature,s,k)['HCI-DEC']; assert pred['failure']=='TIMEOUT' and pred['raw_score'] is None
    m=em.report_metrics([1],[pred],s['models']['HCI-DEC']['operating_point']); assert m['pr_auc_ap'] is None and m['failure_counts']=={'TIMEOUT':1}


def test_score_rehash_rejected(eval_args,committed,tmp_path):
    args,dh=eval_args; path,h=committed; out=tmp_path/'score'; result=ev.score(*args,commit=path,expected_commit=h,expected_partition=dh,release=1001,out=out)
    m=parse((out/'manifest.json').read_bytes()); summary=parse((out/'summary.json').read_bytes()); summary['endpoints']['H2']['equal_regime_mean']=.99
    (out/'summary.json').write_bytes(canonical_bytes(summary)); m['files_sha256']['summary.json']=digest(summary); (out/'manifest.json').write_bytes(canonical_bytes(m))
    with pytest.raises(ValueError,match='replay'): ev.verify_score(*args,commit=path,expected_commit=h,expected_partition=dh,release=1001,run_dir=out,expected_score=digest(m))
