"""Role-separated, digest-anchored supervised risk model selection/calibration.

Only Step 4.2 datasets enter fitting. No world or restricted path argument.
The local trusted operator supplies the expected input and model digests.
"""
from pathlib import Path
import math
from .protocol import require, load_frozen, ROLES, _keys
from .artifacts import canonical_bytes, digest, sha, parse, safe_file, fresh_bundle, hash_value, minute, read_bundle, FEATURE_IDS
from .dataset import load_dataset
from . import risk_models as r

SCOPE = 'DEVELOPMENT_ONLY_NOT_H1_H5_EVALUATION'
PRIMARY = ('S1','S2')


def producer():
    root=Path(__file__).resolve().parent
    return {'version':r.VERSION,'source_sha256':{n:sha((root/n).read_text(encoding='utf-8').encode('utf-8')) for n in ('risk_models.py','risk_training.py','dataset.py','artifacts.py')},
            'numeric_precision':r.PRECISION,'optimizer':'DAMPED_NEWTON_L2_ALL_COEFFICIENTS','max_iterations':200,'gradient_tolerance':1e-8}


def population(design_path,h,partition,ds,dh,asof):
    records=load_dataset(design_path,h,partition,ds,dh,purpose=ROLES[partition],as_of_minute=asof)
    design=load_frozen(design_path,h)
    m,_=read_bundle(ds,'DATASET',dh)
    regimes={a['world_id']:a['regime_id'] for a in design['allocation'] if a['partition']==partition}
    return {'source':{'partition':partition,'manifest_sha256':dh,'rows_sha256':m['rows_sha256'],'row_count':len(records),'class_counts':m['class_counts']},
            'vectors':[v for _,v,_ in records],'labels':[y for _,_,y in records],
            'regimes':[regimes[i[1]] for i,_,_ in records]}


def primary(pop,ranks):
    indices=[i for i,g in enumerate(pop['regimes']) if g in PRIMARY]
    return [pop['labels'][i] for i in indices],[ranks[i] for i in indices]


def diagnostics(pop,ranks,point):
    return {'pooled_all':r.metrics(pop['labels'],ranks,point),
            'pooled_s1_s2':r.metrics(*primary(pop,ranks),point),
            'by_regime':{g:r.metrics([y for y,h in zip(pop['labels'],pop['regimes']) if h==g], [s for s,h in zip(ranks,pop['regimes']) if h==g],point) for g in sorted(set(pop['regimes']))}}


def compute_selection(design_path,h,train,th,development,dh,asof):
    minute(asof,'consumer cutoff')
    tr=population(design_path,h,'TRAIN',train,th,asof)
    dev=population(design_path,h,'DEVELOPMENT',development,dh,asof)
    require(set(tr['labels'])=={0,1},'TRAIN needs both classes')
    y,_=primary(dev,[0]*len(dev['labels']))
    require(set(y)=={0,1},'DEVELOPMENT S1/S2 needs both classes')
    models={}
    for method in r.METHODS:
        if method in r.SUPERVISED:
            pre=r.fit_preprocessor(tr['vectors'],method)
            candidates=[]
            for ridge,weight in r.GRID:
                model=r.fit_candidate(tr['vectors'],tr['labels'],method,ridge,weight,pre)
                ranks=r.scores(method,dev['vectors'],model)
                ap=r.average_precision(*primary(dev,ranks))
                require(ap is not None,'Supervised selection score unavailable')
                candidates.append((ap,model,ranks))
            # Maximum AP; tie: stronger regularization, lower class weight.
            best=min(candidates,key=lambda c:(-c[0],-c[1]['ridge'],c[1]['positive_weight']))
            _,model,ranks=best
            search=[{'ridge':m['ridge'],'positive_weight':m['positive_weight'],'pr_auc_ap':ap} for ap,m,_ in candidates]
        else:
            model=None
            ranks=r.scores(method,dev['vectors'])
            search=[]
        py,pr=primary(dev,ranks)
        ap=r.average_precision(py,pr)
        point=r.operating_point(py,pr) if ap is not None else None
        models[method]={'fitted_model':model,'candidate_search':search,'operating_point':point,
                        'selection_pr_auc_ap':ap,'development_diagnostics':diagnostics(dev,ranks,point)}
    eligible=[m for m in r.INDIVIDUAL if models[m]['selection_pr_auc_ap'] is not None]
    require(eligible,'No eligible individual comparator')
    comparator=min(eligible,key=lambda m:(-models[m]['selection_pr_auc_ap'],m))
    return {'kind':'RISK_SELECTION','scope':SCOPE,'design_sha256':h,'as_of_minute':asof,'producer':producer(),
            'feature_ids':list(FEATURE_IDS),'sources':{'TRAIN':tr['source'],'DEVELOPMENT':dev['source']},
            'selection_policy':{'primary_regimes':list(PRIMARY),'aggregation':'POOLED_REPORT_WEIGHTED_DEVELOPMENT_ONLY',
                'pr_auc':'AVERAGE_PRECISION_GROUPED_TIES_NO_POSITIVES_OR_MISSING_SCORES_NULL','candidate_grid':[{'ridge':a,'positive_weight':b} for a,b in r.GRID],
                'candidate_tie_break':'STRONGER_RIDGE_THEN_LOWER_POSITIVE_WEIGHT','comparator_tie_break':'LEXICOGRAPHIC_METHOD_ID',
                'threshold':'MIN_BALANCED_ERROR_HIGHER_THRESHOLD_TIE_BREAK_NULL_NO_ALERT'},
            'models':models,'strongest_individual':comparator}


