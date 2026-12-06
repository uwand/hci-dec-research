"""Step 5.3.B: independent synthetic fitting, calibration and qualification.
Qualification predictions are committed before restricted scoring. No final held-out access.
"""
from collections import Counter,defaultdict
from copy import deepcopy
from itertools import product
from math import fsum,log
from pathlib import Path
from . import enriched_qualification as eq, enriched_documents as gen, enriched_assessment as assess
from . import enriched_model_risk as risk, enriched_model_likelihood as lk, risk_models as r
from . import consensus_models as cm, protocol as p, qualification as prior
from .artifacts import canonical_bytes,digest,sha,parse,fresh_bundle

VERSION='enriched-model-qualification-0.1'
SCOPE='SYNTHETIC_ENRICHED_MODEL_DIAGNOSTICS_NOT_FINAL_H1_H2_H3'
ROLES=('TRAIN','DEVELOPMENT','CALIBRATION','QUALIFICATION')
FLAGS=eq.FLAGS
POLICY_SHA='0575a98956932d13e19f3b2376c0693f52d2e22d2fb763dbae63be9e96290ac6'


def producer():
    root=Path(__file__).parent
    names=('enriched_model_qualification.py','enriched_model_likelihood.py','enriched_model_risk.py','enriched_model_cli.py','enriched_qualification.py','enriched_documents.py','enriched_assessment.py','risk_models.py','consensus_models.py','artifacts.py','protocol.py')
    return {n:sha((root/n).read_text(encoding='utf-8').encode()) for n in names}


def compute_plan(config):
    config=Path(config); policy=parse(config.read_bytes()); p.require(digest(policy)==POLICY_SHA,'Frozen enriched model policy mismatch')
    old_config=config.parent/'step5_3a_enriched_documents.json'; old_plan,old_design=eq.compute_plan(old_config); representation=old_plan['policy']
    p.require(digest(representation)==policy['representation_policy_sha256'],'Representation version mismatch')
    p.require(policy['likelihood_grid']==[list(x) for x in lk.GRID] and policy['risk_grid']==[list(x) for x in risk.GRID] and policy['object_copy_probability']==lk.COPY,'Grid binding mismatch')
    historical=eq.historical(old_config); all_old=[*historical,old_design]; seen={a['seed'] for d in all_old for a in d['allocation']}; seen.update(s for a in old_design['allocation'] for s in a['station_seeds']); ids={a['world_id'] for d in all_old for a in d['allocation']}
    seen.update(p._seed(20261128,g,phase,i) for g in [f'S{j}' for j in range(8)] for phase in (('pre_shift','post_shift') if g=='S7' else (None,)) for i in (1,2))
    allocation=[]
    for role in ROLES:
        for stratum in sorted(representation['profiles']):
            for j in range(1,policy['worlds_per_stratum'][role]+1):
                w=f"{policy['study_id']}-{role}-{stratum}-r{j:04d}"; seed=gen.seed(policy['master_seed'],w); ss=[gen.seed(seed,f'ST-{i+1:04d}') for i in range(representation['stations_per_world'])]
                p.require(w not in ids and seed not in seen and seed not in ss and len(set(ss))==len(ss) and not set(ss)&seen,'Allocation overlap'); seen.update([seed,*ss]); ids.add(w)
                allocation.append({'world_id':w,'role':role,'stratum':stratum,'seed':seed,'station_seeds':ss})
    design={'version':VERSION,'allocation':allocation,'historical_design_sha256':[digest(x) for x in all_old],'derivation':'Versioned SHA256 semantic streams, role-disjoint allocations','random_streams':list(gen.STREAMS)}
    return {'version':VERSION,'scope':SCOPE,'policy':policy,'representation':representation,'representation_plan_sha256':digest(old_plan),'producer':producer(),'design_sha256':digest(design),**FLAGS},design


def plan(config,out):
    v,d=compute_plan(config)
    with fresh_bundle(out,(config,)) as stage: eq.write(stage/'plan.json',v); eq.write(stage/'design.json',d)
    return {'result':'PASS','plan_sha256':digest(v),'design_sha256':digest(d),**FLAGS}


def route(config,root,ph):
    v,d=compute_plan(config); root=Path(root); p.require(prior.load_json(root,'plan.json',ph)==v and prior.load_json(root,'design.json',v['design_sha256'])==d,'Enriched model plan mismatch'); return v,d


def subset(d,role):
    p.require(role in ROLES,'Role locked'); return {**d,'allocation':[a for a in d['allocation'] if a['role']==role]}


