"""Trusted prequential operator, with file commitments before each feedback release.

The learner receives only the current public vectors and released binary labels.
Allocation and restricted integrity checks belong to the operator, not learners.
All artifacts are engineering-only; no EVALUATION or ROBUSTNESS access.
"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import os
import tempfile
from . import adaptive_models as m, risk_models as r, risk_training as rt
from . import consensus_training as ct, consensus_models as cm
from . import protocol as p
from .artifacts import (canonical_bytes, digest, sha, parse, safe_file, fresh_bundle,
                        hash_value, predictor_values, identity, minute)
from .features import _world, extract_context, producer as feature_producer
from hci_dec.consensus.contracts import build_consensus_context
from hci_dec.simulation.event_emulator import replay
from hci_dec.simulation.config import ScenarioConfig
from hci_dec.simulation.stores import verify_run

SCOPE='ENGINEERING_PREQUENTIAL_NOT_H5_EVALUATION'
ROLES=p.OPEN_PARTITIONS


def producer():
    root=Path(__file__).resolve().parent
    return {'version':m.VERSION,'source_sha256':{n:sha((root/n).read_text(encoding='utf-8').encode()) for n in ('adaptive_models.py','adaptive_training.py')},
            'feature_producer':feature_producer(), 'risk_producer':rt.producer(), 'consensus_producer':ct.producer()}


def schedule(initial, stream):
    p.require(initial['protocol']['purpose']==stream['protocol']['purpose']=='ENGINEERING','Engineering designs only')
    for key in ('seed','world_id'):
        p.require(not ({a[key] for a in initial['allocation']} & {a[key] for a in stream['allocation']}),'Initial/stream allocation overlap')
    # Same data-generating factors and cutoffs; only seed, study name and replication may differ.
    for k in ('base_config','core_regimes','robustness_regimes','fixed_cutoff','sequential_cutoffs'):
        p.require(initial['protocol'][k]==stream['protocol'][k],'Stream protocol factor/cutoff mismatch')
    counts=[stream['protocol']['replicates'][role] for role in ROLES]
    p.require(len(set(counts))==1 and 2<=counts[0]<=m.POLICY['max_batches']//2,'Stream needs matched replication counts, 2 to 8 per phase')
    cutoff=stream['protocol']['fixed_cutoff']
    # Distinct global stream ticks, not local world visibility minutes.
    batches=[]
    for phase in ('pre_shift','post_shift'):
        for rep in range(1,counts[0]+1):
            worlds={a['partition']:a for a in stream['allocation'] if a['regime_id']=='S7' and a['phase_id']==phase and a['replicate']==rep and a['partition'] in ROLES}
            p.require(set(worlds)==set(ROLES),'Incomplete stream allocation')
            tick=cutoff+100+2*len(batches)
            batches.append({'batch':len(batches)+1,'phase':phase,'predict_tick':tick,'release_tick':tick+1,'worlds':worlds})
    return batches


def _load_initial(design,h,train,th,calibration,ch,selection,sh,calibrated,mh,consensus,coh,first_tick):
    s=rt._read(selection,'RISK_SELECTION',sh); c=rt._read(calibrated,'RISK_CALIBRATION',mh)
    p.require(s['design_sha256']==c['design_sha256']==h and c['selection_sha256']==sh and c['strongest_individual']==s['strongest_individual'],'Initial risk artifact binding mismatch')
    p.require(s['as_of_minute']<=c['as_of_minute']<first_tick,'Initial model not available before stream')
    t=rt.population(design,h,'TRAIN',train,th,s['as_of_minute'])
    k=rt.population(design,h,'CALIBRATION',calibration,ch,c['as_of_minute'])
    p.require(t['source']==s['sources']['TRAIN'] and k['source']==c['source'],'Initial dataset does not bind to fitted artifacts')
    fitted=s['models']['HCI-DEC']['fitted_model']; mapping=c['mappings']['HCI-DEC']['mapping']
    # Verify the selected coefficients and mapping (not rerun DEVELOPMENT search).
    pre=r.fit_preprocessor(t['vectors'],'HCI-DEC')
    p.require(r.fit_candidate(t['vectors'],t['labels'],'HCI-DEC',fitted['ridge'],fitted['positive_weight'],pre)==fitted,'Initial selected fit replay mismatch')
    p.require(r.fit_calibrator(r.scores('HCI-DEC',k['vectors'],fitted),k['labels'])==mapping,'Initial calibration replay mismatch')
    point=s['models']['HCI-DEC']['operating_point']['threshold']
    p.require(point is None or mapping['slope']>0,'Initial calibrated alert threshold requires positive slope')
    threshold=None if point is None else r.calibrated_probability(point,mapping)
    co=ct.check_model(design,h,consensus,coh,first_tick-1)
    return m.state(fitted,mapping,threshold), (t['vectors'],t['labels']), (k['vectors'],k['labels']), co


def _partition_index(stream,role,run,expected):
    """Verify public allocation/index only; no restricted reads here."""
    hash_value(expected,'stream partition'); root=Path(run).absolute()
    raw=safe_file(root,'plan_manifest.json').read_bytes()
    p.require(sha(raw)==expected,'Stream partition manifest digest mismatch')
    index=parse(raw); protocol=stream['protocol']
    p.require(safe_file(root,'plan.yaml').read_bytes()==canonical_bytes(p._plan(protocol,role)) and safe_file(root,'base_config.yaml').read_bytes()==canonical_bytes(protocol['base_config']),'Stream partition plan differs from lock')
    expected_rows=[a for a in stream['allocation'] if a['partition']==role]
    p.require(len(index['worlds'])==len(expected_rows),'Stream partition world count mismatch')
    result={}
    for a,b in zip(expected_rows,index['worlds']):
        rel=a['relative_path'].split('/',1)[1]
        p.require(b['relative_path']==rel and all(a[k]==b[k] for k in ('regime_id','phase_id','replicate','seed')),'Stream world allocation mismatch')
        hash_value(b['run_manifest_sha256'],'stream world manifest')
        result[a['world_id']]=b['run_manifest_sha256']
    return result


def _public(stream_hash, allocation, run, expected_world, cutoff):
    root=Path(run).absolute(); rel=allocation['relative_path'].split('/',1)[1]
    raw=safe_file(root,f'{rel}/run_manifest.json').read_bytes()
    p.require(sha(raw)==expected_world,'World manifest digest mismatch')
    manifest=parse(raw)
    p.require(manifest['scenario_id']==allocation['world_id'] and manifest['seed']==allocation['seed'],'Stream world identity mismatch')
    config=safe_file(root,f'{rel}/scenario.yaml')
    p.require(sha(config.read_bytes())==manifest['sha256']['scenario.yaml'] and digest(ScenarioConfig.load(config).raw)==allocation['config_sha256'],'Stream world configuration mismatch')
    p.require(set(manifest['sha256'])=={'scenario.yaml','public/contest.json','public/stations.json','public/events.jsonl','restricted/ground_truth.json','restricted/hidden_labels.json'},'Unexpected stream artifact inventory')
    contest,stations,events,hashes=_world(root,rel,allocation['station_count'])
    p.require(all(h==manifest['sha256']['public/'+n] for n,h in hashes.items()),'Stream public digest mismatch')
    contexts=[]; rows=[]
    for station in stations:
        ctx=build_consensus_context(public_contest=contest,public_station=station,observable_snapshot=replay(events[station['station_id']],station['station_id'],cutoff))
        contexts.append(ctx)
        rows.extend({'design_sha256':stream_hash,'world_id':allocation['world_id'],'partition':allocation['partition'],**f} for f in extract_context(ctx))
    return sorted(rows,key=identity),contexts,hashes


def _commit(path,value):
    raw=canonical_bytes(value)
    with path.open('xb') as f:
        f.write(raw); f.flush(); os.fsync(f.fileno())
    return sha(raw)


def _release(path,commit,features,batch,runs,index,as_of):
    """Operator-only release after persisted predictions, one batch, exact rows."""
    p.require(__debug__,'Operator verification requires assertions enabled')
    minute(as_of,'stream release tick')
    p.require(batch['predict_tick']<batch['release_tick']==as_of,'Feedback not authorized at this tick')
    raw=path.read_bytes()
    p.require(sha(raw)==commit,'Prediction commitment mismatch')
    value=parse(raw)
    p.require(sha(path.with_name(path.name.replace('-predictions.json','-features.json')).read_bytes())==digest(features),'Persisted feature commitment mismatch')
    p.require(value['batch']==batch['batch'] and value['predict_tick']==batch['predict_tick'] and value['feature_commit_sha256']==digest(features),'Prediction population mismatch')
    p.require([x['feature_sha256'] for x in value['predictions']]==[digest(f) for f in features] and all(set(x['methods'])==set(m.METHODS) for x in value['predictions']),'Incomplete committed predictions')
    labels={}
    for role,a in batch['worlds'].items():
        root=Path(runs[role]).absolute(); rel=a['relative_path'].split('/',1)[1]
        raw=safe_file(root,f'{rel}/run_manifest.json').read_bytes()
        p.require(sha(raw)==index[role][a['world_id']],'World manifest changed before release')
        manifest=parse(raw)
        # Verify only this world, after its prediction commit. Integrity verifier
        # reads truth as well, but only binary labels leave this authority.
        for name in manifest['sha256']:
            safe_file(root,f'{rel}/{name}')
        p.require(verify_run(root/rel)['result']=='PASS','World integrity check failed')
        data=safe_file(root,f'{rel}/restricted/hidden_labels.json').read_bytes()
        p.require(sha(data)==manifest['sha256']['restricted/hidden_labels.json'],'Label digest mismatch')
        source=parse(data); idx={x['report_id']:x for x in source}
        p.require(len(idx)==len(source),'Duplicate hidden report ID')
        for f in features:
            if f['partition']!=role: continue
            x=idx.get(f['report_id'])
            p.require(f['world_id']==a['world_id'] and x is not None and x['station_id']==f['station_id'] and type(x['is_manipulated']) is bool,'Missing or mismatched hidden label')
            labels[identity(f)]={k:f[k] for k in ('design_sha256','world_id','report_id','partition')}|{'feature_sha256':digest(f),'prediction_commit_sha256':commit,'release_tick':as_of,'label':int(x['is_manipulated'])}
    return [labels[identity(f)] for f in features]


def _execute(stage,design,h,stream_path,stream_hash,train,th,calibration,ch,selection,sh,calibrated,mh,consensus,coh,runs,hashes):
    initial_design=p.load_frozen(design,h); stream=p.load_frozen(stream_path,stream_hash)
    batches=schedule(initial_design,stream); cutoff=stream['protocol']['fixed_cutoff']
    p.require(set(runs)==set(hashes)==set(ROLES),'Missing or unauthorized stream role')
    initial,t,k,co=_load_initial(design,h,train,th,calibration,ch,selection,sh,calibrated,mh,consensus,coh,batches[0]['predict_tick'])
    index={role:_partition_index(stream,role,runs[role],hashes[role]) for role in ROLES}
    states={name:deepcopy(initial) for name in m.METHODS}; history=[]; fits=dict.fromkeys(m.METHODS,0)
    updates=dict.fromkeys(m.METHODS,0); rollbacks=0; ref=None; ref_loss=None
    scores={phase:{name:([],[]) for name in m.METHODS} for phase in ('pre_shift','post_shift')}
    previous=digest({'initial':initial,'selection_sha256':sh,'calibration_sha256':mh,'consensus_sha256':coh,'stream_design_sha256':stream_hash,'policy':m.POLICY})
    start=previous; status=Counter(); public_sources=[]
    for i,batch in enumerate(batches):
        stem=f'batch-{batch["batch"]:04d}'; features=[]; stations=[]
        for role in ROLES:
            a=batch['worlds'][role]
            rows,contexts,source=_public(stream_hash,a,runs[role],index[role][a['world_id']],cutoff)
            features.extend(rows); public_sources.append({'world_id':a['world_id'],'partition':role,'public_sha256':source})
            if role=='TRAIN':
                for ctx in contexts:
                    prediction=cm.predict_context(ctx,co['selected_grid_point'])
                    cert=prediction['explanation_certificate']; decision=cert['consensus']
                    st=decision['decision_status']; status[st]+=1
                    stations.append({'world_id':a['world_id'],'station_id':ctx.station_id,'snapshot_sha256':cert['snapshot_sha256'],'decision_sha256':digest(decision),'certificate_sha256':cert['certificate_sha256'],'status':st})
        features.sort(key=identity)
        feature_hash=_commit(stage/f'{stem}-features.json',features)
        vectors=[predictor_values(f) for f in features]
        results={name:m.predict(s,vectors) for name,s in states.items()}
        predictions={'batch':batch['batch'],'predict_tick':batch['predict_tick'],'phase':batch['phase'],'previous_sha256':previous,'feature_commit_sha256':feature_hash,
                     'states':deepcopy(states),'consensus_artifact_sha256':coh,'shared_station_decisions':stations,
                     'predictions':[{'feature_sha256':digest(f),'methods':{name:results[name][j] for name in m.METHODS}} for j,f in enumerate(features)]}
        commit=_commit(stage/f'{stem}-predictions.json',predictions)
        releases=_release(stage/f'{stem}-predictions.json',commit,features,batch,runs,index,batch['release_tick'])
        release_hash=_commit(stage/f'{stem}-feedback.json',releases)
        pairs=m.feedback_pairs(features,releases,commit,batch['release_tick'])
        x,y=pairs['TRAIN']; train_indices=[j for j,f in enumerate(features) if f['partition']=='TRAIN']
        measured={name:m.metrics(y,[results[name][j] for j in train_indices]) for name in m.METHODS}
        for name in m.METHODS:
            ys,ps=scores[batch['phase']][name]; ys.extend(y); ps.extend(results[name][j] for j in train_indices)
        recent=m.feature_summary(x)
        if ref is None: ref=recent; ref_loss=measured['GUARDED']['brier']
        monitor=m.drift(ref,recent,ref_loss,measured['GUARDED']['brier'])
        t[0].extend(x); t[1].extend(y); k[0].extend(pairs['CALIBRATION'][0]); k[1].extend(pairs['CALIBRATION'][1])
        actions={name:{'action':'RETAIN','reason':'STATIC_POLICY' if name=='STATIC' else 'NO_TRIGGER','before_sha256':digest(states[name])} for name in m.METHODS}
        terminal=i==len(batches)-1
        if terminal:
            for name in ('SCHEDULED','GUARDED'): actions[name]['reason']='FINAL_BATCH_NO_FUTURE_PREDICTION'
        else:
            # Both methods have the same one-fit budget per tick. A candidate is
            # deterministic given the common released history; do not reuse a
            # fit to hide per-policy resource accounting.
            for name in ('SCHEDULED','GUARDED'):
                incumbent=states[name]; action=actions[name]
                if name=='GUARDED' and incumbent['revision']>0:
                    restored, outcome, rollback=m.guarded_transition(incumbent,initial,pairs['DEVELOPMENT'],rollback=True)
                    action['rollback_check']=rollback
                    if outcome=='ROLLBACK':
                        states[name]=restored; updates[name]+=1; rollbacks+=1
                        action.update(action='ROLLBACK',reason='FRESH_GUARD_PREFERS_INITIAL_ANCHOR')
                        continue
                if name=='GUARDED' and not monitor['triggered']: continue
                fits[name]+=1
                try:
                    candidate=m.candidate(initial,t,k)
                except (ValueError,ArithmeticError) as exc:
                    action.update(action='REJECT',reason='FIT_FAILED',failure=str(exc)); continue
                action['candidate']=candidate
                if name=='GUARDED':
                    approved,outcome,check=m.guarded_transition(incumbent,candidate,pairs['DEVELOPMENT']); action['qualification']=check
                    if outcome!='COMMIT':
                        action.update(action='REJECT',reason='GUARD_CONSTRAINT_FAILED_OR_NO_CHANGE'); continue
                    states[name]=approved
                else:
                    states[name]=m.next_revision(incumbent,candidate)
                updates[name]+=1
                action.update(action='COMMIT',reason='SCHEDULED_UPDATE' if name=='SCHEDULED' else 'QUALIFIED_BY_ENGINEERING_GUARDS')
        for name in m.METHODS: actions[name]['after_sha256']=digest(states[name])
        record={'batch':batch['batch'],'phase':batch['phase'],'predict_tick':batch['predict_tick'],'release_tick':batch['release_tick'],'previous_sha256':previous,
                'feature_commit_sha256':feature_hash,'prediction_commit_sha256':commit,'feedback_sha256':release_hash,'monitor':monitor,
                'metrics':measured,'feedback_counts':{role:{'rows':len(ys),'positive':sum(ys)} for role,(_,ys) in pairs.items()},
                'fit_rows':len(t[1]),'calibration_rows':len(k[1]),'fit_population_sha256':digest(t),'calibration_population_sha256':digest(k),'guard_population_sha256':digest(pairs['DEVELOPMENT']),'actions':actions,'next_states':deepcopy(states),
                'protected_consensus_sha256':coh,'scientific_qualification':False}
        previous=_commit(stage/f'{stem}-update.json',record)
        history.append({'batch':batch['batch'],'phase':batch['phase'],'update_sha256':previous,'monitor':monitor,'metrics':measured,'feedback_counts':record['feedback_counts'],
                        'actions':{name:actions[name]['action'] for name in m.METHODS}})
    aggregates={phase:{name:m.metrics(*v) for name,v in branch.items()} for phase,branch in scores.items()}
    post=aggregates['post_shift']
    summary={'result':'PASS','scope':SCOPE,'scientific_qualification':False,'initial_design_sha256':h,'stream_design_sha256':stream_hash,
             'initial_selection_sha256':sh,'initial_calibration_sha256':mh,'consensus_sha256':coh,'initial_state_sha256':digest(initial),
             'start_sha256':start,'head_sha256':previous,'batch_count':len(batches),'fit_attempts':fits,'revision_counts':updates,'rollback_count':rollbacks,
             'shared_consensus_status_counts':dict(sorted(status.items())),'phase_metrics':aggregates,
             'post_shift_static_minus_guarded_brier':r.rounded(post['STATIC']['brier']-post['GUARDED']['brier']),
             'post_shift_static_minus_scheduled_brier':r.rounded(post['STATIC']['brier']-post['SCHEDULED']['brier']),
             'batches':history,'final_states_sha256':{name:digest(s) for name,s in states.items()}}
    _commit(stage/'summary.json',summary)
    manifest={'kind':'ADAPTIVE_ENGINEERING_RUN','scope':SCOPE,'producer':producer(),'policy':m.POLICY,'initial_design_sha256':h,'stream_design_sha256':stream_hash,
              'initial_artifacts':{'TRAIN':th,'CALIBRATION':ch,'selection':sh,'calibration':mh,'consensus':coh},'stream_partitions':hashes,'public_sources':public_sources,
              'files_sha256':{f.name:sha(f.read_bytes()) for f in sorted(stage.iterdir())},'scientific_qualification':False}
    _commit(stage/'manifest.json',manifest)
    return summary|{'manifest_sha256':digest(manifest)}


def run(*args,out):
    # Positional contract is internal to the CLI; prevent output/input overlap.
    inputs=[args[i] for i in (0,2,4,6,8,10,12)]+list(args[14].values())
    with fresh_bundle(out,inputs) as stage:
        return _execute(stage,*args)


def verify(*args,run_dir,expected):
    hash_value(expected,'adaptive manifest')
    root=Path(run_dir).absolute(); raw=safe_file(root,'manifest.json').read_bytes(); manifest=parse(raw)
    p.require(sha(raw)==expected and raw==canonical_bytes(manifest),'Adaptive manifest digest mismatch')
    files=manifest['files_sha256']
    p.require(set(f.name for f in root.iterdir())==set(files)|{'manifest.json'},'Unexpected adaptive inventory')
    for name,h in files.items():
        p.require(Path(name).name==name and sha(safe_file(root,name).read_bytes())==h,'Adaptive file digest mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp)
        result=_execute(stage,*args)
        p.require({f.name for f in stage.iterdir()}=={f.name for f in root.iterdir()} and all(f.read_bytes()==safe_file(root,f.name).read_bytes() for f in stage.iterdir()),'Adaptive deterministic replay mismatch')
    return result|{'verification_status':'ADAPTIVE_PREQUENTIAL_REPLAY_MATCH','external_manifest_checked':True}