def _finite(value):
    return type(value) in (int,float) and math.isfinite(value)


def validate_artifact(value, kind):
    """Validate prediction-critical contract; replay additionally checks all diagnostics."""
    common={'kind','scope','design_sha256','as_of_minute','producer','strongest_individual'}
    extra=({'feature_ids','sources','selection_policy','models'} if kind=='RISK_SELECTION' else
           {'selection_sha256','source','mappings','uncalibrated_detectors','calibration_policy','probability_semantics','qualification_status'})
    _keys(value,common|extra,'risk artifact')
    require(value['kind']==kind and value['scope']==SCOPE and value['producer']==producer(),'Model artifact kind/scope/producer mismatch')
    hash_value(value['design_sha256'],'design')
    minute(value['as_of_minute'],'artifact cutoff')
    require(value['strongest_individual'] in r.INDIVIDUAL,'Invalid individual comparator')
    if kind=='RISK_SELECTION':
        require(value['feature_ids']==list(FEATURE_IDS),'Feature order mismatch')
        _keys(value['sources'],('TRAIN','DEVELOPMENT'),'selection sources')
        _keys(value['models'],r.METHODS,'selected methods')
        for method,item in value['models'].items():
            _keys(item,('fitted_model','candidate_search','operating_point','selection_pr_auc_ap','development_diagnostics'),'selected model')
            ap=item['selection_pr_auc_ap']; point=item['operating_point']
            require(ap is None or (_finite(ap) and 0<=ap<=1),'Invalid selection AP')
            if point is not None:
                _keys(point,('threshold','balanced_error','rule'),'operating point')
                require((point['threshold'] is None or _finite(point['threshold'])) and _finite(point['balanced_error']) and 0<=point['balanced_error']<=1 and point['rule']=='RAW_SCORE_GE_THRESHOLD_NULL_NO_ALERT','Invalid operating point')
            require((ap is None)==(point is None),'Selection score/operating point mismatch')
            model=item['fitted_model']
            if method not in r.SUPERVISED:
                require(model is None and item['candidate_search']==[],'Unexpected fitted individual detector')
                continue
            require(ap is not None,'Missing supervised selection AP')
            _keys(model,('method','ridge','positive_weight','preprocessor','coefficients'),'fitted model')
            require(model['method']==method and (model['ridge'],model['positive_weight']) in r.GRID,'Invalid fitted candidate')
            pre=model['preprocessor']; names=r.feature_names(method)
            _keys(pre,('method','medians','observed_train_counts','feature_names','mean','scale'),'preprocessor')
            require(pre['method']==method and pre['feature_names']==names,'Preprocessor feature order mismatch')
            require(type(pre['medians']) is list and len(pre['medians'])==4 and all(_finite(v) and 0<=v<=1 for v in pre['medians']),'Invalid imputation parameters')
            require(type(pre['observed_train_counts']) is list and len(pre['observed_train_counts'])==4 and all(type(v) is int and v>=0 for v in pre['observed_train_counts']),'Invalid training availability counts')
            for key,count in (('mean',len(names)),('scale',len(names))):
                require(type(pre[key]) is list and len(pre[key])==count and all(_finite(v) for v in pre[key]),'Invalid scaling parameters')
            require(all(v>0 for v in pre['scale']),'Invalid scale')
            require(type(model['coefficients']) is list and len(model['coefficients'])==len(names)+1 and all(_finite(v) for v in model['coefficients']),'Invalid coefficients')
        eligible=[k for k in r.INDIVIDUAL if value['models'][k]['selection_pr_auc_ap'] is not None]
        require(eligible and value['strongest_individual']==min(eligible,key=lambda k:(-value['models'][k]['selection_pr_auc_ap'],k)),'Comparator does not match selection scores')
    else:
        hash_value(value['selection_sha256'],'selection')
        require(value['qualification_status']=='CALIBRATION_FITTED_NOT_INDEPENDENTLY_QUALIFIED' and value['probability_semantics']=='ESTIMATED_SYNTHETIC_MANIPULATION_RISK_NOT_ELECTORAL_TRUTH','Invalid calibration semantics')
        require(value['uncalibrated_detectors']==['INTEGRITY','PATTERN','FUZZY'],'Invalid uncalibrated detector set')
        _keys(value['mappings'],r.SUPERVISED,'calibration mappings')
        for item in value['mappings'].values():
            _keys(item,('mapping','diagnostics','diagnostics_scope'),'calibration mapping')
            m=item['mapping']
            _keys(m,('kind','mean','scale','intercept','slope','ridge'),'sigmoid parameters')
            require(m['kind']=='MONOTONE_SIGMOID' and all(_finite(m[k]) for k in ('mean','scale','intercept','slope','ridge')) and m['scale']>0 and m['slope']>=0 and m['ridge']==.001,'Invalid calibration mapping')
            require(item['diagnostics_scope']=='IN_SAMPLE_CALIBRATION_FIT_NOT_INDEPENDENT_ASSESSMENT','Invalid calibration diagnostic scope')
    sources=value['sources'] if kind=='RISK_SELECTION' else {'CALIBRATION':value['source']}
    for role,source in sources.items():
        _keys(source,('partition','manifest_sha256','rows_sha256','row_count','class_counts'),'dataset source')
        require(source['partition']==role,'Invalid source partition')
        for k in ('manifest_sha256','rows_sha256'): hash_value(source[k],k)
        _keys(source['class_counts'],('positive','negative'),'source class counts')
        require(type(source['row_count']) is int and all(type(n) is int and n>=0 for n in source['class_counts'].values()) and sum(source['class_counts'].values())==source['row_count'],'Invalid source counts')


