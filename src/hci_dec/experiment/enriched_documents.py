"""Versioned engineering generator. Truth -> source versions -> reports/captures.

SHA-256 keyed draws isolate processes; no mutable RNG and no retry on outcomes.
The public side contains synthetic observations, not image-derived evidence.
"""
from collections import Counter
from .artifacts import canonical_bytes, sha, digest
from .protocol import require, _keys

VERSION = 'enriched-documentary-0.2'
CANDIDATES = ('A', 'B', 'C')
TYPES = ('TALLY_BOARD', 'PAPER_MINUTES', 'OBSERVER_TALLY_SHEET', 'COUNTING_OBSERVATION')
STREAMS = ('electoral_truth','document_creation','document_lineage','coordination',
           'contributor_behavior','document_selection','transcription','media_acquisition',
           'content_extraction','network_availability','provenance_assessment')
ARMS = ('SPARSE','RICH','NOISY','LATE')


def seed(*parts):
    return int(sha(canonical_bytes([VERSION, *parts]))[:16], 16)


def draw(root, stream, *parts, n=100):
    require(stream in STREAMS and type(n) is int and n > 0, 'Invalid random stream')
    # Rejection removes modulo bias; never redraw because of generated outcomes.
    bound = (2**64 // n) * n
    i = 0
    while True:
        v = seed(root, stream, *parts, i)
        if v < bound: return v % n
        i += 1


def change(vector, direction):
    v = list(vector); a = direction % 3; b = (a+1)%3
    amount = min(v[a], 8)
    if not amount: a,b = max(range(3),key=lambda j:v[j]), min(range(3),key=lambda j:v[j]); amount=min(v[a],8)
    v[a] -= amount; v[b] += amount
    return v


def generate_station(world_seed, station_id, profile, rates, policy):
    s = seed(world_seed, station_id)
    def d(stream,*keys,n=100): return draw(s,stream,*keys,n=n)
    def chance(rate,stream,*keys): return d(stream,*keys)<rate
    truth = [70+d('electoral_truth',j,n=101) for j in range(3)]
    coordinated = chance(rates['coordinated_station'],'coordination','station')
    false_vector = change(truth,d('coordination','direction',n=3))
    sources = []
    for k in range(profile):
        typ = TYPES[k] if k<2 else TYPES[2+d('document_creation','third_type',n=2)]
        parent = k>0 and (chance(rates['copy_minutes'],'document_lineage',k) if k==1 else rates['copy_minutes']==100)
        origin = 0 if parent else k
        vector = list(sources[0]['versions'][-1]['values']) if parent else list(truth)
        # A coordinated source error is generated upstream, not to match a report post hoc.
        if k==0 and coordinated: vector = list(false_vector)
        elif chance(rates['source_error'],'document_creation',k,'error'): vector=change(vector,d('document_creation',k,'direction',n=3))
        final = 38 if k==0 else 68 if k==1 else 45
        versions = ([{'stage':'INTERMEDIATE','created':25,'values':[v//2 for v in vector]}] if k==0 else [])
        versions.append({'stage':'FINAL','created':final,'values':vector})
        sources.append({'object':k,'type':typ,'parent':0 if parent else None,'error_origin':origin,'versions':versions})
    reports=[]; media=[]; hidden_reports=[]; hidden_media=[]
    n=2+d('contributor_behavior','count',n=7)
    for i in range(n):
        rid=f'R{i+1:02d}'
        deliberate=chance(rates['intentional_report_error'],'contributor_behavior',i,'intent')
        ordinary=not deliberate and chance(rates['ordinary_report_error'],'transcription',i,'ordinary')
        collaborator=coordinated and chance(65,'coordination',i,'collaborator')
        primary=0 if collaborator else d('document_selection',i,'primary',n=profile)
        source=sources[primary]; version=source['versions'][-1]
        vals=list(version['values'])
        if deliberate: vals=change(vals,d('transcription',i,'intentional',n=3))
        elif ordinary: vals=change(vals,d('transcription',i,'ordinary',n=3))
        submit=version['created']+2+d('network_availability',i,'submit',n=12)
        arrival=submit+d('network_availability',i,'report',n=8)
        captures=[]
        if chance(rates['primary_media'],'media_acquisition',i,'primary'): captures.append((primary,len(source['versions'])-1))
        # Additional documents chosen without consulting concordance.
        if chance(rates['extra_media'],'media_acquisition',i,'extra'):
            k=d('document_selection',i,'extra',n=profile); captures.append((k,len(sources[k]['versions'])-1))
        if chance(20,'media_acquisition',i,'intermediate'): captures.append((0,0))
        if captures: submit=max(submit,max(sources[k]['versions'][v]['created']+1 for k,v in captures)); arrival=max(arrival,submit)
        mids=[]
        for j,(k,v) in enumerate(captures):
            src=sources[k]; ver=src['versions'][v]; mid=f'M{i+1:02d}-{j+1:02d}'; mids.append(mid)
            captured=ver['created']+1
            delivered=arrival+d('network_availability',i,j,'media',n=6)
            if chance(rates['late_media'],'network_availability',i,j,'late'): delivered=1005
            read_at=delivered+d('network_availability',i,j,'interpret',n=4)
            # A short direct-counting clip cannot establish the full final vector.
            clip=src['type']=='COUNTING_OBSERVATION' and j<2
            captured_fields=[f for f in range(3) if not clip or f!=d('media_acquisition',i,j,'clip_missing',n=3)]
            observed=[]; conf=[]
            for f,x in enumerate(ver['values']):
                missing=f not in captured_fields or chance(rates['missing_field'],'content_extraction',i,j,f,'missing')
                wrong=chance(rates['wrong_read'],'content_extraction',i,j,f,'wrong')
                observed.append(None if missing else x+1 if wrong else x)
                conf.append(0 if missing else 70 if wrong and chance(70,'content_extraction',i,j,f,'uncertain') else 95)
            context='UNKNOWN' if chance(rates['unknown_context'],'content_extraction',i,j,'context') else 'MATCH'
            media.append({'id':mid,'report_id':rid,'modality':'VIDEO' if src['type']=='COUNTING_OBSERVATION' and j<2 else 'PHOTO',
                          'duration_seconds':25 if src['type']=='COUNTING_OBSERVATION' and j<2 else None,
                          'claimed_type':src['type'],'stage':ver['stage'],'context':context,'claimed_version_minute':ver['created'],
                          'capture_minute':captured,'delivery_minute':delivered,'interpretation_minute':read_at,
                          'quality':80+d('media_acquisition',i,j,'quality',n=21),'values':observed,'confidence':conf})
            hidden_media.append({'id':mid,'object':k,'version':v,'captured_fields':captured_fields})
        reports.append({'id':rid,'contributor':f'C{i+1:02d}','revision':1,'visible_minute':arrival,'values':vals,'media_ids':mids,'eligible':True})
        hidden_reports.append({'id':rid,'primary':primary,'intentional':deliberate or collaborator,'ordinary_error':ordinary})
    # Pairwise comparisons are a synthetic measurement proxy. Public IDs only name media.
    by_id={m['id']:m for m in media}; actual={m['id']:m['object'] for m in hidden_media}
    aliases={mid:(actual[mid]+1)%max(profile,2) if chance(policy['noisy_alias_percent'],'provenance_assessment',mid,'alias') else actual[mid] for mid in actual}
    comparisons={a:[] for a in ARMS}
    for i,a in enumerate(sorted(actual)):
        for b in sorted(actual)[i+1:]:
            if not chance(policy['pair_review_percent'],'provenance_assessment',a,b,'review'): continue
            at=max(by_id[a]['interpretation_minute'],by_id[b]['interpretation_minute'])+1
            same=actual[a]==actual[b]; noisy_same=aliases[a]==aliases[b]
            if chance(policy['noisy_flip_percent'],'provenance_assessment',a,b,'flip'): noisy_same=not noisy_same
            for arm,eq,t in [('RICH',same,at),('LATE',same,max(1005,at)),('NOISY',noisy_same,at)]:
                rel='SAME' if eq else 'DISTINCT'
                lineage='DERIVED' if not eq and (sources[actual[a]]['parent']==actual[b] or sources[actual[b]]['parent']==actual[a]) else 'UNKNOWN'
                if arm=='NOISY' and chance(policy['noisy_flip_percent'],'provenance_assessment',a,b,'lineage'): lineage='UNKNOWN' if lineage=='DERIVED' else 'DERIVED'
                comparisons[arm].append({'id':f'P-{a}-{b}','a':a,'b':b,'relation':rel,'lineage':lineage,'visible_minute':t,
                    'retracted_minute':t+15 if arm=='NOISY' and chance(policy['noisy_retract_percent'],'provenance_assessment',a,b,'retract') else None})
    public={'station_id':station_id,'registered_voters':600,'reports':reports,'media':media,'comparisons':comparisons}
    private={'station_id':station_id,'truth':truth,'sources':sources,'reports':hidden_reports,'media':hidden_media,'coordinated':coordinated}
    return public,private


def generate_world(allocation,policy):
    strata=allocation['stratum']; s=allocation['seed']; profile=[]
    for n,count in enumerate(policy['profiles'][strata],1): profile.extend([n]*count)
    # Fixed exact profile counts, permuted without coupling other random streams.
    profile=[v for _,v in sorted(enumerate(profile),key=lambda x:seed(s,'profile-order',x[0]))]
    pairs=[generate_station(s,f'ST-{i+1:04d}',v,policy['rates_percent'][strata],policy) for i,v in enumerate(profile)]
    header={'version':VERSION,'world_id':allocation['world_id'],'stratum':strata}
    return {**header,'stations':[p for p,_ in pairs]}, {**header,'stations':[t for _,t in pairs]}