def prepare(config,root,ph,role,out):
    v,d=route(config,root,ph); d=subset(d,role); policy=v['representation']; pub=[]; secret=[]
    with fresh_bundle(out,(config,root)) as stage:
        (stage/'public').mkdir(); (stage/'restricted').mkdir()
        for a in d['allocation']:
            w,z=gen.generate_world(a,policy); wid=w['world_id']
            for s in w['stations']: assess.validate(s)
            eq.write(stage/'public'/(wid+'.json'),w); eq.write(stage/'restricted'/(wid+'.json'),z); pub.append({'world_id':wid,'sha256':digest(w)}); secret.append({'world_id':wid,'sha256':digest(z)})
        pm={'version':gen.VERSION,'plan_sha256':ph,'sources':pub}; sm={'version':gen.VERSION,'plan_sha256':ph,'public_manifest_sha256':digest(pm),'sources':secret,'release':1001}
        eq.write(stage/'public-manifest.json',pm); eq.write(stage/'restricted-manifest.json',sm)
        summary={'result':'PASS','role':role,'worlds':len(pub),'stations':len(pub)*policy['stations_per_world'],'plan_sha256':ph,'public_manifest_sha256':digest(pm),'restricted_manifest_sha256':digest(sm),**FLAGS}; eq.write(stage/'data-summary.json',summary)
    return summary


def public_population(v,d,ph,role,data,public_hash,arm):
    worlds=eq.load_population(data,'public-manifest.json',public_hash,ph,subset(d,role),'public'); result=[]
    for w in worlds:
        for s in w['stations']:
            sn=assess.snapshot(s,v['policy']['cutoff'],arm,v['representation']); rr=risk.vectors(s,sn)
            result.append({'world_id':w['world_id'],'stratum':w['stratum'],'station':s,'snapshot':sn,'risk':rr})
    return worlds,result


def restricted(v,d,ph,role,data,public_hash,restricted_hash,public):
    ds=subset(d,role); hidden=eq.load_population(data,'restricted-manifest.json',restricted_hash,ph,ds,'restricted',public_hash)
    for a,w,z in zip(ds['allocation'],public,hidden):
        p.require((w,z)==gen.generate_world(a,v['representation']),'Generator replay mismatch')
    return {(w['world_id'],s['station_id']):s for w in hidden for s in w['stations']}


def labelled(cases,truth):
    rows=[]
    for c in cases:
        w=c['world_id']; s=c['station']['station_id']; labels={x['id']:int(x['intentional']) for x in truth[w,s]['reports']}
        for x in c['risk']:
            rows.append({'world_id':w,'station_id':s,'stratum':c['stratum'],'report_id':x['report_id'],'values':x['values'],'label':labels[x['report_id']]})
    return rows


def generator_check(cases,truth):
    rows=[eq.evaluate({'world_id':c['world_id'],'stratum':c['stratum'],**c['snapshot']},c['station'],truth[c['world_id'],c['station']['station_id']]) for c in cases if c['stratum']=='MIXED']
    stats=eq.stats(rows); counts=stats['counts']; n=counts['reports_generated']; checks={'intrinsic_strictly_above_80':100*counts['intrinsic_consistent']>80*n,'observable_strictly_above_80':100*counts['observable_consistent']>80*n,'multiple_available_majority':2*counts['stations_multiple_available']>stats['stations']}
    return {'checks':checks,'status':'PASS' if all(checks.values()) else 'FAIL','counts':counts,'intrinsic_consistency':stats['intrinsic_consistency'],'observable_consistency':stats['observable_consistency']}


def envelope(kind,ph,body): return {'version':VERSION,'scope':SCOPE,'kind':kind,'plan_sha256':ph,'producer':producer(),**FLAGS,'body':body}


def read_artifact(root,kind,h,ph):
    v=prior.load_json(root,kind+'.json',h); p.require(v==envelope(kind,ph,v['body']),'Enriched model artifact mismatch'); return v


