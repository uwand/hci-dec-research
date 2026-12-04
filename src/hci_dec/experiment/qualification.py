"""Step 5.1 role-separated, bounded risk qualification, never a held-out run.

Trusted operator controls external digests and the single independent pass.
The Phase 4 DEVELOPMENT slot is reused as storage for a separate logical
QUALIFICATION role in a different design; it cannot enter the new fit API.
"""
from copy import deepcopy
from pathlib import Path
import math
import os
import tempfile
from . import protocol as p, features as f, labels as l, dataset as d
from . import risk_models as r, qualification_models as q
from .artifacts import (canonical_bytes, digest, sha, parse, safe_file, fresh_bundle,
                        read_bundle, predictor_values, identity, FEATURE_IDS, hash_value)

VERSION='risk-qualification-0.1'
SCOPE='PHASE5_RISK_QUALIFICATION_NOT_FINAL_H1_EVALUATION'
ROLES=('TRAIN','DEVELOPMENT','CALIBRATION','QUALIFICATION')
HISTORICAL={'step4_1_protocol_smoke.json':'46f9dc0612f7e4547eb81560df86b09463058992cdfc590e3060813dd260f510',
            'step4_1_protocol_candidate.json':'2067b83dd3e467e9a35c02f554142c006bd8d290c5a7f790cf8bb17e191053d7',
            'step4_5_protocol_stream.json':'6374c8646b67160e003103ede4db4a2a7c06cb7993860ebc2890d1a36efd6cc3'}
POLICY_SHA='27925f8a8203dfa75c533c604e5d006256e9f0d6c7247b1b7fc10be40f9b6e5c'
ASOF=1001


def producer():
    root=Path(__file__).resolve().parent
    names=('qualification.py','qualification_models.py','qualification_cli.py','protocol.py','features.py','labels.py','dataset.py','artifacts.py','risk_models.py')
    return {n:sha((root/n).read_text(encoding='utf-8').encode('utf-8')) for n in names}


def persist(path,value):
    with Path(path).open('xb') as stream:
        stream.write(canonical_bytes(value)); stream.flush(); os.fsync(stream.fileno())


