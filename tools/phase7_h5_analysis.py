"""Step 7.6: paired trajectory Brier analysis, diagnostic only."""
import argparse,json,tempfile
from collections import Counter,defaultdict
from fractions import Fraction
from math import isfinite
from pathlib import Path
import numpy as np
try:
    from . import phase7_data_extraction as e, phase7_h1_analysis as h1
except ImportError:
    import phase7_data_extraction as e, phase7_h1_analysis as h1
L=e.lock; require=L.require; canonical=L.canonical; sha=L.sha
SCHEMA=L.ROOT/'analysis/phase7_h5_analysis_schema.json'
COMMIT75='57ac1da5a5cb52ff4e1cb3e569070a505aa36785'
AUDIT75='4de22a06e1262e75041bb106d8ad5aee3c56d68b1621b32665862dfe0ca6e79f'
REPORT75='d89f9226e7928b81b4e12a297546e957745a9825d6ed6888d9e0c6a74a9347d4'
STRATA=('ABRUPT','GRADUAL','RECURRENT'); PATTERNS=(*STRATA,'NO_DRIFT'); METHODS=e.ADAPTIVE; COMPARATORS=METHODS[1:]; PRIMARY='GUARDED_CUMULATIVE'; B=9999; SEED=20261208110002
TABLES=('adaptive_batches','adaptive_reports','frozen_stations','units','worlds')
FILES={'h5-report.json','h5-trajectory-diagnostics.jsonl','h5-batch-diagnostics.jsonl','bootstrap-draws.jsonl'}
ARITHMETIC='BINARY64_MULTIPLY_EXACT_SUM_ROUNDED_ONCE_THEN_DIVIDE'
POST=(3,4,5,6); ROLE='TRAIN_FEEDBACK'; STATUS='LOCAL_H5_DIAGNOSTIC_ANALYSIS_COMPLETE_NOT_CONFIRMATORY'
def schema_value():
    return {'version':'0.8.5','scope':L.SCOPE,'patterns':list(PATTERNS),'strata':list(STRATA),'methods':list(METHODS),'primary_method':PRIMARY,'reference':'STATIC','post_batches':list(POST),'role':ROLE,'draws':B,'seed':SEED,'files':sorted(FILES),'aggregation':'pool eligible reports within trajectory; equal trajectories within pattern; equal primary patterns','secondary':'static minus alternative policy; shared indices; no secondary p-values','control':'NO_DRIFT same batches and role, descriptive only','arithmetic_policy':ARITHMETIC}
def schema():
    require(L.parse(SCHEMA.read_bytes())==schema_value(),'H5 schema mismatch')
    require(L.source_matches('tools/phase7_h1_analysis.py','d6dc8f285ad41aa7db193a03a9a1e2c8ee4a267752b2849b1dfe9ef003cb5624',L.text_sha(h1.__file__)),'Locked H1 inference helper changed')
def seed(): return int(sha(canonical(['enriched-documentary-0.2',SEED,'H5']))[:16],16)
def eligible(row): return row['role']==ROLE and row['batch'] in POST and row['pattern'] in STRATA

def verify_inventory(z,m,a):
    require(set(a['inventory'])==set(m)-{'archive-manifest.json'},'Archive inventory mismatch')
    for n,v in a['inventory'].items():
        require(m[n].file_size==v['bytes'],'Member size mismatch: '+n)
        with z.open(m[n]) as f: require(L.stream_sha(f)==v['sha256'],'Member digest mismatch: '+n)

def verify_predecessor(path):
    with L.pinned_zip(path,AUDIT75) as z:
        m=L.members(z,12); a=L.read(z,m,'archive-manifest.json',strict=False); verify_inventory(z,m,a)
        require(a['git_commit']==COMMIT75 and a['h4_report_sha256']==REPORT75 and a['step7_2_archive_sha256']==h1.AUDIT72,'Step 7.5 binding mismatch')
        r=L.read(z,m,'data/h4-report.json',REPORT75); L.flags(r)
        require(r['H4']=='VETO_NO_TEST_NO_INTERVAL' and all(r[k] is None for k in ('estimate','interval','raw_p','adjusted_p')),'H4 veto changed')

class CompareSink:
    def __init__(self,tables): self.rows={k:iter(v) for k,v in tables.items()}; self.counts=Counter()
    def emit(self,k,row):
        require(next(self.rows[k],None)==row,'Primary/extraction row mismatch: '+k); self.counts[k]+=1
    def finish(self): require(all(next(v,None) is None for v in self.rows.values()),'Unmatched extracted rows')