def fit(config,root,ph,sources,release):
    p.require(release==1001,'Qualification release must follow cutoff at frozen tick 1001'); v,d=route(config,root,ph)
    p.require(set(sources)==set(ROLES[:3]),'Fitting population roles mismatch'); data={}; bindings={}; checks={}; train_cases=None; train_truth=None
    for role in ROLES[:3]:
        path,pm,sm=sources[role]; worlds,cases=public_population(v,d,ph,role,path,pm,v['policy']['fit_arm'])
        # Compute public feature/snapshot binding before reading labels.
        feature_digest=digest([{'world_id':c['world_id'],'snapshot_sha256':c['snapshot']['snapshot_sha256'],'risk':c['risk']} for c in cases])
        truth=restricted(v,d,ph,role,path,pm,sm,worlds); data[role]=labelled(cases,truth); checks[role]=generator_check(cases,truth)
        bindings[role]={'public_manifest_sha256':pm,'restricted_manifest_sha256':sm,'public_features_sha256':feature_digest,'labelled_rows_sha256':digest(data[role]),'reports':len(data[role]),'positive':sum(x['label'] for x in data[role]),'stations':len(cases),'worlds':len(worlds)}
        if role=='TRAIN': train_cases=cases; train_truth=truth
    fitted=risk.fit(data['TRAIN'],data['DEVELOPMENT'],data['CALIBRATION']); pre=[lk.prepare(c['station'],c['snapshot']) for c in train_cases]; ys=[train_truth[c['world_id'],c['station']['station_id']]['truth'] for c in train_cases]
    grid={f:[] for f in lk.FAMILIES}
    for point in lk.GRID:
        losses={f:[] for f in lk.FAMILIES}
        for x,y in zip(pre,ys):
            for name,poly in lk.models(x,point).items(): losses[name].append(-lk.log_likelihood(poly,y))
        for name,vals in losses.items(): grid[name].append({'point':list(point),'mean_joint_negative_log_likelihood':r.rounded(fsum(vals)/len(vals))})
    selected={f:min(rows,key=lambda x:(x['mean_joint_negative_log_likelihood'],x['point']))['point'] for f,rows in grid.items()}
    return envelope('fit',ph,{'sources':bindings,'generator_checks':checks,'risk':fitted,'likelihood':{'grid':grid,'selected_grid_points':selected,'oracle_audit':lk.oracle_audit(),'selection_rule':'TRAIN_ONLY_JOINT_NLL_WITHIN_FAMILY_NO_FAMILY_SELECTION'}})


def outcome(status,vector=None,failure=None): return {'status':status,'vector':vector,'failure':failure}


def baseline(s,snap):
    # Historical B1 candidate-level threshold, on the new public projection.
    rs=[r for r in s['reports'] if r['id'] in snap['eligible_report_ids']]; n=len(rs)
    if not n: return outcome('ABSTAIN')
    vv=[]
    for j in range(3):
        freq=Counter(r['values'][j] for r in rs if r['values'][j] is not None); passing=[x for x,k in freq.items() if 100*k>=70*n]
        if len(passing)!=1: return outcome('ABSTAIN')
        vv.append(passing[0])
    return outcome('CONDITIONAL_ACCEPT',vv) if sum(vv)<=s['registered_voters'] else outcome('ABSTAIN')


def point_name(l,m): return f'L{l:.2f}_M{m:.2f}'


def grid_outcomes(bounds,snap,policy):
    gate={tuple(h['vector']):h for h in snap['hypotheses']}; out={}
    for l,m in product(policy['decision_grid']['lower'],policy['decision_grid']['margin']):
        eligible=[b['vector'] for b in bounds if gate[tuple(b['vector'])]['documentary_gate'] and gate[tuple(b['vector'])]['contributor_gate'] and b['lower']>=l and b['margin']>=m and b['margin']>0]
        p.require(len(eligible)<=1,'Robust uniqueness violated')
        review=snap['conditional_status']=='REVIEW'; out[point_name(l,m)]=outcome('REVIEW' if review else 'CONDITIONAL_ACCEPT' if eligible else 'ABSTAIN',eligible[0] if eligible and not review else None)
    return out


