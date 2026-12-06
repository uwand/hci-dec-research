"""Bounded candidate projected likelihoods for the enriched observation contract.
Conditional on selected report/capture masks and observed graph. Distinct objects
are not evidence of independent upstream errors. Not a field-qualified model.
"""
from itertools import product
from math import exp, log, log1p, fsum, isfinite
from fractions import Fraction as F
from . import consensus_models as cm
from .protocol import require

FAMILIES=('COMMON_UPSTREAM','LINKED_UPSTREAM','OBJECT_AMBIGUITY')
GRID=cm.GRID
COPY=.9
MAX_OBSERVATIONS=32

# Scaled nonnegative polynomials. Only relative likelihood is needed for Bayes;
# retained log scale is necessary for joint likelihood fitting and mixtures.
def scale(poly, offset=0.):
    z=max(poly.values()); require(z>0 and isfinite(z),'Invalid polynomial scale')
    return ({k:v/z for k,v in poly.items()}, offset+log(z))


def mul(a,b,n,k):
    out={}
    for x,u in a[0].items():
        for y,v in b[0].items():
            z=cm.merge(x,y)
            if z is not None and cm.feasible_count(n,k,z):
                w=u*v
                require(w>0,'Scaled likelihood coefficient underflow')
                out[z]=out.get(z,0.)+w
                require(len(out)<=cm.MAX_TERMS,'Likelihood term budget exceeded')
    return scale(out,a[1]+b[1])


def latent(a,n,k,copy):
    poly={c:copy*w for c,w in a[0].items()}
    poly[()]=poly.get((),0.)+(1-copy)*cm.average(a[0],n,k)
    return scale(poly,a[1])


def emission(fields,n,k,e):
    if not fields: return ({():1.},0.)
    require(len(dict(fields))==len(fields) and all(type(i) is int and 0<=i<k and type(v) is int and v>=0 for i,v in fields),'Invalid count projection')
    p=1/(n+2); noise=exp(len(fields)*log(p)+sum(v for _,v in fields)*log1p(-p))
    require(noise>0,'Emission underflow')
    a={():e*noise}
    if cm.feasible_count(n,k,fields): a[fields]=1-e
    return scale(a)


def hierarchical(n,k,groups,point,copy=COPY):
    """Y -> upstream U -> object Z -> report/capture projections.
    U copies Y with q, Z copies U with r, each measurement copies Z with 1-e.
    Remaining latent draws are uniform feasible; measurement noise geometric.
    Groups/objects/measurements are nested tuples; masks fixed by design.
    """
    require(tuple(point) in GRID and 0<copy<1 and 1<=k<=8 and 0<=n<=600,'Invalid likelihood configuration')
    require(sum(len(o) for g in groups for o in g)<=MAX_OBSERVATIONS and all(g and all(o for o in g) for g in groups),'Likelihood observation budget exceeded')
    q,e=point; result=({():1.},0.)
    for g in groups:
        upstream=({():1.},0.)
        for obj in g:
            z=({():1.},0.)
            for fields in obj: z=mul(z,emission(fields,n,k,e),n,k)
            upstream=mul(upstream,latent(z,n,k,copy),n,k)
        result=mul(result,latent(upstream,n,k,q),n,k)
    return result


def mixture(a,b):
    m=max(a[1],b[1]); out={}
    for poly,offset in (a,b):
        w=.5*exp(offset-m); require(w>0,'Mixture underflow')
        for k,v in poly.items():
            require(w*v>0,'Mixture coefficient underflow')
            out[k]=out.get(k,0.)+w*v
    require(len(out)<=cm.MAX_TERMS,'Mixture term budget exceeded')
    return scale(out,m)