class AdaptiveReader(e.Reader):
    def __init__(self,*args): super().__init__(*args); self.anchor=None
    def read(self,n):
        obj=super().read(n)
        if n.endswith('-predictions.json') and n.startswith('adaptive/'):
            states=obj['states']
            if self.anchor is None: self.anchor=states['STATIC']
            require(states['STATIC']==self.anchor,'Static state changed across trajectories')
            for s in states.values(): require(s['alert_threshold']==self.anchor['alert_threshold'] and s['model']['preprocessor']==self.anchor['model']['preprocessor'],'Threshold/preprocessor changed')
        return obj

def load(analysis_audit,extraction_audit,campaign_audit,predecessor_audit):
    c,a=e.load_parent(analysis_audit); h=c['frozen_analysis_verbatim']['H5']; req=c['implementation_requirements']['rng_stream_policy']
    require(h['contrast']=='STATIC_MINUS_GUARDED_CUMULATIVE' and h['post_batches']==list(POST) and h['primary_patterns']==list(STRATA) and h['control']=='NO_DRIFT' and h['sensitivity']==['SCHEDULED_CUMULATIVE','SCHEDULED_SLIDING_2','GUARDED_SLIDING_2'] and c['allocation']['adaptive_trajectories']==dict.fromkeys(PATTERNS,20) and c['analysis_seed']==SEED and c['frozen_analysis_verbatim']['contract']['bootstrap_draws']==B and req['strata_order']['H5']==list(STRATA),'H5 contract mismatch')
    verify_predecessor(predecessor_audit)
    with L.pinned_zip(extraction_audit,h1.AUDIT72) as z:
        m=L.members(z,19); am=L.read(z,m,'archive-manifest.json',strict=False); verify_inventory(z,m,am)
        require(am['git_commit']==h1.COMMIT72 and am['extraction_manifest_sha256']==h1.MANIFEST72 and am['analysis_lock_sha256']==e.LOCK71,'Extraction binding mismatch')
        mf=L.read(z,m,'data/extraction-manifest.json',h1.MANIFEST72); L.flags(mf)
        require(mf['result']=='PASS' and mf['analysis_population']=='PRIMARY_ONLY' and mf['scientific_inference_performed'] is False and mf['gate_status']==L.GATES and mf['rows']==e.EXPECTED and mf['H4_veto_ids']==L.VETO and mf['analysis_lock_sha256']==e.LOCK71 and mf['step6_3_archive_sha256']==c['source_pins']['step6_3_archive_sha256'],'Extraction scope mismatch')
        require(L.text_sha(e.SCHEMA)==mf['schema_sha256'] and L.source_matches('tools/phase7_data_extraction.py',mf['extractor_sha256'],L.text_sha(e.__file__)),'Extraction source changed')
        for n,v in mf['inventory'].items(): require({k:v[k] for k in ('bytes','sha256')}==am['inventory']['data/'+n],'Dataset inventory binding mismatch')
        tables={n:h1.read_table(z,m,mf,n+'.jsonl') for n in TABLES}
    tables['units']=[r for r in tables['units'] if r['kind']=='ADAPTIVE']; tables['worlds']=[r for r in tables['worlds'] if r['group'] in PATTERNS]
    p=c['source_pins']; sink=CompareSink(tables); checks=Counter()
    with L.pinned_zip(campaign_audit,p['step6_3_archive_sha256']) as z:
        m=L.members(z,19564); r=L.read(z,m,'primary/data/report.json',p['primary_report_sha256']); L.flags(r)
        require(r['result']=='PASS' and r['gate_status']==L.GATES and r['scientific_inference_performed'] is False,'Campaign scope mismatch')
        rd=AdaptiveReader(z,m,r); d=rd.read('design.json'); ec=rd.read('execution-contract.json'); require(e.digest(d)==p['design_sha256'] and e.digest(ec)==r['execution_contract_sha256'],'Campaign contract mismatch'); L.population(d,r)
        context=ec['operator_context']; adaptive_context=e.digest({**context,'policy':context['adaptive_policy']})
        for t,rec in zip(d['trajectories'],r['records'][869:]):
            uid=rec['unit_id']; n='ledger/'+uid+'-completed.json'; require(rd.read(n)==rec and rd.read('ledger/'+uid+'-started.json')=={'unit_id':uid,'kind':'ADAPTIVE','status':'STARTED'},'Adaptive ledger mismatch')
            sink.emit('units',{**rec,'ledger_source':rd.ref(n)}); e.adaptive(rd,sink,t,rec,adaptive_context,ec['initial_state_sha256'],checks)
        sink.finish()
    require(dict(sink.counts)=={'units':80,'worlds':1440,'adaptive_batches':480,'adaptive_reports':72151,'frozen_stations':4800} and dict(checks)=={'state_links':400,'adaptive_batches':480,'adaptive_labels':72151,'frozen_predictions':4800},'Adaptive replay denominator mismatch')
    return c,mf,tables,dict(checks)

