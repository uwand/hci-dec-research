"""Public prediction and explanation checking for engineering evaluation.

No restricted-store reader or partition integrity verifier is called here.
"""
from dataclasses import asdict
from pathlib import Path
from . import consensus_models as cm, consensus_training as ct, risk_models as r, risk_training as rt
from .features import extract_context, _world
from .protocol import load_frozen, require
from .artifacts import canonical_bytes,digest,sha,parse,safe_file,fresh_bundle,hash_value,predictor_values
from .adaptive_training import _commit
from .evaluation_metrics import SELECTIVE_THRESHOLDS,COVERAGE_TOLERANCE
from hci_dec.consensus.contracts import build_consensus_context
from hci_dec.simulation.event_emulator import replay
from hci_dec.hybrid.integration import _invoke, _vector, InvalidVector
from hci_dec.consensus.integration import METHODS

VERSION='restricted-evaluation-0.1'
SCOPE='ENGINEERING_RESTRICTED_EVALUATOR_NOT_SCIENTIFIC_EVALUATION'
POLICY={'partition':'DEVELOPMENT','purpose':'ENGINEERING','fixed_endpoints':{'H1':['S1','S2'],'H2':['S3','S4'],'H3':['S5'],'H4':['S6'],'H5':['S7']},
        'selective_thresholds':list(SELECTIVE_THRESHOLDS),'coverage_tolerance':COVERAGE_TOLERANCE,'primary_h3_comparator':'SELECTIVE_0.70',
        'forced_rule':'HIGHEST_DISCLOSED_POSTERIOR_ENUMERATED_FEASIBLE_VECTOR_LEXICAL_TIE',
        'ap':'AVERAGE_PRECISION_TIES_GROUPED_UNDEFINED_NO_POSITIVE_OR_MISSING_SCORE','bootstrap':'STRATIFIED_WORLD_COMPLETE_PAIR_DESCRIPTIVE_ONLY',
        'h5':'POST_SHIFT_TRAIN_BRIER_FROM_PREVIOUSLY_VERIFIED_ADAPTIVE_ENGINEERING_RUN','scientific_qualification':False}
CHECKLIST=('scope','feasibility','report_and_evidence_references','provenance','alternatives','decision_rule','versions')


def producer():
    root=Path(__file__).resolve().parents[1]
    # Freeze the whole inference/evaluation source, not only the direct entry point.
    return {p.relative_to(root).as_posix():sha(p.read_text(encoding='utf-8').encode()) for p in sorted(root.rglob('*.py'))}


def engineering_design(design,h,partition):
    require(partition=='DEVELOPMENT','Held-out evaluation locked; DEVELOPMENT engineering only')
    lock=load_frozen(design,h)
    require(lock['protocol']['purpose']=='ENGINEERING','Engineering design required; candidate study locked')
    return lock


def context_rows(lock,run,mode):
    require(mode in ('fixed','sequential'),'Invalid evaluation mode')
    times=[lock['protocol']['fixed_cutoff']] if mode=='fixed' else lock['protocol']['sequential_cutoffs']
    for a in lock['allocation']:
        if a['partition']!='DEVELOPMENT': continue
        rel=a['relative_path'].split('/',1)[1]
        contest,stations,events,hashes=_world(Path(run).absolute(),rel,a['station_count'])
        for station in stations:
            for cutoff in times:
                c=build_consensus_context(public_contest=contest,public_station=station,observable_snapshot=replay(events[station['station_id']],station['station_id'],cutoff))
                yield a,c,hashes


def models(design,h,selection,sh,calibrated,mh,consensus,coh,asof):
    s=rt._read(selection,'RISK_SELECTION',sh); k=rt._read(calibrated,'RISK_CALIBRATION',mh)
    require(s['design_sha256']==k['design_sha256']==h and k['selection_sha256']==sh and k['strongest_individual']==s['strongest_individual'],'Risk model binding mismatch')
    require(type(asof) is int and s['as_of_minute']<=k['as_of_minute']<=asof,'Model not available at consumer authorization')
    return s,k,ct.check_model(design,h,consensus,coh,asof)


