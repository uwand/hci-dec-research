"""Public-only Step 5.4 engineering qualification; frozen historical inputs."""
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations
from math import comb,isfinite,ulp
from pathlib import Path,PurePosixPath
from zipfile import ZipFile
import stat
from . import enriched_model_qualification as b, enriched_qualification as a
from . import enriched_model_likelihood as lk, enriched_model_risk as risk, enriched_assessment as assess
from . import explanation_checker as check, readiness, protocol as p
from .artifacts import canonical_bytes,digest,sha,parse,fresh_bundle,safe_file
VERSION='explanation-qualification-0.1'
SCOPE='PUBLIC_ENGINEERING_EXPLANATION_AND_NUMERIC_QUALIFICATION_NOT_FINAL_H4'
FLAGS=a.FLAGS
MAX_ABSOLUTE=1e-15
MAX_ULP=4
DECISION_KEYS=('B1','OPERATIONAL','documentary_only','FORCED','forced_confidence','SELECTIVE_0.50','SELECTIVE_0.70','SELECTIVE_0.90','grid','failure')
SOURCE_PINS={'a':'ad8f71b9ec372f8208dbf20207991780c324a56dafeca29502cdb24e6b46e448','b':'a9ced693c12c45846ea2e3f32791221a3d08bab0de2a2e4a4ed583c9f3fb117d','legacy':'88b103a8a8315d42a10e99c4901998927474b9428d7b5c9a9e93626e619df414','reference':'45b712a062f59961c9012b97dc15a1d540db9f503344aff77d474207a42658f3'}

def producer():
    root=Path(__file__).parent
    return {n:sha((root/n).read_text(encoding='utf-8').encode()) for n in ('explanation_checker.py','explanation_qualification.py','explanation_cli.py')}

def read_archive(path,key):
    path=Path(path); p.require(sha(path.read_bytes())==SOURCE_PINS[key],f'Historical {key} archive digest mismatch')
    result={}; seen=set()
    with ZipFile(path) as z:
        p.require(len(z.infolist())<=100 and sum(i.file_size for i in z.infolist())<=100*1024*1024,'Archive budget exceeded')
        for i in z.infolist():
            name=i.filename.replace('\\','/'); pp=PurePosixPath(name)
            p.require(not pp.is_absolute() and '..' not in pp.parts and ':' not in name and '\x00' not in name and not stat.S_ISLNK(i.external_attr>>16) and pp.as_posix()==name.rstrip('/') and name.casefold() not in seen,'Unsafe archive member')
            seen.add(name.casefold())
            if i.is_dir(): continue
            keep=(name in ('plan/plan.json','plan/design.json','commit/commit.json','fitted/fit.json','data/public-manifest.json','QUALIFICATION/public-manifest.json','fixed/predictions.json','linux-fixed-predictions.json') or name.startswith(('data/public/','QUALIFICATION/public/')))
            if keep: result[name]=parse(z.read(i))
    return result

def bind(config,archives):
    config=Path(config); av,ad=a.compute_plan(config.parent/'step5_3a_enriched_documents.json'); bv,bd=b.compute_plan(config)
    result={}
    for key,v,d,root,q in (('a',av,ad,'data',a),('b',bv,bd,'QUALIFICATION',b)):
        archive=archives[key]; ph=digest(v)
        p.require(archive['plan/plan.json']==v and archive['plan/design.json']==d,'Historical plan mismatch')
        pm=archive[root+'/public-manifest.json']; mh=digest(pm); rows=[x for x in d['allocation'] if x['role']=='QUALIFICATION']; p.require([x['world_id'] for x in pm['sources']]==[x['world_id'] for x in rows] and pm['plan_sha256']==ph,'Historical population mismatch')
        worlds={}
        for x in pm['sources']:
            w=archive[root+'/public/'+x['world_id']+'.json']; p.require(digest(w)==x['sha256'] and w['world_id']==x['world_id'],'Historical world mismatch'); worlds[w['world_id']]=w
        commit=archive['commit/commit.json']; body=commit['body']; p.require(commit==q.envelope('commit',ph,body) and body['public_manifest_sha256']==mh and body['predictions_sha256']==digest(body['predictions']),'Historical commitment mismatch')
        result[key]=(v,worlds,body)
    fit=archives['b']['fitted/fit.json']; ph=digest(bv); p.require(fit==b.envelope('fit',ph,fit['body']) and digest(fit)==result['b'][2]['fit_sha256'],'Fitted model binding mismatch')
    return result,fit