def exact_sum(values):
    """Sum binary64 inputs exactly as dyadic rationals; round the sum once.

    This avoids platform libm and extended-precision double-rounding effects.
    The final division in mean retains the original sum-then-divide convention.
    """
    total=0; shift=0
    for v in values:
        require(isfinite(v),'Non-finite H5 arithmetic input')
        num,den=v.as_integer_ratio(); k=den.bit_length()-1
        if k>shift: total <<= k-shift; shift=k
        total += num << (shift-k)
    return float(Fraction(total,1<<shift))

def mean(values):
    require(len(values)>0,'Empty population: no H5 inference'); return exact_sum(values)/len(values)

def squared_error(probability,label):
    residual=probability-label
    return residual*residual
def losses(rows):
    require(bool(rows),'Empty TRAIN_FEEDBACK: no H5 inference')
    for r in rows:
        e.label_value(r['label']); require(set(r['methods'])==set(METHODS),'Unpaired methods')
        for v in r['methods'].values(): e.pred_values(v['score'],v['probability'],v['alert'])
    return {m:mean([squared_error(r['methods'][m]['probability'],r['label']) for r in rows]) for m in METHODS}
def gains(bs): return {m:bs['STATIC']-bs[m] for m in COMPARATORS}

def summarize(tables):
    u=e.index(tables['units'],('unit_id',)); b=e.index(tables['adaptive_batches'],('trajectory_id','batch')); w=e.index(tables['worlds'],('world_id',)); rows=tables['adaptive_reports']; e.index(rows,e.KEYS['adaptive_reports']); e.index(tables['frozen_stations'],e.KEYS['frozen_stations'])
    require(len(u)==80 and Counter(x['group'] for x in u.values())==dict.fromkeys(PATTERNS,20),'Trajectory population mismatch')
    by=defaultdict(list); counts=Counter(); roles=Counter(); primary=Counter(); wc=Counter()
    for r in rows:
        tid=r['trajectory_id']; batch=r['batch']; key=(tid,batch); world=w[(r['world_id'],)]
        require(key in b and world['unit_id']==tid and world['batch']==batch and world['role']==r['role'] and world['group']==r['pattern']==b[key]['pattern'] and r['phase']==b[key]['phase'],'Report identity mismatch')
        require(r['primary_H5'] is eligible(r),'Eligibility mismatch'); counts[r['pattern']]+=1; roles[r['role']]+=1; wc[r['world_id']]+=1
        if eligible(r): primary[r['pattern']]+=1
        if r['role']==ROLE: by[key].append(r)
    require(len(rows)==72151 and sum(primary.values())==11948 and all(wc[k[0]]==v['report_count'] for k,v in w.items()),'Report denominator mismatch')
    require(roles=={'TRAIN_FEEDBACK':24026,'CALIBRATION_FEEDBACK':24113,'GUARD_FEEDBACK':24012},'Role denominator mismatch')
    fcount=Counter(); frozen=Counter()
    for x in tables['frozen_stations']:
        require(x['failure'] is None and w[(x['world_id'],)]['role']==ROLE,'Frozen consensus failure'); fcount[(x['trajectory_id'],x['batch'])]+=1; frozen[(x['pattern'],x['decision']['OPERATIONAL']['status'])]+=1
    trajectories=[]; batches=[]; actions=defaultdict(Counter)
    for (tid,),unit in sorted(u.items()):
        g=unit['group']; require(unit['status']=='COMPLETED' and unit['prediction_failures']==unit['fit_failures']==0,'Failed trajectory: no inference')
        rr=[]; local=defaultdict(Counter)
        for n in range(1,7):
            x=b[tid,n]; rs=sorted(by[tid,n],key=lambda r:(r['world_id'],r['station_id'],r['report_id'])); require(fcount[tid,n]==10,'Frozen station denominator mismatch'); bs=losses(rs); require(x['pattern']==g,'Batch pattern mismatch')
            for m,act in x['actions'].items():
                require(act['reason']!='FIT_FAILED','Fit failure: no inference'); local[m][act['reason']]+=1; actions[g,m][act['reason']]+=1
            if n in POST: rr.extend(rs)
            batches.append({'trajectory_id':tid,'pattern':g,'batch':n,'phase':x['phase'],'level':x['level'],'reports':len(rs),'positive':sum(r['label'] for r in rs),'brier':bs,'gains_vs_static':gains(bs),'actions':x['actions'],'prediction_source':x['prediction_source'],'feedback_source':x['feedback_source'],'transition_source':x['transition_source']})
        bs=losses(rr); trajectories.append({'trajectory_id':tid,'pattern':g,'primary_H5':g in STRATA,'reports':len(rr),'positive':sum(r['label'] for r in rr),'brier':bs,'gains_vs_static':gains(bs),'action_reasons':{m:dict(local[m]) for m in METHODS},'trajectory_sha256':unit['score_sha256']})
    require(len(batches)==480 and len(trajectories)==80,'Output denominator mismatch')
    groups={g:[x for x in trajectories if x['pattern']==g] for g in PATTERNS}; summary={}
    for g,tt in groups.items():
        summary[g]={'trajectories':len(tt),'all_role_reports':counts[g],'post_train_reports':sum(x['reports'] for x in tt),'post_train_positive':sum(x['positive'] for x in tt),'mean_brier':{m:mean([x['brier'][m] for x in tt]) for m in METHODS},'mean_gain':{m:mean([x['gains_vs_static'][m] for x in tt]) for m in COMPARATORS},'gain_signs':{m:{'positive':sum(x['gains_vs_static'][m]>0 for x in tt),'zero':sum(x['gains_vs_static'][m]==0 for x in tt),'negative':sum(x['gains_vs_static'][m]<0 for x in tt)} for m in COMPARATORS},'action_reasons':{m:dict(actions[g,m]) for m in METHODS},'frozen_operational_status':{k[1]:v for k,v in frozen.items() if k[0]==g},'batches':[]}
        for n in range(1,7):
            bb=[x for x in batches if x['pattern']==g and x['batch']==n]; summary[g]['batches'].append({'batch':n,'phase':bb[0]['phase'],'level':bb[0]['level'],'reports':sum(x['reports'] for x in bb),'mean_brier':{m:mean([x['brier'][m] for x in bb]) for m in METHODS},'mean_gain':{m:mean([x['gains_vs_static'][m] for x in bb]) for m in COMPARATORS}})
    return trajectories,batches,groups,summary

