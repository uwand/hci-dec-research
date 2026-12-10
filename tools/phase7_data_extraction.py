"""Step 7.2: deterministic, read-only-source analytical extraction; no inference."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
import math
from pathlib import Path
import tempfile
import sys

# CLI and repository test imports both supported.
try:
    from . import phase7_analysis_lock as lock
except ImportError:
    import phase7_analysis_lock as lock

ROOT = lock.ROOT
SCHEMA = ROOT / 'analysis/phase7_extraction_schema.json'
AUDIT71 = 'a44c98d40c6d33352576dc1be1dd892413cabbd6a26bfeb93a50ef2996e535d5'
LOCK71 = '28a76c439b205b64994f7941b48332919ac9e7d8b273f77201f790ccd2d8973d'
COMMIT71 = '4b04a18fcbd5a4bec77f3498c44a1f8cec3b522c'
FIXED = ('ENRICHED_FUSION','ENRICHED_LOGIT','ENRICHED_SVM','LEGACY_PROXY_LOGIT')
ADAPTIVE = ('STATIC','GUARDED_CUMULATIVE','GUARDED_SLIDING_2','SCHEDULED_CUMULATIVE','SCHEDULED_SLIDING_2')
CATEGORIES = ('scope','documents','provenance','hypotheses','risk','observations','posterior','decision','qualification')
MUTATIONS = dict(zip(('bad_scope','bad_future_reference','bad_document_phase','false_provenance','infeasible_hypothesis','risk_alert','wrong_assignment','wrong_probability','wrong_bound','outside_omitted','wrong_decision','wrong_version','qualified_without_basis','missing_provenance','missing_posterior'),('scope','documents','documents','provenance','hypotheses','risk','observations','posterior','posterior','posterior','decision','scope','qualification','provenance','posterior')))
KEYS = {'units':('unit_id',), 'worlds':('world_id',), 'fixed_snapshots':('world_id','station_id','arm','cutoff'), 'risk_reports':('world_id','station_id','report_id'), 'h4_worlds':('world_id',), 'h4_snapshots':('world_id','station_id','arm','cutoff'), 'h4_mutation_cells':('world_id','arm','cutoff','mutation'), 'adaptive_batches':('trajectory_id','batch'), 'adaptive_reports':('trajectory_id','batch','world_id','station_id','report_id'), 'frozen_stations':('trajectory_id','batch','world_id','station_id')}
EXPECTED = {'units':949,'worlds':2309,'fixed_snapshots':22100,'risk_reports':21358,'h4_worlds':447,'h4_snapshots':17880,'h4_mutation_cells':26820,'adaptive_batches':480,'adaptive_reports':72151,'frozen_stations':4800}
require = lock.require
canonical = lock.canonical
sha = lock.sha

def digest(obj): return sha(canonical(obj))

def index(items, fields):
    out = {tuple(x[k] for k in fields): x for x in items}
    require(len(out)==len(items), 'Duplicate observation key')
    return out

def finite(v): return type(v) in (int,float) and math.isfinite(v)

def pred_values(score, probability, alert):
    require(finite(score) and finite(probability) and 0<=probability<=1 and type(alert) is bool, 'Invalid predictive value')

def label_value(v):
    require(type(v) is int and v in (0,1), 'Invalid label')
    return v

def load_parent(path):
    c=lock.contract()
    with lock.pinned_zip(path,AUDIT71) as z:
        m=lock.members(z,9); manifest=lock.read(z,m,'archive-manifest.json',strict=False)
        inv=manifest['inventory']; require(set(inv)==set(m)-{'archive-manifest.json'},'Step 7.1 manifest inventory mismatch')
        for n,spec in inv.items():
            b=z.read(m[n]); require(spec=={'bytes':len(b),'sha256':sha(b)},'Step 7.1 manifest member mismatch: '+n)
        a=lock.read(z,m,'analysis-lock.json',LOCK71); lock.flags(a)
        require(manifest['git_commit']==COMMIT71 and manifest['analysis_lock_sha256']==LOCK71 and manifest['scientific_qualification'] is False,'Step 7.1 manifest binding mismatch')
        require(a['status']=='LOCAL_ANALYSIS_CONTRACT_LOCKED_NOT_CONFIRMATORY' and a['result']=='PASS' and a['source_pins']==c['source_pins'] and a['analysis_population']=='PRIMARY_ONLY' and a['gate_status']==lock.GATES and a['history']['historical_archive_count']==13 and a['history']['frozen_source_count']==109,'Analysis lock binding mismatch')
        require(a['H2']=='HISTORICAL_ONLY' and a['H3']=='NOT_ESTIMABLE' and a['H4']=='VETO_NO_TEST_NO_INTERVAL' and a['analysis_metrics_computed']==a['worlds_generated']==a['model_fits']==0 and a['scientific_inference_performed'] is False,'Analysis lock restrictions changed')
        require(lock.source_matches('analysis/phase7_analysis_contract.json',a['contract_sha256'],lock.text_sha(lock.CONTRACT)) and lock.source_matches('tools/phase7_analysis_lock.py',a['verifier_sha256'],lock.text_sha(lock.__file__)),'Step 7.1 local source changed')
        return c,a

class Reader:
    def __init__(self,z,m,report): self.z=z; self.m=m; self.inv=report['inventory']; self.used=set()
    def read(self,n):
        require(n in self.inv,'Unregistered primary artifact: '+n)
        spec=self.inv[n]; full='primary/data/'+n
        require(full in self.m and self.m[full].file_size==spec['bytes'],'Primary artifact size mismatch: '+n)
        obj=lock.read(self.z,self.m,full,spec['sha256']); self.used.add(n); return obj
    def ref(self,n,position=None):
        r={'member':'primary/data/'+n,'sha256':self.inv[n]['sha256']}
        if position is not None: r['position']=position
        return r

class Sink:
    def __init__(self,directory,stack):
        self.directory=directory; self.keys={k:set() for k in KEYS}; self.files={k:stack.enter_context((directory/(k+'.jsonl')).open('xb')) for k in KEYS}
        self.counts=Counter()
    def emit(self,table,row):
        key=tuple(row[k] for k in KEYS[table]); require(key not in self.keys[table],'Duplicate output key: '+table)
        self.keys[table].add(key); self.files[table].write(canonical(row)); self.counts[table]+=1

def sources(rd,prefix,wid,ph,rh):
    pn=prefix+'public/'+wid+'.json'; hn=prefix+'released/'+wid+'.json'
    pub=rd.read(pn); hid=rd.read(hn)
    require(digest(pub)==ph and digest(hid)==rh and pub['world_id']==hid['world_id']==wid,'World source binding mismatch')
    pi=index(pub['stations'],('station_id',)); hi=index(hid['stations'],('station_id',)); require(set(pi)==set(hi) and len(pi)==10,'Station inventory mismatch')
    labels={}; truth={}
    for k,s in hi.items():
        rr=index(s['reports'],('id',)); pp=index(pi[k]['reports'],('id',)); require(set(rr)==set(pp),'Public/released report mismatch')
        truth[(wid,k[0])]=s['truth']
        for rid,x in rr.items():
            require(type(x['intentional']) is bool,'Invalid intentional label'); labels[(wid,k[0],rid[0])]=int(x['intentional'])
    return labels,truth,rd.ref(pn),rd.ref(hn)

def check_grades(full, minimal):
    if full is None or minimal is None: return False
    require(set(full)==set(minimal)==set(CATEGORIES),'Invalid H4 grade inventory')
    require(all(x in ('CORRECT','INCORRECT','MISSING') for x in [*full.values(),*minimal.values()]),'Invalid H4 grade')
    return all(full[k]==minimal[k] for k in ('scope','decision')) and all(minimal[k]=='MISSING' for k in set(CATEGORIES)-{'scope','decision'}) and all(v=='CORRECT' for v in full.values())

def fixed(rd,sink,w,rec,context_hash,checks):
    wid=w['world_id']; group=w['regime']; pn='worlds/'+wid+'-predictions.json'; sn='worlds/'+wid+'-score.json'; c=rd.read(pn); s=rd.read(sn)
    require(c['world_id']==s['world_id']==wid and c['regime']==s['regime']==group and c['plan_sha256']==context_hash and c['prediction_tick']<s['release_tick'] and s['commit_sha256']==digest(c) and rec['score_sha256']==digest(s),'Fixed commitment mismatch')
    labels,truth,public_ref,hidden_ref=sources(rd,'',wid,c['public_sha256'],c['restricted_sha256'])
    sink.emit('worlds',{'world_id':wid,'unit_id':wid,'group':group,'role':w['role'],'batch':None,'station_count':len(truth),'report_count':len(labels),'public':public_ref,'released':hidden_ref,'nominal_counts':s['nominal_counts'],'score_source':rd.ref(sn)})
    expected={(k[1],arm,tick) for k in truth for arm in (('NOISY','LATE') if group=='S6' else ('RICH',)) for tick in ((50,1000) if group=='S6' else (1000,))}; seen=set(); risks=[]; failed=0; veto=False; missing=False
    for i,row in enumerate(c['rows']):
        pr=row['prediction']; sid=pr['station_id']; arm=pr['arm']; tick=row['cutoff']; key=(sid,arm,tick)
        require(pr['world_id']==wid and key in expected and key not in seen,'Fixed snapshot identity mismatch'); seen.add(key); failed+=int(pr['failure'] is not None)
        common={'world_id':wid,'station_id':sid,'arm':arm,'cutoff':tick,'group':group,'snapshot_sha256':pr['snapshot_sha256'],'failure':pr['failure'],'prediction_source':rd.ref(pn,{'rows':i})}
        sink.emit('fixed_snapshots',{**common,'truth':truth[(wid,sid)],'released':hidden_ref,'decisions':{k:pr[k] for k in ('B1','FORCED','OPERATIONAL','SELECTIVE_0.50','SELECTIVE_0.70','SELECTIVE_0.90','documentary_only','grid')}})
        if group!='S6':
            for j,x in enumerate(pr['risk']):
                k=(wid,sid,x['report_id']); require(k in labels,'Orphan fixed risk report')
                require(all(set(x[q])==set(FIXED) for q in ('scores','probabilities','alerts')),'Fixed method pairing mismatch')
                for m in FIXED: pred_values(x['scores'][m],x['probabilities'][m],x['alerts'][m])
                risk={'station_id':sid,'report_id':x['report_id'],'label':labels[k],**{q:x[q] for q in ('scores','probabilities','alerts')}}; risks.append(risk)
                sink.emit('risk_reports',{'world_id':wid,'group':group,'primary_H1':group in ('S1','S2'),**risk,'prediction_source':rd.ref(pn,{'rows':i,'risk':j}),'released':hidden_ref,'score_source':rd.ref(sn,{'risk_rows':len(risks)-1})})
        else:
            absent= row['certificate'] is None or row['grades'] is None or row['minimal_grades'] is None
            missing |= row['certificate'] is None
            ok=not absent and check_grades(row['grades'],row['minimal_grades']) and pr['failure'] is None
            veto |= not ok
            sink.emit('h4_snapshots',{**common,'certificate_sha256':None if row['certificate'] is None else digest(row['certificate']),'full_grades':row['grades'],'minimal_grades':row['minimal_grades'],'world_veto':rec['H4_veto'],'snapshot_failure':not ok})
    require(seen==expected and risks==s['risk_rows'] and failed==s['prediction_failures']==rec['prediction_failures'],'Fixed coverage/label/failure mismatch')
    if group!='S6': require(set((wid,x['station_id'],x['report_id']) for x in risks)==set(labels) and len(risks)==len(labels),'Missing fixed risk observation')
    checks.update(fixed_snapshots=len(seen),risk_labels=len(risks))
    if group=='S6':
        panel=index(c['mutation_panel'],('arm','cutoff','mutation')); counts={}; missed=0
        for key,x in panel.items():
            arm,tick,name=key; require(name in MUTATIONS and x['target']==MUTATIONS[name] and (x['station_id'],arm,tick) in seen and x['grade'] in ('CORRECT','MISSING','INCORRECT'),'Invalid mutation identity/grade')
            counts.setdefault(name,Counter())['missed' if x['grade']=='CORRECT' else 'detected']+=1; missed+=int(x['grade']=='CORRECT')
        require(counts==c['mutations']==s['mutations'],'Mutation count mismatch'); veto|=bool(missed); h=s['H4']
        require(h['veto']==rec['H4_veto']==veto and bool(h['failures'])==veto and h['snapshots']==len(seen) and h['mutation_applicable']==len(panel) and h['mutation_missed']==missed and h['mutation_unexercised_cells']==60-len(panel) and h['mutation_not_applicable']==(None if missing else 60-len(panel)),'H4 veto/denominator mismatch')
        for arm in ('NOISY','LATE'):
            for tick in (50,1000):
                for name,target in MUTATIONS.items():
                    x=panel.get((arm,tick,name)); sink.emit('h4_mutation_cells',{'world_id':wid,'arm':arm,'cutoff':tick,'mutation':name,'target':target,'status':('UNEXERCISED_UNKNOWN' if missing else 'NOT_APPLICABLE') if x is None else ('MISSED' if x['grade']=='CORRECT' else 'DETECTED'),'record':x,'prediction_source':rd.ref(pn)})
        sink.emit('h4_worlds',{'world_id':wid,'veto':veto,**{k:h[k] for k in ('failures','snapshots','mutation_applicable','mutation_missed','mutation_unexercised_cells','mutation_not_applicable')},'score_source':rd.ref(sn)})
        checks.update(H4_snapshots=len(seen),mutations=len(panel))
    else: require(not c['mutation_panel'] and not c['mutations'] and not rec['H4_veto'],'Unexpected H4 payload')

def adaptive(rd,sink,t,rec,context_hash,initial_hash,checks):
    tid=t['trajectory_id']; pattern=t['pattern']; prefix='adaptive/'+tid+'/'; tn=prefix+'trajectory.json'; result=rd.read(tn)
    require(result['trajectory_id']==tid and result['pattern']==pattern and result['initial_state_sha256']==initial_hash and digest(result)==rec['score_sha256'] and len(result['batches'])==6,'Trajectory binding mismatch')
    previous=None; next_states=None; failed=fit_failed=0
    for b,saved in zip(t['batches'],result['batches']):
        batch=b['batch']; stem=prefix+f'batch-{batch:02d}'; pn=stem+'-predictions.json'; fn=stem+'-feedback.json'; trn=stem+'-transition.json'; c=rd.read(pn); f=rd.read(fn); tr=rd.read(trn)
        require(tr==saved and c['trajectory_id']==tid and c['batch']==tr['batch']==batch and c['plan_sha256']==context_hash and c['predict_tick']==tr['predict_tick']==b['predict_tick']<tr['release_tick']==b['release_tick'] and tr['phase']==b['phase'] and tr['level']==b['level'],'Adaptive temporal binding mismatch')
        require(all(set(x)==set(ADAPTIVE) for x in (c['states'],c['predictions'],tr['actions'],tr['next_states'])),'Adaptive method inventory mismatch')
        if next_states is None:
            require(all(digest(s)==initial_hash for s in c['states'].values()),'Adaptive reset mismatch')
            previous=digest({'initial':c['states']['STATIC'],'trajectory_id':tid,'plan':context_hash})
        else:
            require(c['states']==next_states,'Adaptive state continuity mismatch'); checks['state_links']+=1
        ch=digest(c); require(c['previous_sha256']==previous and tr['commit_sha256']==ch and tr['feedback_sha256']==digest(f),'Adaptive commitment chain mismatch')
        roles={w['world_id']:w['role'] for w in b['worlds']}; require(len(c['sources'])==len(roles)==3 and {x['world_id']:x['role'] for x in c['sources']}==roles,'Adaptive world inventory mismatch')
        labels={}; truth={}; refs={}
        for x in c['sources']:
            wid=x['world_id']; ll,tt,pr,hr=sources(rd,prefix,wid,x['public_sha256'],x['restricted_sha256']); labels.update(ll); truth.update(tt); refs[wid]=hr
            sink.emit('worlds',{'world_id':wid,'unit_id':tid,'group':pattern,'role':roles[wid],'batch':batch,'station_count':len(tt),'report_count':len(ll),'public':pr,'released':hr,'nominal_counts':None,'score_source':rd.ref(tn)})
        rows=c['rows']; idx=index(rows,('world_id','station_id','report_id')); require(set(idx)==set(labels) and len(rows)==len(f) and all(len(c['predictions'][m])==len(rows) for m in ADAPTIVE),'Adaptive paired denominator mismatch')
        for j,(row,feedback) in enumerate(zip(rows,f)):
            k=tuple(row[x] for x in ('world_id','station_id','report_id')); wid,sid,rid=k; role=roles[wid]
            require(row['role']==role and feedback=={'feature_sha256':digest(row),'label':labels[k],'role':role,'commit_sha256':ch,'release_tick':b['release_tick']},'Adaptive feedback binding mismatch'); label_value(feedback['label'])
            methods={m:c['predictions'][m][j] for m in ADAPTIVE}
            for v in methods.values():
                require(set(v)=={'score','probability','alert'},'Adaptive prediction fields mismatch'); pred_values(v['score'],v['probability'],v['alert'])
            sink.emit('adaptive_reports',{'trajectory_id':tid,'pattern':pattern,'batch':batch,'phase':b['phase'],'world_id':wid,'station_id':sid,'report_id':rid,'role':role,'primary_H5':pattern!='NO_DRIFT' and batch>=3 and role=='TRAIN_FEEDBACK','label':feedback['label'],'methods':methods,'snapshot_sha256':row['snapshot_sha256'],'prediction_source':rd.ref(pn,{'rows':j,'predictions':j}),'feedback_source':rd.ref(fn,j),'released':refs[wid]})
        frozen=index(c['shared_station_decisions'],('world_id','station_id')); require(set(frozen)=={(wid,sid) for wid,sid in truth if roles[wid]=='TRAIN_FEEDBACK'},'Frozen station denominator mismatch')
        for j,x in enumerate(c['shared_station_decisions']):
            wid=x['world_id']; sid=x['station_id']; pr=x['frozen_prediction']; require(pr['world_id']==wid and pr['station_id']==sid and pr['snapshot_sha256']==x['snapshot_sha256'] and digest(pr)==x['frozen_prediction_sha256'] and {k:pr[k] for k in x['decision']}==x['decision'] and pr['grid']['L0.70_M0.10']==x['robust'] and pr['failure']==x['failure'],'Frozen prediction binding mismatch')
            failed+=int(x['failure'] is not None)
            sink.emit('frozen_stations',{'trajectory_id':tid,'pattern':pattern,'batch':batch,'world_id':wid,'station_id':sid,'truth':truth[(wid,sid)],'decision':x['decision'],'robust':x['robust'],'failure':x['failure'],'snapshot_sha256':x['snapshot_sha256'],'frozen_prediction_sha256':x['frozen_prediction_sha256'],'prediction_source':rd.ref(pn,{'shared_station_decisions':j}),'released':refs[wid]})
        for m in ADAPTIVE:
            action=tr['actions'][m]; require(action['before_sha256']==digest(c['states'][m]) and action['after_sha256']==digest(tr['next_states'][m]),'Adaptive action binding mismatch')
            if m=='STATIC' or batch==6: require(action['action']=='RETAIN' and c['states'][m]==tr['next_states'][m],'Static or terminal state changed')
            fit_failed+=int(action['reason']=='FIT_FAILED')
        next_states=tr['next_states']; previous=digest({k:v for k,v in tr.items() if k!='transition_sha256'}); require(tr['transition_sha256']==previous,'Transition digest mismatch')
        sink.emit('adaptive_batches',{'trajectory_id':tid,'pattern':pattern,'batch':batch,'phase':b['phase'],'level':b['level'],'predict_tick':b['predict_tick'],'release_tick':b['release_tick'],'previous_sha256':c['previous_sha256'],'transition_sha256':previous,'actions':tr['actions'],'prediction_source':rd.ref(pn),'feedback_source':rd.ref(fn),'transition_source':rd.ref(trn),'trajectory_source':rd.ref(tn,{'batches':batch-1})})
        checks.update(adaptive_batches=1,adaptive_labels=len(f),frozen_predictions=len(frozen))
    require(failed==result['prediction_failures']==rec['prediction_failures'] and fit_failed==rec['fit_failures'] and not rec['H4_veto'],'Adaptive failure ledger mismatch')

def schema():
    obj=lock.parse(SCHEMA.read_bytes()); require(obj['keys']=={k:list(v) for k,v in KEYS.items()} and obj['expected_rows']==EXPECTED and obj['scope']==lock.SCOPE,'Extraction schema mismatch'); return obj

def extract(campaign,parent,directory):
    schema(); contract,a=load_parent(parent); p=contract['source_pins']; checks=Counter(dict.fromkeys(lock.CHECKS,0)); counts=Counter(); eligible=Counter()
    with lock.pinned_zip(campaign,p['step6_3_archive_sha256']) as z:
        m=lock.members(z,19564); r=lock.read(z,m,'primary/data/report.json',p['primary_report_sha256']); lock.flags(r)
        require(r['status']=='FINAL_DIAGNOSTIC_COMPLETE_NOT_CONFIRMATORY' and r['result']=='PASS' and r['gate_status']==lock.GATES and r['scientific_inference_performed'] is False,'Primary report scope mismatch')
        rd=Reader(z,m,r); d=rd.read('design.json'); ec=rd.read('execution-contract.json'); require(digest(d)==p['design_sha256'] and digest(ec)==r['execution_contract_sha256'],'Execution contract mismatch'); lock.population(d,r)
        context=ec['operator_context']; fixed_context=digest(context); adaptive_context=digest({**context,'policy':context['adaptive_policy']})
        with ExitStack() as stack:
            sink=Sink(directory,stack)
            for rec,w in zip(r['records'],d['worlds']+d['trajectories']):
                uid=rec['unit_id']; started='ledger/'+uid+'-started.json'; completed='ledger/'+uid+'-completed.json'; require(rd.read(started)=={'unit_id':uid,'kind':rec['kind'],'status':'STARTED'} and rd.read(completed)==rec,'Unit ledger mismatch')
                sink.emit('units',{**rec,'ledger_source':rd.ref(completed)}); counts[rec['group']]+=1
                if rec['kind']=='FIXED': fixed(rd,sink,w,rec,fixed_context,checks)
                else: adaptive(rd,sink,w,rec,adaptive_context,ec['initial_state_sha256'],checks)
            require(dict(sink.counts)==EXPECTED,'Extraction row counts mismatch'); require(dict(checks)==lock.CHECKS,'Structural denominator mismatch')
        require(rd.used==set(r['inventory']),'Unconsumed primary artifact inventory: '+str(sorted(set(r['inventory'])-rd.used)[:10]))
    for table,flag,group in [('risk_reports','primary_H1','group'),('adaptive_reports','primary_H5','pattern')]:
        with (directory/(table+'.jsonl')).open('rb') as f:
            for line in f:
                row=lock.parse(line); eligible[f'{table}:{row[group]}']+=1
                if row[flag]: eligible[flag]+=1
                if table=='adaptive_reports': eligible['adaptive_role:'+row['role']]+=1
    inv={}
    for path in sorted(directory.glob('*.jsonl')):
        with path.open('rb') as f: inv[path.name]={'sha256':lock.stream_sha(f),'bytes':path.stat().st_size,'rows':EXPECTED[path.stem]}
    manifest={'version':'0.8.1','result':'PASS','status':'LOCAL_DIAGNOSTIC_DATASETS_VALIDATED_NO_INFERENCE','scope':lock.SCOPE,'analysis_population':'PRIMARY_ONLY','source_commit':COMMIT71,'step7_1_archive_sha256':AUDIT71,'analysis_lock_sha256':LOCK71,'step6_3_archive_sha256':p['step6_3_archive_sha256'],'primary_report_sha256':p['primary_report_sha256'],'schema_sha256':lock.text_sha(SCHEMA),'extractor_sha256':lock.text_sha(__file__),'gate_status':lock.GATES,**lock.FLAGS,'worlds_generated':0,'model_fits':0,'analysis_metrics_computed':0,'scientific_inference_performed':False,'H2':'HISTORICAL_ONLY','H3':'NOT_ESTIMABLE','H4':'VETO_NO_TEST_NO_INTERVAL','historical_report_references':a['history']['selected_H2_H3_reports'],'historical_reports_reopened':False,'H4_veto_ids':a['campaign']['H4_veto_ids'],'consumed_primary_inventory':len(rd.used),'structural_checks':dict(checks),'rows':EXPECTED,'unit_groups':dict(counts),'eligibility_counts':dict(eligible),'inventory':inv}
    with (directory/'extraction-manifest.json').open('xb') as f: f.write(canonical(manifest))
    return manifest

def safe_output(path,inputs,fresh):
    p=Path(path).absolute(); require(p.resolve()==p and p.is_relative_to(ROOT/'outputs') and p!=ROOT/'outputs','Unsafe output path (must be below outputs/)')
    for item in inputs:
        x=Path(item).resolve(); require(not p.is_relative_to(x) and not x.is_relative_to(p),'Output overlaps input')
    require(not p.exists() if fresh else p.is_dir(),'Output must be fresh' if fresh else 'Output missing'); return p

def compare(original,replay,expected):
    names={p.name for p in replay.iterdir()}; require({p.name for p in original.iterdir()}==names,'Dataset inventory mismatch')
    require(sha(lock.safe_file(original/'extraction-manifest.json').read_bytes())==expected,'Expected manifest SHA-256 mismatch')
    for n in sorted(names):
        with lock.safe_file(original/n).open('rb') as a, (replay/n).open('rb') as b: require(lock.stream_sha(a)==lock.stream_sha(b),'Dataset replay mismatch: '+n)

def main():
    parser=argparse.ArgumentParser(description=__doc__); subs=parser.add_subparsers(dest='command',required=True)
    for cmd in ('extract','verify'):
        s=subs.add_parser(cmd)
        for k in ('campaign-audit','analysis-audit','out'): s.add_argument('--'+k,required=True)
        if cmd=='verify': s.add_argument('--expected-manifest-sha256',required=True)
    args=parser.parse_args(); inputs=(args.campaign_audit,args.analysis_audit); out=safe_output(args.out,inputs,args.command=='extract')
    if args.command=='extract':
        out.parent.mkdir(parents=True,exist_ok=True); out.mkdir(); result=extract(*inputs,out)
    else:
        with tempfile.TemporaryDirectory(prefix='phase72-replay-',dir=out.parent) as tmp:
            result=extract(*inputs,Path(tmp)); compare(out,Path(tmp),args.expected_manifest_sha256)
    result={**result,'manifest_sha256':digest(result)}
    if args.command=='verify': result['verification_status']='LOCAL_EXTRACTION_REPLAY_MATCH_NO_INFERENCE'
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))

if __name__=='__main__': main()
