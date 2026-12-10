"""Step 7.3: pinned primary-only H1 diagnostic analysis; no qualification."""
import argparse
from collections import Counter, defaultdict
from math import fsum, sqrt, floor, ceil, log, log1p
from statistics import stdev
from pathlib import Path
import json
import tempfile
import numpy as np
try:
    from . import phase7_data_extraction as e
except ImportError:
    import phase7_data_extraction as e

L=e.lock; require=L.require; canonical=L.canonical; sha=L.sha
ROOT=L.ROOT
SCHEMA=ROOT/'analysis/phase7_h1_analysis_schema.json'
AUDIT72='e5e971d3d4418ce194eb2de8458747fe82445e187f64b82cd35af59223028fd2'
MANIFEST72='ffa7ed1107bb7b587960be917f05eaea3cfa3aa920f474c2498e2100be7772a9'
COMMIT72='8d524bf0f16cff8a231c7bb809cfd4b69e2b8a5c'
METHODS=e.FIXED; COMPARATORS=METHODS[1:]; GROUPS=('S0','S1','S2'); STRATA=('S1','S2')
WORLDS=dict(zip(GROUPS,(20,201,201))); ROWS=dict(zip(GROUPS,(1002,10100,10256)))
B=9999; SEED=20261208110002
FILES={'h1-report.json','bootstrap-draws.jsonl','precision-recall.jsonl'}

def fraction(a,b): return a/b if b else None

def seed(): return int(sha(canonical(['enriched-documentary-0.2',SEED,'H1']))[:16],16)

def schema():
    s=L.parse(SCHEMA.read_bytes())
    require(s=={'version':'0.8.2','scope':L.SCOPE,'groups':list(GROUPS),'strata':list(STRATA),'methods':list(METHODS),'draws':B,'seed':SEED,'files':sorted(FILES),'primary_comparator':COMPARATORS[0]},'H1 schema mismatch'); return s

def read_table(z,m,manifest,name):
    raw=z.read(m['data/'+name]); spec=manifest['inventory'][name]
    require(len(raw)==spec['bytes'] and sha(raw)==spec['sha256'],'Dataset digest mismatch: '+name)
    rows=[L.parse(x) for x in raw.splitlines()]; require(len(rows)==spec['rows'],'Dataset row mismatch: '+name); return rows

def load(analysis_audit,extraction_audit):
    contract,a=e.load_parent(analysis_audit)
    require(contract['analysis_seed']==SEED and contract['frozen_analysis_verbatim']['contract']['bootstrap_draws']==B,'Bootstrap binding mismatch')
    with L.pinned_zip(extraction_audit,AUDIT72) as z:
        m=L.members(z,19); am=L.read(z,m,'archive-manifest.json',strict=False)
        inv=am['inventory']; require(set(inv)==set(m)-{'archive-manifest.json'},'Archive inventory mismatch')
        for n,info in inv.items():
            require(m[n].file_size==info['bytes'],'Member size mismatch: '+n)
            with z.open(m[n]) as f: require(L.stream_sha(f)==info['sha256'],'Member digest mismatch: '+n)
        require(am['git_commit']==COMMIT72 and am['extraction_manifest_sha256']==MANIFEST72 and am['analysis_lock_sha256']==e.LOCK71 and am['step7_1_archive_sha256']==e.AUDIT71,'Archive binding mismatch')
        mf=L.read(z,m,'data/extraction-manifest.json',MANIFEST72); L.flags(mf)
        require(mf['result']=='PASS' and mf['status']=='LOCAL_DIAGNOSTIC_DATASETS_VALIDATED_NO_INFERENCE' and mf['analysis_population']=='PRIMARY_ONLY' and mf['gate_status']==L.GATES and mf['analysis_lock_sha256']==e.LOCK71 and mf['step6_3_archive_sha256']==contract['source_pins']['step6_3_archive_sha256'] and mf['scientific_inference_performed'] is False and mf['analysis_metrics_computed']==0,'Extraction binding mismatch')
        require(L.text_sha(e.SCHEMA)==mf['schema_sha256'] and L.source_matches('tools/phase7_data_extraction.py',mf['extractor_sha256'],L.text_sha(e.__file__)),'Extraction source changed')
        require(mf['rows']==e.EXPECTED and mf['H4_veto_ids']==a['campaign']['H4_veto_ids'],'Population binding mismatch')
        for n,info in mf['inventory'].items(): require({k:info[k] for k in ('sha256','bytes')}==inv['data/'+n],'Dataset inventory binding mismatch')
        return mf,read_table(z,m,mf,'risk_reports.jsonl'),read_table(z,m,mf,'worlds.jsonl'),read_table(z,m,mf,'units.jsonl')

