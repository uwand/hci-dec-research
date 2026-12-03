"""Finite projected-vote generative model, conditional on masks and provenance.

No restricted file access and no report manipulation probabilities. Exact
combinatorial integration over the candidate-count simplex, not enumeration.
"""
from itertools import product
from math import comb, fsum, log, exp, isfinite

from hci_dec.hybrid.consensus import (VERSION as OPERATOR_VERSION, OUTSIDE,
    ConditionalModel, ConditionalModelFamily, decide_hybrid_consensus)
from hci_dec.hybrid.contracts import build_hybrid_input
from hci_dec.hybrid.explanation import explain_hybrid_snapshot

VERSION = 'projected-origin-likelihood-0.1'
GRID = tuple(product((.4, .7, .9), (.05, .2, .4)))
MAX_TERMS = 4096
MAX_REPORTS = 32
MAX_CANDIDATES = 8
MAX_REGISTERED = 1000000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def feasible_count(n, m, constraint=()):
    """Number of nonnegative m-vectors of sum <= n satisfying fixed coordinates."""
    require(type(n) is int and n >= 0 and type(m) is int and m >= 0, 'Invalid simplex')
    require(len(dict(constraint)) == len(constraint) and all(type(i) is int and 0 <= i < m and type(v) is int and v >= 0 for i,v in constraint), 'Invalid constraint')
    remaining = n - sum(v for _,v in constraint)
    free = m - len(constraint)
    return comb(remaining+free, free) if remaining >= 0 else 0


def merge(a,b):
    x = dict(a)
    for i,v in b:
        if i in x and x[i] != v:
            return None
        x[i] = v
    return tuple(sorted(x.items()))


def multiply(a,b,n,m):
    out = {}
    for ca,wa in a.items():
        for cb,wb in b.items():
            c = merge(ca,cb)
            if c is not None and feasible_count(n,m,c):
                weight=wa*wb
                require(weight>0 or wa==0 or wb==0, 'Likelihood coefficient underflow')
                out[c] = out.get(c,0.) + weight
                require(len(out) <= MAX_TERMS, 'Likelihood term budget exceeded')
    require(out and all(isfinite(v) for v in out.values()) and any(v > 0 for v in out.values()), 'Likelihood numerical range exceeded')
    return out


def average(poly,n,m):
    total = feasible_count(n,m)
    return fsum(w*(feasible_count(n,m,c)/total) for c,w in poly.items())


def matches(c,vector):
    return all(vector[i]==v for i,v in c)


def at(poly,vector):
    return fsum(w for c,w in poly.items() if matches(c,vector))


def polynomial(n,m,groups,q,e):
    """Joint mass of observed projected counts conditional on authentic Y.

    Each group chooses Z=Y with probability q or uniform feasible Z otherwise.
    Given Z and a fixed observation mask, each report copies its projection
    with probability 1-e or draws independent geometric counts with probability e.
    Groups are independent conditional on Y. All coefficients are nonnegative.
    """
    require((q,e) in GRID, 'Unknown likelihood grid point')
    require(1 <= m <= MAX_CANDIDATES and 0 <= n <= MAX_REGISTERED, 'Likelihood dimension budget exceeded')
    require(all(group for group in groups), 'Empty origin group')
    require(sum(map(len,groups)) <= MAX_REPORTS, 'Likelihood report budget exceeded')
    result = {():1.}
    p = 1/(n+2)
    for group in groups:
        g = {():1.}
        for fields in group:
            if not fields:
                continue
            require(all(type(v) is int and v >= 0 for _,v in fields), 'Invalid observed count')
            noise = exp(len(fields)*log(p)+sum(v for _,v in fields)*log(1-p))
            require(noise > 0, 'Noise likelihood underflow')
            emission = {():e*noise}
            if feasible_count(n,m,fields):
                emission[fields] = 1-e
            g = multiply(g,emission,n,m)
        mixed = {c:q*w for c,w in g.items()}
        mixed[()] = mixed.get((),0.)+(1-q)*average(g,n,m)
        result = multiply(result,mixed,n,m)
    return result


