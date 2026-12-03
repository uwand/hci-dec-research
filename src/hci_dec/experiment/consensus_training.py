"""Trusted operator fitting/diagnostics; never used by the likelihood engine.

Only TRAIN truth enters fitting. DEVELOPMENT truth is opened after committed
public predictions, and used for descriptive diagnostics only.
"""
from pathlib import Path
from math import fsum, log
from collections import Counter
from hci_dec.consensus.contracts import build_consensus_context
from hci_dec.simulation.event_emulator import replay
from hci_dec.hybrid.consensus import decide_hybrid_consensus
from . import consensus_models as m
from .protocol import load_frozen, verify_partition, require, _keys
from .artifacts import canonical_bytes, digest, sha, parse, safe_file, fresh_bundle, hash_value, minute
from .features import _world

SCOPE='DEVELOPMENT_ONLY_CONDITIONAL_CONSENSUS_NOT_H2_H3_EVALUATION'
POLICY={'prior':'UNIFORM_FEASIBLE_CANDIDATE_SIMPLEX','emission':'GROUP_LATENT_VECTOR_PROJECTED_COPY_OR_GEOMETRIC_NOISE',
        'conditioning':'FIXED_MASKS_ELIGIBILITY_AND_DISCLOSED_PROVENANCE; OTHER_OBSERVATIONS_NOT_MODELED',
        'fit':'TRAIN_CONDITIONAL_JOINT_LOG_LOSS_DISCLOSED_GROUPING_ONLY',
        'family':'ALL_GRID_POINTS_DISCLOSED_AND_ALL_COMMON_ORIGIN',
        'outside':'EXACT_UNIFORM_COMPLEMENT_INTEGRAL', 'qualification':'NOT_INDEPENDENTLY_QUALIFIED'}


def producer():
    root=Path(__file__).resolve().parents[1]
    names=('experiment/consensus_models.py','experiment/consensus_training.py','experiment/features.py','experiment/artifacts.py','experiment/protocol.py','hybrid/consensus.py','hybrid/explanation.py','hybrid/contracts.py','hybrid/evidence.py','hybrid/risk.py','consensus/contracts.py','simulation/event_emulator.py','simulation/report_schema.py')
    return {'version':m.VERSION,'source_sha256':{n:sha((root/n).read_text(encoding='utf-8').encode()) for n in names},
            'max_terms':m.MAX_TERMS,'max_reports':m.MAX_REPORTS,'max_candidates':m.MAX_CANDIDATES,'max_registered':m.MAX_REGISTERED}


def population(design,h,partition,run,asof=None):
    require(partition in ('TRAIN','DEVELOPMENT','CALIBRATION'),'Held-out partition locked')
    lock=load_frozen(design,h)
    cutoff=lock['protocol']['fixed_cutoff']
    if asof is not None:
        minute(asof,'authorization cutoff')
        require(asof>cutoff,'Truth release must follow public observation cutoff')
    rows=[]; sources=[]
    for a in lock['allocation']:
        if a['partition']!=partition: continue
        rel=a['relative_path'].split('/',1)[1]
        contest,stations,events,hashes=_world(Path(run).absolute(),rel,a['station_count'])
        sources.append({'world_id':a['world_id'],'public_sha256':hashes})
        for station in stations:
            ctx=build_consensus_context(public_contest=contest,public_station=station,
                observable_snapshot=replay(events[station['station_id']],station['station_id'],cutoff))
            rows.append((a['world_id'],rel,ctx))
    return rows,sources,cutoff


def truth_after_commit(design,h,partition,run,expected,asof,rows,sources):
    require(partition in ('TRAIN','DEVELOPMENT'),'Truth access not permitted for partition')
    hash_value(expected,'partition manifest')
    verify_partition(design,h,partition,run,expected_manifest=expected)
    # Re-read public inputs after the operator verification; detect changes.
    again,inventory,_=population(design,h,partition,run,asof)
    require(sources==inventory and rows==again,'Public population changed before truth release')
    index={}; root=Path(run).absolute()
    for world,rel in sorted({(w,r) for w,r,_ in rows}):
        records=parse(safe_file(root,f'{rel}/restricted/ground_truth.json').read_bytes())
        for rec in records:
            key=(world,rec['station_id'])
            require(key not in index,'Duplicate truth identity')
            index[key]=rec
    require(set(index)=={(w,c.station_id) for w,_,c in rows},'Truth population mismatch')
    result=[]
    for w,_,c in rows:
        rec=index[w,c.station_id]; values=rec['candidate_votes']
        require(rec['contest_id']==c.contest_id and rec['registered_voters']==c.registered_voters and set(values)==set(c.candidates),'Truth scope mismatch')
        v=tuple(values[k] for k in c.candidates)
        require(all(type(x) is int and x>=0 for x in v) and sum(v)<=c.registered_voters,'Infeasible truth')
        result.append(v)
    return result


