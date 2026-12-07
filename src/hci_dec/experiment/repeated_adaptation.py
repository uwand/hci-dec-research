"""Step 5.5: paired prequential engineering, with a trusted feedback operator."""
from collections import Counter, defaultdict
from copy import deepcopy
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from . import enriched_documents as gen, enriched_assessment as assess
from . import enriched_model_qualification as mq, enriched_model_risk as risk
from . import enriched_qualification as eq, risk_models as r
from . import protocol as p, qualification as prior
from .artifacts import digest, sha, parse, safe_file, fresh_bundle

VERSION='repeated-enriched-adaptation-0.1'
POLICY_SHA='fdf8ffacf9a02747f24887183707bf956e6b7dcafc9bc1b8eee3b7e75eb27245'
AUDIT_SHA='a9ced693c12c45846ea2e3f32791221a3d08bab0de2a2e4a4ed583c9f3fb117d'
FIT_SHA='17c7996146385b15426b7389262ba8834e4ef54a9f7c28c0c060ccfa099db5dd'
FLAGS=eq.FLAGS
METHODS=('STATIC','SCHEDULED_CUMULATIVE','GUARDED_CUMULATIVE','SCHEDULED_SLIDING_2','GUARDED_SLIDING_2')

def producer():
    root=Path(__file__).parent
    return {**mq.producer(),**{n:sha((root/n).read_text(encoding='utf-8').encode()) for n in ('repeated_adaptation.py','repeated_adaptation_cli.py')}}

def compute_plan(config):
    config=Path(config); policy=parse(config.read_bytes()); p.require(digest(policy)==POLICY_SHA,'Frozen adaptive policy mismatch')
    base,old=mq.compute_plan(config.parent/'step5_3b_enriched_models.json'); _,a=eq.compute_plan(config.parent/'step5_3a_enriched_documents.json')
    history=[*eq.historical(config.parent/'step5_3a_enriched_documents.json'),a,old]
    seen={x['seed'] for d in history for x in d['allocation']}; seen.update(s for d in history for x in d['allocation'] for s in x.get('station_seeds',[])); ids={x['world_id'] for d in history for x in d['allocation']}
    seen.update(p._seed(20261128,g,phase,i) for g in [f'S{j}' for j in range(8)] for phase in (('pre_shift','post_shift') if g=='S7' else (None,)) for i in (1,2))
    trajectories=[]
    for pattern,levels in sorted(policy['levels'].items()):
        for rep in range(1,policy['replicates_per_pattern']+1):
            tid=f'HCI55-ADAPT-{pattern}-r{rep:04d}'; batches=[]
            for j,level in enumerate(levels):
                tick=policy['first_predict_tick']+j*policy['tick_spacing']; worlds=[]
                for role in policy['roles']:
                    wid=f'{tid}-b{j+1:02d}-{role}'; seed=gen.seed(policy['master_seed'],wid); ss=[gen.seed(seed,f'ST-{i+1:04d}') for i in range(policy['stations_per_world'])]
                    p.require(wid not in ids and len(set([seed,*ss]))==len(ss)+1 and not seen.intersection([seed,*ss]),'Adaptive allocation collision'); ids.add(wid); seen.update([seed,*ss]); worlds.append({'world_id':wid,'role':role,'stratum':'MIXED','seed':seed,'station_seeds':ss})
                batches.append({'batch':j+1,'phase':'pre_shift' if j<2 else 'post_shift','level':level,'predict_tick':tick,'release_tick':tick+policy['feedback_delay'],'worlds':worlds})
            trajectories.append({'trajectory_id':tid,'pattern':pattern,'batches':batches})
    design={'version':VERSION,'trajectories':trajectories,'historical_design_sha256':[digest(x) for x in history]}
    v={'version':VERSION,'scope':'PREQUENTIAL_ENGINEERING_NOT_CONFIRMATORY_S7_H5','policy':policy,'initial_fit_sha256':FIT_SHA,'source_audit_sha256':AUDIT_SHA,'base_plan_sha256':digest(base),'producer':producer(),'design_sha256':digest(design),**FLAGS}
    return v,design,base,old