def _read(root,kind,expected):
    hash_value(expected,'expected model artifact')
    root=Path(root).absolute()
    filename='selection.json' if kind=='RISK_SELECTION' else 'calibration.json'
    raw=safe_file(root,filename).read_bytes()
    require(sha(raw)==expected,'Model artifact digest mismatch')
    value=parse(raw)
    require(raw==canonical_bytes(value),'Noncanonical model artifact')
    require({p.name for p in root.iterdir()}=={filename},'Unexpected model artifact inventory')
    validate_artifact(value,kind)
    return value


def _write(out,value,inputs):
    validate_artifact(value,value['kind'])
    filename='selection.json' if value['kind']=='RISK_SELECTION' else 'calibration.json'
    with fresh_bundle(out,inputs) as stage:
        (stage/filename).write_bytes(canonical_bytes(value))
    return summary(value)


def summary(value,verification=None):
    result={'result':'PASS','kind':value['kind'],'scope':value['scope'],'design_sha256':value['design_sha256'],
            'artifact_sha256':digest(value),'strongest_individual':value['strongest_individual']}
    if value['kind']=='RISK_SELECTION':
        result['sources']=value['sources']
        result['selection_pr_auc_ap']={k:m['selection_pr_auc_ap'] for k,m in value['models'].items()}
        result['operating_points']={k:m['operating_point'] for k,m in value['models'].items()}
        result['selected_hyperparameters']={k:{n:m['fitted_model'][n] for n in ('ridge','positive_weight')} for k,m in value['models'].items() if m['fitted_model'] is not None}
    else:
        result['selection_sha256']=value['selection_sha256']
        result['source']=value['source']
        result['calibration_fit_diagnostics']={k:{n:m['diagnostics']['pooled_all'][n] for n in ('brier','log_loss','ece_10_bins')} for k,m in value['mappings'].items()}
    if verification:
        result.update(verification_status=verification,external_artifact_checked=True)
    return result


def build_selection(design,h,train,th,development,dh,asof,out):
    return _write(out,compute_selection(design,h,train,th,development,dh,asof),(design,train,development))


