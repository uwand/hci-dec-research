"""Independent structural and numerical checks for enriched explanations.
No import of the documentary assessment, risk or likelihood producers.
The checker reconstructs their *specified* diagnostics, not electoral truth.
"""
from collections import Counter, defaultdict
from itertools import combinations, product
from math import comb, exp, fsum, isclose, isfinite
from .artifacts import digest

ITEMS = ('scope','documents','provenance','hypotheses','risk','observations','posterior','decision','qualification')
FAMILIES = ('COMMON_UPSTREAM','LINKED_UPSTREAM','OBJECT_AMBIGUITY')
POINTS = tuple(product((.4,.7,.9),(.05,.2,.4)))
# Independent arithmetic checker tolerance, NOT the cross-platform comparator.
ABS=1e-12
REL=1e-10


def approx(a,b):
    if type(a)!=type(b): return False
    if isinstance(a,dict): return a.keys()==b.keys() and all(approx(a[k],b[k]) for k in a)
    if isinstance(a,list): return len(a)==len(b) and all(approx(x,y) for x,y in zip(a,b))
    if isinstance(a,float): return isfinite(a) and isfinite(b) and isclose(a,b,abs_tol=ABS,rel_tol=REL)
    return a==b


def conflict(a,b):
    return any(x is not None and y is not None and x!=y for x,y in zip(a,b))


def components(nodes, pairs):
    # Independent connected-component search (rather than producer union-find).
    adj={x:set() for x in nodes}
    for a,b in pairs:
        adj[a].add(b); adj[b].add(a)
    result={}
    for x in sorted(nodes):
        if x in result: continue
        todo=[x]; seen=set()
        while todo:
            y=todo.pop()
            if y not in seen: seen.add(y); todo.extend(adj[y]-seen)
        result.update({y:min(seen) for y in seen})
    return result


def assessment(r,m,t,n,policy):
    a={'media_id':m['id'],'status':'PENDING','readable_fields':[],'matching_fields':[],'mismatching_fields':[],'discrepancy':None,'values':None}
    if m['interpretation_minute']>t or m['delivery_minute']>t: return a
    a['observed_metadata']={k:m[k] for k in ('modality','claimed_type','stage','context','claimed_version_minute','capture_minute','delivery_minute','interpretation_minute','quality','confidence')}
    if m['context']=='WRONG': a['status']='OUT_OF_SCOPE'; return a
    if m['stage']=='INTERMEDIATE': a['status']='INTERMEDIATE_COUNT'; return a
    if m['context']!='MATCH' or m['stage']!='FINAL' or m['quality']<policy['minimum_quality_percent']:
        a['status']='UNDETERMINED'; return a
    v=[x if c>=policy['minimum_read_confidence_percent'] else None for x,c in zip(m['values'],m['confidence'])]
    fields=[j for j,x in enumerate(v) if x is not None]
    if sum(v[j] for j in fields)>n: a['status']='INFEASIBLE_DOCUMENT'; return a
    comparable=[j for j in fields if r['values'][j] is not None]; equal=[j for j in comparable if v[j]==r['values'][j]]; different=[j for j in comparable if j not in equal]
    a.update(values=v,readable_fields=fields,matching_fields=equal,mismatching_fields=different,
             discrepancy=round(sum(abs(v[j]-r['values'][j]) for j in comparable)/max(1,sum(v[j] for j in comparable)),12) if comparable else None,
             status='CONTRADICTORY' if different else 'FULL_SUPPORT' if len(equal)==3 else 'PARTIAL_SUPPORT' if equal else 'NO_NUMERIC_EVIDENCE')
    return a