def risk_predictions(features,s,k):
    values=predictor_values(features); predictions={}
    for method in r.METHODS:
        fitted=s['models'][method]; point=fitted['operating_point']
        try:
            raw=r.score(method,values,fitted['fitted_model'])
            predictions[method]={'raw_score':raw,'alert':None if raw is None or point is None else point['threshold'] is not None and raw>=point['threshold'],
                'manipulation_probability':r.calibrated_probability(raw,k['mappings'][method]['mapping']) if method in r.SUPERVISED else None,'failure':None}
        except TimeoutError: predictions[method]={'raw_score':None,'alert':None,'manipulation_probability':None,'failure':'TIMEOUT'}
        except ArithmeticError: predictions[method]={'raw_score':None,'alert':None,'manipulation_probability':None,'failure':'NUMERICAL_ERROR'}
        except Exception: predictions[method]={'raw_score':None,'alert':None,'manipulation_probability':None,'failure':'EXECUTION_ERROR'}
    return predictions


def outcome(status=None,vector=None,failure=None):
    return {'status':status,'vector':vector,'failure':failure}


def feasible(c,v):
    return type(v) is dict and set(v)==set(c.candidates) and all(type(x) is int and x>=0 for x in v.values()) and sum(v.values())<=c.registered_voters


def checklist(c,cert,reference):
    """Separate checklist implementation; reference is replayed public computation.

    The checker is not an independent implementation of the probabilistic model.
    Missing items are distinguished from present but incorrect items.
    """
    def check(present,correct): return 'CORRECT' if present and correct else 'INCORRECT' if present else 'MISSING'
    result={}; d=reference['consensus']['decision']; e=cert.get('consensus',{}); obs=cert.get('observation_manifest',{})
    scope=('station_id','contest_id','cutoff_minute','snapshot_sha256')
    result['scope']=check(all(x in cert for x in scope),all(cert.get(x)==reference[x] for x in scope))
    hypotheses=e.get('hypotheses',[])
    expected={tuple(sorted(dict(x.candidate_votes).items())) for x in c.reports if x.eligible_for_consensus and feasible(c,dict(x.candidate_votes))}
    actual={tuple(sorted(x['candidate_votes'].items())) for x in hypotheses}
    checks=e.get('decision',{}).get('explanation',{}).get('constraint_checks')
    result['feasibility']=check(checks is not None and 'hypotheses' in e,actual==expected and len(hypotheses)==len(actual) and checks==d['explanation']['constraint_checks'] and all(feasible(c,x['candidate_votes']) for x in hypotheses))
    refs={'report_sha256':{x.report_id:digest(asdict(x)) for x in c.reports},'evidence_sha256':{x.evidence_id:digest(asdict(x)) for x in c.evidence},'event_prefix_ids':list(c.event_prefix_ids)}
    result['report_and_evidence_references']=check(set(refs)<=set(obs),all(obs.get(x)==v for x,v in refs.items()))
    pairs=sorted([sorted((x.report_a,x.report_b)) for x in c.disclosed_provenance])
    result['provenance']=check('disclosed_origin_pairs' in obs and 'observed_provenance' in e,obs.get('disclosed_origin_pairs')==pairs and e.get('observed_provenance')==reference['consensus']['observed_provenance'] and e.get('conditional_models')==reference['consensus']['conditional_models'])
    result['alternatives']=check('hypotheses' in e and 'outside_hypothesis' in e,actual==expected and len(hypotheses)==len(actual) and e.get('outside_hypothesis')==reference['consensus']['outside_hypothesis'])
    result['decision_rule']=check('decision_trace' in cert and 'decision_rule' in e,cert.get('decision_trace')==reference['decision_trace'] and e.get('decision_rule')==reference['consensus']['decision_rule'] and e.get('decision')==d)
    result['versions']=check('versions' in cert and 'certificate_version' in cert,cert.get('versions')==reference['versions'] and cert.get('certificate_version')==reference['certificate_version'])
    return result


