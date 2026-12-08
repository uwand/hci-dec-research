"""Structural checks of committed execution artifacts, without generating worlds.
Checks identity, release order, hash links, paired denominators and metrics.
The full replay separately checks prediction/model computations.
"""
from collections import Counter
from math import fsum, isclose
from pathlib import Path
from hci_dec.experiment import (protocol as p, final_lock as lock, repeated_adaptation as ad,
    enriched_model_qualification as mq, explanation_qualification as exp, explanation_checker as checker)
from hci_dec.experiment.artifacts import parse, safe_file, digest, canonical_bytes, sha


def read(root,name):
    raw=safe_file(root,name).read_bytes(); obj=parse(raw)
    p.require(raw==canonical_bytes(obj),'Noncanonical scientific artifact: '+name)
    return obj


def index(items,fields):
    result={tuple(x[k] for k in fields):x for x in items}
    p.require(len(result)==len(items),'Duplicate scientific identity')
    return result


def source(root,wid,public_hash,restricted_hash):
    w=read(root,'public/'+wid+'.json'); h=read(root,'released/'+wid+'.json')
    p.require(w['world_id']==h['world_id']==wid and digest(w)==public_hash and digest(h)==restricted_hash,'World source binding mismatch')
    wi=index(w['stations'],('station_id',)); hi=index(h['stations'],('station_id',))
    p.require(set(wi)==set(hi) and len(wi)==10,'Station inventory mismatch')
    lookup={}
    for key,s in hi.items():
        labels=index(s['reports'],('id',)); public=index(wi[key]['reports'],('id',))
        p.require(set(labels)==set(public),'Public/restricted report identity mismatch')
        lookup.update({(wid,key[0],rid[0]):int(z['intentional']) for rid,z in labels.items()})
    return wi,hi,lookup


def fixed(root,a,context_hash,rec):
    wid=a['world_id']; c=read(root,'worlds/'+wid+'-predictions.json'); score=read(root,'worlds/'+wid+'-score.json')
    p.require(c['world_id']==score['world_id']==wid and c['regime']==score['regime']==a['regime'] and c['plan_sha256']==context_hash and c['prediction_tick']<score['release_tick'] and score['commit_sha256']==digest(c) and rec['score_sha256']==digest(score),'Fixed commitment/score binding mismatch')
    wi,hi,labels=source(root,wid,c['public_sha256'],c['restricted_sha256']); rows=c['rows']; groups={}; seen=set(); risk_rows=[]
    for row in rows:
        pr=row['prediction']; sid=pr['station_id']; arm=pr['arm']; tick=row['cutoff']; ident=(sid,arm,tick)
        p.require(pr['world_id']==wid and (sid,) in wi and ident not in seen,'Fixed prediction identity mismatch'); seen.add(ident)
        groups.setdefault(f'{arm}:{tick}',[]).append((pr,hi[(sid,)]['truth']))
        if arm=='RICH' and tick==1000:
            for x in pr['risk']:
                risk_rows.append({'station_id':sid,'report_id':x['report_id'],'label':labels[(wid,sid,x['report_id'])],**{k:x[k] for k in ('scores','probabilities','alerts')}})
    expected={(sid[0],arm,tick) for sid in wi for arm in (('NOISY','LATE') if a['regime']=='S6' else ('RICH',)) for tick in ((50,1000) if a['regime']=='S6' else (1000,))}
    p.require(seen==expected,'Fixed snapshot inventory mismatch')
    p.require(score['risk_rows']==risk_rows,'Fixed risk label binding mismatch')
    if a['regime']!='S6': p.require(len(risk_rows)==len(labels) and len({(x['station_id'],x['report_id']) for x in risk_rows})==len(labels),'Missing fixed risk observation')
    metrics={k:{m:mq.station_metrics([(mq.decisions(x)[m],y) for x,y in vals]) for m in mq.decisions(vals[0][0])} for k,vals in groups.items()}
    p.require(metrics==score['metrics'] and score['prediction_failures']==sum(x['prediction']['failure'] is not None for x in rows)==rec['prediction_failures'],'Fixed metrics mismatch')
    result={'fixed_snapshots':len(rows),'risk_labels':len(risk_rows),'H4_snapshots':0,'mutations':0}
    if a['regime']=='S6':
        panel=c['mutation_panel']; keys=set(); mutation_counts={}; idx={(x['prediction']['station_id'],x['prediction']['arm'],x['cutoff']):x for x in rows}
        for item in panel:
            name=item['mutation']; key=(item['arm'],item['cutoff'],name); p.require(key not in keys and exp.MUTATIONS[name]==item['target'],'H4 panel duplicate/target mismatch'); keys.add(key)
            row=idx[(item['station_id'],item['arm'],item['cutoff'])]; changed=exp.mutate(row['certificate'],name)
            p.require(changed is not None and digest(changed)==item['mutated_sha256'],'H4 mutation binding mismatch')
            mutation_counts.setdefault(name,Counter())['missed' if item['grade']=='CORRECT' else 'detected']+=1
        # Independently recover the first applicable certificate in each panel cell.
        expected_panel=[]; visited=set()
        for row in rows:
            if row['certificate'] is None: continue
            for name in exp.MUTATIONS:
                key=(row['prediction']['arm'],row['cutoff'],name)
                if key in visited: continue
                if exp.mutate(row['certificate'],name) is not None:
                    visited.add(key); expected_panel.append((key,row['prediction']['station_id']))
        p.require([( (x['arm'],x['cutoff'],x['mutation']),x['station_id']) for x in panel]==expected_panel,'H4 applicable panel inventory mismatch')
        p.require({k:dict(v) for k,v in mutation_counts.items()}==c['mutations']==score['mutations'],'H4 mutation totals mismatch')
        failures=False; correct=0
        for row in rows:
            if row['certificate'] is None or row['grades'] is None or row['minimal_grades'] is None: failures=True; continue
            try: lock.h4_contrast(row['grades'],row['minimal_grades'])
            except ValueError: failures=True; continue
            failures|=any(x!='CORRECT' for x in row['grades'].values()) or row['prediction']['failure'] is not None
            correct+=sum(row['grades'][k]=='CORRECT' for k in set(checker.ITEMS)-{'scope','decision'})
        missed=sum(x.get('missed',0) for x in mutation_counts.values()); failures|=bool(missed)
        h=score['H4']; p.require(h['veto']==rec['H4_veto']==failures and h['world_contrast']==(0.0 if failures else correct/360) and h['snapshots']==40 and h['mutation_applicable']==len(panel) and h['mutation_missed']==missed and h['mutation_unexercised_cells']==4*len(exp.MUTATIONS)-len(panel) and h['mutation_not_applicable']==(None if any(row['certificate'] is None for row in rows) else 4*len(exp.MUTATIONS)-len(panel)),'H4 endpoint/veto mismatch')
        result.update(H4_snapshots=len(rows),mutations=len(panel))
    return result