def identity(x): return (x['world_id'],x['station_id'],x['arm'])

def allowed_path(path):
    if len(path)==3 and path[0]=='central' and path[1] in lk.FAMILIES and type(path[2]) is int: return 'probability'
    if len(path)==3 and path[0]=='bounds' and type(path[1]) is int and path[2] in ('lower','upper','margin'): return 'margin' if path[2]=='margin' else 'probability'
    if len(path)==2 and path[0]=='outside_bounds' and type(path[1]) is int: return 'probability'
    if path==('forced_confidence',): return 'probability'
    return None

def relation(x,y): return (x>y)-(x<y)

def compare(left,right):
    p.require(len(left)==len(right) and left,'Population mismatch')
    seen=set(); changed=[]; count=0; max_abs=max_ulp=0.; rejects=[]; orders=0; thresholds=0
    def walk(x,y,path):
        nonlocal count,max_abs,max_ulp,thresholds
        if type(x)!=type(y): rejects.append((path,'TYPE')); return
        if isinstance(x,dict):
            if x.keys()!=y.keys(): rejects.append((path,'KEYS')); return
            for k in sorted(x): walk(x[k],y[k],path+(k,))
        elif isinstance(x,list):
            if len(x)!=len(y): rejects.append((path,'LENGTH')); return
            for j,(u,v) in enumerate(zip(x,y)): walk(u,v,path+(j,))
        elif x!=y or type(x) is float and x.hex()!=y.hex():
            kind=allowed_path(path)
            if type(x) is not float or not kind or not isfinite(x) or not isfinite(y): rejects.append((path,'NONPERMITTED')); return
            delta=abs(x-y); units=delta/min(ulp(x),ulp(y)); count+=1; max_abs=max(max_abs,delta); max_ulp=max(max_ulp,units)
            limits=(-1,0,.05,.1,.2,1) if kind=='margin' else (0,.5,.7,.9,1)
            thresholds+=len(limits)
            if delta==0 or delta>MAX_ABSOLUTE or units>MAX_ULP or not all(limits[0]<=v<=1 for v in (x,y)): rejects.append((path,'TOLERANCE'))
            elif any(relation(x,t)!=relation(y,t) for t in limits): rejects.append((path,'THRESHOLD_OR_EQUALITY_CHANGED'))
    for x,y in zip(left,right):
        ident=identity(x); p.require(ident==identity(y) and ident not in seen,'Identity mismatch'); seen.add(ident); start=len(rejects); walk(x,y,())
        if x['central'] is not None and y['central'] is not None and len(rejects)==start:
            for k in lk.FAMILIES:
                for i,j in combinations(range(len(x['central'][k])),2):
                    orders+=1
                    if relation(x['central'][k][i],x['central'][k][j])!=relation(y['central'][k][i],y['central'][k][j]): rejects.append((('central',k,i,j),'POSTERIOR_ORDER_CHANGED'))
        if canonical_bytes(x)!=canonical_bytes(y): changed.append({'identity':list(ident),'within_policy':len(rejects)==start})
    return {'snapshot_count':len(left),'exact_snapshot_count':len(left)-len(changed),'different_snapshot_count':len(changed),'different_numeric_leaves':count,'max_absolute_difference':max_abs,'max_ulp_difference':max_ulp,'different_snapshots':changed,'rejected_difference_count':len(rejects),'rejected_examples':[{'path':list(x),'reason':r} for x,r in rejects[:20]],'comparison_status':'ENGINEERING_NUMERIC_EQUIVALENCE' if not rejects else 'NOT_EQUIVALENT','decisions_exact':all(all(x[k]==y[k] for k in DECISION_KEYS if k!='forced_confidence') for x,y in zip(left,right)),'posterior_order_checks':orders,'changed_leaf_threshold_checks':thresholds}

def seal(items): return {'items':items,'certificate_sha256':digest(items)}

