"""Step 7.7: pinned evidence synthesis and fixed-five-slot diagnostic Holm."""
from __future__ import annotations
import argparse
from decimal import Decimal
from math import isfinite, floor, ceil
from pathlib import Path
import json
import re
import tempfile
try:
    from . import phase7_data_extraction as e
except ImportError:
    import phase7_data_extraction as e
L=e.lock; require=L.require; sha=L.sha; canonical=L.canonical
ROOT=L.ROOT
SCHEMA=ROOT/'analysis/phase7_synthesis_schema.json'
SCHEMA_SHA='11b4e84f300f709c451454d9ca8b92ba7cf612baaac5dfe48cc99224f50ab744'
VERSION='0.8.6'
STATUS='LOCAL_STATISTICAL_SYNTHESIS_COMPLETE_NOT_CONFIRMATORY'
FAMILY=('H1','H2','H3','H4','H5')
FILES={'hypothesis-summary.jsonl','sensitivity-summary.jsonl','synthesis-report.json'}
MANIFEST='synthesis-manifest.json'
PREFIXES={3:'h1',4:'h2-h3',5:'h4',6:'h5'}
PRIMARY={'H1':'ENRICHED_LOGIT','H5':'GUARDED_CUMULATIVE'}
UNAVAILABLE={'H2':'HISTORICAL_ONLY','H3':'NOT_ESTIMABLE','H4':'VETO_NO_TEST_NO_INTERVAL'}
B=9999

def schema():
    require(L.text_sha(SCHEMA)==SCHEMA_SHA,'Synthesis schema changed')
    return L.parse(SCHEMA.read_bytes())

def finite(x): return type(x) in (int,float) and isfinite(x)

def holm(raw,alpha=0.05):
    """Missing slots count internally only; return public results separately."""
    require(set(raw)==set(FAMILY),'Holm family mismatch')
    require(finite(alpha) and 0<alpha<1,'Invalid alpha')
    require(all(v is None or finite(v) and 0<=v<=1 for v in raw.values()),'Invalid p-value')
    values={h:Decimal(1) if raw[h] is None else Decimal(str(raw[h])) for h in FAMILY}
    ordered=sorted(FAMILY,key=lambda h:(values[h],h))
    running=Decimal(0); public={}; trace=[]
    for i,h in enumerate(ordered):
        factor=len(FAMILY)-i
        running=min(Decimal(1),max(running,values[h]*factor))
        public[h]={'raw_p':raw[h],'adjusted_p':None if raw[h] is None else float(running),
                   'diagnostic_below_or_equal_alpha':None if raw[h] is None else running<=Decimal(str(alpha))}
        trace.append({'hypothesis':h,'rank':i+1,'factor':factor,'internal_p':float(values[h]),
                      'substitution_only':raw[h] is None,'internal_adjusted_p':float(running)})
    return {'family':list(FAMILY),'family_size':len(FAMILY),'alpha':alpha,'public':public,
            'internal_computation_only':trace,'policy':'Unavailable internal 1, public null. Approximate diagnostic reference only; no confirmatory rejection.'}

def inventory(z,m,a):
    inv=a['inventory']; require(set(inv)==set(m)-{'archive-manifest.json'},'Archive inventory mismatch')
    for n,s in sorted(inv.items()):
        require(m[n].file_size==s['bytes'],'Archive member size mismatch: '+n)
        with z.open(m[n]) as f: require(L.stream_sha(f)==s['sha256'],'Archive member hash mismatch: '+n)
        if n.startswith('source/') and n not in ('source/README.md','source/pyproject.toml'):
            p=L.safe_file(ROOT/n[7:]); require(L.source_matches(n[7:],sha(z.read(m[n]).replace(b'\r\n',b'\n')),L.text_sha(p)),'Frozen analysis source mismatch: '+n)
    return inv

