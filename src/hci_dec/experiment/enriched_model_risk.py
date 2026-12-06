"""Matched-budget report risk models on the new public feature contract."""
from math import fsum, isfinite
import numpy as np
from . import risk_models as r
from .protocol import require

METHODS=('LEGACY_PROXY_LOGIT','ENRICHED_LOGIT','ENRICHED_SVM','ENRICHED_FUSION')
INDIVIDUAL=('ENRICHED_LOGIT','ENRICHED_SVM')
BASE=('integrity_projection_violation','missing_candidate_fraction','cross_report_field_disagreement','visual_quality_deficit')
DOC=('discrepancy_max','discrepancy_component_mean','field_mismatch_fraction','numeric_support_deficit','full_support_absent','partial_support_present','contradiction_present','inter_document_conflict','extraction_uncertainty','context_mismatch_present','unresolved_present','distinct_support_deficit')
FEATURES=BASE+DOC
GRID=r.GRID


def vectors(station,snap):
    reports={x['id']:x for x in station['reports']}; result=[]
    for f in snap['features']:
        rid=f['report_id']; v=reports[rid]['values']; others=[reports[x]['values'] for x in snap['eligible_report_ids'] if x!=rid]
        comparable=[int(a!=b) for w in others for a,b in zip(v,w) if a is not None and b is not None]
        quality=[a['observed_metadata']['quality']/100 for a in f['assessments'] if 'observed_metadata' in a]
        q=max(quality,default=None); support=f['numeric_support_coverage']; distinct=f['distinct_supporting_sources_lower_bound_capped_2']
        # Legacy proxies are newly defined, not exact historical I/M/D/Q.
        base=[float(sum(x for x in v if x is not None)>station['registered_voters']),sum(x is None for x in v)/3,fsum(comparable)/len(comparable) if comparable else None,None if q is None else 1-q]
        doc=[f['document_discrepancy_max'],f['document_discrepancy_component_mean'],f['document_field_mismatch_fraction'],None if support is None else 1-support,float(not f['full_support_count']),float(bool(f['partial_support_count'])),float(bool(f['contradictory_document_count'])),float(f['inter_document_conflict']),f['document_extraction_uncertainty_max'],float(bool(f['document_context_mismatch_count'])),float(bool(f['unresolved_document_count'])),None if distinct is None else 1-distinct/2]
        result.append({'report_id':rid,'values':[None if x is None else r.rounded(x) for x in base+doc]})
    return result


def expand(v,median,method):
    require(len(v)==len(FEATURES) and all(x is None or type(x) in (int,float) and isfinite(x) and x>=0 for x in v),'Invalid enriched risk vector')
    n=4 if method=='LEGACY_PROXY_LOGIT' else len(FEATURES)
    z=[median[i] if v[i] is None else v[i] for i in range(n)]; missing=[float(v[i] is None) for i in range(n)]
    if method=='ENRICHED_FUSION':
        # Frozen three inter-family interactions (report disagreement, content
        # discrepancy, visual quality); no post-qualification feature search.
        return z+missing+[z[2]*z[4],z[2]*z[7],z[3]*z[4]]
    return z+missing


def preprocessor(vectors,method):
    require(method in METHODS and vectors,'Empty/unknown risk fit')
    n=4 if method=='LEGACY_PROXY_LOGIT' else len(FEATURES)
    cols=[[v[j] for v in vectors if v[j] is not None] for j in range(n)]
    median=[r.rounded(np.median(x)) if x else 0. for x in cols]; x=np.asarray([expand(v,median,method) for v in vectors]); sd=x.std(axis=0)
    return {'method':method,'median':median,'observed_train_counts':[len(c) for c in cols],'mean':[r.rounded(z) for z in x.mean(axis=0)],'scale':[r.rounded(z) if z>1e-10 else 1. for z in sd], 'feature_names':list(FEATURES[:n])+[f'{f}_missing' for f in FEATURES[:n]]+(['disagreement_x_discrepancy','disagreement_x_support_deficit','quality_x_discrepancy'] if method=='ENRICHED_FUSION' else [])}


def matrix(vectors,pre):
    x=np.asarray([expand(v,pre['median'],pre['method']) for v in vectors]); x=(x-np.asarray(pre['mean']))/np.asarray(pre['scale']); return np.column_stack([np.ones(len(x)),x])


def ranks(vectors,model):
    if not vectors: return []
    return [r.rounded(fsum(float(a)*b for a,b in zip(row,model['coefficients']))) for row in matrix(vectors,model['preprocessor'])]


def ap(rows,scores):
    vals={}
    for s in sorted({x['stratum'] for x in rows}):
        ix=[i for i,x in enumerate(rows) if x['stratum']==s]; vals[s]=r.average_precision([rows[i]['label'] for i in ix],[scores[i] for i in ix])
    return {'by_stratum':vals,'equal_stratum_ap':r.rounded(fsum(vals.values())/len(vals)) if vals and all(x is not None for x in vals.values()) else None}


