"""Bounded supervised architectures for Step 5.1; numeric input only."""
from itertools import combinations
import math
import numpy as np
from . import risk_models as r
from .protocol import require
from .artifacts import FEATURE_IDS

FUSIONS = ('HCI-DEC', 'PAIRWISE', 'QUADRATIC')
ABLATIONS = {'NO_INTEGRITY': (0,), 'NO_PATTERN': (1, 2), 'NO_FUZZY': (3,), 'NO_INTERACTIONS': ()}
SUPERVISED = ('LOGISTIC', 'SVM', *FUSIONS)
METHODS = ('INTEGRITY', 'PATTERN', 'FUZZY', *SUPERVISED)
PRIMARY = ('S1', 'S2')


def expanded(v, medians, method):
    v = r.vector(v)
    removed = ABLATIONS.get(method, ())
    z = [0.0 if j in removed else (medians[j] if a is None else float(a)) for j, a in enumerate(v)]
    flags = [0.0 if j in removed else float(a is None) for j, a in enumerate(v)]
    names = [*FEATURE_IDS, *(f'{n}_missing' for n in FEATURE_IDS)]
    values = z + flags
    if method in ('HCI-DEC', 'NO_INTEGRITY', 'NO_PATTERN', 'NO_FUZZY'):
        i, m, d, q = z
        values += [i*(m+d)/2, i*q, (m+d)*q/2]
        names += ['integrity_x_pattern', 'integrity_x_documentary', 'pattern_x_documentary']
    elif method in ('PAIRWISE', 'QUADRATIC'):
        for a,b in combinations(range(4),2):
            names.append(f'{FEATURE_IDS[a]}_x_{FEATURE_IDS[b]}'); values.append(z[a]*z[b])
        if method == 'QUADRATIC':
            names += [f'{n}_squared' for n in FEATURE_IDS]; values += [a*a for a in z]
    else:
        require(method in ('LOGISTIC','SVM','NO_INTERACTIONS'), 'Unknown architecture')
    return names, values


def fit_pre(vectors, method):
    require(bool(vectors), 'Empty fitting population')
    columns = [[v[j] for v in vectors if v[j] is not None] for j in range(4)]
    medians = [r.rounded(np.median(c)) if c else .5 for c in columns]
    # Excluded families have no usable fitted statistics or predictors.
    for j in ABLATIONS.get(method, ()):
        medians[j] = 0.0
    names = expanded(vectors[0], medians, method)[0]
    x = np.asarray([expanded(v, medians, method)[1] for v in vectors])
    return {'method': method, 'feature_names': names, 'medians': medians,
            'mean': [r.rounded(a) for a in x.mean(axis=0)],
            'scale': [r.rounded(a) if a>1e-10 and r.rounded(a)>0 else 1.0 for a in x.std(axis=0)]}


def matrix(vectors, pre):
    if not vectors:
        return np.empty((0, len(pre['mean'])+1))
    x = np.asarray([expanded(v,pre['medians'],pre['method'])[1] for v in vectors])
    x = (x - np.asarray(pre['mean'])) / np.asarray(pre['scale'])
    return np.column_stack([np.ones(len(x)), x])


def fit(x, y, pre, ridge, weight):
    require((ridge,weight) in r.GRID, 'Outside frozen search grid')
    return {'method':pre['method'], 'preprocessor':pre, 'ridge':ridge, 'positive_weight':weight,
            'coefficients':r.fit_linear(x,y,ridge,weight,'hinge' if pre['method']=='SVM' else 'logit')}


def ranks(method, vectors, model=None):
    if method in ('INTEGRITY','PATTERN','FUZZY'):
        return r.scores(method,vectors)
    require(model is not None and model['method']==method, 'Fitted architecture mismatch')
    return [r.rounded(math.fsum(float(a)*b for a,b in zip(row,model['coefficients'])))
            for row in matrix(vectors,model['preprocessor'])]


def auc(labels, scores):
    groups=r.groups(labels,scores); p=sum(labels); n=len(labels)-p
    if not p or not n or any(s is None for s in scores): return None
    negatives_below=n; terms=[]
    for _,(a,b) in groups:
        negatives_below-=b; terms.append(a*(negatives_below+b/2))
    return r.rounded(math.fsum(terms)/(p*n))


def subset(pop, indices):
    return {k:[v[i] for i in indices] for k,v in pop.items() if k in ('vectors','labels','regimes','worlds')}


def indices(pop, regime=None):
    return [i for i,g in enumerate(pop['regimes']) if g in PRIMARY] if regime is None else [i for i,g in enumerate(pop['regimes']) if g==regime]


def ap_contrast_input(pop, scores):
    vals={}
    for g in PRIMARY:
        ix=indices(pop,g)
        vals[g]=r.average_precision([pop['labels'][i] for i in ix],[scores[i] for i in ix])
    return {'by_regime':vals, 'equal_regime_ap':r.rounded(math.fsum(vals.values())/len(vals)) if all(v is not None for v in vals.values()) else None}


def diagnostics(pop, scores, point):
    def calc(ix):
        y=[pop['labels'][i] for i in ix]; s=[scores[i] for i in ix]
        result=r.metrics(y,s,point); result['auroc']=auc(y,s)
        if point is not None:
            result['false_negative_rate']=None if result['recall'] is None else r.rounded(1-result['recall'])
        return result
    return {'primary':calc(indices(pop)), 'by_regime':{g:calc(indices(pop,g)) for g in sorted(set(pop['regimes']))},
            'ap_estimand':ap_contrast_input(pop,scores)}