def bootstrap(groups,stream):
    rng=np.random.Generator(np.random.PCG64(seed())); draws={m:[] for m in COMPARATORS}
    for j in range(B):
        indices={}; values={m:[] for m in COMPARATORS}
        for g in STRATA:
            tt=groups[g]; idx=rng.integers(0,len(tt),size=len(tt)).tolist(); indices[g]=sha(canonical(idx))
            for m in COMPARATORS: values[m].append(mean([tt[i]['gains_vs_static'][m] for i in idx]))
        contrasts={m:mean(values[m]) for m in COMPARATORS}
        for m,v in contrasts.items(): draws[m].append(v)
        stream.write(canonical({'draw':j,'sample_indices_sha256':indices,'contrasts':contrasts}))
    return draws

def analyze(analysis_audit,extraction_audit,campaign_audit,predecessor_audit,out):
    schema(); c,mf,tables,checks=load(analysis_audit,extraction_audit,campaign_audit,predecessor_audit); tt,bb,groups,summary=summarize(tables)
    for name,rr in [('h5-trajectory-diagnostics.jsonl',tt),('h5-batch-diagnostics.jsonl',bb)]:
        with (out/name).open('xb') as f:
            for x in rr: f.write(canonical(x))
    with (out/'bootstrap-draws.jsonl').open('xb') as f: draws=bootstrap(groups,f)
    comparisons={}
    for m in COMPARATORS:
        effects={g:summary[g]['mean_gain'][m] for g in STRATA}; comparisons[m]={'by_pattern':effects,**h1.infer(mean(list(effects.values())),draws[m],m==PRIMARY)}
    provenance={'source_commit':COMMIT75,'step7_5_archive_sha256':AUDIT75,'step7_2_archive_sha256':h1.AUDIT72,'extraction_manifest_sha256':h1.MANIFEST72,'step7_1_archive_sha256':e.AUDIT71,'analysis_lock_sha256':e.LOCK71,'step6_3_archive_sha256':c['source_pins']['step6_3_archive_sha256'],'dataset_sha256':{n:mf['inventory'][n+'.jsonl']['sha256'] for n in TABLES}}
    base={'version':'0.8.5','result':'PASS','status':STATUS,'scope':L.SCOPE,**L.FLAGS,'gate_status':L.GATES,'analysis_population':'PRIMARY_ONLY','arithmetic_policy':ARITHMETIC,'scientific_inference_performed':True,'confirmatory_inference_performed':False,**provenance}
    report={**base,'worlds_generated':0,'model_fits':0,'primary_method':PRIMARY,'reference':'STATIC','primary_trajectories':60,'primary_reports':11948,'seed':SEED,'derived_seed':seed(),'strata_order':list(STRATA),'trajectory_order':{g:[x['trajectory_id'] for x in groups[g]] for g in STRATA},'comparisons':comparisons,'patterns':summary,'primary_mean_brier':{m:mean([summary[g]['mean_brier'][m] for g in STRATA]) for m in METHODS},'source_reconciliation':checks,'holm_status':'DEFERRED_FIXED_FIVE_SLOTS_STEP_7_7','qualification':'NO_GO','H2':'HISTORICAL_ONLY','H3':'NOT_ESTIMABLE','H4':'VETO_NO_TEST_NO_INTERVAL','limitations':['Synthetic complete delayed feedback; relative predictive Brier loss, not operational calibration or improved consensus.','NO_DRIFT and batch curves descriptive; no secondary p-values.','Primary contrast pools reports within trajectory over batches 3–6, no intermediate rounding, equal trajectory and pattern weights.','Sensitivity contrasts use identical draws. No new model fitting, threshold selection or consensus computation.','G11 remains unresolved.']}
    (out/'h5-report.json').write_bytes(canonical(report)); inv={}
    for n in sorted(FILES):
        p=out/n
        with p.open('rb') as f: inv[n]={'bytes':p.stat().st_size,'sha256':L.stream_sha(f)}
    manifest={**base,'schema_sha256':L.text_sha(SCHEMA),'analyzer_sha256':L.text_sha(__file__),'h1_inference_helper_sha256':L.text_sha(h1.__file__),'environment':L.environment(),'inventory':inv}
    (out/'h5-manifest.json').write_bytes(canonical(manifest)); return report,manifest

