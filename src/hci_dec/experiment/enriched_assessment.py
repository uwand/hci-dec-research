"""Observable-only content assessment and conditional object-diversity gate.

No likelihood or manipulation probability is inferred from these features.
The all-common upstream-error model is not excluded by object distinctions.
"""
from collections import Counter, defaultdict
from fractions import Fraction
from .protocol import require, _keys, _integer
from .enriched_documents import ARMS, TYPES
from .artifacts import digest


def vector(v, nullable=False):
    require(type(v) is list and len(v)==3 and all((nullable and x is None) or (type(x) is int and 0<=x<=600) for x in v),'Invalid candidate projection')


def tick(t): _integer(t,0,10**9,'visibility minute')


def token(v): require(type(v) is str and 0<len(v)<=128,'Invalid public identifier')


def validate(s):
    _keys(s,('station_id','registered_voters','reports','media','comparisons'),'public station'); token(s['station_id']); _integer(s['registered_voters'],1,600,'registered voters')
    require(type(s['reports']) is list and type(s['media']) is list and len(s['reports'])<=32 and len(s['media'])<=320,'Station budget exceeded')
    reports={}; media={}; contributors=defaultdict(list)
    for r in s['reports']:
        _keys(r,('id','contributor','revision','visible_minute','values','media_ids','eligible'),'public report')
        token(r['id']); token(r['contributor']); require(r['id'] not in reports,'Duplicate report'); reports[r['id']]=r
        _integer(r['revision'],1,32,'revision'); tick(r['visible_minute']); vector(r['values'],True)
        require(type(r['eligible']) is bool and type(r['media_ids']) is list and len(r['media_ids'])<=10,'Invalid report eligibility/media');
        for mid in r['media_ids']: token(mid)
        require(len(set(r['media_ids']))==len(r['media_ids']),'Duplicate media reference'); contributors[r['contributor']].append(r)
    for rs in contributors.values():
        rs=sorted(rs,key=lambda r:r['revision']); require([r['revision'] for r in rs]==list(range(1,len(rs)+1)) and [r['visible_minute'] for r in rs]==sorted(set(r['visible_minute'] for r in rs)),'Invalid revision history')
    for m in s['media']:
        _keys(m,('id','report_id','modality','duration_seconds','claimed_type','stage','context','claimed_version_minute','capture_minute','delivery_minute','interpretation_minute','quality','values','confidence'),'public media')
        token(m['id']); require(m['id'] not in media and m['report_id'] in reports,'Invalid media reference'); media[m['id']]=m
        require(m['id'] in reports[m['report_id']]['media_ids'],'Unlinked media');
        require(m['modality'] in ('PHOTO','VIDEO'),'Invalid modality')
        if m['modality']=='VIDEO': _integer(m['duration_seconds'],1,30,'video duration')
        else: require(m['duration_seconds'] is None,'Unexpected photo duration')
        require(m['claimed_type'] in (*TYPES,'UNRESOLVED_SOURCE') and m['stage'] in ('INTERMEDIATE','FINAL','UNKNOWN') and m['context'] in ('MATCH','WRONG','UNKNOWN'),'Invalid documentary context')
        for k in ('capture_minute','delivery_minute','interpretation_minute'): tick(m[k])
        if m['claimed_version_minute'] is not None:
            tick(m['claimed_version_minute']); require(m['claimed_version_minute']<=m['capture_minute'],'Future source version')
        require(m['capture_minute']<=reports[m['report_id']]['visible_minute']<=m['delivery_minute']<=m['interpretation_minute'],'Impossible media timeline')
        _integer(m['quality'],0,100,'quality'); vector(m['values'],True)
        require(type(m['confidence']) is list and len(m['confidence'])==3,'Invalid confidence vector')
        for x,c in zip(m['values'],m['confidence']):
            _integer(c,0,100,'confidence'); require(x is not None or c==0,'Missing field confidence')
    for r in reports.values():
        require(all(mid in media and media[mid]['report_id']==r['id'] for mid in r['media_ids']),'Broken media binding')
        require(sum(media[mid]['modality']=='VIDEO' for mid in r['media_ids'])<=2,'Video limit exceeded')
    _keys(s['comparisons'],ARMS,'observation arms')
    for rows in s['comparisons'].values():
        require(type(rows) is list and len(rows)<=51040,'Comparison budget exceeded'); ids=set()
        for c in rows:
            _keys(c,('id','a','b','relation','lineage','visible_minute','retracted_minute'),'public comparison')
            token(c['id']); require(c['id'] not in ids,'Duplicate comparison'); ids.add(c['id'])
            require(c['a'] in media and c['b'] in media and c['a']<c['b'] and c['relation'] in ('SAME','DISTINCT','UNKNOWN') and c['lineage'] in ('DERIVED','UNKNOWN'),'Invalid comparison')
            tick(c['visible_minute']); require(c['visible_minute']>=max(media[c[k]]['interpretation_minute'] for k in ('a','b')),'Premature comparison')
            if c['retracted_minute'] is not None:
                tick(c['retracted_minute']); require(c['retracted_minute']>c['visible_minute'],'Invalid retraction')
    return reports,media