def records(z,m,inv,prefix,manifest_name):
    mf=L.read(z,m,prefix+manifest_name); L.flags(mf)
    for n,s in mf['inventory'].items():
        require({k:s[k] for k in ('bytes','sha256')}==inv[prefix+n],'Nested inventory mismatch: '+n)
    require({prefix+n for n in mf['inventory']}=={n for n in m if n.startswith(prefix)}-{prefix+manifest_name},'Nested inventory incomplete')
    return mf

def verify_draws(rows,comparisons,primary,strata,draws=B):
    """Read retained draws, verify published interval/p; never sample again."""
    require(len(rows)==draws,'Bootstrap draw count mismatch')
    vals={m:[] for m in comparisons}
    for i,row in enumerate(rows):
        require(row['draw']==i and set(row['contrasts'])==set(vals),'Bootstrap identity mismatch')
        indices=row['sample_indices_sha256']; require(set(indices)==set(strata) and all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in indices.values()),'Bootstrap index digest registry mismatch')
        for m,x in row['contrasts'].items():
            require(x is None or finite(x),'Non-finite bootstrap contrast'); vals[m].append(x)
    out={}
    for m,x in comparisons.items():
        observed=x['estimate']; good=sorted(v for v in vals[m] if v is not None); u=draws-len(good)
        zero=bool(good) and good[0]==good[-1]
        valid=finite(observed) and len(good)>1 and u/draws<=.01 and not zero
        interval=[good[floor(.025*(len(good)-1))],good[ceil(.975*(len(good)-1))]] if valid else None
        exceed=sum(v-observed>=observed for v in good) if valid and m==primary else None
        p=(1+u+exceed)/(draws+1) if exceed is not None else None
        require((x['draws'],x['defined_draws'],x['undefined_draws'],x['zero_spread'])==(draws,len(good),u,zero),'Bootstrap denominator mismatch')
        require(x['interval_95_conditional_defined_draws']==interval and x['approximate_centered_p']==p,'Archived inference mismatch: '+m)
        out[m]={'draws':draws,'defined':len(good),'undefined':u,'interval_verified':True,'centered_exceedances':exceed,'raw_p_verified':m==primary and valid}
    return out

