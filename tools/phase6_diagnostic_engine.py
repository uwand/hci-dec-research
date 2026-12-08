"""Phase 6.2 orchestration of frozen Step 5.6/5.5 operators.
Local trusted process: restricted generator output is not passed to predictors.
No statistical inference. No changes to the scientific operators in src/.
"""
from collections import Counter, defaultdict
from copy import deepcopy
import os
from hci_dec.experiment.artifacts import canonical_bytes
from hci_dec.experiment import (statistical_pilot as pilot, repeated_adaptation as ad,
    enriched_documents as gen, enriched_assessment as assess, enriched_model_risk as risk,
    enriched_model_qualification as mq, enriched_qualification as eq, explanation_qualification as exp,
    explanation_checker as checker, risk_models as r, protocol as p, final_lock as lock)
from hci_dec.experiment.artifacts import digest, sha, parse

METHODS = ad.METHODS
representation = pilot.representation


def write(path, value):
    """Atomic local publication, never overwrite a committed artifact."""
    p.require(not path.exists(), 'Artifact already exists: '+path.name)
    tmp = path.with_name(path.name+'.partial')
    with tmp.open('xb') as handle:
        handle.write(canonical_bytes(value)); handle.flush(); os.fsync(handle.fileno())
    p.require(not path.exists(), 'Artifact appeared: '+path.name)
    tmp.rename(path)


def archive_world(directory, wid, public, restricted):
    for role, obj in [('public', public), ('released', restricted)]:
        if obj is not None:
            path = directory / role
            path.mkdir(exist_ok=True)
            write(path / (wid + '.json'), obj)


def h4_world(rows, mutations):
    failures = []
    correct = 0
    for row in rows:
        pr = row['prediction']; key = [pr['station_id'], pr['arm'], row['cutoff']]
        if row['certificate'] is None or row['grades'] is None or row['minimal_grades'] is None:
            failures.append({'snapshot':key,'reason':'MISSING_CERTIFICATE'}); continue
        try:
            lock.h4_contrast(row['grades'], row['minimal_grades'])
            correct += sum(row['grades'][k]=='CORRECT' for k in set(checker.ITEMS)-{'scope','decision'})
        except ValueError as exc:
            failures.append({'snapshot':key,'reason':str(exc)}); continue
        if any(x != 'CORRECT' for x in row['grades'].values()) or pr['failure'] is not None:
            failures.append({'snapshot':key,'reason':'FIDELITY_OR_PREDICTION_FAILURE'})
    applicable = sum(sum(c.values()) for c in mutations.values())
    missed = sum(c.get('missed',0) for c in mutations.values())
    if missed: failures.append({'reason':'MUTATION_MISSED','count':missed})
    if len(rows)!=40: failures.append({'reason':'SNAPSHOT_COUNT_MISMATCH'})
    return {'world_contrast':0.0 if failures else correct/360,
            'veto':bool(failures),'failures':failures,'snapshots':len(rows),
            'mutation_applicable':applicable,'mutation_missed':missed,
            'mutation_unexercised_cells':4*len(exp.MUTATIONS)-applicable,
            'mutation_not_applicable':None if any(row['certificate'] is None for row in rows) or len(rows)!=40 else 4*len(exp.MUTATIONS)-applicable}