def prediction(case,fitted,policy):
    s=case['station']; snap=case['snapshot']; pre=lk.prepare(s,snap); selected=fitted['likelihood']['selected_grid_points']; vectors=[list(x) for x in pre['vectors']]
    result={'world_id':case['world_id'],'station_id':s['station_id'],'stratum':case['stratum'],'arm':snap['arm'],'snapshot_sha256':snap['snapshot_sha256'],'risk':risk.predict(case['risk'],fitted['risk']),
            'vectors':vectors,'observation_count':len(pre['fields']),'report_assignment':pre['report_assignment'],'measurement_objects':pre['measurement_objects'],'upstream_common_admissible':True,'documentary_hypotheses':snap['hypotheses'],'provenance_conflict':snap['provenance_conflict'],'numeric_conflict':snap['numeric_conflict'],
            'B1':baseline(s,snap),'OPERATIONAL':outcome(snap['operational_status']),'documentary_only':outcome(snap['conditional_status'],snap['conditional_vector'])}
    # No silent dropping of numerical/budget failures: retain risk predictions
    # and station denominator; every likelihood-dependent point is a failure.
    try:
        posts=[]; central={}
        for point in lk.GRID:
            for name,poly in lk.models(pre,point).items():
                post=lk.posterior(pre,poly); posts.append(post)
                if list(point)==selected[name]: central[name]=post
        bounds=[{'vector':v,'lower':min(ps[i] for ps in posts),'upper':max(ps[i] for ps in posts),'margin':min(ps[i]-max(ps[j] for j in range(len(ps)) if i!=j) for ps in posts)} for i,v in enumerate(vectors)]
        if vectors:
            ps=central['COMMON_UPSTREAM']; j=min(range(len(vectors)),key=lambda i:(-ps[i],vectors[i])); conf=ps[j]; forced=outcome('CONDITIONAL_ACCEPT',vectors[j])
        else: conf=None; forced=outcome('ABSTAIN')
        result.update(central=central,bounds=bounds,outside_bounds=[min(x[-1] for x in posts),max(x[-1] for x in posts)],model_count=len(posts),FORCED=forced,forced_confidence=conf,grid=grid_outcomes(bounds,snap,policy),failure=None)
        result.update({f'SELECTIVE_{t:.2f}':forced if conf is not None and conf>=t else outcome('ABSTAIN') for t in policy['decision_grid']['selective']})
    except ValueError as exc:
        # Only explicit likelihood resource/numeric errors are permitted to be
        # recorded as execution failures; contract and invariant errors raise.
        if not any(x in str(exc).lower() for x in ('budget exceeded','underflow','invalid polynomial scale','invalid posterior normalizer','zero conditional likelihood')): raise
        failed=outcome('FAILURE',failure=str(exc)); result.update(central=None,bounds=None,outside_bounds=None,model_count=0,FORCED=failed,forced_confidence=None,grid={point_name(l,m):failed for l,m in product(policy['decision_grid']['lower'],policy['decision_grid']['margin'])},failure=str(exc)); result.update({f'SELECTIVE_{t:.2f}':failed for t in policy['decision_grid']['selective']})
    return result


def commit(config,root,ph,fit_root,fh,data,public_hash):
    v,d=route(config,root,ph); f=read_artifact(fit_root,'fit',fh,ph)['body']; preds=[]
    for arm in v['policy']['qualification_arms']:
        _,cases=public_population(v,d,ph,'QUALIFICATION',data,public_hash,arm)
        preds.extend(prediction(c,f,v['policy']) for c in cases)
    return envelope('commit',ph,{'fit_sha256':fh,'public_manifest_sha256':public_hash,'snapshot_count':len(preds),'predictions_sha256':digest(preds),'predictions':preds})


def station_metrics(rows):
    n=len(rows); accepted=[(o,y) for o,y in rows if o['vector'] is not None]; wrong=sum(o['vector']!=y for o,y in accepted); failures=Counter(o['failure'] for o,y in rows if o['failure'] is not None)
    return {'stations':n,'validated':len(accepted),'wrong_validated':wrong,'coverage':eq.fraction(len(accepted),n),'wrong_validation_incidence':eq.fraction(wrong,n),'conditional_error':eq.fraction(wrong,len(accepted)),'failure_counts':dict(failures),'status_counts':dict(Counter(o['status'] for o,y in rows))}


def matched(a,b):
    if a['failure_counts'] or b['failure_counts']: reason='INCOMPLETE_EXECUTION_OR_BUDGET'
    elif not a['validated'] or not b['validated']: reason='ZERO_COVERAGE_OR_EMPTY_POPULATION'
    elif 20*abs(a['validated']-b['validated'])>a['stations']: reason='COVERAGE_NOT_MATCHED'
    else: return {'difference':r.rounded(b['conditional_error']-a['conditional_error']),'reason':'MATCHED_WITHIN_FROZEN_0_05_TOLERANCE'}
    return {'difference':None,'reason':reason}