def prepare(station,snap):
    """Public-only fixed observation selection. Attach report to first readable
    final capture by ID (not by numerical agreement). Alternative assignment
    and unknown provenance are model uncertainty, not known ground truth.
    """
    rs={r['id']:r for r in station['reports']}; ms={m['id']:m for m in station['media']}
    fields={}; links={}; nodes={}; attached={}
    for f in snap['features']:
        rid=f['report_id']; r=rs[rid]; fields['R:'+rid]=tuple((i,x) for i,x in enumerate(r['values']) if x is not None)
        available=[]
        for a in f['assessments']:
            mid=a['media_id']; m=ms[mid]
            # Mask/context/quality only, not agreement with report or feasibility.
            if a['status']=='PENDING' or m['stage']!='FINAL' or m['context']!='MATCH' or m['quality']<50: continue
            vals=tuple((i,x) for i,(x,c) in enumerate(zip(m['values'],m['confidence'])) if x is not None and c>=80)
            if vals:
                key='M:'+mid; fields[key]=vals; available.append(mid); nodes[mid]=snap['source_components'].get(mid,mid)
        attached[rid]=min(available) if available else None
    objects={}
    for key in sorted(fields):
        kind,ident=key.split(':',1)
        obj=('M:'+nodes[ident]) if kind=='M' else ('M:'+nodes[attached[ident]]) if attached[ident] is not None else key
        objects.setdefault(obj,[]).append(fields[key]); links[key]=obj
    # Even a contradictory provenance graph is retained as a model diagnostic,
    # but cannot authorize a conditional decision.
    parents={o:o for o in objects}
    def root(x):
        while parents[x]!=x: x=parents[x]
        return x
    for c in snap['active_claims']:
        if c['lineage']=='DERIVED' and c['a'] in nodes and c['b'] in nodes:
            a,b=root('M:'+nodes[c['a']]),root('M:'+nodes[c['b']]); parents[max(a,b)]=min(a,b)
    # Shared contributor: sources acquired by same actor may share errors.
    for rid in attached:
        objs=sorted({links['M:'+a['media_id']] for f in snap['features'] if f['report_id']==rid for a in f['assessments'] if 'M:'+a['media_id'] in links} | {links['R:'+rid]})
        for obj in objs[1:]:
            a,b=root(objs[0]),root(obj); parents[max(a,b)]=min(a,b)
    groups={}
    for obj in sorted(objects): groups.setdefault(root(obj),[]).append(tuple(objects[obj]))
    vectors=tuple(sorted({tuple(v for _,v in f) for f in fields.values() if len(f)==3 and sum(v for _,v in f)<=station['registered_voters']}))
    all_fields=tuple(fields[x] for x in sorted(fields))
    return {'n':station['registered_voters'],'vectors':vectors,'fields':fields,'report_assignment':attached,'measurement_objects':links,
            'common':(tuple(tuple(v) for v in objects.values()),) if objects else (),
            'linked':tuple(tuple(v) for v in groups.values()),'single_object':((all_fields,),) if all_fields else (),
            'separate_objects':(tuple((v,) for v in all_fields),) if all_fields else ()}


def models(pre,point):
    n=pre['n']; common=hierarchical(n,3,pre['common'],point)
    linked=common if pre['common']==pre['linked'] else hierarchical(n,3,pre['linked'],point)
    ambiguous=mixture(hierarchical(n,3,pre['single_object'],point),hierarchical(n,3,pre['separate_objects'],point))
    return dict(zip(FAMILIES,(common,linked,ambiguous)))


def log_likelihood(poly,y):
    v=cm.at(poly[0],y); require(v>0,'Zero conditional likelihood'); return log(v)+poly[1]


def posterior(pre,poly):
    # Scaled coefficients may exceed a probability if summed; use positive
    # complementary integrals directly, not cm.distribution's probability cap.
    n=pre['n']; vectors=pre['vectors']; total=cm.feasible_count(n,3)
    masses=[cm.at(poly[0],v) for v in vectors]
    outside=fsum(w*(cm.feasible_count(n,3,c)-sum(cm.matches(c,v) for v in vectors)) for c,w in poly[0].items())
    masses.append(outside); z=fsum(masses); require(z>0 and isfinite(z),'Invalid posterior normalizer')
    return [x/z for x in masses]


def rational(n,k,groups,y,point,copy=F(9,10)):
    """Independent finite enumeration of latent states, exact fractions."""
    q,e=map(lambda x:F(str(x)),point); space=[v for v in product(range(n+1),repeat=k) if sum(v)<=n]; p=F(1,n+2)
    def trans(a,b,c): return c*(a==b)+(1-c)/len(space)
    def emit(z,fields):
        noise=F(1)
        for i,v in fields: noise*=p*(1-p)**v
        return (1-e)*all(z[i]==v for i,v in fields)+e*noise
    out=F(1)
    for group in groups:
        mass=F(0)
        for u in space:
            a=trans(y,u,q)
            for obj in group:
                b=F(0)
                for z in space:
                    c=trans(u,z,copy)
                    for fields in obj: c*=emit(z,fields)
                    b+=c
                a*=b
            mass+=a
        out*=mass
    return out


def oracle_audit():
    cases=0; maximum=0.
    fixtures=[(),((((0,1),),),), (((((0,1),),((1,0),)),),), (((((0,1),),),(((0,0),(1,1)),)),), (((((0,1),),),), ((((1,1),),),))]
    # use explicit compact fixtures (group -> object -> observation -> fields)
    a=((0,1),); b=((1,0),); c=((0,0),(1,1)); d=((0,3),)
    fixtures=[(),(((a,),),),(((a,b),),),(((a,),(c,)),),(((a,),),((c,),)),(((a,d),),)]
    for g in fixtures:
        for point in GRID:
            poly=hierarchical(2,2,g,point)
            for y in [(0,0),(1,0),(0,2),(1,1)]:
                got=exp(log_likelihood(poly,y)); expected=float(rational(2,2,g,y,point)); maximum=max(maximum,abs(got-expected)); cases+=1
    require(maximum<=1e-12,'Rational oracle mismatch'); return {'cases':cases,'max_absolute_difference':maximum,'tolerance':1e-12,'status':'PASS','scope':'SMALL_SIMPLEX_JOINT_LIKELIHOOD_ONLY'}