def population(rows,worlds,units):
    w=e.index([x for x in worlds if x['group'] in GROUPS],('world_id',)); u=e.index([x for x in units if x['group'] in GROUPS],('unit_id',))
    require(set(w)==set(u),'World/unit mismatch'); require(Counter(x['group'] for x in w.values())==WORLDS,'World allocation mismatch')
    for key,x in w.items():
        r=u[key]; require(x['unit_id']==key[0] and x['role']=='FINAL_DIAGNOSTIC_LOCAL' and x['batch'] is None and r['group']==x['group'] and r['kind']=='FIXED','World identity mismatch')
        require(r['status']=='COMPLETED' and r['prediction_failures']==r['fit_failures']==0,'Missing primary input / failed invocation: no inference')
    seen=set(); by=defaultdict(list)
    for r in rows:
        key=(r['world_id'],r['station_id'],r['report_id']); require(key not in seen,'Duplicate risk key'); seen.add(key)
        require((key[0],) in w and r['group']==w[(key[0],)]['group'] and r['primary_H1'] is (r['group'] in STRATA),'Risk eligibility mismatch')
        e.label_value(r['label']); require(all(set(r[k])==set(METHODS) for k in ('scores','probabilities','alerts')),'Method pairing mismatch')
        for m in METHODS: e.pred_values(r['scores'][m],r['probabilities'][m],r['alerts'][m])
        by[key[0]].append(r)
    require(set(by)=={k[0] for k in w} and Counter(r['group'] for r in rows)==ROWS,'Report allocation mismatch')
    for key,x in w.items(): require(len(by[key[0]])==x['report_count'],'World denominator mismatch')
    return {g:[(k[0],w[k],sorted(by[k[0]],key=lambda r:(r['station_id'],r['report_id']))) for k in sorted(w) if w[k]['group']==g] for g in GROUPS}

class Ranked:
    """Compress identical raw scores; integer world multiplicities, no score rounding."""
    def __init__(self,labels,scores,world):
        self.y=np.asarray(labels,dtype=np.int64); self.world=np.asarray(world,dtype=np.int64)
        levels,ids=np.unique(np.asarray(scores,dtype=np.float64),return_inverse=True)
        self.levels=levels[::-1]; self.ids=len(levels)-1-ids; self.n=len(levels)
    def counts(self,multiplicity):
        weights=multiplicity[self.world]
        # Counts fit exactly in float64 (all integer counts far below 2**53).
        tot=np.bincount(self.ids,weights=weights,minlength=self.n).astype(np.int64)
        pos=np.bincount(self.ids,weights=weights*self.y,minlength=self.n).astype(np.int64)
        return pos,tot
    def ap(self,multiplicity):
        p,t=self.counts(multiplicity); P=int(p.sum()); N=int(t.sum())-P
        if not P or not N: return None
        tp=np.cumsum(p); total=np.cumsum(t); mask=p>0
        # Same arithmetic order as historical statistical_pilot.weighted_ap.
        return fsum(((p[mask]/P)*tp[mask]/total[mask]).tolist())
    def curve(self,multiplicity):
        p,t=self.counts(multiplicity); P=int(p.sum()); N=int(t.sum())-P
        if not P or not N: return []
        out=[{'threshold':None,'tp':0,'fp':0,'precision':1.0,'recall':0.0}]; tp=fp=0
        for s,a,b in zip(self.levels,p,t):
            if not b: continue
            tp+=int(a); fp+=int(b-a)
            out.append({'threshold':float(s),'tp':tp,'fp':fp,'precision':tp/(tp+fp),'recall':tp/P})
        return out

def calibration(y,p):
    # Historical risk_models.calibration_metrics: ten equal-width bins, 1e-12 log clipping only.
    n=len(y); bins=[]
    for j in range(10):
        ix=[i for i,x in enumerate(p) if min(int(x*10),9)==j]; k=len(ix)
        bins.append({'lower':j/10,'upper':(j+1)/10,'count':k,'mean_probability':round(fsum(p[i] for i in ix)/k,12) if k else None,'positive_fraction':round(sum(y[i] for i in ix)/k,12) if k else None})
    clipped=[min(max(x,1e-12),1-1e-12) for x in p]
    return {'brier':round(fsum((x-v)**2 for x,v in zip(p,y))/n,12),'log_loss':round(-fsum(v*log(x)+(1-v)*log1p(-x) for x,v in zip(clipped,y))/n,12),'ece_10_bins':round(fsum(b['count']*abs(b['mean_probability']-b['positive_fraction']) for b in bins if b['count'])/n,12),'reliability_bins':bins}

def prepare(group):
    y=[]; world=[]; rows=[]
    for i,(_,_,rr) in enumerate(group):
        y.extend(r['label'] for r in rr); world.extend([i]*len(rr)); rows.extend(rr)
    rank={m:Ranked(y,[r['scores'][m] for r in rows],world) for m in METHODS}
    return y,rows,rank