def facts(s,t,arm,policy):
    n=s['registered_voters']; grouped=defaultdict(list)
    for r in s['reports']:
        if r['visible_minute']<=t: grouped[r['contributor']].append(r)
    active=sorted((max(rs,key=lambda r:r['revision']) for rs in grouped.values()),key=lambda r:r['id'])
    rs=[r for r in active if r['eligible'] and sum(x for x in r['values'] if x is not None)<=n]
    ms={m['id']:m for m in s['media']}; visible=[ms[x] for r in rs for x in r['media_ids'] if max(ms[x]['delivery_minute'],ms[x]['interpretation_minute'])<=t]
    aa={r['id']:[assessment(r,ms[x],t,n,policy) for x in r['media_ids']] for r in rs}
    nodes={m['id'] for m in visible if m['context']=='MATCH' and m['quality']>=policy['minimum_quality_percent']}
    claims=[{k:v for k,v in c.items() if k!='retracted_minute'} for c in s['comparisons'][arm] if c['visible_minute']<=t and (c['retracted_minute'] is None or t<c['retracted_minute']) and {c['a'],c['b']}<=nodes]
    comps=components(nodes,[(c['a'],c['b']) for c in claims if c['relation']=='SAME']); edges={(comps[c['a']],comps[c['b']]) for c in claims if c['relation']=='DISTINCT'}
    pc=any(comps[c['a']]==comps[c['b']] and (c['relation']=='DISTINCT' or c['lineage']=='DERIVED') for c in claims)
    def lower(ids):
        roots={comps[x] for x in ids}
        return None if pc else 0 if not roots else 2 if any(a in roots and b in roots for a,b in edges) else 1
    finals=[a for r in rs for a in aa[r['id']] if a['values'] is not None and any(x is not None for x in a['values'])]
    nc=any(a['status']=='CONTRADICTORY' for a in finals) or any(conflict(a['values'],b['values']) for a,b in combinations(finals,2))
    hs=sorted({tuple(x['values']) for x in rs+finals if None not in x['values'] and sum(x['values'])<=n})
    hypotheses=[]
    for h in hs:
        sup=[a['media_id'] for a in finals if tuple(a['values'])==h and a['media_id'] in comps]
        part=[{'media_id':a['media_id'],'fields':[j for j,x in enumerate(a['values']) if x is not None]} for a in finals if None in a['values'] and not conflict(a['values'],h)]
        d=lower(sup); c=sum(tuple(r['values'])==h for r in rs)
        hypotheses.append({'vector':list(h),'supporting_media':sup,'partial_support':part,'distinct_document_lower_bound_capped_2':d,'contributor_count':c,'documentary_gate':d is not None and d>=policy['minimum_distinct_documents'],'contributor_gate':c>=policy['minimum_contributors']})
    features=[]
    for r in rs:
        assessments=aa[r['id']]; support=[a['media_id'] for a in assessments if a['status']=='FULL_SUPPORT']; ds=defaultdict(list)
        for a in assessments:
            if a['discrepancy'] is not None: ds[comps.get(a['media_id'],a['media_id'])].append(a['discrepancy'])
        match={j for a in assessments for j in a['matching_fields']}; mismatch={j for a in assessments for j in a['mismatching_fields']}; total=len(match|mismatch); nr=sum(x is not None for x in r['values']); counts=Counter(a['status'] for a in assessments)
        features.append({'report_id':r['id'],'assessments':assessments,'full_support_count':len(support),'partial_support_count':counts['PARTIAL_SUPPORT'],'contradictory_document_count':counts['CONTRADICTORY'],'document_discrepancy_max':max((max(x) for x in ds.values()),default=None),'document_discrepancy_component_mean':round(fsum(max(x) for x in ds.values())/len(ds),12) if ds else None,'document_field_mismatch_fraction':len(mismatch)/total if total else None,'numeric_support_coverage':len(match)/nr if nr else None,'distinct_supporting_sources_lower_bound_capped_2':lower(support),'inter_document_conflict':any(conflict(a['values'],b['values']) for a,b in combinations(assessments,2) if a['values'] is not None and b['values'] is not None),'document_extraction_uncertainty_max':max((round(1-sum(a['observed_metadata']['confidence'])/300,12) for a in assessments if a['values'] is not None),default=None),'document_context_mismatch_count':counts['OUT_OF_SCOPE'],'unresolved_document_count':sum(counts[k] for k in ('PENDING','UNDETERMINED','NO_NUMERIC_EVIDENCE','INFEASIBLE_DOCUMENT'))})
    selected=[h['vector'] for h in hypotheses if h['documentary_gate'] and h['contributor_gate']]; review=pc or nc or len(selected)>1
    return {'scope':{'station_id':s['station_id'],'cutoff':t,'arm':arm,'eligible_report_ids':[r['id'] for r in rs],'visible_report_count':len(active),'snapshot_sha256':digest({'reports':rs,'media':visible,'claims':claims,'cutoff':t})},'documents':features,'provenance':{'active_claims':claims,'source_components':comps,'provenance_conflict':pc,'upstream_common_error_admissible':True},'hypotheses':hypotheses,'numeric_conflict':nc,'conditional_status':'REVIEW' if review else 'CONDITIONAL_DOCUMENTARY_PASS' if selected else 'INSUFFICIENT_DOCUMENTARY_SUPPORT','conditional_vector':selected[0] if len(selected)==1 and not review else None,'operational_status':'REVIEW' if review else 'ABSTAIN'}