def public_commit(rows):
    from hci_dec.hybrid.contracts import build_hybrid_input
    return digest([{'world_id':w,'station_id':c.station_id,'snapshot_sha256':build_hybrid_input(c,model_version=m.OPERATOR_VERSION).snapshot_sha256} for w,_,c in rows])


def compute_fit(design,h,train,expected,asof):
    rows,sources,cutoff=population(design,h,'TRAIN',train,asof)
    commit=public_commit(rows)
    prepared=[m.prepare(c) for _,_,c in rows]
    truth=truth_after_commit(design,h,'TRAIN',train,expected,asof,rows,sources)
    # All snapshots retained, including no reports (unit likelihood).
    grid=[]
    for q,e in m.GRID:
        losses=[]
        for (_,_,c),p,y in zip(rows,prepared,truth):
            poly=m.joint(c,p[2],p[5][0][1],q,e)
            likelihood=m.at(poly,y)
            require(likelihood>0,'Zero TRAIN likelihood')
            losses.append(-log(likelihood))
        grid.append({'q':q,'e':e,'mean_negative_log_likelihood':round(fsum(losses)/len(rows),12)})
    selected=min(grid,key=lambda g:(g['mean_negative_log_likelihood'],g['q'],g['e']))
    return {'kind':'CONSENSUS_LIKELIHOOD_FIT','scope':SCOPE,'producer':producer(),'policy':POLICY,
            'design_sha256':h,'cutoff_minute':cutoff,'authorized_as_of_minute':asof,
            'source':{'partition':'TRAIN','partition_manifest_sha256':expected,'public_sources':sources,'snapshot_count':len(rows),'public_commit_sha256':commit},
            'grid_results':grid,'selected_grid_point':[selected['q'],selected['e']], 'scientific_qualification':False}


def validate_fit(value):
    _keys(value,('kind','scope','producer','policy','design_sha256','cutoff_minute','authorized_as_of_minute','source','grid_results','selected_grid_point','scientific_qualification'),'fit')
    require(value['kind']=='CONSENSUS_LIKELIHOOD_FIT' and value['scope']==SCOPE and value['producer']==producer() and value['policy']==POLICY and value['scientific_qualification'] is False,'Invalid fit contract')
    hash_value(value['design_sha256'],'design')
    minute(value['cutoff_minute'],'cutoff'); minute(value['authorized_as_of_minute'],'authorization cutoff')
    require(value['authorized_as_of_minute']>value['cutoff_minute'],'Invalid fit time')
    src=value['source']; _keys(src,('partition','partition_manifest_sha256','public_sources','snapshot_count','public_commit_sha256'),'source')
    require(src['partition']=='TRAIN' and type(src['snapshot_count']) is int and src['snapshot_count']>0,'Invalid training population')
    for k in ('partition_manifest_sha256','public_commit_sha256'): hash_value(src[k],k)
    require(type(src['public_sources']) is list and src['public_sources'],'Missing public sources')
    ids=[]
    for s in src['public_sources']:
        _keys(s,('world_id','public_sha256'),'public source'); ids.append(s['world_id'])
        require(type(s['world_id']) is str and s['world_id'],'Invalid world identity')
        _keys(s['public_sha256'],('contest.json','stations.json','events.jsonl'),'public hashes')
        for v in s['public_sha256'].values(): hash_value(v,'public source')
    require(len(ids)==len(set(ids)),'Duplicate source world')
    grid=value['grid_results']; require(type(grid) is list and len(grid)==len(m.GRID),'Invalid grid')
    for g,p in zip(grid,m.GRID):
        _keys(g,('q','e','mean_negative_log_likelihood'),'grid row')
        require((g['q'],g['e'])==p and type(g['mean_negative_log_likelihood']) in (float,int) and 0<=g['mean_negative_log_likelihood']<1e100,'Invalid grid result')
    best=min(grid,key=lambda g:(g['mean_negative_log_likelihood'],g['q'],g['e']))
    require(value['selected_grid_point']==[best['q'],best['e']],'Selected point mismatch')


def read_fit(run,expected):
    hash_value(expected,'model artifact')
    root=Path(run).absolute(); raw=safe_file(root,'model.json').read_bytes(); value=parse(raw)
    require(sha(raw)==expected and raw==canonical_bytes(value),'Model digest or canonical encoding mismatch')
    require({p.name for p in root.iterdir()}=={'model.json'},'Unexpected model artifact inventory')
    validate_fit(value)
    return value


def summary(value):
    return {'result':'PASS','scope':SCOPE,'artifact_sha256':digest(value),'design_sha256':value['design_sha256'],
            'selected_grid_point':value['selected_grid_point'],'grid_results':value['grid_results'],'snapshot_count':value['source']['snapshot_count'],'scientific_qualification':False}


