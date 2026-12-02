"""Small deterministic supervised report-risk models; no file or truth access.

Regularized linear logit, linear squared-hinge SVM, and a logistic fusion
with pairwise interactions between integrity, pattern and evidence families.
All scores are oriented toward the synthetic manipulation label, not truth.
"""
from __future__ import annotations

import math
import numpy as np
from .protocol import require, _keys
from .artifacts import FEATURE_IDS

VERSION = 'supervised-risk-0.1'
SUPERVISED = ('LOGISTIC', 'SVM', 'HCI-DEC')
INDIVIDUAL = ('INTEGRITY', 'PATTERN', 'FUZZY', 'LOGISTIC', 'SVM')
METHODS = (*INDIVIDUAL, 'HCI-DEC')
# Same finite grid for each fitted model; no data-dependent search expansion.
GRID = tuple((ridge, weight) for ridge in (0.01, 0.1) for weight in (1.0, 3.0))
PRECISION = 12


def rounded(v):
    v = float(v)
    require(math.isfinite(v), 'Nonfinite model value')
    r = round(v, PRECISION)
    return 0.0 if r == 0 else r


def vector(values):
    require(isinstance(values, (list, tuple)) and len(values) == len(FEATURE_IDS), 'Expected four nullable predictors')
    require(all(v is None or (type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1) for v in values), 'Invalid predictor value')
    return tuple(values)


def feature_names(method):
    base = list(FEATURE_IDS) + [f'{f}__missing' for f in FEATURE_IDS]
    if method == 'HCI-DEC':
        base += ['integrity_x_pattern', 'integrity_x_documentary', 'pattern_x_documentary']
    return base


def expanded(values, medians, method):
    v = vector(values)
    filled = [m if x is None else float(x) for x, m in zip(v, medians)]
    result = filled + [float(x is None) for x in v]
    if method == 'HCI-DEC':
        i, m, d, q = filled
        pattern = (m + d)/2
        result += [i*pattern, i*q, pattern*q]
    return result


def fit_preprocessor(vectors, method):
    require(method in SUPERVISED and len(vectors)>0, 'Invalid training preprocessor input')
    vectors = [vector(v) for v in vectors]
    columns = [[v[j] for v in vectors if v[j] is not None] for j in range(4)]
    # Neutral numeric placeholder only for an entirely absent TRAIN column;
    # always retain the missingness indicator (not evidence of zero anomaly).
    medians = [rounded(np.median(c)) if c else 0.5 for c in columns]
    x = np.asarray([expanded(v, medians, method) for v in vectors])
    mean = [rounded(a) for a in x.mean(axis=0)]
    std = [rounded(a) for a in x.std(axis=0)]
    scale = [a if a > 1e-10 else 1.0 for a in std]
    return {'method': method, 'medians': medians, 'observed_train_counts': [len(c) for c in columns],
            'feature_names': feature_names(method), 'mean': mean, 'scale': scale}


def transform(vectors, pre):
    x = np.asarray([expanded(v, pre['medians'], pre['method']) for v in vectors], dtype=float)
    x = (x - np.asarray(pre['mean'])) / np.asarray(pre['scale'])
    return np.column_stack([np.ones(len(x)), x])


def sigmoid(z):
    # Stable for large margins.
    return np.exp(-np.logaddexp(0.0, -np.asarray(z, dtype=float)))


def _objective(x, y, w, ridge, positive_weight, kind):
    z = x @ w
    weights = np.where(y == 1, positive_weight, 1.0)
    n = len(y)
    if kind == 'logit':
        prob = sigmoid(z)
        loss = np.logaddexp(0.0, z) - y*z
        grad = weights*(prob-y)
        curvature = weights*prob*(1-prob)
    else:
        sign = 2*y-1
        residual = np.maximum(0.0, 1-sign*z)
        loss = residual**2/2
        grad = -weights*sign*residual
        curvature = weights*(residual>0)
    # Penalize intercept too: strictly convex even on constant columns.
    value = float(np.mean(weights*loss) + ridge*np.dot(w,w)/2)
    g = x.T @ grad/n + ridge*w
    h = (x.T*curvature) @ x/n + ridge*np.eye(x.shape[1])
    return value, g, h