def assess_document(report,media,t,policy):
    """Quality/context gates precede numerical comparison. Null is not zero."""
    result={'media_id':media['id'],'status':None,'readable_fields':[], 'matching_fields':[], 'mismatching_fields':[], 'discrepancy':None,'values':None}
    if max(media['delivery_minute'],media['interpretation_minute'])>t:
        result['status']='PENDING'; return result
    result['observed_metadata']={k:media[k] for k in ('modality','claimed_type','stage','context','claimed_version_minute','capture_minute','delivery_minute','interpretation_minute','quality','confidence')}
    if media['context']=='WRONG': result['status']='OUT_OF_SCOPE'
    elif media['stage']=='INTERMEDIATE': result['status']='INTERMEDIATE_COUNT'
    elif media['context']!='MATCH' or media['stage']!='FINAL' or media['quality']<policy['minimum_quality_percent']: result['status']='UNDETERMINED'
    else:
        vals=[v if v is not None and c>=policy['minimum_read_confidence_percent'] else None for v,c in zip(media['values'],media['confidence'])]
        if sum(v for v in vals if v is not None)>report.get('registered_voters',600): result['status']='INFEASIBLE_DOCUMENT'; return result
        fields=[j for j,v in enumerate(vals) if v is not None]; comparable=[j for j in fields if report['values'][j] is not None]
        match=[j for j in comparable if vals[j]==report['values'][j]]; mismatch=[j for j in comparable if vals[j]!=report['values'][j]]
        result.update(readable_fields=fields,matching_fields=match,mismatching_fields=mismatch,values=vals)
        if comparable: result['discrepancy']=round(float(Fraction(sum(abs(vals[j]-report['values'][j]) for j in comparable),max(1,sum(vals[j] for j in comparable)))),12)
        result['status']='CONTRADICTORY' if mismatch else 'FULL_SUPPORT' if len(match)==3 else 'PARTIAL_SUPPORT' if match else 'NO_NUMERIC_EVIDENCE'
    return result


def graph(nodes,claims):
    parents={m:m for m in nodes}
    def root(a):
        while parents[a]!=a: a=parents[a]
        return a
    for c in claims:
        if c['relation']=='SAME':
            a,b=root(c['a']),root(c['b']); parents[max(a,b)]=min(a,b)
    components={m:root(m) for m in nodes}; edges=set(); conflict=False
    for c in claims:
        a,b=components[c['a']],components[c['b']]
        if c['relation']=='DISTINCT':
            conflict|=a==b; edges.add(tuple(sorted((a,b))))
        if c['lineage']=='DERIVED' and a==b: conflict=True
    return components,edges,conflict


def lower_bound(ids,components,edges,conflict):
    """Exact test for >=2 supporting objects, not a general cardinality estimate.

    If there is no cannot-link among supporting components, they may all merge,
    with all other components separate. No posterior bounds follow from this.
    """
    if conflict: return None
    support={components[x] for x in ids}
    if not support: return 0
    return 2 if any(a in support and b in support for a,b in edges) else 1