def risk_rows(s,f,fit):
    rs={r['id']:r['values'] for r in s['reports']}; out=[]
    for a in f['documents']:
        rid=a['report_id']; v=rs[rid]; known=[x for x in v if x is not None]
        dif=[x!=y for oid in f['scope']['eligible_report_ids'] if oid!=rid for x,y in zip(v,rs[oid]) if x is not None and y is not None]
        quality=[d['observed_metadata']['quality']/100 for d in a['assessments'] if 'observed_metadata' in d]; support=a['numeric_support_coverage']; distinct=a['distinct_supporting_sources_lower_bound_capped_2']
        values=[float(sum(known)>s['registered_voters']),(3-len(known))/3,sum(dif)/len(dif) if dif else None,1-max(quality) if quality else None,a['document_discrepancy_max'],a['document_discrepancy_component_mean'],a['document_field_mismatch_fraction'],None if support is None else 1-support,float(not a['full_support_count']),float(bool(a['partial_support_count'])),float(bool(a['contradictory_document_count'])),float(a['inter_document_conflict']),a['document_extraction_uncertainty_max'],float(bool(a['document_context_mismatch_count'])),float(bool(a['unresolved_document_count'])),None if distinct is None else 1-distinct/2]
        values=[round(x,12) if x is not None else None for x in values]; row={'report_id':rid,'values':values,'scores':{},'probabilities':{},'alerts':{}}
        for name,model in fit['risk']['models'].items():
            pre=model['preprocessor']; n=len(pre['median']); z=[pre['median'][i] if values[i] is None else values[i] for i in range(n)]; vec=z+[float(x is None) for x in values[:n]]
            if name=='ENRICHED_FUSION': vec.extend([z[2]*z[4],z[2]*z[7],z[3]*z[4]])
            std=[(x-m)/sd for x,m,sd in zip(vec,pre['mean'],pre['scale'])]; score=round(fsum(x*y for x,y in zip([1.,*std],model['coefficients'])),12); c=model['calibrator']; zz=c['intercept']+c['slope']*(score-c['mean'])/c['scale']; prob=round(1/(1+exp(-zz)) if zz>=0 else exp(zz)/(1+exp(zz)),12); threshold=model['operating_point']['threshold']; row['scores'][name]=score; row['probabilities'][name]=prob; row['alerts'][name]=threshold is not None and score>=threshold
        out.append(row)
    return out


def observation_structure(s,f):
    rs={r['id']:r for r in s['reports']}; ms={m['id']:m for m in s['media']}; nodes=f['provenance']['source_components']; fields={}; assignments={}; links={}; by_report={}
    for a in f['documents']:
        rid=a['report_id']; rk='R:'+rid; fields[rk]=tuple(x if x is not None else -1 for x in rs[rid]['values']); mids=[]
        for d in a['assessments']:
            mid=d['media_id']; m=ms[mid]
            if d['status']=='PENDING' or m['stage']!='FINAL' or m['context']!='MATCH' or m['quality']<50: continue
            x=tuple(v if v is not None and c>=80 else -1 for v,c in zip(m['values'],m['confidence']))
            if x==(-1,-1,-1): continue
            key='M:'+mid; fields[key]=x; mids.append(mid); links[key]='M:'+nodes.get(mid,mid)
        assignments[rid]=min(mids,default=None); links[rk]=links['M:'+assignments[rid]] if mids else rk; by_report[rid]=[links['M:'+m] for m in mids]+[links[rk]]
    objects=defaultdict(list)
    for k in sorted(fields): objects[links[k]].append(fields[k])
    edges=[]
    for c in f['provenance']['active_claims']:
        if c['lineage']=='DERIVED' and 'M:'+c['a'] in fields and 'M:'+c['b'] in fields: edges.append((links['M:'+c['a']],links['M:'+c['b']]))
    for objs in by_report.values(): edges.extend(zip(objs,objs[1:]))
    comps=components(objects,edges); groups=defaultdict(list)
    for o in sorted(objects): groups[comps[o]].append(objects[o])
    all_fields=[fields[k] for k in sorted(fields)]; vs=sorted({x for x in fields.values() if -1 not in x and sum(x)<=s['registered_voters']})
    public={'vectors':[list(v) for v in vs],'observation_count':len(fields),'report_assignment':assignments,'measurement_objects':links}
    return public,([list(objects.values())] if objects else [],list(groups.values()),[[all_fields]] if fields else [],[[[v] for v in all_fields]] if fields else [])