def world_unit(a,stage,v,base,fit):
    policy=v['policy']; g=a['regime']; rep=representation(base,policy,g); w,h=gen.generate_world(a,rep); wid=a['world_id']; ws=digest(w); hs=digest(h); rows=[]; panel=set(); mutations=defaultdict(Counter); mutation_panel=[]
    archive_world(stage, wid, w, None)
    for arm in policy['regimes'][g]['arms']:
        for cutoff in policy['regimes'][g]['cutoffs']:
            for s in w['stations']:
                sn=assess.snapshot(s,cutoff,arm,rep); case={'world_id':wid,'stratum':'MIXED','station':s,'snapshot':sn,'risk':risk.vectors(s,sn)}; cert=None; grades=None; mini=None
                if g=='S6':
                    binding={'world_id':wid,'stratum':'MIXED','plan_sha256':digest(v),'fit_sha256':ad.FIT_SHA,'public_manifest_sha256':ws,'explanation_version':exp.VERSION,'source_role':v['source_role'],'model_available_before_station_replay':True}
                    try: pr,cert=exp.certificate(case,fit,base['policy'],binding)
                    except ValueError as exc:
                        if str(exc)!='Likelihood failure: explanation scope incomplete': raise
                        pr=mq.prediction(case,fit,base['policy'])
                    if cert is not None:
                        expect=checker.expected(s,cutoff,arm,rep,base['policy'],fit,binding); grades=checker.checklist(cert,expect); mini=checker.checklist(exp.seal({k:cert['items'][k] for k in ('scope','decision')}),expect)
                        for name,target in exp.MUTATIONS.items():
                            key=(arm,cutoff,name)
                            if key in panel: continue
                            changed=exp.mutate(cert,name)
                            if changed is None: continue
                            panel.add(key); grade=checker.checklist(changed,expect)[target]; mutations[name]['detected' if grade!='CORRECT' else 'missed']+=1
                            mutation_panel.append({'arm':arm,'cutoff':cutoff,'station_id':s['station_id'],'mutation':name,'target':target,'grade':grade,'mutated_sha256':digest(changed)})
                else: pr=mq.prediction(case,fit,base['policy'])
                rows.append({'cutoff':cutoff,'prediction':pr,'certificate':cert,'grades':grades,'minimal_grades':mini})
    commit={'world_id':wid,'regime':g,'public_sha256':ws,'restricted_sha256':hs,'rows':rows,'mutations':{k:dict(c) for k,c in mutations.items()},'mutation_panel':mutation_panel,'prediction_tick':1000,'plan_sha256':digest(v)}
    path=stage/'worlds'/(wid+'-predictions.json'); write(path,commit); ch=digest(commit)
    # Trusted synthetic operator, explicit commit before label/truth use.
    p.require(sha(path.read_bytes())==ch,'Fixed commitment mismatch')
    archive_world(stage, wid, None, h)
    secret={z['station_id']:z for z in h['stations']}; public={s['station_id']:s for s in w['stations']}; groups=defaultdict(list); rr=[]; nom=Counter(); correct=Counter(); checks=0
    for row in rows:
        pr=row['prediction']; arm=pr['arm']; t=row['cutoff']; z=secret[pr['station_id']]; s=public[pr['station_id']]; key=f'{arm}:{t}'; groups[key].append((pr,z['truth']))
        if arm=='RICH' and t==1000:
            labels={x['id']:int(x['intentional']) for x in z['reports']}
            p.require(len(pr['risk'])==len(labels) and {x['report_id'] for x in pr['risk']}==set(labels),'Incomplete fixed risk rows')
            rr.extend({'station_id':s['station_id'],'report_id':x['report_id'],'label':labels[x['report_id']],'scores':x['scores'],'probabilities':x['probabilities'],'alerts':x['alerts']} for x in pr['risk'])
            sn=assess.snapshot(s,t,arm,rep); c=eq.evaluate({'world_id':wid,'stratum':'MIXED',**sn},s,z)['counts']; nom.update({k:c.get(k,0) for k in ('reports_generated','intrinsic_consistent','observable_consistent','stations_multiple_available')}); nom['stations']+=1
        if g=='S6':
            checks+=len(checker.ITEMS)
            if row['grades'] is None: correct['failed_snapshots']+=1
            else:
                correct['full_correct']+=sum(x=='CORRECT' for x in row['grades'].values()); correct['minimal_correct']+=sum(x=='CORRECT' for x in row['minimal_grades'].values()); correct['faithfulness_failures']+=sum(x!='CORRECT' for x in row['grades'].values())
    metrics={k:{m:mq.station_metrics([(mq.decisions(x)[m],y) for x,y in vals]) for m in mq.decisions(vals[0][0])} for k,vals in groups.items()}
    score={'world_id':wid,'regime':g,'commit_sha256':ch,'release_tick':1001,'risk_rows':rr,'metrics':metrics,'nominal_counts':dict(nom),'explanation':{'items':checks,**dict(correct)},'mutations':commit['mutations'],'prediction_failures':sum(row['prediction']['failure'] is not None for row in rows)}
    if g=='S6':
        score['H4']=h4_world(rows,commit['mutations'])
    write(stage/'worlds'/(wid+'-score.json'),score); return score