def compare(original,replay,expected):
    names=FILES|{'h5-manifest.json'}; require({p.name for p in original.iterdir()}==names and {p.name for p in replay.iterdir()}==names,'H5 inventory mismatch'); require(sha(L.safe_file(original/'h5-manifest.json').read_bytes())==expected,'Expected manifest mismatch')
    for n in sorted(names):
        with L.safe_file(original/n).open('rb') as a,(replay/n).open('rb') as b: require(L.stream_sha(a)==L.stream_sha(b),'H5 replay mismatch: '+n)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('analyze','verify'):
        s=sub.add_parser(cmd)
        for k in ('analysis-audit','extraction-audit','campaign-audit','predecessor-audit','out'): s.add_argument('--'+k,required=True)
        if cmd=='verify': s.add_argument('--expected-manifest-sha256',required=True)
    a=p.parse_args(); inputs=(a.analysis_audit,a.extraction_audit,a.campaign_audit,a.predecessor_audit); out=e.safe_output(a.out,inputs,a.command=='analyze')
    if a.command=='analyze':
        out.parent.mkdir(parents=True,exist_ok=True); out.mkdir(); report,manifest=analyze(*inputs,out)
    else:
        with tempfile.TemporaryDirectory(prefix='phase76-replay-',dir=out.parent) as tmp:
            report,manifest=analyze(*inputs,Path(tmp)); compare(out,Path(tmp),a.expected_manifest_sha256)
    result={'result':'PASS','version':'0.8.5','status':STATUS,'manifest_sha256':sha(canonical(manifest)),'report_sha256':manifest['inventory']['h5-report.json']['sha256'],'primary':report['comparisons'][PRIMARY],'scientific_qualification':False,'confirmatory_inference_performed':False}
    if a.command=='verify': result['verification_status']='LOCAL_H5_REPLAY_MATCH_NOT_CONFIRMATORY'
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
if __name__=='__main__': main()