# Alternate sparse likelihood algebra using fixed 3-tuples with -1 wildcards.
# All integration counts derived independently with binomial coefficients.
W=(-1,-1,-1)
def size(n,x):
    rem=n-sum(v for v in x if v>=0); k=x.count(-1)
    return comb(rem+k,k) if rem>=0 else 0


def multiply(a,b,n):
    out=defaultdict(float)
    for x,u in a.items():
        for y,v in b.items():
            if any(j>=0 and k>=0 and j!=k for j,k in zip(x,y)): continue
            z=tuple(max(j,k) for j,k in zip(x,y))
            if size(n,z): out[z]+=u*v
    if not out or len(out)>4096: raise ValueError('Independent term budget')
    return dict(out)


def mix_copy(a,n,c):
    out={k:c*v for k,v in a.items()}; out[W]=out.get(W,0.)+(1-c)*fsum(v*size(n,k)/size(n,W) for k,v in a.items()); return out


def poly(n,groups,q,e):
    # Normalize each product by its sum of coefficients; track log scale for
    # mixture using log-scale arithmetic independently from producer max scaling.
    from math import log
    def norm(a,l=0.):
        z=fsum(a.values())
        if not z>0: raise ValueError('Independent zero mass')
        return {k:v/z for k,v in a.items()},l+log(z)
    def mul(a,b): return norm(multiply(a[0],b[0],n),a[1]+b[1])
    def copy(a,c): return norm(mix_copy(a[0],n,c),a[1])
    one=({W:1.},0.); result=one; p=1/(n+2)
    for g in groups:
        u=one
        for o in g:
            z=one
            for x in o:
                fields=[v for v in x if v>=0]
                if not fields: continue
                a={W:e*p**len(fields)*(1-p)**sum(fields)}
                if size(n,x): a[x]=1-e
                z=mul(z,norm(a))
            u=mul(u,copy(z,.9))
        result=mul(result,copy(u,q))
    return result


def distribution(n,vectors,a):
    def match(k,v): return all(x==-1 or x==y for x,y in zip(k,v))
    vals=[fsum(w for k,w in a.items() if match(k,v)) for v in vectors]
    vals.append(fsum(w*(size(n,k)-sum(match(k,v) for v in vectors)) for k,w in a.items())); z=fsum(vals)
    return [v/z for v in vals]


def posteriors(s,obs,groups):
    n=s['registered_voters']; common,linked,single,separate=groups; result=[]
    for q,e in POINTS:
        a=poly(n,common,q,e); b=a if common==linked else poly(n,linked,q,e); c=poly(n,single,q,e); d=poly(n,separate,q,e); mx=max(c[1],d[1]); mix=defaultdict(float)
        for pp,scale in (c,d):
            for k,v in pp.items(): mix[k]+=.5*exp(scale-mx)*v
        for name,pp in zip(FAMILIES,(a[0],b[0],mix)):
            result.append({'family':name,'point':[q,e],'probabilities':distribution(n,obs['vectors'],pp)})
    return result


def posterior_summary(witness,vectors,fit):
    ps=[x['probabilities'] for x in witness]; central={x['family']:x['probabilities'] for x in witness if x['point']==fit['likelihood']['selected_grid_points'][x['family']]}
    bounds=[{'vector':v,'lower':min(p[i] for p in ps),'upper':max(p[i] for p in ps),'margin':min(p[i]-max(p[j] for j in range(len(p)) if j!=i) for p in ps)} for i,v in enumerate(vectors)]
    return {'central':central,'bounds':bounds,'outside_bounds':[min(x[-1] for x in ps),max(x[-1] for x in ps)],'model_count':len(ps)}