def public_batch(batch,rep,fitted,base,directory):
    rows=[]; stations=[]; sources=[]; secrets={}; public={}
    for a in batch['worlds']:
        w,h=gen.generate_world(a,rep); wid=w['world_id']; sources.append({'world_id':wid,'role':a['role'],'public_sha256':digest(w),'restricted_sha256':digest(h)}); secrets[wid]=h; public[wid]=w
        archive_world(directory,wid,w,None)
        for s in w['stations']:
            sn=assess.snapshot(s,1000,'RICH',rep); vv=risk.vectors(s,sn)
            rows.extend({'world_id':wid,'role':a['role'],'station_id':s['station_id'],'report_id':x['report_id'],'snapshot_sha256':sn['snapshot_sha256'],'values':x['values']} for x in vv)
            if a['role']=='TRAIN_FEEDBACK':
                pred=mq.prediction({'world_id':wid,'stratum':'MIXED','station':s,'snapshot':sn,'risk':vv},fitted,base['policy'])
                stations.append({'world_id':wid,'station_id':s['station_id'],'snapshot_sha256':sn['snapshot_sha256'],'decision':{k:pred[k] for k in ('B1','FORCED','OPERATIONAL','documentary_only')},'robust':pred['grid']['L0.70_M0.10'],'frozen_prediction_sha256':digest(pred),'frozen_prediction':pred,'failure':pred['failure']})
    return rows,stations,sources,public,secrets