def regime_summary(g,group,prepared,curvefile):
    y,rows,rank=prepared; n=len(y); P=sum(y); N=n-P; mult=np.ones(len(group),dtype=np.int64); c=Counter()
    for _,w,_ in group: c.update(w['nominal_counts'])
    require(c['reports_generated']==n and c['stations']==10*len(group),'Coherence denominator mismatch')
    i=c['intrinsic_consistent']/n; o=c['observable_consistent']/n
    result={'worlds':len(group),'reports':n,'positive':P,'negative':N,'prevalence':P/n,'class_empty_worlds':sum(not any(r['label'] for r in rr) for _,_,rr in group),'all_positive_worlds':sum(bool(rr) and all(r['label'] for r in rr) for _,_,rr in group),'coherence':{**c,'intrinsic_fraction':i,'observable_fraction':o,'strict_gt_80_both':i>.8 and o>.8,'policy':'STRESS_EXCEPTION' if g=='S2' else 'NOMINAL'},'methods':{}}
    for m in METHODS:
        alerts=[r['alerts'][m] for r in rows]; tp=sum(v==1 and a for v,a in zip(y,alerts)); fp=sum(v==0 and a for v,a in zip(y,alerts))
        result['methods'][m]={'average_precision':rank[m].ap(mult),'tp':tp,'fp':fp,'fn':P-tp,'tn':N-fp,'precision':fraction(tp,tp+fp),'recall':fraction(tp,P),'false_positive_rate':fraction(fp,N),'false_alert_incidence':fp/n,'alert_incidence':(tp+fp)/n,'probability_diagnostics':calibration(y,[r['probabilities'][m] for r in rows])}
        for j,point in enumerate(rank[m].curve(mult)): curvefile.write(canonical({'group':g,'method':m,'point':j,**point}))
    return result

def contrast(a,b): return None if a is None or b is None else a-b

def equal_group(values): return None if any(v is None for v in values) else fsum(values)/len(values)

def infer(observed,draws,primary=True):
    good=sorted(x for x in draws if x is not None); U=len(draws)-len(good); n=len(draws)
    valid=observed is not None and len(good)>1 and U/n<=.01 and good[0]!=good[-1]
    p=(1+U+sum(x-observed>=observed for x in good))/(n+1) if valid and primary else None
    return {'estimate':observed,'draws':n,'defined_draws':len(good),'undefined_draws':U,'zero_spread':bool(good) and good[0]==good[-1],'interval_95_conditional_defined_draws':[good[floor(.025*(len(good)-1))],good[ceil(.975*(len(good)-1))]] if valid else None,'bootstrap_sd':stdev(good) if len(good)>1 else None,'bootstrap_mean_mcse':stdev(good)/sqrt(len(good)) if len(good)>1 else None,'approximate_centered_p':p,'p_mcse_approx':sqrt(p*(1-p)/n) if p is not None else None,'status':'DIAGNOSTIC_REFERENCE_ONLY' if valid and primary else 'SENSITIVITY_INTERVAL_ONLY' if valid else 'INFERENCE_UNAVAILABLE'}

def bootstrap(prepared,groups,stream):
    rng=np.random.Generator(np.random.PCG64(seed())); draws={m:[] for m in COMPARATORS}; sizes=[len(groups[g]) for g in STRATA]
    for b in range(B):
        vals={m:[] for m in COMPARATORS}; indices={}
        for g,n in zip(STRATA,sizes):
            idx=rng.integers(0,n,size=n); indices[g]=sha(canonical(idx.tolist())); mult=np.bincount(idx,minlength=n)
            rank=prepared[g][2]; aps={m:rank[m].ap(mult) for m in METHODS}
            for m in COMPARATORS: vals[m].append(contrast(aps[METHODS[0]],aps[m]))
        row={m:equal_group(vals[m]) for m in COMPARATORS}
        for m,v in row.items(): draws[m].append(v)
        stream.write(canonical({'draw':b,'sample_indices_sha256':indices,'contrasts':row}))
    return draws