def fit_linear(x, y, ridge, positive_weight=1.0, kind='logit'):
    x, y = np.asarray(x,dtype=float), np.asarray(y,dtype=float)
    require(x.ndim==2 and y.ndim==1 and len(x)==len(y)>0 and np.isfinite(x).all() and set(y)=={0,1}, 'Fitting requires finite rows and both classes')
    require(kind in ('logit','hinge') and math.isfinite(ridge) and ridge>0 and math.isfinite(positive_weight) and positive_weight>0, 'Invalid optimization configuration')
    w = np.zeros(x.shape[1])
    for _ in range(200):
        loss, grad, h = _objective(x,y,w,ridge,positive_weight,kind)
        if np.max(np.abs(grad)) <= 1e-8:
            result = [rounded(a) for a in w]
            require(np.max(np.abs(_objective(x,y,np.asarray(result),ridge,positive_weight,kind)[1]))<=2e-8, 'Rounded optimizer did not converge')
            return result
        direction = np.linalg.solve(h,grad)
        descent = float(grad @ direction)
        require(math.isfinite(descent) and descent>0, 'Invalid optimization direction')
        for step in range(50):
            rate = 0.5**step
            trial = w-rate*direction
            value = _objective(x,y,trial,ridge,positive_weight,kind)[0]
            if math.isfinite(value) and value <= loss-1e-4*rate*descent:
                w = trial
                break
        else:
            raise ValueError('Optimizer line search failed')
    raise ValueError('Optimizer did not converge within fixed budget')


def fit_candidate(vectors, labels, method, ridge, weight, pre=None):
    require(method in SUPERVISED and (ridge,weight) in GRID, 'Unknown candidate')
    pre = pre if pre is not None else fit_preprocessor(vectors,method)
    require(pre['method']==method,'Preprocessor method mismatch')
    coef = fit_linear(transform(vectors,pre), labels, ridge, weight, 'hinge' if method=='SVM' else 'logit')
    return {'method':method,'ridge':ridge,'positive_weight':weight,'preprocessor':pre,'coefficients':coef}


def score(method, values, model=None):
    v = vector(values)
    if method=='INTEGRITY':
        return None if v[0] is None else float(v[0]>0)
    if method=='PATTERN':
        available = [x for x in v[1:3] if x is not None]
        return rounded(sum(available)/len(available)) if available else None
    if method=='FUZZY':
        return None if v[3] is None else rounded(v[3])
    require(method in SUPERVISED and model is not None and model['method']==method, 'Unknown or missing fitted model')
    return rounded(math.fsum(float(a)*b for a,b in zip(transform([v],model['preprocessor'])[0],model['coefficients'])))


def scores(method, vectors, model=None):
    if method in SUPERVISED:
        require(model is not None and model['method']==method, 'Missing fitted model')
        if not vectors:
            return []
        return [rounded(math.fsum(float(a)*b for a,b in zip(row,model['coefficients']))) for row in transform(vectors,model['preprocessor'])]
    return [score(method,v) for v in vectors]


def groups(labels, ranks):
    """Group ties before updating the PR curve; no arbitrary tie breaking."""
    require(len(labels)==len(ranks) and all(type(y) is int and y in (0,1) for y in labels), 'Invalid metric population')
    counts = {}
    for y,s in zip(labels,ranks):
        if s is not None:
            require(type(s) in (int,float) and math.isfinite(s), 'Invalid rank score')
            p,n = counts.get(s,(0,0))
            counts[s] = (p+y,n+1-y)
    return sorted(counts.items(), reverse=True)


def average_precision(labels, ranks):
    ordered = groups(labels,ranks)
    pos = sum(y for y in labels)
    if not pos or any(s is None for s in ranks):
        return None
    tp=fp=0
    terms=[]
    for _,(p,n) in ordered:
        tp+=p; fp+=n
        terms.append(p/pos*tp/(tp+fp))
    return rounded(math.fsum(terms))