def load(paths):
    s=schema(); c=L.contract(); pins=s['archives']; base=c['frozen_analysis_verbatim']; checks={}; reports={}; provenance={}; mfs={}
    require(base['contract']['alpha']==s['alpha'] and base['contract']['bootstrap_draws']==B and c['implementation_requirements']['holm']=='Five slots H1-H5; unavailable internal 1, external null; no confirmatory rejection','Holm contract mismatch')
    require(len(paths)==6,'Six archives required')
    for i,path in enumerate(paths,1):
        pin=pins[str(i)]
        with L.pinned_zip(path,pin['archive_sha256']) as z:
            m=L.members(z,pin['members']); a=L.read(z,m,'archive-manifest.json',strict=False)
            require(a['scope']==L.SCOPE and a['scientific_qualification'] is False and a.get('confirmatory_inference_performed',False) is False and a['git_commit']==pin['commit'] and a['version']==pin['version'],'Archive metadata mismatch')
            inv=inventory(z,m,a)
            for n,h in pin['records'].items(): require(inv[n]['sha256']==h,'Pinned record mismatch: '+n)
            provenance[str(i)]={**pin,'inventory_members_verified':len(inv)}
            if i==1:
                lock=L.read(z,m,'analysis-lock.json'); L.flags(lock)
                require(L.source_matches('analysis/phase7_analysis_contract.json',lock['contract_sha256'],L.CONTRACT_SHA) and lock['gate_status']==c['gate_status'],'Lock binding mismatch')
            elif i==2:
                extraction=records(z,m,inv,'data/','extraction-manifest.json')
                require(extraction['gate_status']==c['gate_status'] and extraction['analysis_lock_sha256']==pins['1']['records']['analysis-lock.json'] and extraction['step7_1_archive_sha256']==pins['1']['archive_sha256'] and extraction['step6_3_archive_sha256']==c['source_pins']['step6_3_archive_sha256'] and extraction['analysis_population']=='PRIMARY_ONLY' and extraction['H4_veto_ids']==lock['campaign']['H4_veto_ids'],'Extraction population mismatch')
            else:
                n=PREFIXES[i]; mf=records(z,m,inv,'data/',n+'-manifest.json'); mfs[i]=mf
                r=L.read(z,m,'data/'+n+'-report.json'); reports[i]=r
                for obj in (mf,r):
                    L.flags(obj); require(obj['result']=='PASS' and obj['gate_status']==c['gate_status'] and obj['confirmatory_inference_performed'] is False,'Endpoint scope mismatch')
                    require(obj['source_commit']==pins[str(i-1)]['commit'] and obj['version']==pin['version'],'Endpoint source binding mismatch')
                    require(obj['analysis_lock_sha256']==pins['1']['records']['analysis-lock.json'] and obj['step7_1_archive_sha256']==pins['1']['archive_sha256'],'Endpoint lock mismatch')
                    if i!=4: require(obj['extraction_manifest_sha256']==pins['2']['records']['data/extraction-manifest.json'] and obj['step7_2_archive_sha256']==pins['2']['archive_sha256'] and (obj is mf and 'analysis_population' not in obj or obj.get('analysis_population')=='PRIMARY_ONLY'),'Endpoint extraction mismatch')
                    else: require(obj['analysis_population']=='HISTORICAL_ONLY_NO_POOLING','Historical population mismatch')
                require(r['scientific_inference_performed'] is (i in (3,6)) and mf['scientific_inference_performed'] is (i in (3,6)),'Unexpected endpoint inference flag')
                require(r['model_fits']==r['worlds_generated']==0,'Unexpected execution')
                if i in (3,6):
                    h='H1' if i==3 else 'H5'; primary=PRIMARY[h]
                    require(set(r['comparisons'])=={primary,*base[h]['sensitivity']} and r['strata_order']==base[h]['regimes' if i==3 else 'primary_patterns'],'Comparator or strata mismatch')
                    rows=[L.parse(x) for x in z.read(m['data/bootstrap-draws.jsonl']).splitlines()]
                    checks[h]=verify_draws(rows,r['comparisons'],primary,r['strata_order'])
                if i==6:
                    old=records(z,m,inv,'data-original-v085/','h5-manifest.json'); oldr=L.read(z,m,'data-original-v085/h5-report.json')
                    require(oldr['comparisons']==r['comparisons'] and old['inventory']['bootstrap-draws.jsonl']==mf['inventory']['bootstrap-draws.jsonl'],'H5 correction changed inference')
                    incident=L.read(z,m,'step7-6-arithmetic-divergence.json',strict=False)
                    require(incident['all_comparisons_equal'] is True and incident['bootstrap_byte_identical'] is True,'H5 incident evidence mismatch')
                    correction={'incident_sha256':inv['step7-6-arithmetic-divergence.json']['sha256'],'original_report_sha256':inv['data-original-v085/h5-report.json']['sha256'],'corrected_report_sha256':inv['data/h5-report.json']['sha256'],'original_manifest_sha256':inv['data-original-v085/h5-manifest.json']['sha256'],'corrected_manifest_sha256':inv['data/h5-manifest.json']['sha256'],'original_bootstrap_equals_corrected':True,'all_comparisons_equal':True,'original_divergences':len(incident['differences']),'arithmetic_policy':r['arithmetic_policy'],'corrected_linux_reference_basis':a['corrected_linux_reference_basis'],'full_corrected_linux_cli_replay_verified':False}
    h1,h23,h4,h5=(reports[i] for i in range(3,7))
    require(h1['primary_comparator']==PRIMARY['H1'] and h5['primary_method']==PRIMARY['H5'] and h5['reference']=='STATIC','Primary comparator mismatch')
    require(h23['H2']['status']==UNAVAILABLE['H2'] and h23['H3']['status']==UNAVAILABLE['H3'] and h4['H4']==UNAVAILABLE['H4'],'Unavailable status mismatch')
    for obj in (h23['H2'],h23['H3'],h4): require(obj['raw_p'] is None and obj['adjusted_p'] is None,'Unavailable p fabricated')
    for obj in (h23['H3'],h4): require(obj['estimate'] is None and obj['interval'] is None,'Unavailable estimate fabricated')
    require(h4['veto_ids']==lock['campaign']['H4_veto_ids'] and h4['veto_worlds']==len(h4['veto_ids'])==10,'H4 veto mismatch')
    require(h23['H2']['useful_coverage_established'] is False and all(x['methods']['OPERATIONAL']['coverage']==0 for x in h23['H2']['regimes'].values()) and h23['H3']['positive_matched_points']==0,'H2/H3 coverage mismatch')
    for i,r in ((5,h4),(6,h5)):
        require(r['step6_3_archive_sha256']==c['source_pins']['step6_3_archive_sha256'] and r[f'step7_{i-1}_archive_sha256']==pins[str(i-1)]['archive_sha256'],'Campaign/predecessor binding mismatch')
        require(all(extraction['inventory'][n+'.jsonl']['sha256']==v for n,v in r['dataset_sha256'].items()),'Dataset lineage mismatch')
    require(all(h1[n+'_sha256']==extraction['inventory'][n+'.jsonl']['sha256'] for n in ('risk_reports','units','worlds')),'H1 dataset lineage mismatch')
    require(h23['historical_sources']==mfs[4]['historical_sources'],'Historical source registry mismatch')
    for n,x in h23['historical_sources'].items(): require(x['archive_sha256']==c['historical_evidence'][n]['sha256'] and x['report_sha256']==lock['history']['selected_H2_H3_reports'][n]['sha256'],'Historical report lineage mismatch')
    require(mfs[6]['h1_inference_helper_sha256']==mfs[3]['analyzer_sha256'],'H5 helper binding mismatch')
    return c,lock,extraction,reports,provenance,checks,correction