def fit(train,dev,cal):
    tv=[x['values'] for x in train]; ty=[x['label'] for x in train]; dv=[x['values'] for x in dev]; dy=[x['label'] for x in dev]; cv=[x['values'] for x in cal]; cy=[x['label'] for x in cal]
    fitted={}; search={}
    for method in METHODS:
        pre=preprocessor(tv,method); x=matrix(tv,pre); candidates=[]
        for ridge,weight in GRID:
            model={'method':method,'preprocessor':pre,'ridge':ridge,'positive_weight':weight,'coefficients':r.fit_linear(x,ty,ridge,weight,'hinge' if method=='ENRICHED_SVM' else 'logit')}
            d=ranks(dv,model); metrics=ap(dev,d); require(metrics['equal_stratum_ap'] is not None,'Undefined development AP'); candidates.append((model,metrics))
        winner,metric=min(candidates,key=lambda z:(-z[1]['equal_stratum_ap'],-z[0]['ridge'],z[0]['positive_weight']))
        winner={**winner,'development_ap':metric,'operating_point':r.operating_point(dy,ranks(dv,winner)),'calibrator':r.fit_calibrator(ranks(cv,winner),cy)}
        fitted[method]=winner; search[method]=[{'ridge':m['ridge'],'positive_weight':m['positive_weight'],'development_ap':a} for m,a in candidates]
    baseline=min(INDIVIDUAL,key=lambda m:(-fitted[m]['development_ap']['equal_stratum_ap'],m))
    prevalence={s:r.rounded(sum(x['label'] for x in cal if x['stratum']==s)/sum(x['stratum']==s for x in cal)) for s in sorted({x['stratum'] for x in cal})}
    return {'models':fitted,'search':search,'selected_individual':baseline,'calibration_prevalence':prevalence,'feature_names':list(FEATURES),'selection_rule':'TRAIN_FIT_DEVELOPMENT_EQUAL_STRATUM_AP_CALIBRATION_MONOTONE_SIGMOID'}


def predict(rows,fit):
    out=[{**x,'scores':{},'probabilities':{},'alerts':{}} for x in rows]; vv=[x['values'] for x in rows]
    for name,m in fit['models'].items():
        for x,s in zip(out,ranks(vv,m)):
            x['scores'][name]=s; x['probabilities'][name]=r.calibrated_probability(s,m['calibrator']); t=m['operating_point']['threshold']; x['alerts'][name]=t is not None and s>=t
    return out


def calibration(rows,method,base,limits):
    """Prespecified whole-world resampling; marginal engineering checks only."""
    y=[x['label'] for x in rows]; probs=[x['probabilities'][method] for x in rows]; worlds=sorted({x['world_id'] for x in rows}); n=len(rows)
    metrics=r.calibration_metrics(y,probs); ref=r.calibration_metrics(y,[base]*n)
    out={'worlds':len(worlds),'positive':sum(y),'negative':n-sum(y),'metrics':metrics,'fixed_calibration_prevalence_reference':ref}
    if len(worlds)<limits['min_worlds'] or sum(y)<limits['min_positive'] or n-sum(y)<limits['min_negative']:
        return {**out,'status':'INSUFFICIENT_POPULATION','bounds':None,'checks':None}
    totals=np.zeros((len(worlds),24)); ix={w:i for i,w in enumerate(worlds)}
    def ll(y,p):
        from math import log,log1p
        p=min(max(p,1e-12),1-1e-12); return -y*log(p)-(1-y)*log1p(-p)
    for row,t,p in zip(rows,y,probs):
        j=ix[row['world_id']]; b=min(int(p*10),9); totals[j,0]+=1; totals[j,1]+=p-t; totals[j,2]+=(p-t)**2-(base-t)**2; totals[j,3]+=ll(t,p)-ll(t,base); totals[j,4+b]+=1; totals[j,14+b]+=p-t
    rng=np.random.Generator(np.random.PCG64(limits['bootstrap_seed'])); draws=totals[rng.integers(0,len(worlds),size=(limits['bootstrap_draws'],len(worlds)))].sum(axis=1)
    vals=np.column_stack([abs(draws[:,1]),abs(draws[:,14:24]).sum(axis=1),draws[:,2],draws[:,3]])/draws[:,0,None]
    names=('abs_bias','ece','excess_brier','excess_log_loss'); upper=np.quantile(vals,.95,axis=0,method='higher'); checks={k:bool(x<=limits['max_'+k]) for k,x in zip(names,upper)}
    return {**out,'status':'PASS' if all(checks.values()) else 'FAIL','bounds':{k:r.rounded(x) for k,x in zip(names,upper)},'checks':checks}
