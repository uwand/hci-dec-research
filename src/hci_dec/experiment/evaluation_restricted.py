"""Restricted engineering evaluator. Read truth only after durable public replay.

Never grants held-out access. No fitting, threshold selection or model mutation.
"""
from collections import defaultdict,Counter
from dataclasses import asdict
import tempfile
from pathlib import Path
from math import fsum
from . import evaluation_public as pub, evaluation_metrics as em, risk_training as rt, risk_models as r
from . import adaptive_training as at, adaptive_models as am
from .protocol import require, verify_partition, load_frozen
from .artifacts import canonical_bytes,digest,sha,parse,safe_file,fresh_bundle,hash_value,predictor_values,identity


def restricted_population(args,header,rows,expected_partition,release):
    design,h,partition,run,*_=args
    lock=pub.engineering_design(design,h,partition)
    require(type(release) is int and release>max(x['cutoff_minute'] for x in rows) and release>=header['as_of_minute'],'Truth release must follow committed observation cutoff and model authorization')
    hash_value(expected_partition,'partition')
    verify_partition(design,h,partition,run,expected_manifest=expected_partition)
    # Verify the entire public inventory again after the operator integrity check.
    contexts={}; sources={}
    for a,c,hashes in pub.context_rows(lock,run,header['mode']):
        key=(a['world_id'],c.station_id,c.cutoff_minute); require(key not in contexts,'Duplicate public snapshot'); contexts[key]=c; sources[a['world_id']]=hashes
    require(sources==header['public_sources'] and set(contexts)=={(x['world_id'],x['station_id'],x['cutoff_minute']) for x in rows},'Public population changed before scoring')
    truth={}; labels={}; root=Path(run).absolute()
    for a in lock['allocation']:
        if a['partition']!=partition: continue
        w=a['world_id']; rel=a['relative_path'].split('/',1)[1]
        for t in parse(safe_file(root,f'{rel}/restricted/ground_truth.json').read_bytes()):
            key=(w,t['station_id']); require(key not in truth,'Duplicate truth identity'); truth[key]=t
        for l in parse(safe_file(root,f'{rel}/restricted/hidden_labels.json').read_bytes()):
            key=(w,l['report_id']); require(key not in labels and type(l['is_manipulated']) is bool,'Invalid hidden label identity'); labels[key]=l
    require(set(truth)=={(w,s) for w,s,_ in contexts},'Truth population mismatch')
    result=[]
    for x in rows:
        w=x['world_id']; st=x['station_id']; c=contexts[w,st,x['cutoff_minute']]; t=truth[w,st]
        require(x['snapshot_sha256']==digest(asdict(c)),'Snapshot changed after replay')
        require(t['contest_id']==c.contest_id and t['registered_voters']==c.registered_voters and pub.feasible(c,t['candidate_votes']),'Truth scope or feasibility mismatch')
        report_labels=[]; seen=set()
        for z in x['reports']:
            f=z['features']; key=(w,f['report_id']); l=labels.get(key)
            require(key not in seen and l is not None and l['station_id']==st,'Hidden report join mismatch'); seen.add(key)
            report_labels.append(int(l['is_manipulated']))
        cert=x['certificate']; full=minimal=None
        if cert is not None:
            # Exact public replay was independently performed BEFORE restricted reads.
            # Additional independent structural checks are not a second likelihood engine.
            full=pub.checklist(c,cert,cert); minimal=pub.checklist(c,x['minimal_explanation'],cert)
        result.append({'world_id':w,'regime':x['regime'],'phase':x['phase'],'station_id':st,'cutoff_minute':x['cutoff_minute'],
                       'truth':t['candidate_votes'],'report_labels':report_labels,'full_checks':full,'minimal_checks':minimal})
    return result