def verify_selection(design,h,train,th,development,dh,asof,selection,expected):
    value=_read(selection,'RISK_SELECTION',expected)
    reference=compute_selection(design,h,train,th,development,dh,asof)
    require(canonical_bytes(value)==canonical_bytes(reference),'Selection differs from deterministic replay')
    return summary(value,'RISK_SELECTION_REPLAY_MATCH')


def compute_calibration(design,h,selection,expected,calibration,ch,asof):
    minute(asof,'consumer cutoff')
    frozen=_read(selection,'RISK_SELECTION',expected)
    require(frozen['design_sha256']==h and frozen['as_of_minute']<=asof,'Selection design/time mismatch')
    cal=population(design,h,'CALIBRATION',calibration,ch,asof)
    require(set(cal['labels'])=={0,1},'CALIBRATION needs both classes')
    mappings={}
    for method in r.SUPERVISED:
        ranks=r.scores(method,cal['vectors'],frozen['models'][method]['fitted_model'])
        mapping=r.fit_calibrator(ranks,cal['labels'])
        probs=[r.calibrated_probability(s,mapping) for s in ranks]
        mappings[method]={'mapping':mapping,'diagnostics':{'pooled_all':r.calibration_metrics(cal['labels'],probs),
            'by_regime':{g:r.calibration_metrics([y for y,t in zip(cal['labels'],cal['regimes']) if t==g], [p for p,t in zip(probs,cal['regimes']) if t==g]) for g in sorted(set(cal['regimes']))}},
            'diagnostics_scope':'IN_SAMPLE_CALIBRATION_FIT_NOT_INDEPENDENT_ASSESSMENT'}
    return {'kind':'RISK_CALIBRATION','scope':SCOPE,'producer':producer(),'design_sha256':h,'as_of_minute':asof,
            'selection_sha256':expected,'strongest_individual':frozen['strongest_individual'],'source':cal['source'],
            'mappings':mappings,'uncalibrated_detectors':['INTEGRITY','PATTERN','FUZZY'],
            'calibration_policy':'UNWEIGHTED_REGULARIZED_MONOTONE_SIGMOID_ON_CALIBRATION_ONLY',
            'probability_semantics':'ESTIMATED_SYNTHETIC_MANIPULATION_RISK_NOT_ELECTORAL_TRUTH',
            'qualification_status':'CALIBRATION_FITTED_NOT_INDEPENDENTLY_QUALIFIED'}


def build_calibration(design,h,selection,expected,calibration,ch,asof,out):
    return _write(out,compute_calibration(design,h,selection,expected,calibration,ch,asof),(design,selection,calibration))


def verify_calibration(design,h,selection,expected,calibration,ch,asof,model,expected_model):
    value=_read(model,'RISK_CALIBRATION',expected_model)
    reference=compute_calibration(design,h,selection,expected,calibration,ch,asof)
    require(canonical_bytes(value)==canonical_bytes(reference),'Calibration differs from deterministic replay')
    return summary(value,'RISK_CALIBRATION_REPLAY_MATCH')


def predict_risk(selection,expected,calibrated,expected_calibration,values):
    """Public numeric vector only. Trusted preverified artifact digests required."""
    values=r.vector(values)
    s=_read(selection,'RISK_SELECTION',expected)
    c=_read(calibrated,'RISK_CALIBRATION',expected_calibration)
    require(c['selection_sha256']==expected and c['design_sha256']==s['design_sha256'] and c['strongest_individual']==s['strongest_individual'],'Calibration does not bind to selection')
    predictions={}
    for method in r.METHODS:
        m=s['models'][method]; raw=r.score(method,values,m['fitted_model']); point=m['operating_point']
        predictions[method]={'raw_score':raw,'alert':None if raw is None or point is None else point['threshold'] is not None and raw>=point['threshold'],
            'manipulation_probability':r.calibrated_probability(raw,c['mappings'][method]['mapping']) if method in r.SUPERVISED else None,
            'probability_status':'FITTED_NOT_INDEPENDENTLY_QUALIFIED' if method in r.SUPERVISED else 'NOT_APPLICABLE_UNCALIBRATED_DETECTOR'}
    return {'result':'PASS','scope':SCOPE,'design_sha256':s['design_sha256'],'selection_sha256':expected,'calibration_sha256':expected_calibration,
            'strongest_individual':s['strongest_individual'],'feature_ids':list(FEATURE_IDS),'predictions':predictions}