def synthesize(c,lock,extraction,reports,provenance,checks,correction):
    h1,h23,h4,h5=(reports[i] for i in range(3,7)); h2=h23['H2']; h3=h23['H3']
    raw={h:None for h in FAMILY}
    for h,r in (('H1',h1),('H5',h5)): raw[h]=r['comparisons'][PRIMARY[h]]['approximate_centered_p']
    adjustment=holm(raw,c['frozen_analysis_verbatim']['contract']['alpha']); summary=[]; sensitivity=[]
    for h,r,metric,unit,ref in [('H1',h1,'AVERAGE_PRECISION_DIFFERENCE','WORLD','ENRICHED_FUSION'),('H5',h5,'BRIER_LOSS_REDUCTION','RESET_TRAJECTORY','STATIC')]:
        for m,x in sorted(r['comparisons'].items(),key=lambda y:(y[0]!=PRIMARY[h],y[0])):
            isprimary=m==PRIMARY[h]; row={'hypothesis':h,'metric':metric,'unit':unit,'reference':ref,'comparator':m,'role':'PRIMARY' if isprimary else 'SENSITIVITY','contrast_direction':'FUSION_MINUS_COMPARATOR' if h=='H1' else 'STATIC_MINUS_ADAPTIVE','source_report_sha256':provenance['3' if h=='H1' else '6']['records']['data/'+('h1' if h=='H1' else 'h5')+'-report.json'],'estimate':x['estimate'],'interval_95_marginal':x['interval_95_conditional_defined_draws'],'raw_p':x['approximate_centered_p'] if isprimary else None,'adjusted_p':adjustment['public'][h]['adjusted_p'] if isprimary else None,'by_stratum':x['by_regime' if h=='H1' else 'by_pattern'],'bootstrap_draws':x['draws'],'undefined_draws':x['undefined_draws'],'bootstrap_sd':x['bootstrap_sd'],'bootstrap_mean_mcse':x['bootstrap_mean_mcse'],'p_mcse_approx':x['p_mcse_approx'] if isprimary else None,'interval_scope':'MARGINAL_NOT_SIMULTANEOUS'}
            sensitivity.append(row)
            if isprimary:
                summary.append({**row,'status':'DIAGNOSTIC_FAVORABLE' if adjustment['public'][h]['diagnostic_below_or_equal_alpha'] and x['estimate']>0 else 'INCONCLUSIVE','population':'PRIMARY_ONLY','confirmatory_verdict':None,'independent_units':402 if h=='H1' else 60,'observation_unit':'REPORT','observations':extraction['eligibility_counts']['primary_'+h],'diagnostic_below_or_equal_alpha':adjustment['public'][h]['diagnostic_below_or_equal_alpha']})
    for h,status,metric,observed,step,units,n,claim in [
        ('H2',UNAVAILABLE['H2'],'WRONG_VALIDATION_INCIDENCE',h2['historical_summary'],4,40,400,'Historical reduction at zero operational coverage; no conditional-error superiority.'),
        ('H3',UNAVAILABLE['H3'],'CONDITIONAL_ERROR_AT_MATCHED_POSITIVE_COVERAGE',{'positive_matched_points':h3['positive_matched_points'],'grid_points':len(h3['grid'])},4,20,200,'No positive matched coverage; contrast undefined.'),
        ('H4',UNAVAILABLE['H4'],'BOUNDED_STRUCTURAL_COMPOSITE',h4['bounded_composite_descriptive'],5,447,17880,'Descriptive composite with zero for each veto world; no test or interval.')]:
        nfile=PREFIXES[step]; summary.append({'hypothesis':h,'metric':metric,'status':status,'population':'HISTORICAL_ONLY_NO_POOLING' if step==4 else 'PRIMARY_ONLY','independent_units':units,'unit':'WORLD','observation_unit':'STATION' if step==4 else 'SNAPSHOT','observations':n,'estimate':None,'interval_95_marginal':None,'raw_p':None,'adjusted_p':None,'diagnostic_below_or_equal_alpha':None,'confirmatory_verdict':None,'descriptive_or_historical_evidence':observed,'interpretation':claim,'source_report_sha256':provenance[str(step)]['records']['data/'+nfile+'-report.json']})
    summary.sort(key=lambda x:x['hypothesis'])
    report={'version':VERSION,'status':STATUS,'result':'PASS','scope':L.SCOPE,**L.FLAGS,'gate_status':c['gate_status'],'source_commit':provenance['6']['commit'],'analysis_lock_sha256':provenance['1']['records']['analysis-lock.json'],'extraction_manifest_sha256':provenance['2']['records']['data/extraction-manifest.json'],'analysis_population':'PRIMARY_ONLY_WITH_SEPARATE_HISTORICAL_H2_H3','qualification':'NO_GO','scientific_inference_performed':True,'confirmatory_inference_performed':False,'new_statistical_tests':0,'new_bootstrap_draws':0,'worlds_generated':0,'model_fits':0,'holm_adjustments':1,'provenance':provenance,'holm':adjustment,'holm_status':'FIXED_FIVE_SLOTS_DIAGNOSTIC_COMPLETE','H2':UNAVAILABLE['H2'],'H3':UNAVAILABLE['H3'],'H4':UNAVAILABLE['H4'],'hypotheses':summary,'contrasts':sensitivity,'archived_bootstrap_verification':checks,'H1_regimes':h1['regimes'],'H2_historical':h2,'H3_historical':h3,'H2_H3_structural_context':h23['structural_context'],'H4_descriptive':{k:h4[k] for k in ('worlds','snapshots','certificate_counts','diagnostic_counts','grades_by_category','full_checklist','minimal_checklist','bounded_composite_descriptive','raw_snapshot_difference_descriptive','veto_ids','veto_worlds','snapshot_failures','mutations_by_type','mutation_status_counts','forensic_summary','by_arm_cutoff')},'H5_patterns':h5['patterns'],'H5_primary_mean_brier':h5['primary_mean_brier'],'H5_source_reconciliation':h5['source_reconciliation'],'H5_arithmetic_incident':correction,'reproducibility':c['reproducibility'],'historical_sources':h23['historical_sources'],'historical_pilot_limitations':h23['pilot_limitations'],'endpoint_limitations':{h:r['limitations'] for h,r in [('H1',h1),('H4',h4),('H5',h5)]},'interpretation_constraints':['No cross-endpoint aggregate or ranking of incomparable effect sizes.','No pooling of historical H2/H3 observations with final diagnostic campaign.','No additional tests, comparator selection, or resampling. Sensitivities versus original reference only.','H1: incremental fusion superiority not established; enriched-vs-legacy descriptive comparison is not causal attribution.','H5: small relative predictive improvement; no superiority over alternative adaptive policies, no operational consensus improvement.','H4: structural fidelity only; targeted post-execution recheck does not remove veto.','CDOP is an analytical specialization and future qualification direction, not an implemented or empirically validated alternative.','Diagnostic approximate p-values and marginal intervals do not establish confirmatory familywise error control or scientific qualification.']}
    return report,summary,sensitivity

