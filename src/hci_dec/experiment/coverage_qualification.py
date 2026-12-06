"""Step 5.3 frozen diagnostic grid with public commitments and restricted scoring."""
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from math import fsum
from . import protocol as p, qualification as prior, dependence_qualification as dq
from . import consensus_training as ct, coverage_models as cm, consensus_models as m
from .artifacts import canonical_bytes, digest, sha, parse, safe_file, fresh_bundle
from .evaluation_metrics import station_metrics

VERSION=cm.VERSION
SCOPE='PHASE5_RISK_COVERAGE_QUALIFICATION_NOT_FINAL_H2_H3_EVALUATION'
POLICY_SHA='4e1e47afc15bba3dc5017fd2ff1014ab891515e1e71753f28dd28d59bd598293'
ASOF=1001


def producer():
    root=Path(__file__).resolve().parents[1]
    names=('experiment/coverage_models.py','experiment/coverage_qualification.py','experiment/coverage_cli.py','experiment/evaluation_metrics.py','experiment/risk_models.py','hybrid/integration.py','consensus/b0.py','consensus/b1.py','consensus/b2.py','consensus/b3.py','consensus/integration.py','consensus/contracts.py')
    return {'previous_consensus_qualification':dq.producer(),'source_sha256':{n:sha((root/n).read_text(encoding='utf-8').encode()) for n in names}}