def explanation_metrics(values):
    counts=Counter(); cases=len(values)
    for value in values:
        if value is None: counts['UNAVAILABLE']+=len(pub.CHECKLIST)
        else:
            require(set(value)==set(pub.CHECKLIST),'Checklist inventory mismatch'); counts.update(value.values())
    required=cases*len(pub.CHECKLIST)
    return {'cases':cases,'required_elements':required,'correct':counts['CORRECT'],'missing':counts['MISSING'],'incorrect':counts['INCORRECT'],'unavailable':counts['UNAVAILABLE'],
            'verified_completeness':em.ratio(counts['CORRECT'],required),'faithfulness_error_fraction':em.ratio(counts['INCORRECT'],required)}


def evaluate_group(items,selection,strongest):
    labels=[]; preds=defaultdict(list)
    for x,t in items:
        labels.extend(t['report_labels'])
        for report in x['reports']:
            for m,v in report['predictions'].items(): preds[m].append(v)
    risk={m:em.report_metrics(labels,preds[m],selection['models'][m]['operating_point']) for m in r.METHODS}
    decision={m:em.station_metrics([(x['decisions'][m],t['truth']) for x,t in items]) for m in items[0][0]['decisions']}
    h3={m:em.matched_contrast(decision['HCI-DEC'],v) for m,v in decision.items() if m=='FORCED' or m.startswith('SELECTIVE_')}
    full=explanation_metrics([t['full_checks'] for _,t in items]); minimal=explanation_metrics([t['minimal_checks'] for _,t in items])
    return {'risk':risk,'station':decision,'h3_matched':h3,'explanations':{'full':full,'minimal':minimal},
            'contrasts':{'H1':em.difference(risk['HCI-DEC']['pr_auc_ap'],risk[strongest]['pr_auc_ap']),
                         'H2':em.difference(decision['B1']['wrong_validation_incidence'],decision['HCI-DEC']['wrong_validation_incidence']) if not decision['B1']['failure_counts'] and not decision['HCI-DEC']['failure_counts'] else None,
                         'H3':h3[pub.POLICY['primary_h3_comparator']]['difference'],
                         'H4':em.difference(full['verified_completeness'],minimal['verified_completeness']) if not full['unavailable'] else None}}


def trajectory(items):
    """Discrete observation-grid durations, not continuously observed decisions."""
    stations=defaultdict(list)
    for x,t in items: stations[x['world_id'],x['station_id']].append((x,t))
    result={}
    for m in items[0][0]['decisions']:
        first=[]; wrong_minutes=0; reversals=0; no_correct=0; failed_intervals=0
        for series in stations.values():
            series.sort(key=lambda z:z[0]['cutoff_minute']); found=None
            for i,(x,t) in enumerate(series):
                d=x['decisions'][m]; good=d['failure'] is None and d['status']=='VALIDATED' and d['vector']==t['truth']
                if good and found is None: found=x['cutoff_minute']
                if i+1<len(series):
                    nxt=series[i+1][0]; nd=nxt['decisions'][m]; duration=nxt['cutoff_minute']-x['cutoff_minute']
                    if d['failure'] is not None: failed_intervals+=1
                    elif d['status']=='VALIDATED' and not good: wrong_minutes+=duration
                    if d['failure'] is None and d['status']=='VALIDATED' and nd['failure'] is None and (nd['status']!='VALIDATED' or nd['vector']!=d['vector']): reversals+=1
            if found is None: no_correct+=1
            else: first.append(found)
        result[m]={'stations':len(stations),'first_correct_validation_cutoffs':first,'never_correct_on_grid':no_correct,'incorrect_validation_grid_minutes':wrong_minutes,'validation_reversals':reversals,'failed_intervals':failed_intervals}
    return result