def decisions(s,f,obs,post,policy):
    def outcome(st,v=None): return {'status':st,'vector':v,'failure':None}
    rs=[r['values'] for r in s['reports'] if r['id'] in f['scope']['eligible_report_ids']]; vv=[]
    for j in range(3):
        passing=[x for x,k in Counter(r[j] for r in rs if r[j] is not None).items() if 100*k>=70*len(rs)]
        if len(passing)!=1: break
        vv.append(passing[0])
    baseline=outcome('CONDITIONAL_ACCEPT',vv) if len(vv)==3 and sum(vv)<=s['registered_voters'] else outcome('ABSTAIN')
    result={'B1':baseline,'OPERATIONAL':outcome(f['operational_status']),'documentary_only':outcome(f['conditional_status'],f['conditional_vector']),'failure':None,'grid':{}}
    vectors=obs['vectors']; pp=post['central']['COMMON_UPSTREAM']; i=min(range(len(vectors)),key=lambda j:(-pp[j],vectors[j])) if vectors else None; conf=pp[i] if i is not None else None; forced=outcome('CONDITIONAL_ACCEPT',vectors[i]) if i is not None else outcome('ABSTAIN'); result.update(FORCED=forced,forced_confidence=conf)
    for l in policy['decision_grid']['selective']: result[f'SELECTIVE_{l:.2f}']=forced if conf is not None and conf>=l else outcome('ABSTAIN')
    hs={tuple(h['vector']):h for h in f['hypotheses']}
    for l,m in product(policy['decision_grid']['lower'],policy['decision_grid']['margin']):
        passing=[b['vector'] for b in post['bounds'] if hs[tuple(b['vector'])]['documentary_gate'] and hs[tuple(b['vector'])]['contributor_gate'] and b['lower']>=l and b['margin']>=m and b['margin']>0]
        if len(passing)>1: raise ValueError('Independent uniqueness violation')
        result['grid'][f'L{l:.2f}_M{m:.2f}']=outcome('REVIEW') if f['operational_status']=='REVIEW' else outcome('CONDITIONAL_ACCEPT',passing[0]) if passing else outcome('ABSTAIN')
    return result


def qualification(s,f,post):
    cap=.4+.6/size(s['registered_voters'],W)
    return {'operational_probability_qualified':False,'risk_calibration_qualified':False,'common_upstream_retained':True,'common_q040_upper_ceiling':cap,'robust_lower_ceiling_blocks_all_thresholds':cap<.5,'outside_included':True,'reason_codes':['MODEL_NOT_SCIENTIFICALLY_QUALIFIED','COMMON_UPSTREAM_Q040_CEILING']+(['QUALIFIED_CONFLICT_REVIEW'] if f['operational_status']=='REVIEW' else [])+(['INSUFFICIENT_DOCUMENTARY_OR_CONTRIBUTOR_SUPPORT'] if not any(x['documentary_gate'] and x['contributor_gate'] for x in f['hypotheses']) else [])}


def expected(s,t,arm,representation,policy,fit,scope_binding):
    f=facts(s,t,arm,representation); obs,groups=observation_structure(s,f); witness=posteriors(s,obs,groups); post=posterior_summary(witness,obs['vectors'],fit)
    return {'scope':f['scope']|scope_binding,'documents':f['documents'],'provenance':f['provenance'],'hypotheses':f['hypotheses'],'risk':risk_rows(s,f,fit),'observations':obs,'posterior':post|{'witness':witness},'decision':decisions(s,f,obs,post,policy),'qualification':qualification(s,f,post)}


def checklist(c,expected_items):
    """Checks only independently constructed expected facts; no producer replay.
    Numerical posterior accuracy and exact decision comparisons are separate.
    Unknown keys or changed digest invalidate scope (even when self-rehashed).
    """
    body=c.get('items',{}); result={}
    for k in ITEMS:
        if k not in body: result[k]='MISSING'; continue
        # Exact public structure and decisions; only numeric diagnostics may
        # differ by independent arithmetic tolerance. Threshold decisions exact.
        ok=approx(body[k],expected_items[k]) if k in ('documents','risk','posterior','qualification') else body[k]==expected_items[k]
        if k=='decision':
            v=dict(body[k]); w=dict(expected_items[k]); a=v.pop('forced_confidence',None); b=w.pop('forced_confidence',None); ok=v==w and approx(a,b)
        result[k]='CORRECT' if ok else 'INCORRECT'
    if set(c)!={'items','certificate_sha256'} or set(body)-set(ITEMS) or c.get('certificate_sha256')!=digest(body): result['scope']='INCORRECT'
    return result