def trajectory(t,stage,v,base,fitted,anchor,anchors,checkpoint=lambda:None):
    policy=v['policy']; states={m:deepcopy(anchor) for m in METHODS}; past={'TRAIN_FEEDBACK':[],'CALIBRATION_FEEDBACK':[]}; ref=None; losses={}; history=[]; scores={phase:{m:([],[]) for m in METHODS} for phase in ('pre_shift','post_shift')}; counts={m:Counter() for m in METHODS}; previous=digest({'initial':anchor,'trajectory_id':t['trajectory_id'],'plan':digest(v)}); nominal=Counter(); station_total=defaultdict(list)
    directory=stage/t['trajectory_id']; directory.mkdir()
    for batch in t['batches']:
        checkpoint(); rep=ad.representation(base,policy,batch['level']); rows,stations,sources,public,secrets=public_batch(batch,rep,fitted,base,directory); pred={m:ad.predict(s,rows) for m,s in states.items()}
        commit={'trajectory_id':t['trajectory_id'],'batch':batch['batch'],'predict_tick':batch['predict_tick'],'previous_sha256':previous,'plan_sha256':digest(v),'sources':sources,'rows':rows,'states':deepcopy(states),'predictions':pred,'shared_station_decisions':stations}; stem=f"batch-{batch['batch']:02d}"; path=directory/(stem+'-predictions.json'); write(path,commit); ch=digest(commit)
        p.require(sha(path.read_bytes())==ch,'Adaptive commitment mismatch')
        for wid,h in secrets.items(): archive_world(directory,wid,None,h)
        feedback=ad.release(path,ch,rows,batch,secrets); write(directory/(stem+'-feedback.json'),feedback); fh=digest(feedback); byrole=defaultdict(list); indices=[]
        for j,(row,f) in enumerate(zip(rows,feedback)):
            byrole[row['role']].append({'values':row['values'],'label':f['label']})
            if row['role']=='TRAIN_FEEDBACK': indices.append(j)
        y=[feedback[j]['label'] for j in indices]; now=ad.feature_summary(byrole['TRAIN_FEEDBACK']); measured={}; drift={}; actions={}
        for m in METHODS:
            pp=[pred[m][j] for j in indices]; measured[m]=ad.metrics(y,pp); a,b=scores[batch['phase']][m]; a.extend(y); b.extend(pp)
            if ref is None: losses[m]=measured[m]['brier']
            drift[m]=ad.monitor(now if ref is None else ref,now,losses[m],measured[m]['brier'],policy)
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
                    check=ad.guard(before,anchor,byrole['GUARD_FEEDBACK'],policy,True); action['rollback_check']=check
                    if check['accepted'] and before['model']!=anchor['model']: proposal=deepcopy(anchor); action.update(action='ROLLBACK',reason='FRESH_GUARD_PREFERS_INITIAL')
                if proposal is None and (not guarded or drift[m]['triggered']):
                    counts[m]['fit_attempts']+=1; start=0 if m.endswith('CUMULATIVE') else -2
                    train=anchors['TRAIN']+[x for group in past['TRAIN_FEEDBACK'][start:] for x in group]; cal=anchors['CALIBRATION']+[x for group in past['CALIBRATION_FEEDBACK'][start:] for x in group]; action.update(train_rows=len(train),calibration_rows=len(cal),fit_input_sha256=digest([train,cal]))
                    try:
                        candidate=ad.fit_candidate(anchor,train,cal,policy); action['candidate_sha256']=digest(candidate)
                        if guarded:
                            check=ad.guard(before,candidate,byrole['GUARD_FEEDBACK'],policy); action['guard_check']=check
                            if not check['accepted']: action.update(action='REJECT',reason='GUARD_FAILED')
                            elif before['model']!=candidate['model']: proposal=candidate
                        elif before['model']!=candidate['model']: proposal=candidate
                        if proposal is not None: action.update(action='COMMIT',reason='GUARD_PASSED' if guarded else 'SCHEDULED')
                    except (ValueError,ArithmeticError) as exc: action.update(action='REJECT',reason='FIT_FAILED',failure=str(exc))
                if proposal is not None: proposal['revision']=before['revision']+1; states[m]=proposal
            action['after_sha256']=digest(states[m]); actions[m]=action; counts[m][action['action']]+=1
        tr={'batch':batch['batch'],'predict_tick':batch['predict_tick'],'release_tick':batch['release_tick'],'phase':batch['phase'],'level':batch['level'],'commit_sha256':ch,'feedback_sha256':fh,'measured':measured,'drift':drift,'actions':actions,'next_states':deepcopy(states)}; previous=digest(tr); tr['transition_sha256']=previous; history.append(tr); write(directory/(stem+'-transition.json'),tr); checkpoint()
    scores={phase:{m:ad.metrics(*vals) for m,vals in data.items()} for phase,data in scores.items()}; contrasts={m:r.rounded(scores['post_shift']['STATIC']['brier']-scores['post_shift'][m]['brier']) for m in METHODS if m!='STATIC'}
    return {'trajectory_id':t['trajectory_id'],'pattern':t['pattern'],'initial_state_sha256':digest(anchor),'batches':history,'scores':scores,'post_shift_brier_gain_vs_static':contrasts,'actions':{m:dict(c) for m,c in counts.items()},'nominal_counts':dict(nominal),'shared_station_metrics':{m:mq.station_metrics(x) for m,x in station_total.items()},'prediction_failures':sum(x['failure'] is not None for path in directory.glob('batch-*-predictions.json') for x in parse(path.read_bytes())['shared_station_decisions'])}

