"""Bounded model alternatives and independent small-simplex rational oracle.

The reference is unchanged. The alternative shares the contamination indicator
within a documentary group, conditional on fixed report masks. Neither model
asserts that disclosed components are independent in reality.
"""
from fractions import Fraction as F
from itertools import product
from math import exp, log, fsum
from . import consensus_models as m

FAMILIES = ('REFERENCE', 'SHARED_CONTAMINATION')


def group_shared(n, k, group, q, e):
    """Clean branch: all observed projections copy Z; noise branch: geometric.

    Empty masks contribute unit mass; contradictory projections eliminate the
    clean branch. The independent geometric noise branch is normalized over
    all nonnegative observed counts, including infeasible reports.
    """
    fields = ()
    for obs in group:
        fields = m.merge(fields, obs)
        if fields is None:
            break
    noise_fields = [v for obs in group for _, v in obs]
    if not noise_fields:
        return {(): 1.}
    p = 1 / (n + 2)
    noise = e * exp(len(noise_fields) * log(p) + sum(noise_fields) * log(1-p))
    m.require(noise > 0, 'Shared noise likelihood underflow')
    out = {(): noise}
    if fields is not None and m.feasible_count(n, k, fields):
        out[fields] = q * (1-e)
        out[()] += (1-q)*(1-e)*m.feasible_count(n,k,fields)/m.feasible_count(n,k)
    return out


def polynomial(family, n, k, groups, q, e):
    m.require(family in FAMILIES, 'Unknown family')
    if family == 'REFERENCE':
        return m.polynomial(n,k,groups,q,e)
    m.require((q,e) in m.GRID and 1 <= k <= m.MAX_CANDIDATES and 0 <= n <= m.MAX_REGISTERED, 'Likelihood dimension or grid budget exceeded')
    m.require(all(groups) and sum(map(len,groups)) <= m.MAX_REPORTS, 'Likelihood report budget exceeded')
    result = {(): 1.}
    for group in groups:
        for obs in group:
            m.feasible_count(n,k,obs)  # validates even infeasible counts
        result = m.multiply(result,group_shared(n,k,group,q,e),n,k)
    return result


def joint(family, context, fields, groups, point):
    return polynomial(family,context.registered_voters,len(context.candidates),tuple(tuple(fields[r] for r in g) for g in groups),*point)


def coarsenings(groups, limit=4):
    """All set partitions of observed components, within explicit small budget."""
    m.require(type(limit) is int and 0 <= len(groups) <= limit <= 4, 'Coarsening budget exceeded')
    if not groups:
        return ((),)
    result = []
    def visit(i, blocks):
        if i == len(groups):
            result.append(tuple(sorted(tuple(sorted(r for g in b for r in g)) for b in blocks)))
            return
        for j in range(len(blocks)):
            visit(i+1,blocks[:j]+[blocks[j]+[groups[i]]]+blocks[j+1:])
        visit(i+1,blocks+[[groups[i]]])
    visit(0,[])
    return tuple(sorted(set(result)))


def rational_oracle(family,n,k,groups,q,e,vectors):
    """Independent exhaustive latent-state sum; no polynomial/count helpers."""
    if family not in FAMILIES or not 0 <= n <= 4 or not 1 <= k <= 3 or sum(map(len,groups)) > 4:
        raise ValueError('Oracle budget exceeded')
    q,e=F(str(q)),F(str(e)); p=F(1,n+2)
    omega=[v for v in product(range(n+1),repeat=k) if sum(v)<=n]
    def emission(obs,z):
        return F(all(z[i]==v for i,v in obs)), (p**len(obs))*((1-p)**sum(v for _,v in obs))
    def prod(xs):
        x=F(1)
        for a in xs: x*=a
        return x
    def likelihood(y):
        ans=F(1)
        for group in groups:
            total=F(0)
            for z in omega:
                pairs=[emission(obs,z) for obs in group]
                if family=='REFERENCE':
                    em=prod((1-e)*a+e*b for a,b in pairs)
                else:
                    em=(1-e)*prod(a for a,b in pairs)+e*prod(b for a,b in pairs)
                total+=(q*int(y==z)+(1-q)/len(omega))*em
            ans*=total
        return ans
    ls={y:likelihood(y) for y in omega}
    outside=[v for v in omega if v not in vectors]
    prior=[F(1,len(omega)) for _ in vectors]+[F(len(outside),len(omega))]
    l=[ls[v] for v in vectors]+[sum((ls[v] for v in outside),F(0))/len(outside) if outside else F(0)]
    weights=[a*b for a,b in zip(prior,l)]; z=sum(weights)
    return prior,l,[w/z for w in weights]


def oracle_audit(tolerance=1e-12):
    fixtures=[(0,1,(),()),(2,2,(),((0,0),)),(2,2,(((),),),()),
              (2,2,((((0,1),),((1,1),)),),((1,1),(0,0))),
              (2,2,((((0,1),),((0,2),)),),((1,0),)),
              (2,2,((((0,3),),),(((1,1),),)),((0,1),)),
              (1,1,((((0,0),),),),((0,),(1,))),
              (3,2,((((0,1),(1,1)),),(((0,1),(1,1)),)),((1,1),(2,0))),
              (3,2,((((0,1),(1,1)),((0,1),(1,1))),),((1,1),(2,0)))]
    cases=0; maximum=0.
    for family in FAMILIES:
        for n,k,groups,vectors in fixtures:
            for q,e in m.GRID:
                actual=m.distribution(polynomial(family,n,k,groups,q,e),n,k,vectors)
                exact=rational_oracle(family,n,k,groups,q,e,vectors)
                maximum=max(maximum,max(abs(a-float(b)) for xs,ys in zip(actual,exact) for a,b in zip(xs,ys)))
                cases+=1
    m.require(maximum <= tolerance,'Independent rational oracle mismatch')
    # Empty/noisy projections and copies are probability masses, not posterior calibration.
    return {'cases':cases,'max_absolute_difference':maximum,'tolerance':tolerance,'status':'PASS','scope':'SMALL_SIMPLEX_RATIONAL_ORACLE'}