def certificate(case,fit,model_policy,binding):
    s=case['station']; sn=case['snapshot']; pr=b.prediction(case,fit,model_policy); p.require(pr['failure'] is None,'Likelihood failure: explanation scope incomplete')
    pre=lk.prepare(s,sn); witness=[]
    for point in lk.GRID:
        for name,poly in lk.models(pre,point).items(): witness.append({'family':name,'point':list(point),'probabilities':lk.posterior(pre,poly)})
    scope={k:sn[k] for k in ('station_id','cutoff','arm','eligible_report_ids','visible_report_count','snapshot_sha256')}|binding
    provenance={k:sn[k] for k in ('active_claims','source_components','provenance_conflict','upstream_common_error_admissible')}
    post={k:pr[k] for k in ('central','bounds','outside_bounds','model_count')}|{'witness':witness}
    cap=.4+.6/comb(s['registered_voters']+3,3); qual={'operational_probability_qualified':False,'risk_calibration_qualified':False,'common_upstream_retained':True,'common_q040_upper_ceiling':cap,'robust_lower_ceiling_blocks_all_thresholds':cap<.5,'outside_included':True,'reason_codes':['MODEL_NOT_SCIENTIFICALLY_QUALIFIED','COMMON_UPSTREAM_Q040_CEILING']}
    if pr['OPERATIONAL']['status']=='REVIEW': qual['reason_codes'].append('QUALIFIED_CONFLICT_REVIEW')
    if not any(x['documentary_gate'] and x['contributor_gate'] for x in sn['hypotheses']): qual['reason_codes'].append('INSUFFICIENT_DOCUMENTARY_OR_CONTRIBUTOR_SUPPORT')
    return pr,seal({'scope':scope,'documents':sn['features'],'provenance':provenance,'hypotheses':sn['hypotheses'],'risk':pr['risk'],'observations':{k:pr[k] for k in ('vectors','observation_count','report_assignment','measurement_objects')},'posterior':post,'decision':{k:pr[k] for k in DECISION_KEYS},'qualification':qual})

MUTATIONS={'bad_scope':'scope','bad_future_reference':'documents','bad_document_phase':'documents','false_provenance':'provenance','infeasible_hypothesis':'hypotheses','risk_alert':'risk','wrong_assignment':'observations','wrong_probability':'posterior','wrong_bound':'posterior','outside_omitted':'posterior','wrong_decision':'decision','wrong_version':'scope','qualified_without_basis':'qualification','missing_provenance':'provenance','missing_posterior':'posterior'}

def mutate(cert,name):
    x=dict(cert['items']); k=MUTATIONS[name]; x[k]=deepcopy(x[k])
    if name=='bad_scope': x['scope']['station_id']='FORGED'
    elif name=='bad_future_reference':
        if not x['documents']: return None
        x['documents'][0]['assessments'].append({'media_id':'UNAVAILABLE','status':'FULL_SUPPORT'})
    elif name=='bad_document_phase':
        d=next((a for f in x['documents'] for a in f['assessments'] if a['status']=='INTERMEDIATE_COUNT'),None)
        if d is None: return None
        d['status']='FULL_SUPPORT'
    elif name=='false_provenance': x['provenance']['upstream_common_error_admissible']=False
    elif name=='infeasible_hypothesis':
        if not x['hypotheses']: return None
        x['hypotheses'][0]['vector']=[601,601,601]
    elif name=='risk_alert':
        if not x['risk']: return None
        k=next(iter(x['risk'][0]['alerts'])); x['risk'][0]['alerts'][k]=not x['risk'][0]['alerts'][k]
    elif name=='wrong_assignment':
        if not x['observations']['report_assignment']: return None
        k=next(iter(x['observations']['report_assignment'])); x['observations']['report_assignment'][k]='MISSING'
    elif name=='wrong_probability':
        z=x['posterior']['witness'][0]['probabilities']
        if len(z)<2: return None
        i=max(range(len(z)),key=lambda i:z[i]); j=(i+1)%len(z); transfer=z[i]/2; z[i]-=transfer; z[j]+=transfer
    elif name=='wrong_bound':
        if not x['posterior']['bounds']: return None
        x['posterior']['bounds'][0]['margin']=.8
    elif name=='outside_omitted': x['posterior']['witness'][0]['probabilities'].pop()
    elif name=='wrong_decision': x['decision']['OPERATIONAL']={'status':'VALIDATED','vector':[1,2,3],'failure':None}
    elif name=='wrong_version': x['scope']['fit_sha256']='0'*64
    elif name=='qualified_without_basis': x['qualification']['operational_probability_qualified']=True
    elif name=='missing_provenance': del x['provenance']
    elif name=='missing_posterior': del x['posterior']
    else: raise ValueError('Unknown mutation')
    return seal(x)