def plan(config,out):
    v,d,_,_=compute_plan(config)
    with fresh_bundle(out,(config,)) as stage: eq.write(stage/'plan.json',v); eq.write(stage/'design.json',d)
    return {'result':'PASS','plan_sha256':digest(v),'design_sha256':digest(d),'trajectories':len(d['trajectories']),**FLAGS}

def route(config,root,ph):
    v,d,b,old=compute_plan(config); p.require(prior.load_json(root,'plan.json',ph)==v and prior.load_json(root,'design.json',v['design_sha256'])==d,'Adaptive plan mismatch'); return v,d,b,old

def initial(audit,base,old):
    p.require(sha(Path(audit).read_bytes())==AUDIT_SHA,'Historical fitting archive digest mismatch')
    with ZipFile(audit) as z:
        names={i.filename.replace('\\','/'):i for i in z.infolist() if not i.is_dir()}
        def read(name): return parse(z.read(names[name]))
        fit=read('fitted/fit.json'); ph=digest(base)
        p.require(digest(fit)==FIT_SHA and fit==mq.envelope('fit',ph,fit['body']),'Initial fit binding mismatch')
        p.require(read('plan/plan.json')==base and read('plan/design.json')==old,'Historical design mismatch')
        anchors={}
        for role in ('TRAIN','CALIBRATION'):
            binding=fit['body']['sources'][role]; pm=read(role+'/public-manifest.json'); sm=read(role+'/restricted-manifest.json')
            p.require(digest(pm)==binding['public_manifest_sha256'] and digest(sm)==binding['restricted_manifest_sha256'],'Anchor manifest mismatch')
            cases=[]; truth={}; allocations=[a for a in old['allocation'] if a['role']==role]
            p.require([a['world_id'] for a in allocations]==[x['world_id'] for x in pm['sources']]==[x['world_id'] for x in sm['sources']],'Anchor world identity mismatch')
            for a,x,y in zip(allocations,pm['sources'],sm['sources']):
                w,h=gen.generate_world(a,base['representation']); wid=a['world_id']; p.require(digest(w)==x['sha256'] and digest(h)==y['sha256'] and w==read(role+'/public/'+wid+'.json'),'Anchor generator replay mismatch')
                for s,t in zip(w['stations'],h['stations']):
                    sn=assess.snapshot(s,1000,'RICH',base['representation']); cases.append({'world_id':wid,'stratum':w['stratum'],'station':s,'snapshot':sn,'risk':risk.vectors(s,sn)}); truth[wid,s['station_id']]=t
            rows=mq.labelled(cases,truth); p.require(digest(rows)==binding['labelled_rows_sha256'],'Anchor label binding mismatch'); anchors[role]=[{'values':x['values'],'label':x['label']} for x in rows]
    m=deepcopy(fit['body']['risk']['models']['ENRICHED_FUSION']); threshold=m['operating_point']['threshold']; p.require(threshold is not None and m['calibrator']['slope']>0,'Initial threshold not usable')
    return fit['body'],{'revision':0,'model':m,'alert_threshold':r.calibrated_probability(threshold,m['calibrator'])},anchors

def predict(state,rows):
    m=state['model']; scores=risk.ranks([x['values'] for x in rows],m); probs=[r.calibrated_probability(s,m['calibrator']) for s in scores]
    return [{'score':s,'probability':q,'alert':q>=state['alert_threshold']} for s,q in zip(scores,probs)]

def metrics(labels,pred):
    p.require(len(labels)==len(pred)>0,'Incomplete adaptive predictions'); m=r.calibration_metrics(labels,[x['probability'] for x in pred]); n=sum(labels)
    return {**{k:m[k] for k in ('rows','positive','brier','log_loss','ece_10_bins')},'missed':r.rounded(sum(y and not x['alert'] for y,x in zip(labels,pred))/n) if n else None,'alerts':sum(x['alert'] for x in pred)}