def analyze(paths,out):
    report,summary,sensitivity=synthesize(*load(paths))
    for name,rows in [('hypothesis-summary.jsonl',summary),('sensitivity-summary.jsonl',sensitivity)]:
        with (out/name).open('xb') as f:
            for row in rows: f.write(canonical(row))
    with (out/'synthesis-report.json').open('xb') as f: f.write(canonical(report))
    inv={n:{'bytes':(out/n).stat().st_size,'sha256':sha((out/n).read_bytes())} for n in sorted(FILES)}
    manifest={k:report[k] for k in ('version','status','result','scope',*L.FLAGS,'gate_status','source_commit','analysis_lock_sha256','extraction_manifest_sha256','analysis_population','qualification','scientific_inference_performed','confirmatory_inference_performed','new_statistical_tests','new_bootstrap_draws','worlds_generated','model_fits','provenance','holm_status','H2','H3','H4')}
    manifest.update(schema_sha256=L.text_sha(SCHEMA),analyzer_sha256=L.text_sha(__file__),environment=L.environment(),inventory=inv)
    with (out/MANIFEST).open('xb') as f: f.write(canonical(manifest))
    return report,manifest

def compare(original,replay,expected):
    names=FILES|{MANIFEST}; require({p.name for p in original.iterdir()}==names and {p.name for p in replay.iterdir()}==names,'Synthesis replay inventory mismatch')
    require(sha(L.safe_file(original/MANIFEST).read_bytes())==expected,'Expected synthesis manifest mismatch')
    for n in sorted(names): require(L.safe_file(original/n).read_bytes()==L.safe_file(replay/n).read_bytes(),'Synthesis replay mismatch: '+n)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    keys=('analysis-audit','extraction-audit','h1-audit','h2-h3-audit','h4-audit','h5-audit')
    for cmd in ('analyze','verify'):
        s=sub.add_parser(cmd)
        for k in (*keys,'out'): s.add_argument('--'+k,required=True)
        if cmd=='verify': s.add_argument('--expected-manifest-sha256',required=True)
    a=p.parse_args(); paths=tuple(getattr(a,k.replace('-','_')) for k in keys); out=e.safe_output(a.out,paths,a.command=='analyze')
    if a.command=='analyze':
        out.parent.mkdir(parents=True,exist_ok=True); out.mkdir(); report,mf=analyze(paths,out)
    else:
        with tempfile.TemporaryDirectory(prefix='phase77-replay-',dir=out.parent) as tmp:
            report,mf=analyze(paths,Path(tmp)); compare(out,Path(tmp),a.expected_manifest_sha256)
    result={'result':'PASS','version':VERSION,'status':STATUS,'report_sha256':mf['inventory']['synthesis-report.json']['sha256'],'manifest_sha256':sha(canonical(mf)),'holm_family_size':len(FAMILY),'hypotheses':{r['hypothesis']:{k:r[k] for k in ('status','raw_p','adjusted_p')} for r in report['hypotheses']},'new_statistical_tests':0,'new_bootstrap_draws':0,'scientific_qualification':False,'confirmatory_inference_performed':False}
    if a.command=='verify': result['verification_status']='LOCAL_SYNTHESIS_REPLAY_MATCH_NOT_CONFIRMATORY'
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
if __name__=='__main__': main()