def adaptive(root,t,context_hash,rec,initial_hash):
    tid=t['trajectory_id']; directory=root/'adaptive'/tid; result=read(directory,'trajectory.json'); p.require(result['trajectory_id']==tid and result['pattern']==t['pattern'] and result['initial_state_sha256']==initial_hash and digest(result)==rec['score_sha256'],'Trajectory score binding mismatch')
    previous=None; next_states=None; phase={k:{m:([],[]) for m in ad.METHODS} for k in ('pre_shift','post_shift')}; label_count=0; full_count=0; failed=0; fit_failed=0
    p.require(len(result['batches'])==len(t['batches'])==6,'Trajectory batch inventory mismatch')
    for batch,saved in zip(t['batches'],result['batches']):
        stem=f"batch-{batch['batch']:02d}"; c=read(directory,stem+'-predictions.json'); f=read(directory,stem+'-feedback.json'); tr=read(directory,stem+'-transition.json')
        p.require(tr==saved and c['trajectory_id']==tid and c['batch']==tr['batch']==batch['batch'] and c['plan_sha256']==context_hash and c['predict_tick']==tr['predict_tick']==batch['predict_tick'] and tr['release_tick']==batch['release_tick'] and tr['phase']==batch['phase'] and tr['level']==batch['level'] and batch['predict_tick']<batch['release_tick'],'Adaptive temporal binding mismatch')
        if next_states is None:
            p.require(set(c['states'])==set(ad.METHODS) and all(digest(s)==initial_hash for s in c['states'].values()),'Trajectory reset mismatch')
            previous=digest({'initial':c['states']['STATIC'],'trajectory_id':tid,'plan':context_hash})
        else: p.require(c['states']==next_states,'Adaptive state continuity mismatch')
        p.require(c['previous_sha256']==previous and tr['commit_sha256']==digest(c) and tr['feedback_sha256']==digest(f),'Adaptive commitment chain mismatch')
        roles={x['world_id']:x['role'] for x in batch['worlds']}; lookup={}; truth={}
        p.require(len(c['sources'])==len(roles)==3 and {x['world_id']:x['role'] for x in c['sources']}==roles,'Adaptive source inventory mismatch')
        for x in c['sources']:
            wid=x['world_id']; _,hi,labels=source(directory,wid,x['public_sha256'],x['restricted_sha256']); lookup.update(labels); truth.update({(wid,k[0]):z['truth'] for k,z in hi.items()})
        rows=c['rows']; idx=index(rows,('world_id','station_id','report_id')); p.require(set(idx)==set(lookup) and len(f)==len(rows),'Adaptive feedback denominator mismatch')
        indices=[]; ch=digest(c)
        for j,(row,feedback) in enumerate(zip(rows,f)):
            key=tuple(row[k] for k in ('world_id','station_id','report_id')); role=roles[key[0]]
            p.require(row['role']==role and feedback=={'feature_sha256':digest(row),'label':lookup[key],'role':role,'commit_sha256':ch,'release_tick':batch['release_tick']},'Adaptive feedback binding mismatch')
            if role=='TRAIN_FEEDBACK': indices.append(j)
        label_count+=len(f)
        expected_station={(wid,sid) for wid,sid in truth if roles[wid]=='TRAIN_FEEDBACK'}; frozen=index(c['shared_station_decisions'],('world_id','station_id')); p.require(set(frozen)==expected_station,'Frozen station denominator mismatch')
        for (wid,sid),x in frozen.items():
            pr=x['frozen_prediction']; p.require(pr['world_id']==wid and pr['station_id']==sid and pr['snapshot_sha256']==x['snapshot_sha256'] and digest(pr)==x['frozen_prediction_sha256'] and {k:pr[k] for k in x['decision']}==x['decision'] and pr['grid']['L0.70_M0.10']==x['robust'] and pr['failure']==x['failure'],'Frozen prediction payload mismatch'); failed+=int(x['failure'] is not None); full_count+=1
        y=[f[j]['label'] for j in indices]; p.require(set(c['predictions'])==set(ad.METHODS),'Adaptive policy inventory mismatch')
        for method in ad.METHODS:
            pp=c['predictions'][method]; p.require(len(pp)==len(rows),'Adaptive prediction denominator mismatch'); pp=[pp[j] for j in indices]; actual=tr['measured'][method]
            p.require(ad.metrics(y,pp)==actual,'Adaptive batch metrics mismatch')
            p.require(isclose(fsum((z['probability']-l)**2 for z,l in zip(pp,y))/len(y),actual['brier'],abs_tol=1e-12,rel_tol=0),'Independent Brier recomputation mismatch')
            yy,pr=phase[batch['phase']][method]; yy.extend(y); pr.extend(pp)
            action=tr['actions'][method]; p.require(action['before_sha256']==digest(c['states'][method]) and action['after_sha256']==digest(tr['next_states'][method]),'Adaptive state/action binding mismatch')
            if method=='STATIC' or batch['batch']==6: p.require(action['action']=='RETAIN' and c['states'][method]==tr['next_states'][method],'Static or terminal state changed')
            fit_failed+=int(action['reason']=='FIT_FAILED')
        next_states=tr['next_states']; previous=digest({k:v for k,v in tr.items() if k!='transition_sha256'}); p.require(tr['transition_sha256']==previous,'Transition digest mismatch')
    scores={k:{m:ad.metrics(*vals) for m,vals in methods.items()} for k,methods in phase.items()}
    p.require(scores==result['scores'] and all(isclose(x, scores['post_shift']['STATIC']['brier']-scores['post_shift'][m]['brier'],abs_tol=1e-12,rel_tol=0) for m,x in result['post_shift_brier_gain_vs_static'].items()),'Trajectory endpoint mismatch')
    p.require(failed==result['prediction_failures']==rec['prediction_failures'] and fit_failed==rec['fit_failures'],'Trajectory failure ledger mismatch')
    return {'adaptive_labels':label_count,'frozen_predictions':full_count,'adaptive_batches':6,'state_links':5}


