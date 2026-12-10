"""Step 7.4: pinned historical diagnostic status; no new tests or inference."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from math import comb, isfinite
from pathlib import Path
import json
import tempfile
try:
    from . import phase7_data_extraction as e
except ImportError:
    import phase7_data_extraction as e

L=e.lock
require=L.require
ROOT=L.ROOT
SCHEMA=ROOT/'analysis/phase7_h2_h3_analysis_schema.json'
COMMIT73='026984f4893e5048cdebec33cb2f6ec28d565d14'
A53='step5-3b-audit.zip'; A56='step5-6-audit.zip'
GRID=tuple(f'L{l:.2f}_M{m:.2f}' for l in (.5,.7,.9) for m in (.05,.1,.2))
ARMS=('NOISY','RICH','SPARSE'); STRATA=('DERIVED_HEAVY','MIXED','SAME_HEAVY')
GROUPS={'S3':'RICH:1000','S4':'SPARSE:1000','S5':'RICH:1000'}
REPORT='h2-h3-report.json'; MANIFEST='h2-h3-manifest.json'
METHODS=('B1','OPERATIONAL','FORCED','documentary_only','SELECTIVE_0.50','SELECTIVE_0.70','SELECTIVE_0.90')+tuple('ROBUST_'+k for k in GRID)
STATUS='LOCAL_H2_H3_HISTORICAL_ASSESSMENT_COMPLETE_NO_NEW_INFERENCE'
SOURCES=('enriched_model_qualification.py','enriched_model_likelihood.py','consensus_models.py','statistical_pilot.py')

def schema():
    s=L.parse(SCHEMA.read_bytes())
    require(s=={'version':'0.8.3','scope':L.SCOPE,'H2':'HISTORICAL_ONLY','H3':'NOT_ESTIMABLE','pilot_groups':GROUPS,'grid':list(GRID),'context_arms':list(ARMS),'context_strata':list(STRATA),'files':[REPORT,MANIFEST],'no_new_tests':True},'H2/H3 schema mismatch')
    return s

def fraction(a,b): return round(a/b,12) if b else None

def count(x): return type(x) is int and x>=0

def metric(x,n):
    require(set(x)=={'stations','validated','wrong_validated','coverage','wrong_validation_incidence','conditional_error','failure_counts','status_counts'},'Decision metric fields mismatch')
    c,w=x['validated'],x['wrong_validated']; require(all(count(v) for v in (x['stations'],c,w)) and x['stations']==n and 0<=w<=c<=n,'Invalid decision denominator')
    require(all(count(v) for v in x['status_counts'].values()) and sum(x['status_counts'].values())==n,'Decision status denominator mismatch')
    require(all(count(v) for v in x['failure_counts'].values()),'Invalid failure count')
    require(not x['failure_counts'] and not x['status_counts'].get('FAILURE',0),'Historical execution failure')
    require(c==sum(x['status_counts'].get(k,0) for k in ('CONDITIONAL_ACCEPT','CONDITIONAL_DOCUMENTARY_PASS')),'Validation status mismatch')
    for k,v in [('coverage',fraction(c,n)),('wrong_validation_incidence',fraction(w,n)),('conditional_error',fraction(w,c))]:
        require(x[k]==v and (x[k] is None or type(x[k]) in (int,float)),'Historical rate mismatch: '+k)
    return x

def aggregate(items):
    n=sum(x['stations'] for x in items); c=sum(x['validated'] for x in items); w=sum(x['wrong_validated'] for x in items); statuses=Counter(); failures=Counter()
    for x in items: statuses.update(x['status_counts']); failures.update(x['failure_counts'])
    return {'stations':n,'validated':c,'wrong_validated':w,'coverage':fraction(c,n),'wrong_validation_incidence':fraction(w,n),'conditional_error':fraction(w,c),'failure_counts':dict(failures),'status_counts':dict(statuses)}

def zero(x):
    require(x['validated']==x['wrong_validated']==0 and x['coverage']==x['wrong_validation_incidence']==0 and x['conditional_error'] is None,'Expected zero coverage / undefined conditional error')
    require(set(x['status_counts'])<={'ABSTAIN','REVIEW'},'Unexpected zero-coverage status')

def null_match(x):
    require(x=={'difference':None,'reason':'ZERO_COVERAGE_OR_EMPTY_POPULATION'},'Unexpected historical matched contrast')

def historical(z,m,n,pin):
    # Historical reports use their original serialization, not new canonical bytes.
    return L.read(z,m,n,pin,strict=False)

def historical_flags(j):
    require(all(j[k] is False for k in ('scientific_qualification','held_out_generation_allowed','held_out_evaluation_allowed')),'Historical authorization changed')

def source_bindings(j, names):
    out={}
    for n in names:
        path=ROOT/'src/hci_dec/experiment'/n
        require(L.text_sha(path)==j['producer'][n],'Historical producer mismatch: '+n)
        out[n]=j['producer'][n]
    return out

def pilot(z,m,j):
    historical_flags(j); require(j['scope']=='INDEPENDENT_PRECISION_PILOT_ONLY_NOT_CONFIRMATORY_S0_S7' and j['qualification_status']=='PRECISION_PILOT_COMPLETED_NO_CONFIRMATORY_AUTHORIZATION','Wrong pilot scope')
    a=j['analysis']; ws=j['worlds']; require(j['world_count']==len(ws)==140 and Counter(w['regime'] for w in ws)==dict.fromkeys(('S0','S1','S2','S3','S4','S5','S6'),20),'Pilot world allocation mismatch')
    require(len({w['world_id'] for w in ws})==len(ws),'Duplicate pilot world')
    checked={}; lineage=[]
    for g,key in GROUPS.items():
        d=a['decisions'][g][key]; require(set(d)==set(METHODS),'Pilot method inventory mismatch')
        for x in d.values(): metric(x,200)
        per=defaultdict(list)
        for w in sorted((w for w in ws if w['regime']==g),key=lambda w:w['world_id']):
            n='run/worlds/'+w['world_id']+'-score.json'; s=historical(z,m,n,w['score_sha256'])
            require(s['world_id']==w['world_id'] and s['regime']==g and s['commit_sha256']==w['commit_sha256'],'Pilot score identity mismatch')
            dd=s['metrics'][key]; require(set(dd)==set(METHODS),'Pilot score method inventory mismatch')
            for k,x in dd.items(): per[k].append(metric(x,10))
            lineage.append({'regime':g,'world_id':w['world_id'],'member':n,'sha256':w['score_sha256']})
        require(all(aggregate(per[k])==d[k] for k in METHODS),'Pilot aggregate mismatch: '+g)
        zero(d['OPERATIONAL']); checked[g]=d
    h2=a['H2']; require(h2['interpretation']=='DESCRIPTIVE_INCIDENCE_ONLY_ZERO_OPERATIONAL_COVERAGE' and h2['units_per_group']==[20,20] and h2['bootstrap_draws']==1000 and h2['undefined_draws']==0,'Historical H2 status mismatch')
    contrasts={g:round(checked[g]['B1']['wrong_validation_incidence']-checked[g]['OPERATIONAL']['wrong_validation_incidence'],12) for g in ('S3','S4')}
    require(h2['estimate']==round(sum(contrasts.values())/2,12),'Historical H2 contrast mismatch')
    lo,hi=h2['interval_95_conditional_defined_draws']; require(0<=lo<=h2['estimate']<=hi<=1,'Historical H2 interval malformed')
    require(all(x=={'raw_p':None,'adjusted_p':None,'reject':False} for x in a['multiplicity_policy']['pilot_pvalues'].values()) and set(a['multiplicity_policy']['pilot_pvalues'])=={'H1','H2','H3','H4','H5'},'Pilot p values unavailable')
    require(a['H3']['interpretation']=='NO_POSITIVE_MATCHED_COVERAGE' and set(a['H3']['matched_grid'])==set(GRID),'Historical H3 status mismatch')
    grid=[]
    for k in GRID:
        match=a['H3']['matched_grid'][k]; null_match(match); robust=checked['S5']['ROBUST_'+k]; sel=checked['S5']['SELECTIVE_'+k[1:5]]; zero(robust)
        grid.append({'point':k,'robust':robust,'selective':sel,'matched':match,'coverage_gap':round(abs(robust['coverage']-sel['coverage']),12)})
    return {'H2':{'status':'HISTORICAL_ONLY','historical_summary':h2,'regimes':{g:{'key':GROUPS[g],'worlds':20,'methods':{k:checked[g][k] for k in ('B1','OPERATIONAL')},'incidence_difference':contrasts[g]} for g in ('S3','S4')},'useful_coverage_established':False,'raw_p':None,'adjusted_p':None,'interpretation':'Reduction in wrong-validation incidence with zero operational coverage; no comparative conditional-error claim.'},'H3':{'status':'NOT_ESTIMABLE','historical_summary':a['H3'],'regime':'S5','key':GROUPS['S5'],'worlds':20,'stations':200,'grid':grid,'positive_matched_points':0,'matched_coverage_absolute_tolerance':0.05,'positive_coverage_required_for_both':True,'estimate':None,'interval':None,'raw_p':None,'adjusted_p':None},'pilot_score_lineage':lineage,'pilot_limitations':j['limitations']}

def context(z,m,j):
    historical_flags(j); require(j['scope']=='SYNTHETIC_ENRICHED_MODEL_DIAGNOSTICS_NOT_FINAL_H1_H2_H3','Wrong context scope')
    b=j['body']; require(b['snapshot_count']==2160 and b['qualification_status']=='SYNTHETIC_MODEL_DIAGNOSTICS_COMPLETED_OPERATIONAL_QUALIFICATION_BLOCKED','Context status mismatch')
    require(set(b['by_arm_stratum'])==set(ARMS),'Context arm mismatch'); rows=[]; total=Counter()
    for arm in ARMS:
        require(set(b['by_arm_stratum'][arm])==set(STRATA),'Context stratum mismatch')
        for st in STRATA:
            x=b['by_arm_stratum'][arm][st]; d=x['decision_metrics']; require(set(d)==set(METHODS),'Context methods mismatch')
            for v in d.values(): metric(v,240)
            zero(d['OPERATIONAL']); null_match(x['operational_matched_reference']); require(set(x['conditional_matched_grid'])==set(GRID),'Context grid mismatch')
            for k in GRID: zero(d['ROBUST_'+k]); null_match(x['conditional_matched_grid'][k])
            p=x['provenance']; c=p['counts']; require(p['stations']==240 and p['operational_coverage']==0 and p['operational_conditional_error'] is None,'Context provenance scope mismatch')
            require(c.get('conditional_pass',0)==d['documentary_only']['validated'] and c.get('wrong_conditional_pass',0)==d['documentary_only']['wrong_validated'],'Documentary denominator mismatch')
            bounds={k.removeprefix('max_supporting_object_bound_'):v for k,v in c.items() if k.startswith('max_supporting_object_bound_')}; require(all(count(v) for v in bounds.values()) and sum(bounds.values())==240,'Context object bound denominator mismatch')
            shared=c.get('pass_shared_upstream',0); require(count(shared) and shared<=d['documentary_only']['validated'],'Invalid shared upstream count')
            total.update(d['OPERATIONAL']['status_counts'])
            rows.append({'arm':arm,'stratum':st,'snapshots':240,'operational':d['OPERATIONAL'],'documentary_only':d['documentary_only'],'pass_shared_upstream':shared,'max_supporting_object_bounds':bounds,'robust_validated_by_point':{k:d['ROBUST_'+k]['validated'] for k in GRID},'matched_grid':x['conditional_matched_grid']})
    # Verify the report-bound prediction commitment, not recompute likelihoods.
    n='commit/commit.json'; c=historical(z,m,n,b['commit_sha256']); historical_flags(c)
    require(c['scope']==j['scope'] and c['plan_sha256']==j['plan_sha256'] and c['kind']=='commit','Context commitment scope mismatch')
    cb=c['body']; p=cb['predictions']; require(cb['snapshot_count']==len(p)==2160 and L.sha(L.canonical(p))==cb['predictions_sha256'] and cb['fit_sha256']==b['fit_sha256'] and cb['public_manifest_sha256']==b['public_manifest_sha256'],'Context prediction commitment mismatch')
    seen=set(); counts=Counter(); status=defaultdict(Counter); robust_status=defaultdict(Counter); lowers=[]
    for r in p:
        key=(r['arm'],r['world_id'],r['station_id']); require(key not in seen,'Duplicate context snapshot'); seen.add(key); group=(r['arm'],r['stratum']); counts[group]+=1
        require(r['upstream_common_admissible'] is True and r['model_count']==27 and r['failure'] is None,'Context family or failure mismatch')
        require(set(r['grid'])==set(GRID),'Context commitment grid mismatch')
        for v in [r['OPERATIONAL'],*r['grid'].values()]: require(v['vector'] is None and v['failure'] is None and v['status'] in ('ABSTAIN','REVIEW'),'Unexpected context acceptance')
        status[group][r['OPERATIONAL']['status']]+=1
        for k in GRID: robust_status[group,k][r['grid'][k]['status']]+=1
        for v in r['bounds']:
            x=v['lower']; require(type(x) in (int,float) and isfinite(x) and 0<=x<=1,'Invalid archived lower bound'); lowers.append(x)
    require(counts=={(a,s):240 for a in ARMS for s in STRATA},'Context prediction allocation mismatch')
    require(all(status[r['arm'],r['stratum']]==r['operational']['status_counts'] for r in rows),'Context status reconciliation mismatch')
    require(all(robust_status[(a,s),k]==b['by_arm_stratum'][a][s]['decision_metrics']['ROBUST_'+k]['status_counts'] for a in ARMS for s in STRATA for k in GRID),'Context robust status reconciliation mismatch')
    # Structural bound from the existing model/grid argument, uniform feasible vectors, n=600,k=3.
    q=Fraction(2,5); N=comb(603,3); ceiling=q+(1-q)/N
    require(lowers and max(lowers)<float(ceiling)<.5,'Historical ceiling mismatch')
    return {'scope':j['scope'],'status':b['qualification_status'],'snapshots':2160,'operational_status_counts':dict(total),'groups':rows,'robust_grid_comparisons':81,'positive_matched_points':0,'limitations':b['limitations'],'historical_gates':b['gates'],'structural_ceiling':{'family':'COMMON_UPSTREAM','q':0.4,'registered_voters':600,'candidate_count':3,'feasible_vectors':N,'theoretical_ceiling':float(ceiling),'exact_ceiling_fraction':str(ceiling),'observed_maximum_robust_lower':max(lowers),'minimum_grid_lower':0.5,'model_count_per_snapshot':27,'commit_member':n,'commit_sha256':b['commit_sha256'],'predictions_sha256':cb['predictions_sha256'],'interpretation':'Model/grid-specific upper bound; not a universal impossibility result or field qualification.'}}

def assess(analysis_audit,context_audit,pilot_audit,out):
    schema(); c,a=e.load_parent(analysis_audit); h=c['implementation_requirements']['historical_H2_H3']; refs=a['history']['selected_H2_H3_reports']; require(h['context_source']==A53 and h['primary_historical_source']==A56 and set(refs)=={A53,A56},'Historical source selection mismatch')
    provenance={}; producers={}; pieces={}
    for name,path,member,fn in [(A53,context_audit,h['context_member'],context),(A56,pilot_audit,h['member'],pilot)]:
        spec=c['historical_evidence'][name]; ref=refs[name]; require(ref['member']==member,'Historical report binding mismatch')
        with L.pinned_zip(path,spec['sha256']) as z:
            m=L.members(z,spec['members'],windows=True); require(z.testzip() is None,'Historical CRC failure'); j=historical(z,m,member,ref['sha256']); producers[name]=source_bindings(j,SOURCES[:3] if name==A53 else SOURCES); pieces[name]=fn(z,m,j)
        provenance[name]={'archive_sha256':spec['sha256'],'members':spec['members'],'report_member':member,'report_sha256':ref['sha256']}
    report={'version':'0.8.3','result':'PASS','status':STATUS,'scope':L.SCOPE,'analysis_population':'HISTORICAL_ONLY_NO_POOLING','source_commit':COMMIT73,'step7_1_archive_sha256':e.AUDIT71,'analysis_lock_sha256':e.LOCK71,'gate_status':L.GATES,**L.FLAGS,'historical_sources':provenance,'historical_producer_sha256':producers,**pieces[A56],'structural_context':pieces[A53],'worlds_generated':0,'model_fits':0,'new_bootstrap_draws':0,'new_statistical_tests':0,'scientific_inference_performed':False,'confirmatory_inference_performed':False,'holm_slots':{'H2':None,'H3':None},'historical_reservations':c['reproducibility']['historical_reservations']}
    raw=L.canonical(report); (out/REPORT).write_bytes(raw)
    manifest={'version':'0.8.3','result':'PASS','status':STATUS,'scope':L.SCOPE,'analysis_population':report['analysis_population'],'source_commit':COMMIT73,'step7_1_archive_sha256':e.AUDIT71,'analysis_lock_sha256':e.LOCK71,'historical_sources':provenance,'gate_status':L.GATES,**L.FLAGS,'schema_sha256':L.text_sha(SCHEMA),'analyzer_sha256':L.text_sha(__file__),'environment':L.environment(),'inventory':{REPORT:{'bytes':len(raw),'sha256':L.sha(raw)}},'new_statistical_tests':0,'scientific_inference_performed':False,'confirmatory_inference_performed':False}
    (out/MANIFEST).write_bytes(L.canonical(manifest)); return report,manifest

def compare(original,replay,expected):
    names={REPORT,MANIFEST}; require({p.name for p in original.iterdir()}==names=={p.name for p in replay.iterdir()},'H2/H3 output inventory mismatch')
    require(L.sha(L.safe_file(original/MANIFEST).read_bytes())==expected,'Expected H2/H3 manifest mismatch')
    for n in sorted(names): require(L.safe_file(original/n).read_bytes()==(replay/n).read_bytes(),'H2/H3 replay mismatch: '+n)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('assess','verify'):
        s=sub.add_parser(cmd)
        for k in ('analysis-audit','context-audit','pilot-audit','out'): s.add_argument('--'+k,required=True)
        if cmd=='verify': s.add_argument('--expected-manifest-sha256',required=True)
    a=p.parse_args(); inputs=(a.analysis_audit,a.context_audit,a.pilot_audit); out=e.safe_output(a.out,inputs,a.command=='assess')
    if a.command=='assess':
        out.parent.mkdir(parents=True,exist_ok=True); out.mkdir(); report,m=assess(*inputs,out)
    else:
        with tempfile.TemporaryDirectory(prefix='phase74-replay-',dir=out.parent) as tmp:
            report,m=assess(*inputs,Path(tmp)); compare(out,Path(tmp),a.expected_manifest_sha256)
    r={'result':'PASS','status':STATUS,'version':'0.8.3','report_sha256':m['inventory'][REPORT]['sha256'],'manifest_sha256':L.sha(L.canonical(m)),'H2':'HISTORICAL_ONLY','H2_historical_estimate':report['H2']['historical_summary']['estimate'],'H3':'NOT_ESTIMABLE','H3_positive_matched_points':0,'new_statistical_tests':0,'scientific_qualification':False,'scientific_inference_performed':False,'confirmatory_inference_performed':False}
    if a.command=='verify': r['verification_status']='LOCAL_H2_H3_REPLAY_MATCH_NO_NEW_INFERENCE'
    print(json.dumps(r,sort_keys=True,indent=2,allow_nan=False))

if __name__=='__main__': main()