def score(*args,commit,expected_commit,expected_partition,release,out):
    # Two separate CLI actions: a durable prediction bundle must preexist.
    pub.engineering_design(args[0],args[1],args[2])
    require(type(release) is int and release>load_frozen(args[0],args[1])['protocol']['fixed_cutoff'],'Truth release must follow committed observation cutoff')
    header,rows=pub.verify_commit(*args,path=commit,expected=expected_commit)
    with fresh_bundle(out,(args[0],args[3],args[4],args[6],args[8],commit)) as stage:
        scored=restricted_population(args,header,rows,expected_partition,release)
        s=rt._read(args[4],'RISK_SELECTION',args[5]); strongest=header['strongest_individual']; groups=defaultdict(list); regimes=defaultdict(list)
        for x,t in zip(rows,scored):
            groups[x['world_id'],x['cutoff_minute']].append((x,t)); regimes[x['regime'],x['cutoff_minute']].append((x,t))
        worlds=[{'world_id':w,'regime':items[0][0]['regime'],'cutoff_minute':cutoff,**evaluate_group(items,s,strongest)} for (w,cutoff),items in sorted(groups.items())]
        regime_metrics=[{'regime':g,'cutoff_minute':cutoff,**evaluate_group(items,s,strongest)} for (g,cutoff),items in sorted(regimes.items())]
        lock=load_frozen(args[0],args[1]); fixed=lock['protocol']['fixed_cutoff']; endpoints={}
        for hypothesis in ('H1','H2','H3','H4'):
            relevant=pub.POLICY['fixed_endpoints'][hypothesis]
            pairs=[{'world_id':w['world_id'],'regime':w['regime'],'difference':w['contrasts'][hypothesis]} for w in worlds if w['cutoff_minute']==fixed and w['regime'] in relevant]
            endpoints[hypothesis]=em.paired_summary(pairs,relevant)|{'pairs':pairs}
        # Retain all observations in a separate pooled-by-regime AP diagnostic.
        # It is a different estimand, never a silent replacement of world AP.
        pooled={v['regime']:v['contrasts']['H1'] for v in regime_metrics if v['cutoff_minute']==fixed and v['regime'] in ('S1','S2')}
        endpoints['H1']['pooled_regime_ap_differences']=pooled
        endpoints['H1']['equal_regime_pooled_ap_difference']=r.rounded(fsum(pooled.values())/2) if set(pooled)=={'S1','S2'} and all(v is not None for v in pooled.values()) else None
        summary={'result':'PASS','version':pub.VERSION,'kind':'RESTRICTED_EVALUATION_SUMMARY','scope':pub.SCOPE,'scientific_qualification':False,'design_sha256':args[1],'partition':args[2],'mode':header['mode'],'snapshot_count':len(rows),'report_observations':sum(len(x['reports']) for x in rows),'strongest_individual':strongest,
                 'endpoints':endpoints,'regime_metrics':regime_metrics,'world_metrics':worlds,'sequential_diagnostics':trajectory(list(zip(rows,scored))) if header['mode']=='sequential' else None,
                 'h5_status':'SEPARATE_ADAPTIVE_AUDIT_REQUIRED','multiplicity_status':'NOT_APPLIED_NO_QUALIFIED_PVALUES','failure_policy':'ALL_CASE_DENOMINATORS; PRIMARY_PAIRED_CONTRAST_UNDEFINED_ON_MISSING_REQUIRED_METRIC'}
        from .adaptive_training import _commit
        scored_hash=_commit(stage/'scored.json',scored); summary_hash=_commit(stage/'summary.json',summary)
        manifest={'kind':'RESTRICTED_ENGINEERING_SCORE','version':pub.VERSION,'scope':pub.SCOPE,'policy':pub.POLICY,'design_sha256':args[1],'public_manifest_sha256':expected_commit,'partition_manifest_sha256':expected_partition,'release_minute':release,'files_sha256':{'scored.json':scored_hash,'summary.json':summary_hash},'scientific_qualification':False}
        mh=_commit(stage/'manifest.json',manifest)
    return {'result':'PASS','scope':pub.SCOPE,'manifest_sha256':mh,'summary_sha256':summary_hash,'snapshot_count':len(rows),'report_observations':summary['report_observations'],'endpoints':{k:{a:b for a,b in v.items() if a!='pairs'} for k,v in endpoints.items()},'scientific_qualification':False}