def distribution(poly,n,m,vectors):
    """Uniform prior over feasible Y; OUTSIDE is exact complement integral.

    Accumulate outside mass by combinatorial counts per positive term, avoiding
    subtraction of nearly equal floating point probabilities.
    """
    total = feasible_count(n,m)
    require(len(set(vectors))==len(vectors) and all(len(v)==m and all(type(x) is int and x>=0 for x in v) and sum(v)<=n for v in vectors), 'Invalid hypotheses')
    outside_count = total-len(vectors)
    prior = [1/total]*len(vectors)+[outside_count/total]
    likelihood = [at(poly,v) for v in vectors]
    outside = fsum(w*((feasible_count(n,m,c)-sum(matches(c,v) for v in vectors))/outside_count) for c,w in poly.items()) if outside_count else 0.
    likelihood.append(outside)
    require(all(isfinite(v) and 0<=v<=1+1e-12 for v in likelihood), 'Invalid joint likelihood')
    likelihood = [min(1.,v) for v in likelihood]
    weights = [p*l for p,l in zip(prior,likelihood)]
    z = fsum(weights)
    require(z>0 and isfinite(z), 'Zero or nonfinite marginal likelihood')
    return prior, likelihood, [v/z for v in weights]


def prepare(context):
    """Use the unchanged Chapter 7 candidate and disclosed-component rules."""
    state = build_hybrid_input(context, model_version=OPERATOR_VERSION)
    base = decide_hybrid_consensus(state)
    reports = {r.report_id:r for r in context.reports if r.eligible_for_consensus}
    observed = tuple(sorted(tuple(sorted(c['eligible_report_ids'])) for c in base['observed_provenance']['components'] if c['eligible_report_ids']))
    idx = {k:i for i,k in enumerate(context.candidates)}
    fields = {rid:tuple(sorted((idx[k],v) for k,v in r.candidate_votes)) for rid,r in reports.items()}
    vectors = tuple(tuple(h['candidate_votes'][k] for k in context.candidates) for h in base['hypotheses'])
    ids = tuple(h['hypothesis_id'] for h in base['hypotheses'])+(OUTSIDE,)
    scenarios = [('DISCLOSED',observed)]
    if len(observed)>1:
        scenarios.append(('COMMON',(tuple(sorted(reports)),)))
    return state, base, fields, vectors, ids, scenarios


def joint(context,fields,groups,q,e):
    return polynomial(context.registered_voters,len(context.candidates),tuple(tuple(fields[r] for r in g) for g in groups),q,e)


def conditional_family(context, prepared=None):
    """Full prespecified grid under both explicit provenance scenarios.

    No scientific qualification asserted. The all-common case is retained;
    its documentary gate can preclude every automatic validation.
    """
    state,base,fields,vectors,ids,scenarios = prepare(context) if prepared is None else prepared
    if not vectors:
        return None
    models=[]
    for name,groups in scenarios:
        for i,(q,e) in enumerate(GRID):
            p,l,_ = distribution(joint(context,fields,groups,q,e),context.registered_voters,len(context.candidates),vectors)
            models.append(ConditionalModel(f'{name}-{i+1:02d}',groups,tuple(zip(ids,p)),tuple(zip(ids,l)),
                f'Projected-count likelihood conditional on masks and {name} grouping; q={q}, e={e}; uniform simplex prior; fixed sensitivity grid, not independently qualified.',
                'Uniform feasible simplex conditional on exclusion of enumerated complete hypotheses; exact combinatorial integral.'))
    return ConditionalModelFamily(VERSION,state.snapshot_sha256,tuple(models))


def predict_context(context,selected):
    """Public context and a TRAIN-selected grid point only. No truth argument."""
    require(tuple(selected) in GRID,'Unknown selected grid point')
    prep = prepare(context)
    state,base,fields,vectors,ids,scenarios = prep
    family=conditional_family(context,prep)
    central={}
    for name,groups in scenarios:
        _,_,posterior=distribution(joint(context,fields,groups,*selected),context.registered_voters,len(context.candidates),vectors)
        central[name]=dict(zip(ids,posterior))
    cert=explain_hybrid_snapshot(state,family=family)
    # The old operator deliberately has no conditional inference when no
    # numerical candidate exists. The mathematical outside-only diagnostic
    # is retained separately, never interpreted as a validation.
    return {'model_version':VERSION,'scope':'CONDITIONAL_DEVELOPMENT_INFERENCE_NOT_QUALIFIED',
        'selected_grid_point':list(selected),'hypothesis_ids':list(ids),
        'feasible_vector_count':feasible_count(context.registered_voters,len(context.candidates)),
        'outside_vector_count':feasible_count(context.registered_voters,len(context.candidates))-len(vectors),
        'central_posteriors':central,'family_size':len(family.models) if family else 0,
        'scientific_qualification':False,'explanation_certificate':cert}