def posterior_metrics(rows,family):
    vals=[]; failures=0
    for x,y in rows:
        if x['central'] is None: failures+=1; continue
        vv=x['vectors']; i=vv.index(y) if y in vv else len(vv)
        if family=='UNIFORM_PRIOR':
            total=cm.feasible_count(600,3); pp=[1/total]*len(vv)+[(total-len(vv))/total]
        else: pp=x['central'][family]
        j=max(range(len(pp)),key=lambda a:pp[a]); vals.append((i,pp,j))
    n=len(vals)
    if not n: return {'count':0,'failures':failures,'log_loss':None,'brier':None,'mean_outside':None,'outside_truth_fraction':None,'top_calibration':None}
    return {'count':n,'failures':failures,'log_loss':r.rounded(fsum(-log(max(p[i],1e-300)) for i,p,j in vals)/n),'brier':r.rounded(fsum(fsum((x-int(k==i))**2 for k,x in enumerate(p)) for i,p,j in vals)/n),'mean_outside':r.rounded(fsum(p[-1] for i,p,j in vals)/n),'outside_truth_fraction':eq.fraction(sum(i==len(p)-1 for i,p,j in vals),n),'top_calibration':r.calibration_metrics([int(i==j) for i,p,j in vals],[p[j] for i,p,j in vals])}


def decisions(x): return {k:x[k] for k in ('B1','OPERATIONAL','FORCED','SELECTIVE_0.50','SELECTIVE_0.70','SELECTIVE_0.90','documentary_only')}|{'ROBUST_'+k:v for k,v in x['grid'].items()}