def compute_plan(config,fit,fh):
    config=Path(config); policy=parse(config.read_bytes()); p.require(digest(policy)==POLICY_SHA,'Frozen risk coverage policy mismatch')
    old,designs=dq.compute_plan(config.parent/'step5_2_consensus_qualification.json')
    f=dq.read_artifact(fit,'fit',fh,digest(old))['body']
    p.require(f['design_sha256']==old['designs']['fit'] and f['oracle_audit']['status']=='PASS','Predecessor fit binding mismatch')
    selected={}
    for family in cm.dm.FAMILIES:
        grid=f['grid'][family]
        p.require([tuple(x['point']) for x in grid]==list(m.GRID),'Predecessor grid mismatch')
        selected[family]=min(grid,key=lambda x:(x['mean_negative_log_likelihood'],x['point']))['point']
    p.require(selected==f['selected_grid_points'],'Predecessor selection mismatch')
    historical=[p.build_design(parse((config.parent/n).read_bytes())) for n in prior.HISTORICAL]
    _,risk_designs=prior.compute_plan(config.parent/'step5_1_risk_qualification.json')
    cfg=deepcopy(historical[0]['protocol']); cfg.update(study_id='HCI53-COVERAGE',study_seed=policy['study_seed'],purpose='ENGINEERING')
    cfg['base_config']['stations']['count']=policy['stations_per_world']; cfg['replicates']={k:policy['qualification_replicates_per_regime'] if k=='DEVELOPMENT' else 1 for k in p.PARTITIONS}
    design=p.build_design(cfg); seeds=set(); ids=set()
    for d in [*historical,*risk_designs.values(),*designs.values(),design]:
        s={a['seed'] for a in d['allocation']}; j={a['world_id'] for a in d['allocation']}
        p.require(not s&seeds and not j&ids,'Allocation overlap'); seeds|=s; ids|=j
    return {'version':VERSION,'scope':SCOPE,'policy':policy,'producer':producer(),'previous_plan_sha256':digest(old),'fit_sha256':fh,'selected_grid_points':selected,'design_sha256':digest(design),'role':'QUALIFICATION','physical_slot':'DEVELOPMENT','held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'scientific_qualification':False},design


def plan(config,fit,fh,out):
    v,d=compute_plan(config,fit,fh)
    with fresh_bundle(out,(config,fit)) as stage:
        prior.persist(stage/'plan.json',v); prior.persist(stage/'design.json',d)
    return {'result':'PASS','plan_sha256':digest(v),'design_sha256':digest(d),'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'scientific_qualification':False}


def route(config,fit,fh,root,ph):
    v,d=compute_plan(config,fit,fh); root=Path(root)
    p.require(prior.load_json(root,'plan.json',ph)==v,'Risk coverage plan mismatch')
    p.require({x.name for x in root.iterdir()}=={'plan.json','design.json'},'Unexpected plan inventory')
    p.require(prior.load_json(root,'design.json',v['design_sha256'])==d,'Risk coverage design mismatch')
    return v,root/'design.json',v['design_sha256'],d


def prepare(config,fit,fh,root,ph,role,out):
    p.require(role=='QUALIFICATION','Risk coverage role locked')
    _,d,h,_=route(config,fit,fh,root,ph)
    with fresh_bundle(out,(config,fit,root)) as stage:
        s=p.generate_partition(d,h,'DEVELOPMENT',stage/'worlds')
        v={'result':'PASS','role':role,'plan_sha256':ph,'design_sha256':h,'partition_manifest_sha256':s['plan_manifest_sha256'],'worlds':s['worlds'],'stations':s['stations']}
        prior.persist(stage/'data-summary.json',v)
    return v


def envelope(kind,ph,body):
    return {'version':VERSION,'kind':kind,'scope':SCOPE,'plan_sha256':ph,'producer':producer(),'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'scientific_qualification':False,'body':body}


def read_artifact(root,kind,h,ph):
    v=prior.load_json(root,kind+'.json',h)
    p.require(v==envelope(kind,ph,v['body']),'Risk coverage artifact contract mismatch')
    p.require({x.name for x in Path(root).iterdir()}=={kind+'.json'},'Unexpected artifact inventory')
    return v


def summary(v,verify=False):
    b=v['body']; out={k:v[k] for k in ('kind','scope','plan_sha256','held_out_generation_allowed','held_out_evaluation_allowed','scientific_qualification')}
    out.update(result='PASS',artifact_sha256=digest(v))
    if v['kind']=='commit': out.update(snapshot_count=len(b['predictions']),predictions_sha256=digest(b['predictions']))
    else: out.update({k:b[k] for k in ('snapshot_count','qualification_status','gates','structural_diagnostics','primary_h2','primary_h3','primary_points')})
    if verify: out['verification_status']='RISK_COVERAGE_REPLAY_MATCH'
    return out


def save(out,v,inputs):
    with fresh_bundle(out,inputs) as stage: prior.persist(stage/(v['kind']+'.json'),v)
    return summary(v)


def population(config,fit,fh,root,ph,data):
    v,d,h,design=route(config,fit,fh,root,ph)
    rows,sources,_=ct.population(d,h,'DEVELOPMENT',Path(data)/'worlds',ASOF)
    return v,d,h,design,rows,sources


def commit(config,fit,fh,root,ph,data):
    v,_,h,design,rows,sources=population(config,fit,fh,root,ph,data)
    regimes={a['world_id']:(a['regime_id'],a['phase_id']) for a in design['allocation'] if a['partition']=='DEVELOPMENT'}
    preds=[{'world_id':w,'regime':regimes[w][0],'phase':regimes[w][1],**cm.public_prediction(c,v['selected_grid_points'])} for w,_,c in rows]
    return envelope('commit',ph,{'fit_sha256':fh,'design_sha256':h,'public_sources':sources,'predictions':preds,'scope':'PUBLIC_ONLY_NO_ORACLE_NO_TRUTH'})


def match(full,other):
    if full['failure_counts'] or other['failure_counts']:
        return {'difference':None,'reason':'INCOMPLETE_EXECUTION_OR_BUDGET'}
    if not full['validated'] or not other['validated']:
        return {'difference':None,'reason':'ZERO_COVERAGE_OR_EMPTY_POPULATION'}
    # Same matched population; compare integer counts without rounded ratios.
    p.require(full['stations']==other['stations'],'Matched population mismatch')
    if 20*abs(full['validated']-other['validated'])>full['stations']:
        return {'difference':None,'reason':'COVERAGE_NOT_MATCHED'}
    return {'difference':round(other['wrong_validated']/other['validated']-full['wrong_validated']/full['validated'],12),'reason':'MATCHED_WITHIN_FROZEN_0_05_TOLERANCE'}


def outcomes(pred,oracle):
    out={k:pred[k] for k in ('B1','FORCED','SELECTIVE_0.50','SELECTIVE_0.70','SELECTIVE_0.90')}; out['OPERATIONAL']=pred['operational']
    for scenario,a in {**pred['diagnostics'],'TRUE_ORIGIN':oracle}.items():
        for key,x in a['grid'].items(): out[scenario+'_'+key]=x
    return out


def metrics(cases):
    return {k:station_metrics([(d[k],truth) for d,truth in cases]) for k in sorted(cases[0][0])}


def primary_h2(worlds):
    contrasts=[]
    for w in worlds:
        if w['regime'] not in ('S3','S4'): continue
        a,b=w['metrics']['B1'],w['metrics']['OPERATIONAL']
        value=None if a['failure_counts'] or b['failure_counts'] else round(a['wrong_validation_incidence']-b['wrong_validation_incidence'],12)
        contrasts.append({'world_id':w['world_id'],'regime':w['regime'],'difference':value,'baseline_coverage':a['coverage'],'operational_coverage':b['coverage']})
    strata={g:[x['difference'] for x in contrasts if x['regime']==g] for g in ('S3','S4')}
    estimate=round(fsum(fsum(xs)/len(xs) for xs in strata.values())/2,12) if all(xs and all(x is not None for x in xs) for xs in strata.values()) else None
    return {'equal_regime_mean_wrong_incidence_difference':estimate,'worlds':contrasts,'scope':'DESCRIPTIVE_ONLY_ZERO_OPERATIONAL_COVERAGE_NOT_USEFUL_H2_SUCCESS'}


def primary_h3(worlds,regimes):
    s=regimes['S5']; pairs=[{'world_id':w['world_id'],**match(w['metrics']['OPERATIONAL'],w['metrics']['SELECTIVE_0.70'])} for w in worlds if w['regime']=='S5']
    sensitivity={}
    for scenario in cm.SCENARIOS:
        sensitivity[scenario]={}
        for l,t in cm.GRID:
            key=cm.point_name(l,t); a=s[scenario+'_'+key]; b=s[f'SELECTIVE_{l:.2f}']
            sensitivity[scenario][key]=match(a,b)
    return {'primary_pair':match(s['OPERATIONAL'],s['SELECTIVE_0.70']),'forced_pair':match(s['OPERATIONAL'],s['FORCED']),'world_pairs':pairs,'fixed_grid_same_lower_threshold_pairs':sensitivity,'scope':'NO_POST_HOC_MATCH_SELECTION_NOT_H3_TEST'}


def gate_diagnostics(pred,oracle):
    a=pred['diagnostics']['DISCLOSED']; h=a['hypotheses']; no_candidate=not bool(h); review=a['mandatory_review']
    doc=any(x['minimum_documented_groups']>=2 for x in h)
    prob=any(x['lower'] is not None and x['lower']>=.7-1e-12 and x['margin']>=.1-1e-12 for x in h)
    both=a['grid'][cm.PRIMARY]['status']=='VALIDATED'
    # Mutually exclusive first blocking reason in the conditional disclosed setting.
    reason='NO_FEASIBLE_VECTOR' if no_candidate else 'MANDATORY_REVIEW' if review else 'INSUFFICIENT_DOCUMENTARY_GROUPS' if not doc else 'PROBABILITY_OR_MARGIN_OR_JOINT_REQUIREMENT' if not both else 'CONDITIONAL_ACCEPTANCE'
    return {'disclosed_first_blocker':reason,'disclosed_documentary_ceiling':int(doc and not review),'disclosed_probability_only_ceiling':int(prob and not review),'oracle_documentary_ceiling':None if 'skip_reason' in oracle else int(not oracle['mandatory_review'] and any(x['minimum_documented_groups']>=2 for x in oracle['hypotheses'])),'exhaustive_budget_skip':int('skip_reason' in pred['diagnostics']['ALL_COARSENINGS'])}


def score(config,fit,fh,root,ph,data,commit_dir,kh,partition_hash,release):
    p.require(release==ASOF,'Qualification release must follow cutoff at frozen tick 1001')
    stored=read_artifact(commit_dir,'commit',kh,ph)
    p.require(canonical_bytes(stored)==canonical_bytes(commit(config,fit,fh,root,ph,data)),'Public risk coverage commitment replay mismatch')
    _,d,h,design,rows,sources=population(config,fit,fh,root,ph,data)
    p.require(sources==stored['body']['public_sources'],'Public sources changed before truth release')
    worldroot=Path(data)/'worlds'; truth=ct.truth_after_commit(d,h,'DEVELOPMENT',worldroot,partition_hash,release,rows,sources)
    hidden={w:{x['report_id']:x for x in parse(safe_file(worldroot.absolute(),f'{rel}/restricted/hidden_labels.json').read_bytes())} for w,rel in sorted({(w,r) for w,r,_ in rows})}
    world_cases=defaultdict(list); regime_cases=defaultdict(list); all_cases=[]; details=[]; diag=Counter(); blockers=Counter(); reg={}
    for (w,_,c),pred,y in zip(rows,stored['body']['predictions'],truth):
        group=defaultdict(list)
        for rid in pred['eligible_report_ids']:
            rec=hidden[w][rid]; p.require(rec['station_id']==c.station_id,'Hidden report station mismatch'); group[rec['true_origin_group']].append(rid)
        groups=tuple(sorted(tuple(sorted(g)) for g in group.values()))
        oracle=cm.oracle_prediction(c,groups)
        ds=gate_diagnostics(pred,oracle); blockers[ds['disclosed_first_blocker']]+=1
        for k,x in ds.items():
            if k!='disclosed_first_blocker': diag[k]+=x or 0
        diag['oracle_budget_or_incompatibility']+=int('skip_reason' in oracle); diag['operational_validation_ceiling']+=pred['operational_validation_ceiling']; diag['outside_truth_count']+=int(list(y) not in pred['vectors'])
        case=(outcomes(pred,oracle),dict(zip(c.candidates,y))); world_cases[w].append(case); regime_cases[pred['regime']].append(case); all_cases.append(case); reg[w]=pred['regime']
        details.append({'world_id':w,'station_id':c.station_id,'oracle':oracle,'diagnostics':ds})
    worlds=[{'world_id':w,'regime':reg[w],'metrics':metrics(cases)} for w,cases in sorted(world_cases.items())]
    regimes={g:metrics(cases) for g,cases in sorted(regime_cases.items())}; overall=metrics(all_cases)
    primary={k:overall[k] for k in ('B1','OPERATIONAL','FORCED','SELECTIVE_0.70',*(s+'_'+cm.PRIMARY for s in cm.SCENARIOS))}
    return envelope('report',ph,{'fit_sha256':fh,'commit_sha256':kh,'partition_manifest_sha256':partition_hash,'snapshot_count':len(rows),'world_count':len(worlds),'structural_diagnostics':dict(diag)|{'disclosed_first_blockers':dict(blockers)},'overall':overall,'by_regime':regimes,'by_world':worlds,'restricted_oracle_diagnostics':details,'primary_points':primary,'primary_h2':primary_h2(worlds),'primary_h3':primary_h3(worlds,regimes),'qualification_status':'NO_DEFENSIBLE_POSITIVE_COVERAGE_H3_NOT_ESTIMABLE','gates':{'G04':'BLOCKED_PROVENANCE_AND_MODEL_ADEQUACY','G05':'BLOCKED_ZERO_DEFENSIBLE_COVERAGE','G08':'REVIEW_REQUIRED_FINAL_SENSITIVITY_GRID'},'limitations':['Candidate-vector projection only. No qualified likelihood or proof of distinct documentary origins.','DISCLOSED and TRUE_ORIGIN are conditional diagnostics, not operational authorization or proof of independence.','ALL_COARSENINGS covers finite two-family grid only; >4 observed components recorded as budget skips, not ordinary abstentions.','H3 compares prespecified points only; no search for favorable matched coverage. No final inference or held-out authorization.']})