def tally(counter,grades):
    for k,v in grades.items(): counter[k][v]+=1

def totals(counter): return {k:dict(v) for k,v in counter.items()}

def compare_a(v,worlds,body):
    index={(w['world_id'],s['station_id']):s for w in worlds.values() for s in w['stations']}; checked=0; failures=[]; by_cutoff=Counter(); before={}; late_pairs=0
    for row in body['predictions']:
        s=index[row['world_id'],row['station_id']]; t=row['cutoff']; arm=row['arm']; f=check.facts(s,t,arm,v['policy']); expected=f['scope']|{'features':f['documents'],'hypotheses':f['hypotheses'],'conditional_status':f['conditional_status'],'conditional_vector':f['conditional_vector'],'operational_status':f['operational_status'],'numeric_conflict':f['numeric_conflict']}|f['provenance']
        if not check.approx(expected,{k:row[k] for k in expected}): failures.append([row['world_id'],row['station_id'],t,arm])
        ident=(row['world_id'],row['station_id'],t)
        if arm=='SPARSE': before[ident]={k:x for k,x in row.items() if k!='arm'}
        if arm=='LATE':
            p.require(before[ident]=={k:x for k,x in row.items() if k!='arm'},'Late provenance altered prefix'); late_pairs+=1
        checked+=1; by_cutoff[t]+=1
    return {'snapshot_count':checked,'correct':checked-len(failures),'failure_examples':failures[:20],'by_cutoff':{str(k):n for k,n in sorted(by_cutoff.items())},'sparse_late_pairs':late_pairs}