def score(config,root,ph,fit_root,fh,data,public_hash,commit_root,kh,restricted_hash,release):
    p.require(release==1001,'Qualification release must follow cutoff at frozen tick 1001'); v,d=route(config,root,ph); f=read_artifact(fit_root,'fit',fh,ph)['body']; locked=read_artifact(commit_root,'commit',kh,ph)
    p.require(locked==commit(config,root,ph,fit_root,fh,data,public_hash),'Enriched model public commitment mismatch')
    worlds=eq.load_population(data,'public-manifest.json',public_hash,ph,subset(d,'QUALIFICATION'),'public'); hidden=restricted(v,d,ph,'QUALIFICATION',data,public_hash,restricted_hash,worlds)
    cases=defaultdict(list); report_rows=defaultdict(list); prov=defaultdict(list); grouped_worlds=defaultdict(list); nominal_cases=[]
    index={(w['world_id'],s['station_id']):s for w in worlds for s in w['stations']}
    for x in locked['body']['predictions']:
        key=(x['world_id'],x['station_id']); z=hidden[key]; s=index[key]; arm=x['arm']; g=x['stratum']; group=arm,g; cases[group].append((x,z['truth'])); grouped_worlds[(arm,x['world_id'])].append((x,z['truth']))
        labels={r['id']:int(r['intentional']) for r in z['reports']}
        for rr in x['risk']: report_rows[group].append({**rr,'world_id':key[0],'station_id':key[1],'stratum':g,'label':labels[rr['report_id']]})
        sn=assess.snapshot(s,1000,arm,v['representation']); prov[group].append(eq.evaluate({'world_id':key[0],'stratum':g,**sn},s,z))
        if arm=='RICH': nominal_cases.append({'world_id':key[0],'stratum':g,'station':s,'snapshot':sn})
    summary={}; worlds_summary=[]
    for (arm,g),rows in sorted(cases.items()):
        ds={k:station_metrics([(decisions(x)[k],y) for x,y in rows]) for k in decisions(rows[0][0])}; rr=report_rows[arm,g]; labels=[x['label'] for x in rr]
        rm={name:{'ranking':r.metrics(labels,[x['scores'][name] for x in rr],f['risk']['models'][name]['operating_point']),'calibration':risk.calibration(rr,name,f['risk']['calibration_prevalence'][g],v['policy']['calibration_limits'])} for name in risk.METHODS}
        post={name:posterior_metrics(rows,name) for name in (*lk.FAMILIES,'UNIFORM_PRIOR')}; comparison={}
        for l,m in product(v['policy']['decision_grid']['lower'],v['policy']['decision_grid']['margin']): comparison[point_name(l,m)]=matched(ds['ROBUST_'+point_name(l,m)],ds[f'SELECTIVE_{l:.2f}'])
        summary.setdefault(arm,{})[g]={'risk':rm,'consensus':post,'decision_metrics':ds,'conditional_matched_grid':comparison,'operational_matched_reference':matched(ds['OPERATIONAL'],ds['SELECTIVE_0.70']),'provenance':eq.stats(prov[arm,g])}
    for (arm,w),rows in sorted(grouped_worlds.items()):
        ds={k:station_metrics([(decisions(x)[k],y) for x,y in rows]) for k in ('B1','OPERATIONAL','ROBUST_L0.70_M0.10','SELECTIVE_0.70')}; worlds_summary.append({'arm':arm,'world_id':w,'stratum':rows[0][0]['stratum'],'decision_metrics':ds,'matched_conditional':matched(ds['ROBUST_L0.70_M0.10'],ds['SELECTIVE_0.70'])})
    contrasts={}
    for arm in v['policy']['qualification_arms']:
        rr=[x for (a,g),rows in report_rows.items() if a==arm for x in rows]; ap={name:risk.ap(rr,[x['scores'][name] for x in rr]) for name in risk.METHODS}; baseline_name=f['risk']['selected_individual']; av=ap['ENRICHED_FUSION']['equal_stratum_ap']; bv=ap[baseline_name]['equal_stratum_ap']
        contrasts[arm]={'ap':ap,'selected_individual':baseline_name,'fusion_minus_selected_individual':None if av is None or bv is None else r.rounded(av-bv),'fusion_minus_legacy_proxy':None if av is None or ap['LEGACY_PROXY_LOGIT']['equal_stratum_ap'] is None else r.rounded(av-ap['LEGACY_PROXY_LOGIT']['equal_stratum_ap'])}
    checks=generator_check(nominal_cases,hidden); cal_status={name:'PASS' if all(summary['RICH'][g]['risk'][name]['calibration']['status']=='PASS' for g in summary['RICH']) else 'NOT_QUALIFIED' for name in risk.METHODS}
    return envelope('report',ph,{'fit_sha256':fh,'commit_sha256':kh,'public_manifest_sha256':public_hash,'restricted_manifest_sha256':restricted_hash,'snapshot_count':len(locked['body']['predictions']),'generator_checks':checks,'risk_contrasts':contrasts,'nominal_calibration_status':cal_status,'by_arm_stratum':summary,'by_world':worlds_summary,'qualification_status':'SYNTHETIC_MODEL_DIAGNOSTICS_COMPLETED_OPERATIONAL_QUALIFICATION_BLOCKED','gates':{'G03':'REVIEW_REQUIRED_SYNTHETIC_CALIBRATION_NOT_FIELD_VALIDATED' if cal_status['ENRICHED_FUSION']=='PASS' else 'BLOCKED_ENRICHED_FUSION_CALIBRATION','G04':'BLOCKED_PROVENANCE_CHANNEL_AND_LIKELIHOOD_ADEQUACY','G05':'BLOCKED_NO_QUALIFIED_MATCHED_COVERAGE','G08':'REVIEW_REQUIRED','G11':'REVIEW_REQUIRED'},'limitations':['New MIXED/SAME_HEAVY/DERIVED_HEAVY strata are not S1–S5 confirmatory regimes.','Conditional on fixed masks, graph, eligibility and simplified source assignment; no verified real extraction or provenance error rates.','Finite 27-model family is not an exhaustive uncertainty envelope. Common upstream remains admissible.','Risk scores do not enter electoral likelihoods. Candidate projection only; OUTSIDE is exact complement under each model.','No positive operational coverage is authorized. No H1/H2/H3 test, no final held-out access.']})


def summary(v,verify=False):
    b=v['body']; out={'result':'PASS','kind':v['kind'],'plan_sha256':v['plan_sha256'],'artifact_sha256':digest(v),**FLAGS}
    if v['kind']=='fit': out.update(sources=b['sources'],generator_checks=b['generator_checks'],selected_individual=b['risk']['selected_individual'],development_ap={k:x['development_ap'] for k,x in b['risk']['models'].items()},selected_grid_points=b['likelihood']['selected_grid_points'],oracle_audit=b['likelihood']['oracle_audit'])
    elif v['kind']=='commit': out.update(snapshot_count=b['snapshot_count'],predictions_sha256=b['predictions_sha256'])
    else: out.update({k:b[k] for k in ('snapshot_count','generator_checks','nominal_calibration_status','risk_contrasts','qualification_status','gates')}); out['main_nominal']=b['by_arm_stratum']['RICH']['MIXED']
    if verify: out['verification_status']='ENRICHED_MODEL_REPLAY_MATCH'
    return out


def save(out,v,inputs):
    with fresh_bundle(out,inputs) as stage: eq.write(stage/(v['kind']+'.json'),v)
    return summary(v)