def feature_summary(rows):
    cols=[[x['values'][j] for x in rows if x['values'][j] is not None] for j in range(len(risk.FEATURES))]; return {'means':[r.rounded(fsum(c)/len(c)) if c else None for c in cols],'missing':[r.rounded(1-len(c)/len(rows)) for c in cols]}

def monitor(ref,now,ref_loss,loss,policy):
    shifts=[abs(a-b) for a,b in zip(ref['means'],now['means']) if a is not None and b is not None]+[abs(a-b) for a,b in zip(ref['missing'],now['missing'])]; x=r.rounded(max(shifts)); y=r.rounded(loss-ref_loss)
    return {'max_feature_shift':x,'brier_increase':y,'triggered':x>=policy['feature_shift_threshold'] or y>=policy['loss_shift_threshold']}

def fit_candidate(initial,train,cal,policy):
    p.require(0<len(train)<=policy['max_rows_per_fit'] and 0<len(cal)<=policy['max_rows_per_fit'],'Fit row budget exceeded'); m=deepcopy(initial['model']); y=[x['label'] for x in train]; cy=[x['label'] for x in cal]; p.require(set(y)==set(cy)=={0,1},'Both classes needed')
    m['coefficients']=r.fit_linear(risk.matrix([x['values'] for x in train],m['preprocessor']),y,m['ridge'],m['positive_weight']); m['calibrator']=r.fit_calibrator(risk.ranks([x['values'] for x in cal],m),cy)
    return {'revision':0,'model':m,'alert_threshold':initial['alert_threshold']}

def guard(old,new,rows,policy,rollback=False):
    y=[x['label'] for x in rows]; a,b=predict(old,rows),predict(new,rows); ma,mb=metrics(y,a),metrics(y,b); delta=r.rounded(max(abs(x['probability']-z['probability']) for x,z in zip(a,b)))
    checks={'both_classes':set(y)=={0,1},'brier_gain':r.rounded(ma['brier']-mb['brier'])>=policy['rollback_min_brier_gain' if rollback else 'guard_min_brier_gain'],'log_loss_nonincrease':mb['log_loss']<=ma['log_loss'],'missed_nonincrease':ma['missed'] is not None and mb['missed']<=ma['missed'],'trust_region':delta<=policy['guard_max_probability_change'],'fixed_preprocessor':old['model']['preprocessor']==new['model']['preprocessor'],'fixed_threshold':old['alert_threshold']==new['alert_threshold']}
    return {'old':ma,'new':mb,'max_probability_change':delta,'checks':checks,'accepted':all(checks.values())}

def representation(base,policy,level):
    rep=deepcopy(base['representation']); rep['stations_per_world']=policy['stations_per_world']; rep['profiles']['MIXED']=policy['profiles']; rates=rep['rates_percent']['MIXED']; rates['intentional_report_error']+=level*policy['intentional_increment']; rates['coordinated_station']+=level*policy['coordination_increment']; return rep

def public_batch(batch,rep,fitted,base):
    rows=[]; stations=[]; sources=[]; secrets={}; public={}
    for a in batch['worlds']:
        w,h=gen.generate_world(a,rep); wid=w['world_id']; sources.append({'world_id':wid,'role':a['role'],'public_sha256':digest(w),'restricted_sha256':digest(h)}); secrets[wid]=h; public[wid]=w
        for s in w['stations']:
            sn=assess.snapshot(s,1000,'RICH',rep); vv=risk.vectors(s,sn)
            rows.extend({'world_id':wid,'role':a['role'],'station_id':s['station_id'],'report_id':x['report_id'],'snapshot_sha256':sn['snapshot_sha256'],'values':x['values']} for x in vv)
            if a['role']=='TRAIN_FEEDBACK':
                pred=mq.prediction({'world_id':wid,'stratum':'MIXED','station':s,'snapshot':sn,'risk':vv},fitted,base['policy'])
                stations.append({'world_id':wid,'station_id':s['station_id'],'snapshot_sha256':sn['snapshot_sha256'],'decision':{k:pred[k] for k in ('B1','FORCED','OPERATIONAL','documentary_only')},'robust':pred['grid']['L0.70_M0.10'],'frozen_prediction_sha256':digest(pred),'failure':pred['failure']})
    return rows,stations,sources,public,secrets

