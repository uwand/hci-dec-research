"""Step 5.2 bounded consensus qualification, with persistent public commitment.

No final held-out role is accessible. The independent diagnostic population is
never used to choose a likelihood family or change a fitted grid point.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations
from math import fsum, log
from pathlib import Path
from . import protocol as p, qualification as prior, consensus_models as m, dependence_models as dm
from . import consensus_training as ct
from .artifacts import canonical_bytes, digest, sha, parse, safe_file, fresh_bundle
from hci_dec.hybrid.consensus import ConditionalModel, ConditionalModelFamily, decide_hybrid_consensus

VERSION='consensus-qualification-0.1'
SCOPE='PHASE5_CONSENSUS_QUALIFICATION_NOT_FINAL_H2_H3_EVALUATION'
POLICY_SHA='330fdec3ec1e6b63be010de5ec656a65056d3ee5c27c212a4d4b3b0ad0777835'
ASOF=1001
ROLES=('TRAIN','QUALIFICATION')


def producer():
    root=Path(__file__).resolve().parent
    return {'previous_consensus':ct.producer(),'previous_risk_plan':prior.producer(),
            'source_sha256':{n:sha((root/n).read_text(encoding='utf-8').encode()) for n in ('dependence_models.py','dependence_qualification.py','dependence_cli.py')}}


def envelope(kind,ph,body):
    return {'version':VERSION,'kind':kind,'scope':SCOPE,'plan_sha256':ph,'producer':producer(),
            'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'scientific_qualification':False,'body':body}


def summary(v,verify=False):
    b=v['body']; out={k:v[k] for k in ('kind','scope','plan_sha256','held_out_generation_allowed','held_out_evaluation_allowed','scientific_qualification')}
    out.update(result='PASS',artifact_sha256=digest(v))
    if v['kind']=='fit': out.update(selected_grid_points=b['selected_grid_points'],snapshot_count=b['snapshot_count'],fit_attempts=18,oracle_audit=b['oracle_audit'])
    elif v['kind']=='commit': out.update(snapshot_count=len(b['predictions']),predictions_sha256=digest(b['predictions']))
    elif v['kind']=='report': out.update(gates=b['gates'],qualification_status=b['qualification_status'],snapshot_count=b['snapshot_count'],provenance=b['provenance'],status_counts=b['status_counts'],central_diagnostics=b['central_diagnostics'],projection=b['projection'],sensitivity=b['sensitivity'])
    if verify: out['verification_status']='CONSENSUS_QUALIFICATION_REPLAY_MATCH'
    return out


def read_artifact(root,kind,h,ph):
    v=prior.load_json(root,kind+'.json',h)
    p.require(v==envelope(kind,ph,v['body']),'Consensus qualification artifact contract mismatch')
    p.require({x.name for x in Path(root).iterdir()}=={kind+'.json'},'Unexpected artifact inventory')
    return v


def save(out,v,inputs):
    with fresh_bundle(out,inputs) as stage: prior.persist(stage/(v['kind']+'.json'),v)
    return summary(v)


def compute_plan(config):
    config=Path(config); policy=parse(config.read_bytes()); p.require(digest(policy)==POLICY_SHA,'Frozen consensus policy mismatch')
    old,previous=prior.compute_plan(config.parent/'step5_1_risk_qualification.json')
    historical=[p.build_design(parse((config.parent/n).read_bytes())) for n in prior.HISTORICAL]
    base=historical[0]['protocol']; designs={}
    for i,(name,slot,count) in enumerate((('fit','TRAIN',policy['train_replicates_per_regime']),('qualification','DEVELOPMENT',policy['qualification_replicates_per_regime']))):
        cfg=deepcopy(base); cfg.update(study_id='HCI52-'+name.upper(),study_seed=policy['study_seed']+i,purpose='ENGINEERING')
        cfg['base_config']['stations']['count']=policy['stations_per_world']; cfg['replicates']={k:count if k==slot else 1 for k in p.PARTITIONS}
        designs[name]=p.build_design(cfg)
    seeds=set(); ids=set()
    for design in [*historical,*previous.values(),*designs.values()]:
        s={a['seed'] for a in design['allocation']}; j={a['world_id'] for a in design['allocation']}
        p.require(not s&seeds and not j&ids,'Allocation overlap'); seeds|=s; ids|=j
    return {'version':VERSION,'scope':SCOPE,'policy':policy,'producer':producer(),'previous_risk_plan_sha256':digest(old),
            'designs':{k:digest(v) for k,v in designs.items()},'roles':{'TRAIN':['fit','TRAIN'],'QUALIFICATION':['qualification','DEVELOPMENT']},
            'held_out_generation_allowed':False,'held_out_evaluation_allowed':False},designs


def plan(config,out):
    v,designs=compute_plan(config)
    with fresh_bundle(out,(config,)) as stage:
        prior.persist(stage/'plan.json',v)
        for k,d in designs.items(): prior.persist(stage/(k+'.json'),d)
    return {'result':'PASS','plan_sha256':digest(v),'designs':v['designs'],'held_out_generation_allowed':False,'held_out_evaluation_allowed':False}


def route(config,root,ph,role):
    p.require(role in ROLES,'Consensus qualification role locked')
    v,designs=compute_plan(config)
    p.require(prior.load_json(root,'plan.json',ph)==v,'Consensus qualification plan mismatch')
    p.require({x.name for x in Path(root).iterdir()}=={'plan.json','fit.json','qualification.json'},'Unexpected plan inventory')
    for k,d in designs.items(): p.require(prior.load_json(root,k+'.json',v['designs'][k])==d,'Consensus design mismatch')
    name,slot=v['roles'][role]
    return Path(root)/(name+'.json'),v['designs'][name],slot,designs[name]


def prepare(config,root,ph,role,out):
    d,h,slot,_=route(config,root,ph,role)
    with fresh_bundle(out,(config,root)) as stage:
        s=p.generate_partition(d,h,slot,stage/'worlds')
        v={'result':'PASS','role':role,'plan_sha256':ph,'design_sha256':h,'partition_manifest_sha256':s['plan_manifest_sha256'],'worlds':s['worlds'],'stations':s['stations']}
        prior.persist(stage/'data-summary.json',v)
    return v


def population(config,root,ph,role,data):
    d,h,slot,design=route(config,root,ph,role)
    rows,sources,cutoff=ct.population(d,h,slot,Path(data)/'worlds',ASOF)
    return d,h,slot,design,rows,sources,cutoff


def fit(config,root,ph,train,th):
    d,h,slot,_,rows,sources,_=population(config,root,ph,'TRAIN',train)
    prep=[m.prepare(c) for _,_,c in rows]
    truth=ct.truth_after_commit(d,h,slot,Path(train)/'worlds',th,ASOF,rows,sources)
    grid={}; selected={}
    for family in dm.FAMILIES:
        values=[]
        for point in m.GRID:
            losses=[]
            for (_,_,c),a,y in zip(rows,prep,truth):
                likelihood=m.at(dm.joint(family,c,a[2],a[5][0][1],point),y)
                p.require(likelihood>0,'Zero TRAIN conditional likelihood')
                losses.append(-log(likelihood))
            values.append({'point':list(point),'mean_negative_log_likelihood':round(fsum(losses)/len(rows),12)})
        grid[family]=values; selected[family]=min(values,key=lambda x:(x['mean_negative_log_likelihood'],x['point']))['point']
    return envelope('fit',ph,{'training_partition_sha256':th,'design_sha256':h,'public_sources':sources,'snapshot_count':len(rows),'public_commit_sha256':ct.public_commit(rows),'grid':grid,'selected_grid_points':selected,'oracle_audit':dm.oracle_audit(),'selection_rule':'TRAIN_ONLY_DISCLOSED_CONDITIONAL_LOG_LOSS_WITHIN_EACH_FAMILY_NO_BETWEEN_FAMILY_SELECTION'})


def prediction(c,selected):
    state,base,fields,vectors,ids,scenarios=m.prepare(c)
    n,k=c.registered_voters,len(c.candidates); observed=scenarios[0][1]
    central={}; status={}; sensitivity={}
    for family in dm.FAMILIES:
        point=selected[family]; central[family]={}; models=[]; posteriors=[]
        for name,groups in scenarios:
            for i,grid in enumerate(m.GRID):
                prior_,lik,post=m.distribution(dm.joint(family,c,fields,groups,grid),n,k,vectors)
                posteriors.append(post)
                if list(grid)==point: central[family][name]=post
                if vectors:
                    models.append(ConditionalModel(f'{name}-{i+1:02d}',groups,tuple(zip(ids,prior_)),tuple(zip(ids,lik)),f'{family} conditional projected likelihood; not qualified','Uniform feasible complement'))
        result=decide_hybrid_consensus(state,family=ConditionalModelFamily(VERSION,state.snapshot_sha256,tuple(models)) if models else None)
        status[family]=result['decision_status']
        extra=0; intermediate_change=0.
        if len(observed)<=4:
            extremes={g for _,g in scenarios}
            for groups in dm.coarsenings(observed):
                if groups in extremes: continue
                _,_,post=m.distribution(dm.joint(family,c,fields,groups,point),n,k,vectors)
                extra+=1
                ends=list(central[family].values())
                intermediate_change=max(intermediate_change,max(max(min(a[i] for a in ends)-v,v-max(a[i] for a in ends),0.) for i,v in enumerate(post)))
        sensitivity[family]={'grid_extreme_model_count':len(posteriors),'outside_lower':min(x[-1] for x in posteriors),'outside_upper':max(x[-1] for x in posteriors),'intermediate_count':extra,'intermediate_excess_beyond_selected_extremes':intermediate_change,'intermediate_budget_skipped':len(observed)>4}
    return {'station_id':c.station_id,'snapshot_sha256':state.snapshot_sha256,'candidates':list(c.candidates),'registered_voters':n,'vectors':[list(v) for v in vectors],'observed_groups':observed,'eligible_report_ids':sorted(fields),'central':central,'status':status,'sensitivity':sensitivity}


def commit(config,root,ph,fit_dir,fh,qualification):
    f=read_artifact(fit_dir,'fit',fh,ph)['body']
    _,h,_,_,rows,sources,_=population(config,root,ph,'QUALIFICATION',qualification)
    predictions=[{'world_id':w,**prediction(c,f['selected_grid_points'])} for w,_,c in rows]
    return envelope('commit',ph,{'fit_sha256':fh,'design_sha256':h,'public_sources':sources,'predictions':predictions,'scope':'PUBLIC_ONLY_NO_ORACLE_NO_TRUTH'})


def metric(rows):
    return {'count':len(rows),'log_loss':round(fsum(x[0] for x in rows)/len(rows),12),'brier':round(fsum(x[1] for x in rows)/len(rows),12),'mean_outside_probability':round(fsum(x[2] for x in rows)/len(rows),12)}


def score(config,root,ph,fit_dir,fh,qualification,commit_dir,kh,partition_hash,release):
    p.require(release==ASOF,'Qualification release must follow cutoff at frozen tick 1001')
    stored=read_artifact(commit_dir,'commit',kh,ph)
    p.require(canonical_bytes(stored)==canonical_bytes(commit(config,root,ph,fit_dir,fh,qualification)),'Public commitment replay mismatch')
    f=read_artifact(fit_dir,'fit',fh,ph)['body']
    d,h,slot,design,rows,sources,_=population(config,root,ph,'QUALIFICATION',qualification)
    p.require(sources==stored['body']['public_sources'],'Public sources changed before truth release')
    worlds=Path(qualification)/'worlds'; truth=ct.truth_after_commit(d,h,slot,worlds,partition_hash,release,rows,sources)
    hidden={}; full={}
    for w,rel in sorted({(w,r) for w,r,_ in rows}):
        hidden[w]={x['report_id']:x for x in parse(safe_file(worlds.absolute(),f'{rel}/restricted/hidden_labels.json').read_bytes())}
        full[w]={x['station_id']:x for x in parse(safe_file(worlds.absolute(),f'{rel}/restricted/ground_truth.json').read_bytes())}
    regimes={a['world_id']:a['regime_id'] for a in design['allocation'] if a['partition']==slot}
    prov=Counter(); projection=Counter(); status=defaultdict(Counter); sens=defaultdict(Counter); metrics=defaultdict(list); by_regime=defaultdict(list)
    outside_count=0
    for (w,_,c),pred,y in zip(rows,stored['body']['predictions'],truth):
        vectors=pred['vectors']; target=vectors.index(list(y)) if list(y) in vectors else len(vectors); outside_count+=target==len(vectors)
        observed=pred['observed_groups']; groups={}; eligible=pred['eligible_report_ids']; prov['eligible_reports']+=len(eligible)
        for rid in eligible:
            rec=hidden[w][rid]; p.require(rec['station_id']==c.station_id,'Hidden report station mismatch')
            groups.setdefault(rec['true_origin_group'],[]).append(rid)
        oracle=tuple(sorted(tuple(sorted(v)) for v in groups.values()))
        prov['stations_with_two_true_origins']+=len(oracle)>=2; prov['stations_with_two_disclosed_components']+=len(observed)>=2
        prov['stations_with_established_distinct_origins']+=0  # public contract has no such relation
        og={r:i for i,g in enumerate(observed) for r in g}
        for a,b in combinations(eligible,2):
            ra,rb=hidden[w][a],hidden[w][b]; same=ra['true_origin_group']==rb['true_origin_group']; linked=og[a]==og[b]
            prov['pairs']+=1; prov['true_shared_pairs']+=same; prov['disclosed_shared_pairs']+=linked; prov['missed_shared_pairs']+=same and not linked; prov['false_shared_pairs']+=linked and not same
            prov['distinct_origin_coordinated_pairs']+=not same and ra['coordination_group_id'] is not None and ra['coordination_group_id']==rb['coordination_group_id']
        tr=full[w][c.station_id]
        for r in c.reports:
            if r.report_id not in eligible or dict(r.candidate_votes)!=dict(zip(c.candidates,y)): continue
            projection['authentic_candidate_vector_reports']+=1
            totals=(r.claimed_valid_votes,r.claimed_invalid_ballots,r.claimed_ballots_cast)
            actual=(tr['valid_votes'],tr['invalid_ballots'],tr['ballots_cast'])
            projection['candidate_correct_totals_missing']+=any(x is None for x in totals)
            projection['candidate_correct_observed_total_wrong']+=any(x is not None and x!=z for x,z in zip(totals,actual))
        prep=m.prepare(c); fields=prep[2]
        n,k=c.registered_voters,len(c.candidates)
        uniform=[1/m.feasible_count(n,k)]*len(vectors)+[(m.feasible_count(n,k)-len(vectors))/m.feasible_count(n,k)]
        def record(name,post):
            p.require(post[target]>0,'Zero augmented authentic posterior')
            val=(-log(post[target]),fsum((a-int(i==target))**2 for i,a in enumerate(post)),post[-1]); metrics[name].append(val); by_regime[(regimes[w],name)].append(val)
        record('UNIFORM_PRIOR',uniform)
        for family in dm.FAMILIES:
            for name,post in pred['central'][family].items(): record(family+'_'+name,post)
            if 'COMMON' in pred['central'][family]: record(family+'_DISCLOSED_PAIRED',pred['central'][family]['DISCLOSED'])
            _,_,post=m.distribution(dm.joint(family,c,fields,oracle,f['selected_grid_points'][family]),n,k,tuple(tuple(v) for v in vectors))
            record(family+'_TRUE_ORIGIN_ORACLE',post)
            status[family][pred['status'][family]]+=1
            s=pred['sensitivity'][family]; sens[family]['intermediate_partitions']+=s['intermediate_count']; sens[family]['stations_budget_skipped']+=s['intermediate_budget_skipped']; sens[family]['stations_intermediate_outside_extreme_range']+=s['intermediate_excess_beyond_selected_extremes']>1e-12
            sens[family]['max_intermediate_excess']=max(sens[family]['max_intermediate_excess'],s['intermediate_excess_beyond_selected_extremes'])
    return envelope('report',ph,{'fit_sha256':fh,'commit_sha256':kh,'partition_manifest_sha256':partition_hash,'snapshot_count':len(rows),'outside_truth_count':outside_count,
        'provenance':dict(prov),'projection':dict(projection),'status_counts':{k:dict(v) for k,v in status.items()},'sensitivity':{k:dict(v) for k,v in sens.items()},
        'central_diagnostics':{k:metric(v) for k,v in metrics.items()},'by_regime':{g:{k:metric(v) for (gg,k),v in by_regime.items() if gg==g} for g in sorted(set(regimes.values()))},
        'gates':{'G04':'BLOCKED_PROVENANCE_IDENTIFIABILITY_AND_MODEL_ADEQUACY','G08':'REVIEW_REQUIRED_FINAL_SENSITIVITY_GRID','G05':'BLOCKED_NO_ESTABLISHED_DISTINCT_ORIGINS'},'qualification_status':'LIKELIHOODS_MATHEMATICALLY_CHECKED_NOT_SCIENTIFICALLY_QUALIFIED',
        'limitations':['Positive shared-origin disclosures do not prove distinct origins; COMMON remains admissible.','True-origin oracle is restricted diagnostic, not independence oracle; coordinated distinct origins can remain dependent.','Candidate projection excludes independent totals; outside refers to projected truth only.','Two fixed families and finite sensitivity grid do not establish conditional model adequacy. Intermediate coarsenings checked only at fitted points and <=4 components.','No family selected using qualification outcomes; no risk probability enters likelihood.']})