def feature_audit(pop):
    def one(ix):
        y=[pop['labels'][i] for i in ix]; vs=[pop['vectors'][i] for i in ix]
        stats={}
        for j,name in enumerate(FEATURE_IDS):
            entry={}
            for label in (0,1):
                allv=[v[j] for v,t in zip(vs,y) if t==label]; known=[v for v in allv if v is not None]
                entry[str(label)]={'rows':len(allv),'observed':len(known),'missing':len(allv)-len(known),
                    'mean':r.rounded(math.fsum(known)/len(known)) if known else None,
                    'quantiles_10_50_90':[r.rounded(a) for a in np.quantile(known,[.1,.5,.9])] if known else None}
            entry['observed_only_ap']=r.average_precision([t for v,t in zip(vs,y) if v[j] is not None],[v[j] for v in vs if v[j] is not None])
            stats[name]=entry
        correlations={}
        for a,b in combinations(range(4),2):
            pairs=[(v[a],v[b]) for v in vs if v[a] is not None and v[b] is not None]
            x=[v[0] for v in pairs]; z=[v[1] for v in pairs]
            correlations[f'{FEATURE_IDS[a]}|{FEATURE_IDS[b]}']={'pairs':len(pairs),'pearson':r.rounded(np.corrcoef(x,z)[0,1]) if len(set(x))>1 and len(set(z))>1 else None}
        return {'rows':len(ix),'positive':sum(y),'negative':len(y)-sum(y),'features':stats,'correlations':correlations}
    return {'all':one(list(range(len(pop['labels'])))), 'by_regime':{g:one(indices(pop,g)) for g in sorted(set(pop['regimes']))}}


def calibration_check(pop, probs, baseline, limits, allocated_worlds):
    """World-cluster bootstrap of descriptive qualification bounds per regime.

    Baseline prevalence fixed on CALIBRATION, never fit to qualification labels.
    Empty allocated worlds retain their cluster slot. Bounds not simultaneous.
    """
    out={}
    for gi,g in enumerate(PRIMARY):
        ix=indices(pop,g); y=[pop['labels'][i] for i in ix]; pp=[probs[i] for i in ix]
        worlds=allocated_worlds[g]; require(len(set(worlds))==len(worlds) and all(pop['worlds'][i] in worlds for i in ix),'Unexpected qualification world')
        base=baseline[g]; metrics=r.calibration_metrics(y,pp); ref=r.calibration_metrics(y,[base]*len(y))
        entry={'world_count':len(worlds),'observed_world_count':len({pop['worlds'][i] for i in ix}),'negative':len(y)-sum(y),'positive':sum(y),'metrics':metrics,'fixed_calibration_prevalence_reference':ref}
        enough=(entry['observed_world_count']>=limits['min_worlds'] and sum(y)>=limits['min_positive'] and len(y)-sum(y)>=limits['min_negative'])
        if not enough:
            entry.update(status='INSUFFICIENT_POPULATION',bounds=None,checks=None); out[g]=entry; continue
        # Per-world sufficient statistics: n, bias, loss deltas, bin counts/signed residuals.
        totals=np.zeros((len(worlds),24)); lookup={w:j for j,w in enumerate(worlds)}
        def ll(y,p):
            p=min(max(p,1e-12),1-1e-12); return -y*math.log(p)-(1-y)*math.log1p(-p)
        for i in ix:
            t=pop['labels'][i]; p=probs[i]; j=lookup[pop['worlds'][i]]; b=min(int(p*10),9)
            totals[j,0]+=1; totals[j,1]+=p-t; totals[j,2]+=(p-t)**2-(base-t)**2; totals[j,3]+=ll(t,p)-ll(t,base)
            totals[j,4+b]+=1; totals[j,14+b]+=p-t
        rng=np.random.Generator(np.random.PCG64(limits['bootstrap_seed']+gi))
        draw=totals[rng.integers(0,len(worlds),size=(limits['bootstrap_draws'],len(worlds)))].sum(axis=1)
        require(bool(np.all(draw[:,0]>0)), 'Empty bootstrap population')
        vals=np.column_stack([abs(draw[:,1]),abs(draw[:,14:24]).sum(axis=1),draw[:,2],draw[:,3]])/draw[:,0,None]
        names=('abs_bias','ece','excess_brier','excess_log_loss')
        # Use unrounded values for comparisons; serialize both bounds and policy.
        upper=np.quantile(vals,.95,axis=0,method='higher')
        bounds={k:r.rounded(v) for k,v in zip(names,upper)}
        checks={k:bool(v<=limits['max_'+k]) for k,v in zip(names,upper)}
        entry.update(status='PASS' if all(checks.values()) else 'FAIL',bounds=bounds,checks=checks)
        out[g]=entry
    return {'status':'PASS' if all(v['status']=='PASS' for v in out.values()) else 'NOT_QUALIFIED','by_regime':out,
            'scope':'S1_S2_SYNTHETIC_MARGINAL_CALIBRATION_ENGINEERING_CRITERIA_ONLY'}