def adaptive_audit(design,h,stream,sh,run,expected,selection_hash,calibration_hash,consensus_hash):
    """Re-score authorized Step 4.5 commits. Not a new independent H5 experiment.

    External digest must come from the independently verified run; this checks
    data/feedback/state bindings and predictions, not a second model-fit replay.
    """
    initial=pub.engineering_design(design,h,'DEVELOPMENT'); stream_lock=load_frozen(stream,sh); schedule=at.schedule(initial,stream_lock)
    hash_value(expected,'adaptive manifest'); root=Path(run).absolute(); raw=safe_file(root,'manifest.json').read_bytes(); manifest=parse(raw)
    require(sha(raw)==expected and raw==canonical_bytes(manifest),'Adaptive manifest digest mismatch')
    require(manifest['kind']=='ADAPTIVE_ENGINEERING_RUN' and manifest['producer']==at.producer() and manifest['policy']==am.POLICY and manifest['scientific_qualification'] is False,'Invalid adaptive source contract')
    require(manifest['initial_design_sha256']==h and manifest['stream_design_sha256']==sh,'Adaptive design binding mismatch')
    require(all(manifest['initial_artifacts'][k]==v for k,v in {'selection':selection_hash,'calibration':calibration_hash,'consensus':consensus_hash}.items()),'Adaptive model binding mismatch')
    names={'summary.json'}|{f'batch-{b["batch"]:04d}-{kind}.json' for b in schedule for kind in ('features','predictions','feedback','update')}
    require(set(manifest['files_sha256'])==names and {p.name for p in root.iterdir()}==names|{'manifest.json'},'Adaptive inventory mismatch')
    files={}
    for name in names:
        data=safe_file(root,name).read_bytes(); value=parse(data)
        require(sha(data)==manifest['files_sha256'][name] and data==canonical_bytes(value),'Adaptive file digest mismatch'); files[name]=value
    history=files['summary.json']; previous=history['start_sha256']; prior_states=None; initial_state=None; worlds=[]; phase_scores=defaultdict(lambda:defaultdict(lambda:([],[]))); seen=set()
    for b in schedule:
        stem=f'batch-{b["batch"]:04d}'; f,p,l,u=(files[f'{stem}-{kind}.json'] for kind in ('features','predictions','feedback','update'))
        pc=digest(p); require(p['batch']==u['batch']==b['batch'] and p['phase']==u['phase']==b['phase'] and p['predict_tick']==u['predict_tick']==b['predict_tick'] and u['release_tick']==b['release_tick'],'Adaptive schedule mismatch')
        require(p['previous_sha256']==u['previous_sha256']==previous and p['feature_commit_sha256']==u['feature_commit_sha256']==digest(f) and u['prediction_commit_sha256']==pc and u['feedback_sha256']==digest(l),'Adaptive history binding mismatch')
        require(p['consensus_artifact_sha256']==u['protected_consensus_sha256']==consensus_hash,'Adaptive consensus binding mismatch')
        states=p['states']; require(set(states)==set(am.METHODS),'Adaptive policy inventory mismatch')
        if prior_states is None:
            initial_state=states['STATIC']; require(all(v==initial_state for v in states.values()) and digest(initial_state)==history['initial_state_sha256'],'Unequal initial adaptive states')
            require(previous==digest({'initial':initial_state,'selection_sha256':selection_hash,'calibration_sha256':calibration_hash,'consensus_sha256':consensus_hash,'stream_design_sha256':sh,'policy':am.POLICY}),'Adaptive start mismatch')
        else: require(states==prior_states,'Adaptive state transition mismatch')
        require(states['STATIC']==initial_state and u['next_states']['STATIC']==initial_state,'Static state mutated')
        require(len(p['predictions'])==len(f),'Incomplete adaptive predictions')
        for feature in f:
            require(feature['design_sha256']==sh and feature['world_id']==b['worlds'][feature['partition']]['world_id'] and feature['cutoff_minute']==stream_lock['protocol']['fixed_cutoff'] and identity(feature) not in seen,'Adaptive feature population mismatch'); seen.add(identity(feature))
        pairs=am.feedback_pairs(f,l,pc,b['release_tick']); vectors=[predictor_values(x) for x in f]
        predictions={m:am.predict(states[m],vectors) for m in am.METHODS}
        require(p['predictions']==[{'feature_sha256':digest(x),'methods':{m:predictions[m][i] for m in am.METHODS}} for i,x in enumerate(f)],'Adaptive prediction replay mismatch')
        idx=[i for i,x in enumerate(f) if x['partition']=='TRAIN']; y=pairs['TRAIN'][1]; metrics={}
        for m in am.METHODS:
            pred=[predictions[m][i] for i in idx]; metrics[m]=am.metrics(y,pred); ys,ps=phase_scores[b['phase']][m]; ys.extend(y); ps.extend(pred)
            require(u['actions'][m]['before_sha256']==digest(states[m]) and u['actions'][m]['after_sha256']==digest(u['next_states'][m]),'Adaptive revision digest mismatch')
        require(metrics==u['metrics'],'Adaptive metric replay mismatch')
        worlds.append({'world_id':b['worlds']['TRAIN']['world_id'],'phase':b['phase'],'batch':b['batch'],'metrics':metrics,'difference':em.difference(metrics['STATIC']['brier'],metrics['GUARDED']['brier'])})
        previous=digest(u); prior_states=u['next_states']
    require(previous==history['head_sha256'] and history['final_states_sha256']=={m:digest(v) for m,v in prior_states.items()},'Adaptive terminal commitment mismatch')
    agg={phase:{m:am.metrics(*v) for m,v in methods.items()} for phase,methods in phase_scores.items()}; require(agg==history['phase_metrics'],'Adaptive aggregate replay mismatch')
    post=agg['post_shift']; post_worlds=[w for w in worlds if w['phase']=='post_shift']
    return {'result':'PASS','kind':'ADAPTIVE_ENDPOINT_AUDIT','version':pub.VERSION,'scope':pub.SCOPE,'scientific_qualification':False,'adaptive_manifest_sha256':expected,'head_sha256':previous,'world_metrics':worlds,'phase_metrics':agg,'post_shift_report_weighted_static_minus_guarded':em.difference(post['STATIC']['brier'],post['GUARDED']['brier']),
            'post_shift_report_weighted_static_minus_scheduled':em.difference(post['STATIC']['brier'],post['SCHEDULED']['brier']),
            'post_shift_equal_world_mean_static_minus_guarded':r.rounded(fsum(w['difference'] for w in post_worlds)/len(post_worlds)), 'post_shift_world_count':len(post_worlds),
            'uncertainty_status':'UNAVAILABLE_SINGLE_DEPENDENT_ADAPTIVE_TRAJECTORY','verification_scope':'AUTHORIZED_COMMIT_RESCORING_NOT_FULL_ADAPTIVE_REFIT_REPLAY'}


def verify_score(*args,commit,expected_commit,expected_partition,release,run_dir,expected_score):
    pub.engineering_design(args[0],args[1],args[2])
    hash_value(expected_score,'restricted score manifest')
    root=Path(run_dir).absolute(); raw=safe_file(root,'manifest.json').read_bytes(); manifest=parse(raw)
    require(sha(raw)==expected_score and raw==canonical_bytes(manifest),'Restricted score manifest digest mismatch')
    require(set(manifest['files_sha256'])=={'scored.json','summary.json'} and {p.name for p in root.iterdir()}=={'manifest.json','scored.json','summary.json'},'Restricted score inventory mismatch')
    for name,h in manifest['files_sha256'].items():
        require(sha(safe_file(root,name).read_bytes())==h,'Restricted score digest mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'replay'
        result=score(*args,commit=commit,expected_commit=expected_commit,expected_partition=expected_partition,release=release,out=dest)
        require(all(p.read_bytes()==safe_file(root,p.name).read_bytes() for p in dest.iterdir()),'Restricted score replay mismatch')
    return result|{'verification_status':'RESTRICTED_SCORE_REPLAY_MATCH','external_manifest_checked':True}
