"""Digest-bound revised Step 5.3.A. No fitted model is reused or authorized."""
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from . import protocol as p, qualification as prior, dependence_qualification as dq
from . import enriched_documents as gen, enriched_assessment as assess
from .artifacts import canonical_bytes, digest, sha, parse, safe_file, fresh_bundle

VERSION=gen.VERSION
SCOPE='ENRICHED_DOCUMENTARY_ENGINEERING_NOT_H1_H2_H3_QUALIFICATION'
POLICY_SHA='5f50d3ac7d2257a615877a20d8cf7be799c243ee8ab4f3d7fe9050c0afeab2ba'
FLAGS={'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'scientific_qualification':False}


def producer():
    root=Path(__file__).parent
    names=('enriched_documents.py','enriched_assessment.py','enriched_qualification.py','enriched_cli.py','artifacts.py','protocol.py')
    return {n:sha((root/n).read_text(encoding='utf-8').encode()) for n in names}


def historical(config):
    path=Path(config).parent
    designs=[p.build_design(parse((path/n).read_bytes())) for n in prior.HISTORICAL]
    _,risk=prior.compute_plan(path/'step5_1_risk_qualification.json'); _,dep=dq.compute_plan(path/'step5_2_consensus_qualification.json')
    policy=parse((path/'step5_3_risk_coverage.json').read_bytes())
    cfg=deepcopy(designs[0]['protocol']); cfg.update(study_id='HCI53-COVERAGE',study_seed=policy['study_seed'],purpose='ENGINEERING')
    cfg['base_config']['stations']['count']=policy['stations_per_world']; cfg['replicates']={k:policy['qualification_replicates_per_regime'] if k=='DEVELOPMENT' else 1 for k in p.PARTITIONS}
    coverage=p.build_design(cfg)
    # Also exclude the never-installed earlier conditional 5.3.A proposal.
    aborted=[]
    for i,(name,prob) in enumerate((('MULTIPLE',0.0),('SINGLE',1.0))):
        old=deepcopy(cfg); old.update(study_id='HCI53A-'+name,study_seed=2026120501+i)
        old['base_config']['stations']['count']=12; old['base_config']['contributors']['per_station_range']=[2,4]; old['base_config']['reporting']['shared_origin_probability']=prob
        for regime in old['core_regimes']:
            regime['overrides'].setdefault('reporting',{})['shared_origin_probability']=prob
            for phase in regime.get('phases',[]): phase['overrides'].setdefault('reporting',{})['shared_origin_probability']=prob
        old['replicates']={k:2 if k=='DEVELOPMENT' else 1 for k in p.PARTITIONS}; aborted.append(p.build_design(old))
    return [*designs,*risk.values(),*dep.values(),coverage,*aborted]


def compute_plan(config):
    policy=parse(Path(config).read_bytes()); p.require(digest(policy)==POLICY_SHA,'Frozen enriched documentary policy mismatch')
    old=historical(config); old_seeds={a['seed'] for d in old for a in d['allocation']}; old_ids={a['world_id'] for d in old for a in d['allocation']}
    old_seeds.update(p._seed(20261128,r,phase,i) for r in [f'S{j}' for j in range(8)] for phase in (('pre_shift','post_shift') if r=='S7' else (None,)) for i in (1,2))
    allocation=[]
    for stratum in sorted(policy['profiles']):
        for r in range(1,policy['worlds_per_stratum']+1):
            w=f"{policy['study_id']}-{stratum}-r{r:04d}"; s=gen.seed(policy['master_seed'],w)
            p.require(s not in old_seeds and w not in old_ids,'Allocation overlap'); old_seeds.add(s); old_ids.add(w)
            station_seeds=[gen.seed(s,f'ST-{i+1:04d}') for i in range(policy['stations_per_world'])]
            p.require(len(set(station_seeds))==len(station_seeds) and not old_seeds.intersection(station_seeds),'Station seed collision'); old_seeds.update(station_seeds)
            allocation.append({'world_id':w,'stratum':stratum,'seed':s,'station_seeds':station_seeds,'role':'QUALIFICATION'})
    design={'version':VERSION,'allocation':allocation,'random_streams':list(gen.STREAMS),'derivation':'SHA256 canonical JSON keyed rejection sampling; version/root/stream/semantic keys/counter','historical_design_sha256':[digest(d) for d in old]}
    return {'version':VERSION,'scope':SCOPE,'policy':policy,'producer':producer(),'design_sha256':digest(design),**FLAGS},design


def write(path,v): path.write_bytes(canonical_bytes(v))


def plan(config,out):
    v,d=compute_plan(config)
    with fresh_bundle(out,(config,)) as stage: write(stage/'plan.json',v); write(stage/'design.json',d)
    return {'result':'PASS','plan_sha256':digest(v),'design_sha256':digest(d),**FLAGS}


def route(config,root,ph):
    v,d=compute_plan(config); root=Path(root)
    p.require(prior.load_json(root,'plan.json',ph)==v and prior.load_json(root,'design.json',v['design_sha256'])==d,'Enriched plan mismatch')
    return v,d


def prepare(config,root,ph,role,out):
    p.require(role=='QUALIFICATION','Role locked'); v,d=route(config,root,ph); pub=[]; secret=[]
    with fresh_bundle(out,(config,root)) as stage:
        (stage/'public').mkdir(); (stage/'restricted').mkdir()
        for a in d['allocation']:
            public,private=gen.generate_world(a,v['policy']); w=a['world_id']
            for s in public['stations']: assess.validate(s)
            write(stage/'public'/(w+'.json'),public); write(stage/'restricted'/(w+'.json'),private)
            pub.append({'world_id':w,'sha256':digest(public)}); secret.append({'world_id':w,'sha256':digest(private)})
        pm={'version':VERSION,'plan_sha256':ph,'sources':pub}; sm={'version':VERSION,'plan_sha256':ph,'public_manifest_sha256':digest(pm),'sources':secret,'release':v['policy']['release']}
        write(stage/'public-manifest.json',pm); write(stage/'restricted-manifest.json',sm)
        r={'result':'PASS','plan_sha256':ph,'role':role,'worlds':len(pub),'stations':len(pub)*v['policy']['stations_per_world'],'public_manifest_sha256':digest(pm),'restricted_manifest_sha256':digest(sm),**FLAGS}; write(stage/'data-summary.json',r)
    return r


def load_population(data,manifest,expected,ph,design,role,public_hash=None):
    data=Path(data); m=prior.load_json(data,manifest,expected)
    keys=['version','plan_sha256','sources']+(['public_manifest_sha256','release'] if role=='restricted' else [])
    p._keys(m,keys,'population manifest'); p.require(m['version']==VERSION and m['plan_sha256']==ph,'Manifest binding mismatch')
    if role=='restricted': p.require(m['public_manifest_sha256']==public_hash and m['release']==1001,'Restricted manifest binding mismatch')
    ids=[a['world_id'] for a in design['allocation']]; p.require([s['world_id'] for s in m['sources']]==ids,'Population allocation mismatch')
    directory=data/role; p.require({x.name for x in directory.iterdir()}=={w+'.json' for w in ids},'Unexpected population inventory')
    worlds=[]
    for a,src in zip(design['allocation'],m['sources']):
        p._keys(src,('world_id','sha256'),'source'); w=prior.load_json(directory,a['world_id']+'.json',src['sha256'])
        p._keys(w,('version','world_id','stratum','stations'),'world'); p.require(w['version']==VERSION and w['world_id']==a['world_id'] and w['stratum']==a['stratum'],'World binding mismatch')
        p.require([s['station_id'] for s in w['stations']]==[f'ST-{i+1:04d}' for i in range(len(a['station_seeds']))],'Station allocation mismatch'); worlds.append(w)
    return worlds


def envelope(kind,ph,body): return {'version':VERSION,'scope':SCOPE,'kind':kind,'plan_sha256':ph,'producer':producer(),**FLAGS,'body':body}


def read_artifact(root,kind,h,ph):
    v=prior.load_json(root,kind+'.json',h); p.require(v==envelope(kind,ph,v['body']),'Artifact contract mismatch'); return v


def commit(config,root,ph,data,public_hash):
    v,d=route(config,root,ph); policy=v['policy']; worlds=load_population(data,'public-manifest.json',public_hash,ph,d,'public')
    predictions=[]
    for w in worlds:
        for s in w['stations']:
            for t in policy['cutoffs']:
                for arm in policy['arms']:
                    predictions.append({'world_id':w['world_id'],'stratum':w['stratum'],**assess.snapshot(s,t,arm,policy)})
    return envelope('commit',ph,{'public_manifest_sha256':public_hash,'predictions_sha256':digest(predictions),'predictions':predictions,'snapshot_count':len(predictions)})


def intrinsic(s,z):
    media={m['id']:m for m in z['media']}; reports={r['id']:r for r in s['reports']}; sources=z['sources']; flags={}
    for r in reports.values():
        flags[r['id']]=any(len(media[mid]['captured_fields'])==3 and sources[media[mid]['object']]['versions'][media[mid]['version']]['stage']=='FINAL' and sources[media[mid]['object']]['versions'][media[mid]['version']]['values']==r['values'] for mid in r['media_ids'])
    return flags


def fraction(a,b): return round(a/b,12) if b else None


def stats(rows):
    n=len(rows); c=Counter()
    for row in rows: c.update(row['counts'])
    c=dict(sorted(c.items())); accepted=c.get('conditional_pass',0); wrong=c.get('wrong_conditional_pass',0); reports=c.get('reports_generated',0)
    return {'stations':n,'counts':c,'intrinsic_consistency':fraction(c.get('intrinsic_consistent',0),reports),'observable_consistency':fraction(c.get('observable_consistent',0),reports),
            'conditional_coverage':fraction(accepted,n),'conditional_wrong_incidence':fraction(wrong,n),'conditional_error':fraction(wrong,accepted),
            'operational_coverage':0.0,'operational_conditional_error':None,'review_rate':fraction(c.get('review',0),n),'extraction_accuracy':fraction(c.get('extracted_correct_fields',0),c.get('extracted_readable_fields',0))}


def evaluate(pred,s,z):
    t=pred['cutoff']; rs={r['id']:r for r in s['reports']}; ms={m['id']:m for m in s['media']}; hm={m['id']:m for m in z['media']}; sources=z['sources']; flags=intrinsic(s,z); c=Counter(reports_generated=len(rs),intrinsic_consistent=sum(flags.values()),reports_visible=pred['visible_report_count'],eligible_reports=len(pred['eligible_report_ids']),intentional_reports=sum(r['intentional'] for r in z['reports']),ordinary_error_reports=sum(r['ordinary_error'] for r in z['reports']))
    available=[o for o in sources if any(v['created']<=t for v in o['versions'])]; delivered={hm[mid]['object'] for mid,m in ms.items() if m['delivery_minute']<=t}; c.update({'available_objects':len(available),'stations_multiple_available':int(len(available)>=2),'delivered_objects':len(delivered),'stations_multiple_delivered':int(len(delivered)>=2),'available_upstream_groups':len({o['error_origin'] for o in available}),'captured_objects':len({hm[mid]['object'] for mid,m in ms.items() if m['capture_minute']<=t}),'available_objects_'+str(len(available)):1,'delivered_objects_'+str(len(delivered)):1})
    for f in pred['features']:
        c['observable_consistent']+=int(f['full_support_count']>0)
        if f['full_support_count']>0 and not flags[f['report_id']]: c['false_observable_consistent']+=1
        for a in f['assessments']:
            c['document_'+a['status']]+=1
            if a['values'] is not None:
                m=hm[a['media_id']]; true=sources[m['object']]['versions'][m['version']]['values']
                for j in a['readable_fields']: c['extracted_readable_fields']+=1; c['extracted_correct_fields']+=int(a['values'][j]==true[j])
    for claim in pred['active_claims']:
        a,b=hm[claim['a']]['object'],hm[claim['b']]['object']; eq=a==b
        c['claims_'+claim['relation']]+=1
        if claim['relation']=='SAME' and not eq: c['false_merge']+=1
        if claim['relation']=='DISTINCT' and eq: c['false_split']+=1
        if claim['relation']!='UNKNOWN': c['correct_comparisons']+=int((claim['relation']=='SAME')==eq)
        if claim['lineage']=='DERIVED': c['false_lineage']+=int(sources[a]['parent']!=b and sources[b]['parent']!=a)
    c['provenance_conflict']+=int(pred['provenance_conflict']); c['numeric_conflict']+=int(pred['numeric_conflict']); c['review']+=int(pred['conditional_status']=='REVIEW')
    c['stations_documentary_gate']+=int(any(h['documentary_gate'] for h in pred['hypotheses']))
    bounds=[h['distinct_document_lower_bound_capped_2'] for h in pred['hypotheses'] if h['distinct_document_lower_bound_capped_2'] is not None]
    c['max_supporting_object_bound_'+str(max(bounds,default=0) if not pred['provenance_conflict'] else 'UNRESOLVED')]+=1
    h=pred['conditional_vector']; c['conditional_pass']+=int(h is not None)
    if h is not None:
        c['wrong_conditional_pass']+=int(h!=z['truth']); row=next(r for r in pred['hypotheses'] if r['vector']==h)
        objects={hm[mid]['object'] for mid in row['supporting_media'] if len(hm[mid]['captured_fields'])==3 and sources[hm[mid]['object']]['versions'][hm[mid]['version']]['stage']=='FINAL' and sources[hm[mid]['object']]['versions'][hm[mid]['version']]['values']==h}
        c['false_documentary_pass']+=int(len(objects)<2)
        c['pass_shared_upstream']+=int(len({sources[i]['error_origin'] for i in objects})<2)
    return {'world_id':pred['world_id'],'station_id':pred['station_id'],'stratum':pred['stratum'],'arm':pred['arm'],'cutoff':t,'counts':dict(c),'status':pred['conditional_status']}


def score(config,root,ph,data,public_hash,commit_root,kh,restricted_hash,release):
    p.require(release==1001,'Qualification release must follow cutoff at frozen tick 1001')
    v,d=route(config,root,ph); locked=read_artifact(commit_root,'commit',kh,ph)
    replay=commit(config,root,ph,data,public_hash); p.require(locked==replay,'Public commitment replay mismatch')
    public=load_population(data,'public-manifest.json',public_hash,ph,d,'public'); private=load_population(data,'restricted-manifest.json',restricted_hash,ph,d,'restricted',public_hash)
    # Validate restricted generator binding independently of decision evaluation.
    for a,pu,pr in zip(d['allocation'],public,private):
        expected_pub,expected_priv=gen.generate_world(a,v['policy']); p.require(pu==expected_pub and pr==expected_priv,'Generator replay mismatch')
    index={(w['world_id'],s['station_id']):s for w in public for s in w['stations']}; hidden={(w['world_id'],s['station_id']):s for w in private for s in w['stations']}
    cases=[evaluate(x,index[x['world_id'],x['station_id']],hidden[x['world_id'],x['station_id']]) for x in locked['body']['predictions']]
    groups=defaultdict(list); world_groups=defaultdict(list); transitions=defaultdict(list)
    for r in cases:
        groups[(r['stratum'],r['arm'],r['cutoff'])].append(r); world_groups[(r['world_id'],r['arm'],r['cutoff'])].append(r); transitions[(r['world_id'],r['station_id'],r['arm'])].append(r)
    aggregate=[{'stratum':s,'arm':a,'cutoff':t,**stats(rows)} for (s,a,t),rows in sorted(groups.items())]
    worlds=[{'world_id':w,'arm':a,'cutoff':t,**stats(rows)} for (w,a,t),rows in sorted(world_groups.items())]
    transition_counts=Counter(); first_pass=Counter()
    for (w,station,arm),rows in transitions.items():
        ordered=sorted(rows,key=lambda r:r['cutoff']); first=next((r['cutoff'] for r in ordered if r['status']=='CONDITIONAL_DOCUMENTARY_PASS'),None)
        first_pass[(ordered[0]['stratum'],arm,str(first))]+=1
        for a,b in zip(ordered,ordered[1:]): transition_counts[(a['stratum'],arm,a['cutoff'],b['cutoff'],a['status'],b['status'])]+=1
    main=next(r for r in aggregate if r['stratum']=='MIXED' and r['arm']=='RICH' and r['cutoff']==1000); counts=main['counts']; n=counts['reports_generated']; floor=v['policy']['strict_consistency_floor_percent']
    checks={'intrinsic_strictly_above_80':100*counts['intrinsic_consistent']>floor*n,'observable_strictly_above_80':100*counts['observable_consistent']>floor*n,'multiple_available_majority':2*counts['stations_multiple_available']>main['stations'],'all_operational_validation_withheld':all(x['operational_status']!='VALIDATED' for x in locked['body']['predictions'])}
    by_world={(r['world_id'],r['arm'],r['cutoff']):r for r in worlds}; paired=[{'world_id':w['world_id'],'rich_minus_sparse_conditional_coverage':round(by_world[w['world_id'],'RICH',1000]['conditional_coverage']-by_world[w['world_id'],'SPARSE',1000]['conditional_coverage'],12)} for w in public]
    return envelope('report',ph,{'commit_sha256':kh,'public_manifest_sha256':public_hash,'restricted_manifest_sha256':restricted_hash,'snapshot_count':len(cases),'generator_checks':checks,'generator_status':'PASS' if all(checks.values()) else 'FAIL','qualification_status':'REPRESENTATION_CHECKED_MODELS_NOT_SCIENTIFICALLY_QUALIFIED' if all(checks.values()) else 'GENERATOR_CRITERION_FAILED_NO_RESEEDING',
        'gates':{'G03':'BLOCKED_NEW_FEATURE_CALIBRATION','G04':'BLOCKED_MULTI_DOCUMENT_LIKELIHOOD_AND_PROVENANCE_CHANNEL','G05':'BLOCKED_NO_QUALIFIED_MATCHED_COVERAGE','G08':'REVIEW_REQUIRED','G11':'REVIEW_REQUIRED'},'main_nominal':main,'aggregate':aggregate,'world_metrics':worlds,'paired_world_differences':paired,'first_conditional_pass_cutoff':[{'stratum':s,'arm':a,'cutoff':t,'count':n} for (s,a,t),n in sorted(first_pass.items())],'transitions':[{'stratum':s,'arm':a,'from_cutoff':t,'to_cutoff':u,'from_status':x,'to_status':y,'count':n} for (s,a,t,u,x,y),n in sorted(transition_counts.items())]})


def summary(v,verify=False):
    b=v['body']; r={'result':'PASS','kind':v['kind'],'artifact_sha256':digest(v),'plan_sha256':v['plan_sha256'],'snapshot_count':b['snapshot_count'],**FLAGS}
    if v['kind']=='commit': r['predictions_sha256']=b['predictions_sha256']
    else: r.update({k:b[k] for k in ('generator_checks','generator_status','qualification_status','main_nominal','gates')})
    if verify: r['verification_status']='ENRICHED_DOCUMENTARY_REPLAY_MATCH'
    return r


def save(out,v,inputs):
    with fresh_bundle(out,inputs) as stage: write(stage/(v['kind']+'.json'),v)
    return summary(v)