def station_prediction(c,s,k,co):
    reports=[{'features':f,'predictions':risk_predictions(f,s,k)} for f in extract_context(c)]
    baselines={}; decisions={}
    for method,call in METHODS:
        row=_invoke(c,method,lambda call=call:call(c)); baselines[method]=row
        decisions[method]=outcome(row['decision_status'],row['candidate_votes'],None if row['failure_kind'] is None else row['execution_status'])
    cert=None; central=None; failure=None
    try:
        pred=cm.predict_context(c,co['selected_grid_point'])
        if pred is None:
            failure='MISSING_OUTPUT'
            raise ValueError('Missing prediction')
        cert=pred['explanation_certificate']; central=pred['central_posteriors']['DISCLOSED']
        d=cert['consensus']['decision']; _vector(c,d['candidate_votes'],d['status'])
        decisions['HCI-DEC']=outcome(d['status'],d['candidate_votes'])
    except InvalidVector: failure='INVALID_VECTOR'
    except TimeoutError: failure='TIMEOUT'
    except ArithmeticError: failure='NUMERICAL_ERROR'
    except (KeyError,TypeError): failure='INVALID_OUTPUT'
    except Exception: failure=failure or 'EXECUTION_ERROR'
    if failure:
        decisions['HCI-DEC']=outcome(failure=failure); cert=None; central=None
    forced=None; confidence=None; minimal=None
    if cert is not None:
        hypotheses=cert['consensus']['hypotheses']
        if hypotheses:
            top=min(hypotheses,key=lambda h:(-central[h['hypothesis_id']],h['hypothesis_id']))
            forced=top['candidate_votes']; confidence=central[top['hypothesis_id']]
        minimal={x:cert[x] for x in ('contest_id','station_id','cutoff_minute','snapshot_sha256','versions','certificate_version')}
        minimal['status']=d['status']; minimal['reason']=d['reason']; minimal['highest_enumerated_posterior']=confidence
    decisions['FORCED']=outcome('VALIDATED',forced) if forced is not None else outcome('ABSTAIN',failure=failure)
    for threshold in SELECTIVE_THRESHOLDS:
        decisions[f'SELECTIVE_{threshold:.2f}']=outcome('VALIDATED',forced) if forced is not None and confidence>=threshold else outcome('ABSTAIN',failure=failure)
    return {'reports':reports,'decisions':decisions,'baseline_records':baselines,'certificate':cert,'minimal_explanation':minimal,'central_posterior':central,'forced_confidence':confidence}


def compute(design,h,partition,run,selection,sh,calibrated,mh,consensus,coh,asof,mode):
    lock=engineering_design(design,h,partition); s,k,co=models(design,h,selection,sh,calibrated,mh,consensus,coh,asof)
    rows=[]; sources={}
    for a,c,hashes in context_rows(lock,run,mode):
        sources[a['world_id']]=hashes
        rows.append({'world_id':a['world_id'],'station_id':c.station_id,'contest_id':c.contest_id,'cutoff_minute':c.cutoff_minute,'regime':a['regime_id'],'phase':a['phase_id'],
                     'snapshot_sha256':digest(asdict(c)),**station_prediction(c,s,k,co)})
    return {'kind':'PUBLIC_EVALUATION_COMMIT','version':VERSION,'scope':SCOPE,'policy':POLICY,'producer':producer(),'design_sha256':h,'partition':partition,'mode':mode,'model_artifacts':{'selection':sh,'calibration':mh,'consensus':coh},'as_of_minute':asof,'strongest_individual':s['strongest_individual'],'public_sources':sources,'scientific_qualification':False},rows


def commit(*args,out):
    header,rows=compute(*args)
    with fresh_bundle(out,(args[0],args[3],args[4],args[6],args[8])) as stage:
        rh=_commit(stage/'predictions.json',rows)
        header.update(predictions_sha256=rh,snapshot_count=len(rows))
        mh=_commit(stage/'manifest.json',header)
    return {'result':'PASS','scope':SCOPE,'manifest_sha256':mh,'predictions_sha256':rh,'snapshot_count':len(rows),'scientific_qualification':False}


def read_commit(path,expected):
    hash_value(expected,'public commitment'); root=Path(path).absolute(); raw=safe_file(root,'manifest.json').read_bytes(); m=parse(raw)
    require(sha(raw)==expected and raw==canonical_bytes(m),'Public manifest digest mismatch')
    require({p.name for p in root.iterdir()}=={'manifest.json','predictions.json'},'Unexpected public bundle inventory')
    data=safe_file(root,'predictions.json').read_bytes(); rows=parse(data)
    require(data==canonical_bytes(rows) and sha(data)==m['predictions_sha256'] and len(rows)==m['snapshot_count'],'Prediction commitment mismatch')
    return m,rows


def verify_commit(*args,path,expected):
    engineering_design(args[0],args[1],args[2])
    m,rows=read_commit(path,expected); header,replayed=compute(*args)
    require(m==header|{'predictions_sha256':digest(replayed),'snapshot_count':len(replayed)} and canonical_bytes(rows)==canonical_bytes(replayed),'Public prediction replay mismatch')
    return m,rows