def release(path,expected,rows,batch,secrets):
    p.require(batch['release_tick']>batch['predict_tick'],'Premature feedback release'); raw=path.read_bytes(); p.require(sha(raw)==expected,'Prediction commitment mismatch'); committed=parse(raw); p.require(committed['rows']==rows and committed['predict_tick']==batch['predict_tick'],'Feedback population mismatch')
    lookup={(w,s['station_id'],x['id']):int(x['intentional']) for w,h in secrets.items() for s in h['stations'] for x in s['reports']}; roles={x['world_id']:x['role'] for x in batch['worlds']}; p.require(len(rows)==len(lookup),'Incomplete feedback'); seen=set(); result=[]
    for row in rows:
        key=tuple(row[k] for k in ('world_id','station_id','report_id')); p.require(key not in seen and row['role']==roles[key[0]],'Feedback identity mismatch'); seen.add(key); result.append({'feature_sha256':digest(row),'label':lookup[key],'role':row['role'],'commit_sha256':expected,'release_tick':batch['release_tick']})
    return result

def trajectory(t,stage,v,base,fitted,anchor,anchors):
    policy=v['policy']; states={m:deepcopy(anchor) for m in METHODS}; past={'TRAIN_FEEDBACK':[],'CALIBRATION_FEEDBACK':[]}; ref=None; losses={}; history=[]; scores={phase:{m:([],[]) for m in METHODS} for phase in ('pre_shift','post_shift')}; counts={m:Counter() for m in METHODS}; previous=digest({'initial':anchor,'trajectory_id':t['trajectory_id'],'plan':digest(v)}); nominal=Counter(); station_total=defaultdict(list)
    directory=stage/t['trajectory_id']; directory.mkdir()
    for batch in t['batches']:
        rep=representation(base,policy,batch['level']); rows,stations,sources,public,secrets=public_batch(batch,rep,fitted,base); pred={m:predict(s,rows) for m,s in states.items()}
        commit={'trajectory_id':t['trajectory_id'],'batch':batch['batch'],'predict_tick':batch['predict_tick'],'previous_sha256':previous,'sources':sources,'rows':rows,'states':deepcopy(states),'predictions':pred,'shared_station_decisions':stations}; stem=f"batch-{batch['batch']:02d}"; path=directory/(stem+'-predictions.json'); eq.write(path,commit); ch=digest(commit)
        feedback=release(path,ch,rows,batch,secrets); eq.write(directory/(stem+'-feedback.json'),feedback); fh=digest(feedback); byrole=defaultdict(list); indices=[]
        for j,(row,f) in enumerate(zip(rows,feedback)):
            byrole[row['role']].append({'values':row['values'],'label':f['label']})
            if row['role']=='TRAIN_FEEDBACK': indices.append(j)
        y=[feedback[j]['label'] for j in indices]; now=feature_summary(byrole['TRAIN_FEEDBACK']); measured={}; drift={}; actions={}
        for m in METHODS:
            pp=[pred[m][j] for j in indices]; measured[m]=metrics(y,pp); a,b=scores[batch['phase']][m]; a.extend(y); b.extend(pp)
            if ref is None: losses[m]=measured[m]['brier']
            drift[m]=monitor(now if ref is None else ref,now,losses[m],measured[m]['brier'],policy)
        if ref is None: ref=now
        for role in past: past[role].append(byrole[role])
        for wid,w in public.items():
            for s,z in zip(w['stations'],secrets[wid]['stations']):
                if batch['level']==0:
                    sn=assess.snapshot(s,1000,'RICH',rep); c=eq.evaluate({'world_id':wid,'stratum':'MIXED',**sn},s,z)['counts']; nominal.update({k:c.get(k,0) for k in ('reports_generated','intrinsic_consistent','observable_consistent','stations_multiple_available')}); nominal['stations']+=1
        for s in stations:
            truth=next(z['truth'] for z in secrets[s['world_id']]['stations'] if z['station_id']==s['station_id'])
            for name,o in {**s['decision'],'ROBUST':s['robust']}.items(): station_total[name].append((o,truth))
        terminal=batch['batch']==len(t['batches'])
        for m in METHODS:
            before=states[m]; action={'action':'RETAIN','reason':'STATIC' if m=='STATIC' else 'FINAL_BATCH' if terminal else 'NO_TRIGGER','before_sha256':digest(before)}
            if m!='STATIC' and not terminal:
                guarded=m.startswith('GUARDED'); proposal=None
                if guarded and before['revision']>0:
                    check=guard(before,anchor,byrole['GUARD_FEEDBACK'],policy,True); action['rollback_check']=check
                    if check['accepted'] and before['model']!=anchor['model']: proposal=deepcopy(anchor); action.update(action='ROLLBACK',reason='FRESH_GUARD_PREFERS_INITIAL')
                if proposal is None and (not guarded or drift[m]['triggered']):
                    counts[m]['fit_attempts']+=1; start=0 if m.endswith('CUMULATIVE') else -2
                    train=anchors['TRAIN']+[x for group in past['TRAIN_FEEDBACK'][start:] for x in group]; cal=anchors['CALIBRATION']+[x for group in past['CALIBRATION_FEEDBACK'][start:] for x in group]; action.update(train_rows=len(train),calibration_rows=len(cal),fit_input_sha256=digest([train,cal]))
                    try:
                        candidate=fit_candidate(anchor,train,cal,policy); action['candidate_sha256']=digest(candidate)
                        if guarded:
                            check=guard(before,candidate,byrole['GUARD_FEEDBACK'],policy); action['guard_check']=check
                            if not check['accepted']: action.update(action='REJECT',reason='GUARD_FAILED')
                            elif before['model']!=candidate['model']: proposal=candidate
                        elif before['model']!=candidate['model']: proposal=candidate
                        if proposal is not None: action.update(action='COMMIT',reason='GUARD_PASSED' if guarded else 'SCHEDULED')
                    except (ValueError,ArithmeticError) as exc: action.update(action='REJECT',reason='FIT_FAILED',failure=str(exc))
                if proposal is not None: proposal['revision']=before['revision']+1; states[m]=proposal
            action['after_sha256']=digest(states[m]); actions[m]=action; counts[m][action['action']]+=1
        tr={'batch':batch['batch'],'predict_tick':batch['predict_tick'],'release_tick':batch['release_tick'],'phase':batch['phase'],'level':batch['level'],'commit_sha256':ch,'feedback_sha256':fh,'measured':measured,'drift':drift,'actions':actions,'next_states':deepcopy(states)}; previous=digest(tr); tr['transition_sha256']=previous; history.append(tr)
    scores={phase:{m:metrics(*vals) for m,vals in data.items()} for phase,data in scores.items()}; contrasts={m:r.rounded(scores['post_shift']['STATIC']['brier']-scores['post_shift'][m]['brier']) for m in METHODS if m!='STATIC'}
    return {'trajectory_id':t['trajectory_id'],'pattern':t['pattern'],'initial_state_sha256':digest(anchor),'batches':history,'scores':scores,'post_shift_brier_gain_vs_static':contrasts,'actions':{m:dict(c) for m,c in counts.items()},'nominal_counts':dict(nominal),'shared_station_metrics':{m:mq.station_metrics(x) for m,x in station_total.items()}}