def operating_point(labels,ranks):
    ordered=groups(labels,ranks)
    p=sum(labels); n=len(labels)-p
    require(p>0 and n>0 and all(s is not None for s in ranks), 'Operating-point selection requires both classes and complete scores')
    # Null threshold means deliberately no alerts, not a missing estimate.
    best=(0.5,None)
    tp=fp=0
    for threshold,(a,b) in ordered:
        tp+=a; fp+=b
        loss=rounded(((p-tp)/p+fp/n)/2)
        if loss<best[0]:
            best=(loss,threshold)
    return {'threshold':best[1],'balanced_error':best[0], 'rule':'RAW_SCORE_GE_THRESHOLD_NULL_NO_ALERT'}


def metrics(labels,ranks,point=None):
    groups(labels,ranks)
    n=len(labels); p=sum(labels); neg=n-p
    available=sum(s is not None for s in ranks)
    result={'rows':n,'positive':p,'negative':neg,'scored':available,'missing_scores':n-available,
            'prevalence':rounded(p/n) if n else None,'pr_auc_ap':average_precision(labels,ranks)}
    if point is None:
        return result
    # Do not silently classify unavailable scores as negatives.
    threshold=point['threshold']
    a=[(y,s is not None and threshold is not None and s>=threshold) for y,s in zip(labels,ranks) if s is not None]
    tp=sum(y==1 and alert for y,alert in a); fp=sum(y==0 and alert for y,alert in a)
    fn=sum(y==1 and not alert for y,alert in a); tn=sum(y==0 and not alert for y,alert in a)
    result.update(tp=tp,fp=fp,fn=fn,tn=tn,precision=rounded(tp/(tp+fp)) if tp+fp else None,
                  recall=rounded(tp/p) if p and available==n else None,
                  false_positive_rate=rounded(fp/neg) if neg and available==n else None)
    return result


def fit_calibrator(ranks,labels):
    require(len(ranks)==len(labels)>0 and all(s is not None and math.isfinite(s) for s in ranks) and set(labels)=={0,1}, 'Calibration requires both classes and complete scores')
    mean=rounded(np.mean(ranks)); std=rounded(np.std(ranks)); scale=std if std>1e-10 else 1.0
    x=np.column_stack([np.ones(len(ranks)),(np.asarray(ranks)-mean)/scale])
    # Monotone (nonnegative slope) regularized sigmoid calibration, unweighted.
    ridge=0.001
    coef=fit_linear(x,labels,ridge)
    if coef[1]<0:
        coef=[fit_linear(x[:,:1],labels,ridge)[0],0.0]
    return {'kind':'MONOTONE_SIGMOID','mean':mean,'scale':scale,'intercept':coef[0],'slope':coef[1],'ridge':ridge}


def calibrated_probability(rank,cal):
    require(rank is not None and math.isfinite(rank),'Missing calibration score')
    return rounded(sigmoid(cal['intercept']+cal['slope']*(rank-cal['mean'])/cal['scale']))


def calibration_metrics(labels,probs):
    require(len(labels)==len(probs) and all(type(y) is int and y in (0,1) for y in labels) and all(type(p) in (int,float) and 0<=p<=1 for p in probs),'Invalid probability diagnostic')
    n=len(labels)
    bins=[]
    for j in range(10):
        indices=[i for i,p in enumerate(probs) if min(int(p*10),9)==j]
        c=len(indices)
        bins.append({'lower':j/10,'upper':(j+1)/10,'count':c,
                     'mean_probability':rounded(math.fsum(probs[i] for i in indices)/c) if c else None,
                     'positive_fraction':rounded(sum(labels[i] for i in indices)/c) if c else None})
    # Clipping only for finite log loss, not for predictions or Brier.
    clipped=[min(max(p,1e-12),1-1e-12) for p in probs]
    return {'rows':n,'positive':sum(labels),'brier':rounded(math.fsum((p-y)**2 for p,y in zip(probs,labels))/n) if n else None,
            'log_loss':rounded(-math.fsum(y*math.log(p)+(1-y)*math.log1p(-p) for p,y in zip(clipped,labels))/n) if n else None,
            'ece_10_bins':rounded(math.fsum(b['count']*abs(b['mean_probability']-b['positive_fraction']) for b in bins if b['count'])/n) if n else None,
            'reliability_bins':bins}
