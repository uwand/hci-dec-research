"""World-level paired engineering estimands. No truth-store or inference access."""
from collections import Counter
from math import fsum
import numpy as np
from .protocol import require
from . import risk_models as r

COVERAGE_TOLERANCE = .05
SELECTIVE_THRESHOLDS = (.5, .7, .9)


def ratio(a, b):
    return r.rounded(a/b) if b else None


def difference(a,b):
    return r.rounded(a-b) if a is not None and b is not None else None


def station_metrics(cases):
    """All eligible stations, including missing outputs and infeasible results."""
    n=len(cases); statuses=Counter(); failures=Counter(); wrong=validated=0
    for outcome, truth in cases:
        status=outcome['status']; failure=outcome['failure']
        if failure is not None:
            failures[failure]+=1
            continue
        require(status in ('VALIDATED','PROVISIONAL','ABSTAIN','REVIEW','UNRESOLVED'),'Unknown decision status')
        statuses[status]+=1
        if status=='VALIDATED':
            validated+=1; wrong+=outcome['vector']!=truth
    return {'stations':n,'status_counts':dict(sorted(statuses.items())), 'failure_counts':dict(sorted(failures.items())),
            'validated':validated,'wrong_validated':wrong,'wrong_validation_incidence':ratio(wrong,n),
            'coverage':ratio(validated,n),'conditional_error':ratio(wrong,validated),
            'failure_rate':ratio(sum(failures.values()),n),'infeasible_rate':ratio(failures['INVALID_VECTOR'],n)}


def matched_contrast(full, comparator):
    if full['conditional_error'] is None or comparator['conditional_error'] is None:
        return {'difference':None,'reason':'ZERO_COVERAGE_OR_EMPTY_POPULATION'}
    if abs(full['coverage']-comparator['coverage'])>COVERAGE_TOLERANCE:
        return {'difference':None,'reason':'COVERAGE_NOT_MATCHED'}
    if any(x['failure_counts'] for x in (full,comparator)):
        return {'difference':None,'reason':'EXECUTION_FAILURE'}
    return {'difference':difference(comparator['conditional_error'],full['conditional_error']),'reason':'MATCHED_WITHIN_ENGINEERING_TOLERANCE'}


def report_metrics(labels,predictions,point):
    result=r.metrics(labels,[p['raw_score'] for p in predictions],point)
    probs=[p['manipulation_probability'] for p in predictions]
    result['failure_counts']=dict(sorted(Counter(p['failure'] for p in predictions if p['failure'] is not None).items()))
    result['calibration']=r.calibration_metrics(labels,probs) if probs and all(p is not None for p in probs) else None
    return result


def paired_summary(rows, regimes, *, seed=4601, draws=2000):
    """Equal regime weights, bootstrap independent worlds within each regime.

    Undefined pairs counted, never zero-imputed. Intervals are descriptive
    complete-pair diagnostics only; no hypothesis test or qualification.
    """
    require(len({x['world_id'] for x in rows})==len(rows),'Duplicate world in paired contrast')
    require(bool(regimes) and len(set(regimes))==len(regimes),'Invalid strata')
    strata={g:[x['difference'] for x in rows if x['regime']==g and x['difference'] is not None] for g in regimes}
    counts={g:{'total':sum(x['regime']==g for x in rows),'defined':len(v)} for g,v in strata.items()}
    estimate=None; interval=None; mcse=None
    if all(strata.values()):
        estimate=r.rounded(fsum(fsum(v)/len(v) for v in strata.values())/len(strata))
        if all(len(v)>=2 for v in strata.values()):
            mcse=r.rounded(float(np.sqrt(sum(np.var(v,ddof=1)/len(v) for v in strata.values()))/len(strata)))
            rng=np.random.Generator(np.random.PCG64(seed)); samples=np.zeros(draws)
            for v in strata.values():
                arr=np.asarray(v); samples+=arr[rng.integers(0,len(v),size=(draws,len(v)))].mean(axis=1)/len(strata)
            interval=[r.rounded(float(x)) for x in np.quantile(samples,[.025,.975])]
    return {'world_counts':counts,'equal_regime_mean':estimate,'complete_world_population':all(c['total']==c['defined'] and c['total']>0 for c in counts.values()),'descriptive_bootstrap_95':interval,'descriptive_mcse':mcse,
            'bootstrap_draws':draws,'bootstrap_seed':seed,'inference_status':'ENGINEERING_COMPLETE_PAIR_DIAGNOSTIC_NOT_HYPOTHESIS_TEST'}


def holm(pvalues):
    """Holm adjusted p values for a *complete* prespecified family only."""
    require(set(pvalues)=={'H1','H2','H3','H4','H5'},'Incomplete hypothesis family')
    require(all(type(v) in (int,float) and 0<=v<=1 for v in pvalues.values()),'Undefined or invalid p value')
    out={}; prev=0.
    for i,(k,v) in enumerate(sorted(pvalues.items(),key=lambda kv:(kv[1],kv[0]))):
        prev=max(prev,min(1.,(len(pvalues)-i)*v)); out[k]=r.rounded(prev)
    return out