def compute(config,root,ph,audit,stage):
    v,d,base,old=route(config,root,ph); fitted,anchor,anchors=initial(audit,base,old); trajectories=[trajectory(t,stage,v,base,fitted,anchor,anchors) for t in d['trajectories']]; groups={}; counts=Counter()
    for t in trajectories: counts.update(t['nominal_counts'])
    for pattern in v['policy']['levels']:
        tt=[t for t in trajectories if t['pattern']==pattern]; groups[pattern]={'trajectories':len(tt),'post_shift_mean_brier':{m:r.rounded(fsum(t['scores']['post_shift'][m]['brier'] for t in tt)/len(tt)) for m in METHODS},'mean_paired_gain':{m:r.rounded(fsum(t['post_shift_brier_gain_vs_static'][m] for t in tt)/len(tt)) for m in METHODS if m!='STATIC'},'positive_gain_trajectories':{m:sum(t['post_shift_brier_gain_vs_static'][m]>0 for t in tt) for m in METHODS if m!='STATIC'}}
    checks={'intrinsic_strictly_above_80':100*counts['intrinsic_consistent']>80*counts['reports_generated'],'observable_strictly_above_80':100*counts['observable_consistent']>80*counts['reports_generated'],'multiple_available_majority':2*counts['stations_multiple_available']>counts['stations']}
    report={'version':VERSION,'scope':v['scope'],'plan_sha256':ph,'design_sha256':v['design_sha256'],'initial_fit_sha256':FIT_SHA,'initial_state_sha256':digest(anchor),'anchor_counts':{k:len(x) for k,x in anchors.items()},'producer':producer(),**FLAGS,'trajectory_count':len(trajectories),'batch_count':sum(len(t['batches']) for t in trajectories),'world_count':sum(len(b['worlds']) for t in d['trajectories'] for b in t['batches']),'nominal_counts':dict(counts),'generator_checks':checks,'groups':groups,'trajectories':trajectories,'gates':{'G03':'BLOCKED_ENRICHED_FUSION_CALIBRATION','G04':'BLOCKED_PROVENANCE_CHANNEL_AND_LIKELIHOOD_ADEQUACY','G05':'BLOCKED_NO_QUALIFIED_MATCHED_COVERAGE','G06':'REVIEW_REQUIRED','G07':'REVIEW_REQUIRED_ENGINEERING_TRAJECTORIES_NOT_CONFIRMATORY_S7','G08':'REVIEW_REQUIRED','G11':'REVIEW_REQUIRED'},'qualification_status':'PREQUENTIAL_ENGINEERING_COMPLETED_NOT_H5_CONFIRMATION'}; eq.write(stage/'report.json',report); return report

def summary(report,verify=False):
    out={'result':'PASS','report_sha256':digest(report),**{k:report[k] for k in ('trajectory_count','batch_count','world_count','groups','nominal_counts','generator_checks','gates','qualification_status')},**FLAGS}
    if verify: out['verification_status']='REPEATED_ADAPTATION_REPLAY_MATCH'
    return out

def run(config,root,ph,audit,out):
    with fresh_bundle(out,(config,root,audit)) as stage: report=compute(config,root,ph,audit,stage)
    return summary(report)

def verify(config,root,ph,audit,run,expected):
    path=Path(run); report=prior.load_json(path,'report.json',expected)
    with TemporaryDirectory() as tmp:
        stage=Path(tmp); replay=compute(config,root,ph,audit,stage); p.require(report==replay,'Adaptive report replay mismatch'); files={x.relative_to(stage).as_posix() for x in stage.rglob('*') if x.is_file()}; actual={x.relative_to(path).as_posix() for x in path.rglob('*') if x.is_file()}; p.require(files==actual,'Adaptive inventory mismatch')
        for name in sorted(files): p.require(safe_file(path.absolute(),name).read_bytes()==(stage/name).read_bytes(),'Adaptive batch replay mismatch: '+name)
    return summary(report,True)