def fit(design,h,train,expected,asof,out):
    value=compute_fit(design,h,train,expected,asof); validate_fit(value)
    with fresh_bundle(out,(design,train)) as stage: (stage/'model.json').write_bytes(canonical_bytes(value))
    return summary(value)


def verify_fit(design,h,train,expected,asof,model,mh):
    v=read_fit(model,mh)
    require(canonical_bytes(v)==canonical_bytes(compute_fit(design,h,train,expected,asof)),'Fit replay mismatch')
    return summary(v)|{'verification_status':'CONSENSUS_LIKELIHOOD_FIT_REPLAY_MATCH','external_artifact_checked':True}


def check_model(design,h,model,mh,asof):
    v=read_fit(model,mh); lock=load_frozen(design,h)
    minute(asof,'consumer cutoff')
    require(v['design_sha256']==h and v['cutoff_minute']==lock['protocol']['fixed_cutoff'] and v['authorized_as_of_minute']<=asof,'Model design or time mismatch')
    require([s['world_id'] for s in v['source']['public_sources']]==[a['world_id'] for a in lock['allocation'] if a['partition']=='TRAIN'] and v['source']['snapshot_count']==lock['station_counts']['TRAIN'],'Model allocation mismatch')
    return v


def predict(design,h,partition,run,world,station,model,mh,asof):
    v=check_model(design,h,model,mh,asof)
    rows,sources,_=population(design,h,partition,run)
    if partition=='TRAIN':
        require(sources==v['source']['public_sources'],'TRAIN public source mismatch')
    source=next((s for s in sources if s['world_id']==world),None)
    chosen=[c for w,_,c in rows if w==world and c.station_id==station]
    require(len(chosen)==1,'Snapshot identity not uniquely allocated')
    return {'result':'PASS','design_sha256':h,'partition':partition,'world_id':world,'public_source':source,'artifact_sha256':mh,**m.predict_context(chosen[0],v['selected_grid_point'])}


def diagnostics(design,h,development,expected,model,mh,asof):
    v=check_model(design,h,model,mh,asof)
    rows,sources,cutoff=population(design,h,'DEVELOPMENT',development,asof)
    commit=public_commit(rows); predictions=[]
    for w,_,c in rows:
        prep=m.prepare(c); state,_,fields,vectors,ids,scenarios=prep
        central={}
        for name,groups in scenarios:
            _,_,post=m.distribution(m.joint(c,fields,groups,*v['selected_grid_point']),c.registered_voters,len(c.candidates),vectors)
            central[name]=post
        family=m.conditional_family(c,prep)
        decision=decide_hybrid_consensus(state,family=family)
        predictions.append({'world_id':w,'station_id':c.station_id,'snapshot_sha256':state.snapshot_sha256,'vectors':vectors,'central':central,'family_size':len(family.models) if family else 0,'status':decision['decision_status']})
    prediction_commit=digest(predictions)
    truth=truth_after_commit(design,h,'DEVELOPMENT',development,expected,asof,rows,sources)
    losses={}; briers={}; outside=0
    for pred,y in zip(predictions,truth):
        vectors=pred['vectors']; target=vectors.index(y) if y in vectors else len(vectors)
        outside+=target==len(vectors)
        scenarios=dict(pred['central'])
        if 'COMMON' in scenarios: scenarios['DISCLOSED_PAIRED']=scenarios['DISCLOSED']
        for name,p in scenarios.items():
            require(p[target]>0,'Zero posterior on authentic augmented class')
            losses.setdefault(name,[]).append(-log(p[target]))
            briers.setdefault(name,[]).append(fsum((x-int(i==target))**2 for i,x in enumerate(p)))
    return {'result':'PASS','scope':SCOPE,'design_sha256':h,'artifact_sha256':mh,'partition':'DEVELOPMENT','partition_manifest_sha256':expected,
        'cutoff_minute':cutoff,'authorized_as_of_minute':asof,'public_commit_sha256':commit,'prediction_commit_sha256':prediction_commit,
        'snapshot_count':len(rows),'outside_truth_count':outside,'family_available_count':sum(p['family_size']>0 for p in predictions),
        'status_counts':dict(sorted(Counter(p['status'] for p in predictions).items())),
        'central_diagnostics':{k:{'count':len(losses[k]),'mean_log_loss':round(fsum(losses[k])/len(losses[k]),12),'mean_multiclass_brier':round(fsum(briers[k])/len(briers[k]),12)} for k in sorted(losses)},
        'scientific_qualification':False,'qualification_note':'Development diagnostics only; COMMON and DISCLOSED_PAIRED use the same subset with >1 disclosed component; no held-out evaluation or calibration claim.'}