def compute(config,paths,stage):
    archives={k:read_archive(paths[k],k) for k in SOURCE_PINS}; bound,fit=bind(config,archives); av,aw,ab=bound['a']; bv,bw,bb=bound['b']; f=fit['body']; ph=digest(bv); fh=digest(fit)
    timeline=compare_a(av,aw,ab)
    historic=readiness.compare_predictions(archives['legacy']['fixed/predictions.json'],archives['reference']['linux-fixed-predictions.json'])
    index={(w['world_id'],s['station_id']):s for w in bw.values() for s in w['stations']}; certs=[]; preds=[]; full=defaultdict(Counter); minimal=defaultdict(Counter); mutations=defaultdict(Counter); failures=[]; groups=defaultdict(Counter)
    # One first applicable station per world, arm and mutation, not cherry-picked by success.
    panel=set()
    for row in bb['predictions']:
        w,sid,arm=identity(row); s=index[w,sid]; sn=assess.snapshot(s,1000,arm,bv['representation']); binding={'world_id':w,'stratum':row['stratum'],'plan_sha256':ph,'fit_sha256':fh,'public_manifest_sha256':bb['public_manifest_sha256'],'explanation_version':VERSION,'source_role':'QUALIFICATION','model_available_before_station_replay':True}
        case={'world_id':w,'stratum':row['stratum'],'station':s,'snapshot':sn,'risk':risk.vectors(s,sn)}
        pr,cert=certificate(case,f,bv['policy'],binding); expected=check.expected(s,1000,arm,bv['representation'],bv['policy'],f,binding); grades=check.checklist(cert,expected); mini=seal({k:cert['items'][k] for k in ('scope','decision')}); mg=check.checklist(mini,expected)
        tally(full,grades); tally(minimal,mg); groups[(arm,row['stratum'])].update({'snapshots':1,'full_correct':sum(x=='CORRECT' for x in grades.values()),'minimal_correct':sum(x=='CORRECT' for x in mg.values())})
        if any(x!='CORRECT' for x in grades.values()): failures.append({'identity':[w,sid,arm],'grades':grades})
        for name,target in MUTATIONS.items():
            key=(w,arm,name)
            if key in panel: continue
            changed=mutate(cert,name)
            if changed is None: continue
            panel.add(key); found=check.checklist(changed,expected)[target]!='CORRECT'; mutations[name]['detected' if found else 'missed']+=1
        preds.append(pr); certs.append(cert)
    for name in MUTATIONS: mutations[name]['inapplicable']=len(bw)*3-sum(mutations[name].values())
    comparison=compare(bb['predictions'],preds); errors=sum(v.get('missed',0) for v in mutations.values()); total=len(certs)*len(check.ITEMS)
    report={'version':VERSION,'scope':SCOPE,**FLAGS,'producer':producer(),'source_archives_sha256':SOURCE_PINS,'fit_sha256':fh,'legacy_fixed_comparison':historic,'representation_timeline':timeline,'enriched_cross_environment_comparison':comparison,'checklist_items':list(check.ITEMS),'full_checklist':totals(full),'minimal_checklist':totals(minimal),'snapshot_count':len(certs),'full_correct_fraction':sum(v['CORRECT'] for v in full.values())/total,'minimal_correct_fraction':sum(v['CORRECT'] for v in minimal.values())/total,'by_arm_stratum':[{'arm':arm,'stratum':g,**dict(x)} for (arm,g),x in sorted(groups.items())],'checklist_failures':len(failures),'failure_examples':failures[:20],'mutation_results':totals(mutations),'mutation_misses':errors,'certificates_sha256':digest(certs),'predictions_sha256':digest(preds),'gates':{'G03':'BLOCKED_ENRICHED_FUSION_CALIBRATION','G04':'BLOCKED_PROVENANCE_CHANNEL_AND_LIKELIHOOD_ADEQUACY','G05':'BLOCKED_NO_QUALIFIED_MATCHED_COVERAGE','G06':'REVIEW_REQUIRED_ENGINEERING_CHECKLIST_NOT_INDEPENDENT_S6_H4','G08':'REVIEW_REQUIRED','G11':'REVIEW_REQUIRED_HISTORICAL_SEQUENTIAL_AND_ADAPTIVE_EVIDENCE'},'limitations':['No new confirmatory S6 population or human study; checker is independently coded, not independently authored or externally authenticated.','Step 4.6 sequential full Windows predictions and four Step 4.5 divergent complete certificates absent from original audit; recover separately, no inferred equivalence.','Step 5.1 complementary audit remains open; Step 5.3 margin comparison is separate historical evidence.','No risk or likelihood requalification, no model changes, no reserved data generation.','Independent checker tolerance is not a cross-platform identity rule.']}
    report['engineering_status']='PASS' if not failures and not errors and timeline['correct']==timeline['snapshot_count'] and comparison['comparison_status']=='ENGINEERING_NUMERIC_EQUIVALENCE' and historic['comparison_status']=='ENGINEERING_NUMERIC_EQUIVALENCE' else 'REVIEW_REQUIRED'
    for name,obj in (('certificates.json',certs),('predictions.json',preds),('report.json',report)): (stage/name).write_bytes(canonical_bytes(obj))
    return report

def summary(report,verify=False):
    result={k:report[k] for k in ('engineering_status','snapshot_count','full_correct_fraction','minimal_correct_fraction','checklist_failures','mutation_misses','representation_timeline','enriched_cross_environment_comparison','legacy_fixed_comparison','mutation_results','gates','certificates_sha256','predictions_sha256')}
    result.update(result='PASS',report_sha256=digest(report),**FLAGS)
    if verify: result['verification_status']='EXPLANATION_QUALIFICATION_REPLAY_MATCH'
    return result

def qualify(config,paths,out):
    with fresh_bundle(out,(config,*paths.values())) as stage: report=compute(config,paths,stage)
    return summary(report)

def verify(config,paths,run,expected):
    import tempfile
    root=Path(run); raw=safe_file(root,'report.json').read_bytes(); p.require(sha(raw)==expected,'Report digest mismatch'); report=parse(raw)
    p.require({x.name for x in root.iterdir()}=={'certificates.json','predictions.json','report.json'},'Audit inventory mismatch')
    for name,key in (('certificates.json','certificates_sha256'),('predictions.json','predictions_sha256')): p.require(sha(safe_file(root,name).read_bytes())==report[key],'Audit member digest mismatch')
    with tempfile.TemporaryDirectory() as d:
        replay=compute(config,paths,Path(d)); p.require(replay==report and all(safe_file(root,n).read_bytes()==(Path(d)/n).read_bytes() for n in ('certificates.json','predictions.json','report.json')),'Explanation audit replay mismatch')
    return summary(report,True)