def analyze(analysis_audit,extraction_audit,out):
    schema(); mf,rows,worlds,units=load(analysis_audit,extraction_audit); groups=population(rows,worlds,units); prepared={g:prepare(groups[g]) for g in GROUPS}
    with (out/'precision-recall.jsonl').open('xb') as f: summary={g:regime_summary(g,groups[g],prepared[g],f) for g in GROUPS}
    with (out/'bootstrap-draws.jsonl').open('xb') as f: draws=bootstrap(prepared,groups,f)
    comparisons={}
    for m in COMPARATORS:
        effects={g:contrast(summary[g]['methods'][METHODS[0]]['average_precision'],summary[g]['methods'][m]['average_precision']) for g in STRATA}
        comparisons[m]={'by_regime':effects,**infer(equal_group(list(effects.values())),draws[m],m==COMPARATORS[0])}
    report={'version':'0.8.2','result':'PASS','status':'LOCAL_H1_DIAGNOSTIC_ANALYSIS_COMPLETE_NOT_CONFIRMATORY','scope':L.SCOPE,**L.FLAGS,'gate_status':L.GATES,'analysis_population':'PRIMARY_ONLY','scientific_inference_performed':True,'confirmatory_inference_performed':False,'worlds_generated':0,'model_fits':0,'source_commit':COMMIT72,'step7_2_archive_sha256':AUDIT72,'extraction_manifest_sha256':MANIFEST72,'step7_1_archive_sha256':e.AUDIT71,'analysis_lock_sha256':e.LOCK71,'risk_reports_sha256':mf['inventory']['risk_reports.jsonl']['sha256'],'worlds_sha256':mf['inventory']['worlds.jsonl']['sha256'],'units_sha256':mf['inventory']['units.jsonl']['sha256'],'seed':SEED,'derived_seed':seed(),'strata_order':list(STRATA),'world_order':{g:[x[0] for x in groups[g]] for g in STRATA},'primary_comparator':COMPARATORS[0],'comparisons':comparisons,'regimes':summary,'holm_status':'DEFERRED_FIXED_FIVE_SLOTS_STEP_7_7','qualification':'NO_GO','H2':'HISTORICAL_ONLY','H3':'NOT_ESTIMABLE','H4':'VETO_NO_TEST_NO_INTERVAL','limitations':['Synthetic intentional labels and enriched proxies only; relative discrimination, not operational fraud detection or absolute calibration.','Approximate diagnostic p and marginal interval, not simultaneous or confirmatory.','Sensitivity contrasts use the same draws; no secondary p-values.','No threshold fitting or score rounding; alerts as archived.','G11 unresolved; same-environment replay only required.']}
    (out/'h1-report.json').write_bytes(canonical(report)); inv={}
    for n in sorted(FILES):
        p=out/n
        with p.open('rb') as f: inv[n]={'bytes':p.stat().st_size,'sha256':L.stream_sha(f)}
    manifest={'version':'0.8.2','result':'PASS','status':report['status'],'scope':L.SCOPE,**L.FLAGS,'gate_status':L.GATES,'source_commit':COMMIT72,'step7_2_archive_sha256':AUDIT72,'step7_1_archive_sha256':e.AUDIT71,'extraction_manifest_sha256':MANIFEST72,'analysis_lock_sha256':e.LOCK71,'schema_sha256':L.text_sha(SCHEMA),'analyzer_sha256':L.text_sha(__file__),'environment':L.environment(),'inventory':inv,'scientific_inference_performed':True,'confirmatory_inference_performed':False}
    (out/'h1-manifest.json').write_bytes(canonical(manifest)); return report,manifest

def compare(original,replay,expected):
    names=FILES|{'h1-manifest.json'}; require({p.name for p in original.iterdir()}==names and {p.name for p in replay.iterdir()}==names,'H1 inventory mismatch')
    require(sha(L.safe_file(original/'h1-manifest.json').read_bytes())==expected,'Expected H1 manifest mismatch')
    for n in sorted(names):
        with L.safe_file(original/n).open('rb') as a,(replay/n).open('rb') as b: require(L.stream_sha(a)==L.stream_sha(b),'H1 replay mismatch: '+n)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('analyze','verify'):
        s=sub.add_parser(cmd)
        for k in ('analysis-audit','extraction-audit','out'): s.add_argument('--'+k,required=True)
        if cmd=='verify': s.add_argument('--expected-manifest-sha256',required=True)
    a=p.parse_args(); inputs=(a.analysis_audit,a.extraction_audit); out=e.safe_output(a.out,inputs,a.command=='analyze')
    if a.command=='analyze':
        out.parent.mkdir(parents=True,exist_ok=True); out.mkdir(); report,manifest=analyze(*inputs,out)
    else:
        with tempfile.TemporaryDirectory(prefix='phase73-replay-',dir=out.parent) as tmp:
            report,manifest=analyze(*inputs,Path(tmp)); compare(out,Path(tmp),a.expected_manifest_sha256)
    result={'result':'PASS','status':report['status'],'manifest_sha256':sha(canonical(manifest)),'report_sha256':manifest['inventory']['h1-report.json']['sha256'],'primary':report['comparisons'][COMPARATORS[0]],'scientific_qualification':False,'confirmatory_inference_performed':False}
    if a.command=='verify': result['verification_status']='LOCAL_H1_REPLAY_MATCH_NOT_CONFIRMATORY'
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))

if __name__=='__main__': main()