def envelope(kind,plan,body):
    return {'version':VERSION,'kind':kind,'scope':SCOPE,'plan_sha256':plan,'producer':producer(),
            'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'scientific_qualification':False,'body':body}


def load_json(root,name,expected):
    hash_value(expected,'external artifact')
    raw=safe_file(Path(root).absolute(),name).read_bytes(); value=parse(raw)
    p.require(sha(raw)==expected and raw==canonical_bytes(value),'Qualification artifact digest mismatch')
    return value


def read_artifact(root,kind,expected,ph):
    v=load_json(root,kind+'.json',expected)
    p.require(set(v)=={'version','kind','scope','plan_sha256','producer','held_out_generation_allowed','held_out_evaluation_allowed','scientific_qualification','body'},'Unexpected qualification artifact fields')
    p.require(v==envelope(kind,ph,v['body']),'Qualification artifact scope/producer mismatch')
    p.require({x.name for x in Path(root).iterdir()}=={kind+'.json'},'Unexpected artifact inventory')
    return v


def write_artifact(out,kind,value,inputs):
    with fresh_bundle(out,inputs) as stage: persist(stage/(kind+'.json'),value)
    return summary(value)


def summary(v,verified=False):
    result={'result':'PASS','kind':v['kind'],'scope':SCOPE,'artifact_sha256':digest(v),
            'plan_sha256':v['plan_sha256'],'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'scientific_qualification':False}
    b=v['body']; kind=v['kind']
    if kind=='selection':
        result.update(selected_fusion=b['selected_fusion'],strongest_individual=b['strongest_individual'],fit_attempts=b['fit_attempts'],selection_ap={k:m['selection']['equal_regime_ap'] for k,m in b['models'].items()})
    elif kind=='calibration': result.update(selected_fusion=b['selected_fusion'],calibrated_methods=sorted(b['mappings']))
    elif kind=='commit': result.update(report_count=len(b['predictions']),prediction_sha256=digest(b['predictions']))
    elif kind=='report': result.update(qualification_status=b['qualification_status'],selected_fusion=b['selected_fusion'],strongest_individual=b['strongest_individual'],gates=b['gates'],h1_diagnostic=b['h1_diagnostic'],calibration_status={k:v['status'] for k,v in b['calibration_checks'].items()})
    if verified: result['verification_status']='RISK_QUALIFICATION_REPLAY_MATCH'
    return result


def compute_plan(config):
    config=Path(config); policy=parse(config.read_bytes())
    p.require(digest(policy)==POLICY_SHA,'Qualification policy differs from frozen budget')
    old={}
    for name,h in HISTORICAL.items():
        v=parse((config.parent/name).read_bytes()); p.require(digest(v)==h,'Historical protocol differs from audited design')
        old[name]=p.build_design(v)
    base=old['step4_1_protocol_candidate.json']['protocol']
    designs={}
    for j,(role,n) in enumerate((('fit',policy['fit_replicates_per_regime']),('qualification',policy['qualification_replicates_per_regime']),('pilot',policy['reserved_pilot_replicates_per_regime']))):
        cfg=deepcopy(base); cfg.update(study_id='HCI51-'+role.upper(),study_seed=policy['study_seed']+j,purpose='ENGINEERING')
        cfg['base_config']['stations']['count']=policy['stations_per_world']
        cfg['replicates']={k:(n if k in p.OPEN_PARTITIONS and (role=='fit' or k=='DEVELOPMENT') else 1) for k in p.PARTITIONS}
        designs[role]=p.build_design(cfg)
    seeds=set(); ids=set()
    for design in [*old.values(),*designs.values()]:
        s={a['seed'] for a in design['allocation']}; i={a['world_id'] for a in design['allocation']}
        p.require(not seeds.intersection(s) and not ids.intersection(i),'Qualification allocation overlap'); seeds|=s; ids|=i
    return {'version':VERSION,'scope':SCOPE,'policy':policy,'producer':producer(),
            'historical_design_sha256':{k:digest(v) for k,v in old.items()},'designs':{k:digest(v) for k,v in designs.items()},
            'logical_roles':{**{k:{'design':'fit','partition':k,'generation_allowed':True} for k in ROLES[:3]},
                'QUALIFICATION':{'design':'qualification','partition':'DEVELOPMENT','generation_allowed':True},
                'PRECISION_PILOT':{'design':'pilot','partition':'DEVELOPMENT','generation_allowed':False}},
            'held_out_generation_allowed':False,'held_out_evaluation_allowed':False},designs


def build_plan(config,out):
    value,designs=compute_plan(config)
    with fresh_bundle(out,(config,)) as stage:
        persist(stage/'plan.json',value)
        for k,v in designs.items(): persist(stage/(k+'.json'),v)
    return {'result':'PASS','plan_sha256':digest(value),'designs':value['designs'],'logical_roles':value['logical_roles'],'held_out_generation_allowed':False,'held_out_evaluation_allowed':False}


def read_plan(config,root,ph):
    value=load_json(root,'plan.json',ph); expected,designs=compute_plan(config)
    p.require(value==expected,'Qualification plan replay mismatch')
    p.require({x.name for x in Path(root).iterdir()}=={'plan.json','fit.json','qualification.json','pilot.json'},'Unexpected plan inventory')
    for k,v in designs.items():
        p.require(load_json(root,k+'.json',value['designs'][k])==v,'Qualification design replay mismatch')
    return value,designs


def route(config,plan,ph,role):
    p.require(role in ROLES,'Role not authorized for Step 5.1')
    meta,designs=read_plan(config,plan,ph); slot=meta['logical_roles'][role]; name=slot['design']
    return Path(plan)/(name+'.json'),meta['designs'][name],slot['partition'],designs[name],meta['policy']


def prepare_data(config,plan,ph,role,out):
    design,h,part,_,_=route(config,plan,ph,role)
    with fresh_bundle(out,(plan,config)) as stage:
        partition=p.generate_partition(design,h,part,stage/'worlds')
        feat=f.build_features(design,h,part,stage/'worlds',stage/'features')
        result={'result':'PASS','role':role,'plan_sha256':ph,'design_sha256':h,'partition_manifest_sha256':partition['plan_manifest_sha256'],'feature_manifest_sha256':feat['manifest_sha256'],'row_count':feat['row_count'],'dataset_manifest_sha256':None,'class_counts':None}
        if role!='QUALIFICATION':
            lab=l.release_labels(design,h,part,stage/'worlds',partition['plan_manifest_sha256'],stage/'features',feat['manifest_sha256'],ASOF,ASOF,stage/'labels')
            ds=d.build_dataset(design,h,part,stage/'features',feat['manifest_sha256'],stage/'labels',lab['manifest_sha256'],ASOF,stage/'dataset')
            result.update(dataset_manifest_sha256=ds['manifest_sha256'],class_counts=ds['class_counts'])
        persist(stage/'data-summary.json',result)
    return result


def pop_from_rows(rows,design,part):
    regime={a['world_id']:a['regime_id'] for a in design['allocation'] if a['partition']==part}
    p.require(all(row['world_id'] in regime for row in rows),'Unallocated risk row')
    return {'vectors':[predictor_values(row) for row in rows],'labels':[row['label'] for row in rows],
            'regimes':[regime[row['world_id']] for row in rows],'worlds':[row['world_id'] for row in rows]}


def load_population(config,plan,ph,role,root,expected):
    p.require(role in ROLES[:3],'Qualification cannot enter fitting or selection')
    design,h,part,allocation,_=route(config,plan,ph,role)
    records=d.load_dataset(design,h,part,Path(root)/'dataset',expected,purpose=p.ROLES[part],as_of_minute=ASOF)
    m,rows=read_bundle(Path(root)/'dataset','DATASET',expected)
    p.require(len(records)==len(rows),'Dataset population mismatch')
    return pop_from_rows(rows,allocation,part),{'role':role,'design_sha256':h,'dataset_manifest_sha256':expected,'rows_sha256':m['rows_sha256'],'rows':len(rows),'class_counts':m['class_counts']}


def select(config,plan,ph,train,th,development,dh):
    tr,ts=load_population(config,plan,ph,'TRAIN',train,th); dev,ds=load_population(config,plan,ph,'DEVELOPMENT',development,dh)
    # Same all-regime TRAIN for every supervised architecture, primary S1/S2 for selection.
    p.require(set(tr['labels'])=={0,1} and all(set(dev['labels'][i] for i in q.indices(dev,g))=={0,1} for g in q.PRIMARY),'Insufficient TRAIN or DEVELOPMENT classes')
    models={}; attempts=0
    for method in (*q.METHODS,*q.ABLATIONS):
        search=[]; model=None
        if method in (*q.SUPERVISED,*q.ABLATIONS):
            pre=q.fit_pre(tr['vectors'],method); x=q.matrix(tr['vectors'],pre); choices=[]
            for ridge,weight in r.GRID:
                fitted=q.fit(x,tr['labels'],pre,ridge,weight); scores=q.ranks(method,dev['vectors'],fitted); ap=q.ap_contrast_input(dev,scores)
                p.require(ap['equal_regime_ap'] is not None,'Undefined selection objective')
                choices.append((ap['equal_regime_ap'],fitted,scores)); search.append({'ridge':ridge,'positive_weight':weight,'ap':ap}); attempts+=1
            _,model,scores=min(choices,key=lambda v:(-v[0],-v[1]['ridge'],v[1]['positive_weight']))
        else: scores=q.ranks(method,dev['vectors'])
        ap=q.ap_contrast_input(dev,scores); ix=q.indices(dev); y=[dev['labels'][i] for i in ix]; ss=[scores[i] for i in ix]
        point=r.operating_point(y,ss) if ap['equal_regime_ap'] is not None else None
        models[method]={'model':model,'search':search,'selection':ap,'operating_point':point,'diagnostics':q.diagnostics(dev,scores,point)}
    p.require(attempts==36,'Search budget exceeded or incomplete')
    # Architecture tie prefers historical, then smaller expansion. No qualification data.
    selected=min(q.FUSIONS,key=lambda k:(-models[k]['selection']['equal_regime_ap'],q.FUSIONS.index(k)))
    available=[k for k in r.INDIVIDUAL if models[k]['selection']['equal_regime_ap'] is not None]
    p.require(available,'No defined individual comparator'); strongest=min(available,key=lambda k:(-models[k]['selection']['equal_regime_ap'],k))
    return envelope('selection',ph,{'sources':[ts,ds],'selected_fusion':selected,'strongest_individual':strongest,'models':models,'fit_attempts':attempts,
        'selection_rule':'EQUAL_REGIME_POOLED_AP_S1_S2_THEN_FIXED_TIES','fit_population':'ALL_TRAIN_REGIMES','feature_ids':list(FEATURE_IDS),
        'ap_policy':'GROUPED_TIES_NO_POSITIVES_OR_MISSING_SCORE_NULL_ALL_POSITIVE_ONE_NO_REGIME_DROPPING',
        'feature_audit':{'TRAIN':q.feature_audit(tr),'DEVELOPMENT':q.feature_audit(dev)}})


def calibrate(config,plan,ph,selection,sh,calibration,ch):
    s=read_artifact(selection,'selection',sh,ph)['body']; pop,source=load_population(config,plan,ph,'CALIBRATION',calibration,ch)
    ix=q.indices(pop); primary=q.subset(pop,ix); y=primary['labels']; p.require(set(y)=={0,1},'Insufficient CALIBRATION classes')
    baseline={}
    for g in q.PRIMARY:
        yy=[pop['labels'][i] for i in q.indices(pop,g)]; p.require(set(yy)=={0,1},'Calibration reference requires both classes per regime'); baseline[g]=r.rounded(sum(yy)/len(yy))
    mappings={}
    for method in ('LOGISTIC','SVM',s['selected_fusion']):
        raw=q.ranks(method,primary['vectors'],s['models'][method]['model']); mapping=r.fit_calibrator(raw,y)
        mappings[method]={'mapping':mapping,'fit_metrics':r.calibration_metrics(y,[r.calibrated_probability(v,mapping) for v in raw])}
    return envelope('calibration',ph,{'selection_sha256':sh,'source':source,'selected_fusion':s['selected_fusion'],'mappings':mappings,
        'fixed_prevalence_reference_by_regime':baseline,'target':'POOLED_S1_S2_REPORTS_ONLY','out_of_scope':'OTHER_REGIMES_NOT_CALIBRATION_QUALIFIED'})


def commit(config,plan,ph,selection,sh,calibration,ch,qualification,fh):
    design,h,part,allocation,_=route(config,plan,ph,'QUALIFICATION')
    s=read_artifact(selection,'selection',sh,ph)['body']; c=read_artifact(calibration,'calibration',ch,ph)['body']
    p.require(c['selection_sha256']==sh and c['selected_fusion']==s['selected_fusion'],'Calibration selection mismatch')
    fm,rows=read_bundle(Path(qualification)/'features','FEATURES',fh)
    p.require(fm['design_sha256']==h and fm['partition']==part and fm['producer']==f.producer() and fm['cutoff_minute']==1000,'Qualification feature role mismatch')
    p.require([v['world_id'] for v in fm['public_sources']]==[a['world_id'] for a in allocation['allocation'] if a['partition']==part],'Qualification feature allocation mismatch')
    p.require(fm['snapshot_count']==allocation['station_counts'][part],'Qualification snapshot count mismatch')
    # Verify features from public inputs; no label or restricted access here.
    f.verify_features(design,h,part,Path(qualification)/'worlds',Path(qualification)/'features',fh)
    next_regime={a['world_id']:a['regime_id'] for a in allocation['allocation'] if a['partition']==part}
    vs=[predictor_values(row) for row in rows]; methods=(*r.INDIVIDUAL,s['selected_fusion']); predictions=[]
    columns={k:q.ranks(k,vs,s['models'][k]['model']) for k in methods}
    for i,row in enumerate(rows):
        output={}
        for k in methods:
            raw=columns[k][i]; point=s['models'][k]['operating_point']; threshold=point['threshold'] if point is not None else None
            output[k]={'raw_score':raw,'alert':None if raw is None or point is None else threshold is not None and raw>=threshold,
                       'probability':r.calibrated_probability(raw,c['mappings'][k]['mapping']) if k in c['mappings'] else None}
        predictions.append({'identity':list(identity(row)),'feature_sha256':digest(row),'predictions':output,'probability_scope':'S1_S2_TARGET' if next_regime[row['world_id']] in q.PRIMARY else 'OUT_OF_TARGET_EXTRAPOLATION'})
    return envelope('commit',ph,{'selection_sha256':sh,'calibration_sha256':ch,'feature_manifest_sha256':fh,'design_sha256':h,'cutoff_minute':1000,'predictions':predictions})


def score(config,plan,ph,selection,sh,calibration,ch,qualification,fh,commit_path,kh,partition_hash,release):
    p.require(type(release) is int and release==ASOF,'Qualification release must follow cutoff at frozen tick 1001')
    committed=read_artifact(commit_path,'commit',kh,ph)
    p.require(committed==commit(config,plan,ph,selection,sh,calibration,ch,qualification,fh),'Qualification commitment differs from public replay')
    design,h,part,allocation,policy=route(config,plan,ph,'QUALIFICATION')
    # Only after persistent external commitment verified does the release authority read labels.
    lm,data=l.compute_release(design,h,part,Path(qualification)/'worlds',partition_hash,Path(qualification)/'features',fh,release,release)
    labels=[parse(line) for line in data.splitlines()]; _,rows=read_bundle(Path(qualification)/'features','FEATURES',fh)
    predictions=committed['body']['predictions']; p.require(len(rows)==len(labels)==len(predictions),'Qualification population mismatch')
    joined=[]
    for row,label,pred in zip(rows,labels,predictions):
        p.require(identity(row)==identity(label)==tuple(pred['identity']) and digest(row)==label['feature_sha256']==pred['feature_sha256'],'Qualification label/commit binding mismatch')
        joined.append({**row,'label':label['label']})
    pop=pop_from_rows(joined,allocation,part); s=read_artifact(selection,'selection',sh,ph)['body']; c=read_artifact(calibration,'calibration',ch,ph)['body']; selected=s['selected_fusion']; strongest=s['strongest_individual']
    methods=(*r.INDIVIDUAL,selected); diags={}; checks={}; worlds={g:[a['world_id'] for a in allocation['allocation'] if a['partition']==part and a['regime_id']==g] for g in q.PRIMARY}
    for k in methods:
        raw=[row['predictions'][k]['raw_score'] for row in predictions]; diags[k]=q.diagnostics(pop,raw,s['models'][k]['operating_point'])
        if k in c['mappings']:
            probs=[row['predictions'][k]['probability'] for row in predictions]; checks[k]=q.calibration_check(pop,probs,c['fixed_prevalence_reference_by_regime'],policy['qualification_limits'],worlds)
            diags[k]['calibration_by_regime']={g:r.calibration_metrics([pop['labels'][i] for i in q.indices(pop,g)],[probs[i] for i in q.indices(pop,g)]) for g in sorted(set(pop['regimes']))}
    ap1=diags[selected]['ap_estimand']['equal_regime_ap']; ap0=diags[strongest]['ap_estimand']['equal_regime_ap']; qualified=all(v['status']=='PASS' for v in checks.values())
    world_counts=[{'world_id':a['world_id'],'regime':a['regime_id'],'rows':pop['worlds'].count(a['world_id']), 'positive':sum(y for y,w in zip(pop['labels'],pop['worlds']) if w==a['world_id'])} for a in allocation['allocation'] if a['partition']==part]
    return envelope('report',ph,{'selection_sha256':sh,'calibration_sha256':ch,'commit_sha256':kh,'partition_manifest_sha256':partition_hash,'label_manifest_sha256':digest(lm),'label_rows_sha256':lm['rows_sha256'],
        'selected_fusion':selected,'strongest_individual':strongest,'world_counts':world_counts,'diagnostics':diags,'calibration_checks':checks,
        'qualification_status':'TARGET_CALIBRATION_CRITERIA_MET' if qualified else 'TARGET_CALIBRATION_NOT_QUALIFIED',
        'gates':{'G02':'REVIEW_REQUIRED_FINAL_ESTIMAND_AND_RESAMPLING_STEP5_6','G03':'REVIEW_REQUIRED_OTHER_REGIMES_AND_INDEPENDENT_REVIEW' if qualified else 'BLOCKED_CALIBRATION_CRITERIA'},
        'h1_diagnostic':{'equal_regime_pooled_ap_difference':None if ap1 is None or ap0 is None else r.rounded(ap1-ap0),'scope':'QUALIFICATION_DIAGNOSTIC_NOT_H1_TEST'},
        'qualification_passes_used':1,'reselection_allowed_on_qualification':False,'other_regimes':'DESCRIPTIVE_OUT_OF_TARGET_ONLY'})


def verify_artifact(kind,expected,path,computed,ph):
    actual=read_artifact(path,kind,expected,ph)
    p.require(actual==computed,'Qualification artifact differs from replay')
    return summary(actual,True)