def check(root,report):
    root=Path(root).absolute(); d=read(root,'design.json'); c=read(root,'execution-contract.json'); context=c['operator_context']
    p.require(digest(d)==report['design_sha256']==c['design_sha256']==context['design_sha256'] and digest(c)==report['execution_contract_sha256'],'Execution context binding mismatch')
    records=report['records']; expected=[(x['world_id'],'FIXED',x) for x in d['worlds']]+[(x['trajectory_id'],'ADAPTIVE',x) for x in d['trajectories']]
    p.require([(r['unit_id'],r['kind']) for r in records]==[(uid,k) for uid,k,_ in expected],'Unit ledger order or completeness mismatch')
    totals=Counter()
    for rec,(uid,kind,unit) in zip(records,expected):
        p.require(read(root,'ledger/'+uid+'-started.json')=={'unit_id':uid,'kind':kind,'status':'STARTED'} and read(root,'ledger/'+uid+'-completed.json')==rec,'Unit ledger artifact mismatch')
        p.require(rec['status']==('COMPLETED_WITH_RECORDED_FAILURES' if rec['prediction_failures'] or rec['fit_failures'] or rec['H4_veto'] else 'COMPLETED'),'Failure status mismatch')
        totals.update(fixed(root,unit,digest(context),rec) if kind=='FIXED' else adaptive(root,unit,digest({**context,'policy':context['adaptive_policy']}),rec,c['initial_state_sha256']))
    p.require(dict(Counter(x['status'] for x in records))==report['status_counts'],'Execution status counts mismatch')
    return dict(totals)