def snapshot(s,t,arm,policy):
    require(arm in ARMS,'Unknown arm'); tick(t); reports,media=validate(s)
    active={}
    for r in sorted(reports.values(),key=lambda r:r['revision']):
        if r['visible_minute']<=t: active[r['contributor']]=r
    active=sorted(active.values(),key=lambda r:r['id']); eligible=[r for r in active if r['eligible'] and sum(x for x in r['values'] if x is not None)<=s['registered_voters']]
    # No assessment or public hash refers to future media contents/claims.
    visible_media={m['id']:m for r in eligible for m in (media[x] for x in r['media_ids']) if m['delivery_minute']<=t and m['interpretation_minute']<=t}
    assessed={r['id']:[assess_document({**r,'registered_voters':s['registered_voters']},media[x],t,policy) for x in r['media_ids']] for r in eligible}
    nodes={m for m,x in visible_media.items() if x['context']=='MATCH' and x['quality']>=policy['minimum_quality_percent']}
    claims=[c for c in s['comparisons'][arm] if c['visible_minute']<=t and (c['retracted_minute'] is None or c['retracted_minute']>t) and c['a'] in nodes and c['b'] in nodes]
    # Exclude retraction metadata not yet visible from snapshot binding.
    claims=[{k:v for k,v in c.items() if k!='retracted_minute'} for c in claims]
    comps,edges,provenance_conflict=graph(nodes,claims)
    all_assess=[a for aa in assessed.values() for a in aa]
    finals=[a for a in all_assess if a['values'] is not None and any(x is not None for x in a['values'])]
    numeric_conflict=any(a['status']=='CONTRADICTORY' for a in finals) or any(any(x is not None and y is not None and x!=y for x,y in zip(a['values'],b['values'])) for i,a in enumerate(finals) for b in finals[i+1:])
    hypotheses={tuple(r['values']) for r in eligible if None not in r['values']}
    hypotheses.update(tuple(a['values']) for a in finals if None not in a['values'] and sum(a['values'])<=s['registered_voters'])
    hypotheses=sorted(hypotheses)
    rows=[]
    for h in hypotheses:
        supporting=[a['media_id'] for a in finals if tuple(a['values'])==h and a['media_id'] in comps]
        partial=[{'media_id':a['media_id'],'fields': [i for i,x in enumerate(a['values']) if x is not None and x==h[i]]} for a in finals if None in a['values'] and all(x is None or x==h[i] for i,x in enumerate(a['values']))]
        count=lower_bound(supporting,comps,edges,provenance_conflict)
        contributors=sum(tuple(r['values'])==h for r in eligible)
        rows.append({'vector':list(h),'supporting_media':supporting,'partial_support':partial,'distinct_document_lower_bound_capped_2':count,'contributor_count':contributors,'documentary_gate':count is not None and count>=policy['minimum_distinct_documents'],'contributor_gate':contributors>=policy['minimum_contributors']})
    features=[]
    for r in eligible:
        aa=assessed[r['id']]; values=[a['discrepancy'] for a in aa if a['discrepancy'] is not None]
        support=[a['media_id'] for a in aa if a['status']=='FULL_SUPPORT']; per_component={}
        for a in aa:
            if a['discrepancy'] is not None:
                k=comps.get(a['media_id'],a['media_id']); per_component[k]=max(a['discrepancy'],per_component.get(k,0))
        comparable={j for a in aa for j in a['matching_fields']+a['mismatching_fields']}
        matching={j for a in aa for j in a['matching_fields']}; mismatching={j for a in aa for j in a['mismatching_fields']}
        features.append({'report_id':r['id'],'assessments':aa,'full_support_count':len(support),'partial_support_count':sum(a['status']=='PARTIAL_SUPPORT' for a in aa),'contradictory_document_count':sum(a['status']=='CONTRADICTORY' for a in aa),
            'document_discrepancy_max':max(values,default=None),'document_discrepancy_component_mean':round(sum(per_component.values())/len(per_component),12) if per_component else None,'document_field_mismatch_fraction':len(mismatching)/len(comparable) if comparable else None,
            'numeric_support_coverage':len(matching)/sum(x is not None for x in r['values']) if any(x is not None for x in r['values']) else None,
            'distinct_supporting_sources_lower_bound_capped_2':lower_bound(support,comps,edges,provenance_conflict),
            'inter_document_conflict':any(any(x is not None and y is not None and x!=y for x,y in zip(a['values'],b['values'])) for i,a in enumerate(aa) for b in aa[i+1:] if a['values'] is not None and b['values'] is not None),
            'document_extraction_uncertainty_max':max((round(1-sum(a['observed_metadata']['confidence'])/300,12) for a in aa if a['values'] is not None),default=None),
            'document_context_mismatch_count':sum(a['status']=='OUT_OF_SCOPE' for a in aa),
            'unresolved_document_count':sum(a['status'] in ('PENDING','UNDETERMINED','NO_NUMERIC_EVIDENCE','INFEASIBLE_DOCUMENT') for a in aa)})
    selected=[h for h in rows if h['documentary_gate'] and h['contributor_gate']]
    review=provenance_conflict or numeric_conflict or len(selected)>1
    status='REVIEW' if review else 'CONDITIONAL_DOCUMENTARY_PASS' if len(selected)==1 else 'INSUFFICIENT_DOCUMENTARY_SUPPORT'
    result={'station_id':s['station_id'],'cutoff':t,'arm':arm,'eligible_report_ids':[r['id'] for r in eligible], 'visible_report_count':len(active),'features':features,'active_claims':claims,'source_components':comps,'hypotheses':rows,
            'provenance_conflict':provenance_conflict,'numeric_conflict':numeric_conflict,'conditional_status':status,'conditional_vector':selected[0]['vector'] if status=='CONDITIONAL_DOCUMENTARY_PASS' else None,
            'upstream_common_error_admissible':True,'operational_status':'REVIEW' if review else 'ABSTAIN','probabilistic_status':'UNQUALIFIED_MULTI_DOCUMENT_LIKELIHOOD','outside_status':'UNMODELED_PROBABILITY_NO_VALIDATION'}
    # The commitment includes only evaluated public prefix, not hidden or future observations.
    result['snapshot_sha256']=digest({'reports':eligible,'media':list(visible_media.values()),'claims':claims,'cutoff':t})
    return result
