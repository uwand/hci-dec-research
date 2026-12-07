"""One bounded, independent precision/resource pilot; no held-out authorization.

Scientific artifacts are deterministic. Resource observations are separately bound
and validated, not treated as reproducible numerical scientific outcomes.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from math import ceil, fsum, log, sqrt, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from statistics import stdev
import os, platform, sys
import numpy as np
from . import repeated_adaptation as ad, enriched_documents as gen
from . import enriched_assessment as assess, enriched_model_risk as risk
from . import enriched_model_qualification as mq, enriched_qualification as eq
from . import explanation_qualification as exp, explanation_checker as checker
from . import risk_models as r, protocol as p, qualification as prior
from .artifacts import digest, sha, parse, fresh_bundle, safe_file

VERSION='statistical-computational-pilot-0.1'
POLICY_SHA='888dd99be31092632fd8f56135612a556d017c95434f55fe47e5af5169ac9662'
FLAGS=ad.FLAGS
SCOPE='INDEPENDENT_PRECISION_PILOT_ONLY_NOT_CONFIRMATORY_S0_S7'
ENDPOINTS=('H1','H2','H3','H4','H5')

def producer():
    root=Path(__file__).parent
    return {**ad.producer(),**exp.producer(),**{n:sha((root/n).read_text(encoding='utf-8').encode()) for n in ('statistical_pilot.py','statistical_pilot_cli.py')}}

def compute_plan(config):
    config=Path(config); policy=parse(config.read_bytes()); p.require(digest(policy)==POLICY_SHA,'Frozen statistical pilot policy mismatch')
    av,ad_design,base,old=ad.compute_plan(config.parent/'step5_5_adaptive_trajectories.json')
    _,a=eq.compute_plan(config.parent/'step5_3a_enriched_documents.json')
    history=[*eq.historical(config.parent/'step5_3a_enriched_documents.json'),a,old]
    prior_alloc=[x for d in history for x in d['allocation']]+[x for t in ad_design['trajectories'] for b in t['batches'] for x in b['worlds']]
    seen={x['seed'] for x in prior_alloc}; seen.update(s for x in prior_alloc for s in x.get('station_seeds',[])); ids={x['world_id'] for x in prior_alloc}
    seen.update(p._seed(20261128,g,phase,i) for g in [f'S{j}' for j in range(8)] for phase in (('pre_shift','post_shift') if g=='S7' else (None,)) for i in (1,2))
    def allocate(wid,role):
        seed=gen.seed(policy['master_seed'],wid); ss=[gen.seed(seed,f'ST-{i+1:04d}') for i in range(policy['stations_per_world'])]
        p.require(wid not in ids and len(set([seed,*ss]))==len(ss)+1 and not seen.intersection([seed,*ss]),'Pilot allocation collision'); ids.add(wid); seen.update([seed,*ss]); return {'world_id':wid,'role':role,'stratum':'MIXED','seed':seed,'station_seeds':ss}
    worlds=[{**allocate(f'HCI56-PILOT-{g}-r{i:04d}','PRECISION_PILOT'),'regime':g} for g in sorted(policy['regimes']) for i in range(1,policy['worlds_per_regime']+1)]
    ap=deepcopy(av['policy']); trajectories=[]
    for pattern,levels in sorted(ap['levels'].items()):
        for i in range(1,policy['trajectories_per_pattern']+1):
            tid=f'HCI56-PILOT-S7-{pattern}-r{i:04d}'; batches=[]
            for j,level in enumerate(levels):
                tick=ap['first_predict_tick']+j*ap['tick_spacing']; batches.append({'batch':j+1,'phase':'pre_shift' if j<2 else 'post_shift','level':level,'predict_tick':tick,'release_tick':tick+ap['feedback_delay'],'worlds':[allocate(f'{tid}-b{j+1:02d}-{role}',role) for role in ap['roles']]})
            trajectories.append({'trajectory_id':tid,'pattern':pattern,'batches':batches})
    design={'version':VERSION,'role':'PRECISION_PILOT','worlds':worlds,'trajectories':trajectories,'historical_design_sha256':[digest(x) for x in history]+[digest(ad_design)]}
    v={'version':VERSION,'scope':SCOPE,'policy':policy,'adaptive_policy':ap,'initial_fit_sha256':ad.FIT_SHA,'source_audit_sha256':ad.AUDIT_SHA,'base_plan_sha256':digest(base),'producer':producer(),'design_sha256':digest(design),**FLAGS}
    return v,design,base,old

def plan(config,out):
    v,d,_,_=compute_plan(config)
    with fresh_bundle(out,(config,)) as stage: eq.write(stage/'plan.json',v); eq.write(stage/'design.json',d)
    return {'result':'PASS','plan_sha256':digest(v),'design_sha256':digest(d),'world_count':len(d['worlds']),'trajectory_count':len(d['trajectories']),**FLAGS}

def route(config,root,ph):
    v,d,b,old=compute_plan(config); p.require(prior.load_json(root,'plan.json',ph)==v and prior.load_json(root,'design.json',v['design_sha256'])==d,'Pilot plan mismatch'); return v,d,b,old

def representation(base,policy,g):
    rep=deepcopy(base['representation']); rep['stations_per_world']=policy['stations_per_world']; rep['profiles']['MIXED']=policy['profiles']; rep['rates_percent']['MIXED'].update(policy['regimes'][g]['rates']); return rep

def world_unit(a,stage,v,base,fit):
    policy=v['policy']; g=a['regime']; rep=representation(base,policy,g); w,h=gen.generate_world(a,rep); wid=a['world_id']; ws=digest(w); hs=digest(h); rows=[]; panel=set(); mutations=defaultdict(Counter)
    for arm in policy['regimes'][g]['arms']:
        for cutoff in policy['regimes'][g]['cutoffs']:
            for s in w['stations']:
                sn=assess.snapshot(s,cutoff,arm,rep); case={'world_id':wid,'stratum':'MIXED','station':s,'snapshot':sn,'risk':risk.vectors(s,sn)}; cert=None; grades=None; mini=None
                if g=='S6':
                    binding={'world_id':wid,'stratum':'MIXED','plan_sha256':digest(v),'fit_sha256':ad.FIT_SHA,'public_manifest_sha256':ws,'explanation_version':exp.VERSION,'source_role':'PRECISION_PILOT','model_available_before_station_replay':True}
                    try: pr,cert=exp.certificate(case,fit,base['policy'],binding)
                    except ValueError as exc:
                        if str(exc)!='Likelihood failure: explanation scope incomplete': raise
                        pr=mq.prediction(case,fit,base['policy'])
                    if cert is not None:
                        expect=checker.expected(s,cutoff,arm,rep,base['policy'],fit,binding); grades=checker.checklist(cert,expect); mini=checker.checklist(exp.seal({k:cert['items'][k] for k in ('scope','decision')}),expect)
                        for name,target in exp.MUTATIONS.items():
                            key=(arm,cutoff,name)
                            if key in panel: continue
                            changed=exp.mutate(cert,name)
                            if changed is None: continue
                            panel.add(key); mutations[name]['detected' if checker.checklist(changed,expect)[target]!='CORRECT' else 'missed']+=1
                else: pr=mq.prediction(case,fit,base['policy'])
                rows.append({'cutoff':cutoff,'prediction':pr,'certificate':cert,'grades':grades,'minimal_grades':mini})
    commit={'world_id':wid,'regime':g,'public_sha256':ws,'restricted_sha256':hs,'rows':rows,'mutations':{k:dict(c) for k,c in mutations.items()},'prediction_tick':1000,'plan_sha256':digest(v)}
    path=stage/'worlds'/(wid+'-predictions.json'); eq.write(path,commit); ch=digest(commit)
    # Trusted synthetic operator, explicit commit before label/truth use.
    p.require(sha(path.read_bytes())==ch,'Pilot commitment mismatch')
    secret={z['station_id']:z for z in h['stations']}; public={s['station_id']:s for s in w['stations']}; groups=defaultdict(list); rr=[]; nom=Counter(); correct=Counter(); checks=0
    for row in rows:
        pr=row['prediction']; arm=pr['arm']; t=row['cutoff']; z=secret[pr['station_id']]; s=public[pr['station_id']]; key=f'{arm}:{t}'; groups[key].append((pr,z['truth']))
        if arm=='RICH' and t==1000:
            labels={x['id']:int(x['intentional']) for x in z['reports']}
            rr.extend({'station_id':s['station_id'],'report_id':x['report_id'],'label':labels[x['report_id']],'scores':x['scores'],'probabilities':x['probabilities'],'alerts':x['alerts']} for x in pr['risk'])
            sn=assess.snapshot(s,t,arm,rep); c=eq.evaluate({'world_id':wid,'stratum':'MIXED',**sn},s,z)['counts']; nom.update({k:c.get(k,0) for k in ('reports_generated','intrinsic_consistent','observable_consistent','stations_multiple_available')}); nom['stations']+=1
        if g=='S6':
            checks+=len(checker.ITEMS)
            if row['grades'] is None: correct['failed_snapshots']+=1
            else:
                correct['full_correct']+=sum(x=='CORRECT' for x in row['grades'].values()); correct['minimal_correct']+=sum(x=='CORRECT' for x in row['minimal_grades'].values()); correct['faithfulness_failures']+=sum(x!='CORRECT' for x in row['grades'].values())
    metrics={k:{m:mq.station_metrics([(mq.decisions(x)[m],y) for x,y in vals]) for m in mq.decisions(vals[0][0])} for k,vals in groups.items()}
    score={'world_id':wid,'regime':g,'commit_sha256':ch,'release_tick':1001,'risk_rows':rr,'metrics':metrics,'nominal_counts':dict(nom),'explanation':{'items':checks,**dict(correct)},'mutations':commit['mutations'],'prediction_failures':sum(row['prediction']['failure'] is not None for row in rows)}
    eq.write(stage/'worlds'/(wid+'-score.json'),score); return score

def rounded(x): return round(float(x),12)

def weighted_ap(labels,scores,weights):
    """Tie-group AP with integer multiplicities; no positives/missing => undefined."""
    p.require(len(labels)==len(scores)==len(weights),'AP length mismatch')
    counts=defaultdict(lambda:[0,0]); positives=0
    for y,s,w in zip(labels,scores,weights):
        if not w: continue
        if s is None: return None
        p.require(y in (0,1) and isfinite(s) and w>=0,'Invalid AP input'); counts[s][0]+=w*y; counts[s][1]+=w; positives+=w*y
    if not positives: return None
    tp=total=0; terms=[]
    for s in sorted(counts,reverse=True):
        a,b=counts[s]; tp+=a; total+=b; terms.append(a/positives*tp/total)
    return fsum(terms)

def ap_pair(group,indices,individual):
    mult=Counter(indices); rows=[(row,mult[i]) for i,w in enumerate(group) if mult[i] for row in w['risk_rows']]; y=[x['label'] for x,_ in rows]; weights=[n for _,n in rows]
    a=weighted_ap(y,[x['scores']['ENRICHED_FUSION'] for x,_ in rows],weights); b=weighted_ap(y,[x['scores'][individual] for x,_ in rows],weights)
    return None if a is None or b is None else a-b

def equal_group(values):
    return None if not values or any(x is None for x in values) else fsum(values)/len(values)

def bootstrap(groups,estimator,policy,key):
    """Resample independent units within regime, matched method inputs.
    Undefined draws retained as explicit counts, never redrawn.
    """
    n=[len(g) for g in groups]; observed=equal_group([estimator(g,list(range(len(g)))) for g in groups]); draws=[]
    rng=np.random.default_rng(gen.seed(policy['bootstrap_seed'],key))
    for _ in range(policy['bootstrap_draws']):
        value=equal_group([estimator(g,rng.integers(0,len(g),size=len(g)).tolist()) for g in groups]); draws.append(value)
    good=[x for x in draws if x is not None]; undef=len(draws)-len(good); width=None; interval=None; se=None
    if observed is not None and len(good)>1 and undef/len(draws)<=policy['max_undefined_fraction']:
        # Deterministic order-statistic quantile, no interpolation.
        ordered=sorted(good); lo=ordered[int(.025*(len(ordered)-1))]; hi=ordered[ceil(.975*(len(ordered)-1))]; interval=[rounded(lo),rounded(hi)]; width=max(abs(observed-lo),abs(hi-observed)); se=stdev(good)
    return {'estimate':None if observed is None else rounded(observed),'units_per_group':n,'bootstrap_draws':len(draws),'undefined_draws':undef,'interval_95_conditional_defined_draws':interval,'bootstrap_se':None if se is None else rounded(se),'half_width':None if width is None else rounded(width),'zero_spread':width==0 if width is not None else False}

def mean_sample(group,indices): return equal_group([group[i] for i in indices])

def size_proposal(stat,policy,key,range_width=None,blocked=False):
    """Approximate equal-n precision projection, not power or final allocation."""
    n=stat['units_per_group']; h=policy['half_width_targets'][key]; w=stat['half_width']; minimum=policy['minimum_final_units_per_group']; maximum=policy['maximum_final_units_per_group']
    if blocked: return {'status':'BLOCKED_NO_AUTHORIZATION','target_half_width':h,'recommended_per_group':None,'diagnostic_per_group':None}
    if w is None or not n or len(set(n))!=1: return {'status':'INSUFFICIENT_PRECISION_EVIDENCE','target_half_width':h,'recommended_per_group':None,'diagnostic_per_group':None}
    if stat['zero_spread'] or w==0:
        if range_width is None: return {'status':'DEGENERATE_PILOT_NO_SIZE','target_half_width':h,'recommended_per_group':None,'diagnostic_per_group':None}
        # Distribution-free conservative per-group bound (simultaneous over groups).
        raw=ceil(range_width**2*log(2*len(n)/policy['alpha'])/(2*h*h)); method='HOEFFDING_BOUNDED_ZERO_SPREAD_FALLBACK'
    else: raw=ceil(n[0]*(w/h)**2); method='BOOTSTRAP_HALF_WIDTH_SQRT_N_HEURISTIC'
    need=max(minimum,raw); return {'status':'PROPOSED_FOR_REVIEW' if need<=maximum else 'EXCEEDS_FROZEN_UNIT_CAP','target_half_width':h,'recommended_per_group':need if need<=maximum else None,'diagnostic_per_group':need,'method':method}

def holm(pvalues,alpha=.05):
    """Fixed family of five. Unavailable tests are kept as p=1 for adjustment,
    with no fabricated test statistic or scientific verdict."""
    p.require(set(pvalues)==set(ENDPOINTS) and 0<alpha<1,'Invalid Holm family')
    for x in pvalues.values(): p.require(x is None or (isfinite(x) and 0<=x<=1),'Invalid p value')
    ordered=sorted(ENDPOINTS,key=lambda h:(1 if pvalues[h] is None else pvalues[h],h)); adj={}; running=0
    for i,h in enumerate(ordered):
        running=max(running,min(1,(len(ordered)-i)*(1 if pvalues[h] is None else pvalues[h]))); adj[h]={'raw_p':pvalues[h],'adjusted_p':None if pvalues[h] is None else running,'reject':pvalues[h] is not None and running<=alpha}
    return adj

def combine_metrics(units,key,method):
    vals=[u['metrics'][key][method] for u in units]; n=sum(x['stations'] for x in vals); c=sum(x['validated'] for x in vals); w=sum(x['wrong_validated'] for x in vals); f=Counter(); statuses=Counter()
    for x in vals: f.update(x['failure_counts']); statuses.update(x['status_counts'])
    return {'stations':n,'validated':c,'wrong_validated':w,'coverage':eq.fraction(c,n),'wrong_validation_incidence':eq.fraction(w,n),'conditional_error':eq.fraction(w,c),'failure_counts':dict(f),'status_counts':dict(statuses)}

def analysis(worlds,trajectories,v,fit):
    policy=v['policy']; by={g:[x for x in worlds if x['regime']==g] for g in policy['regimes']}; individual=fit['risk']['selected_individual']; risk_summary={}; nominal={}; decision={}
    for g,units in by.items():
        rows=[x for u in units for x in u['risk_rows']]; y=[x['label'] for x in rows]; c=Counter()
        for u in units: c.update(u['nominal_counts'])
        if rows:
            risk_summary[g]={'worlds':len(units),'class_empty_worlds':sum(not any(x['label'] for x in u['risk_rows']) for u in units),'all_positive_worlds':sum(bool(u['risk_rows']) and all(x['label'] for x in u['risk_rows']) for u in units),'models':{m:{'ranking':r.metrics(y,[x['scores'][m] for x in rows],fit['risk']['models'][m]['operating_point']),'probability_diagnostics':r.calibration_metrics(y,[x['probabilities'][m] for x in rows])} for m in risk.METHODS}}
        if c: nominal[g]={**dict(c),'intrinsic_fraction':eq.fraction(c['intrinsic_consistent'],c['reports_generated']),'observable_fraction':eq.fraction(c['observable_consistent'],c['reports_generated']),'multiple_available_fraction':eq.fraction(c['stations_multiple_available'],c['stations'])}
        decision[g]={k:{m:combine_metrics(units,k,m) for m in units[0]['metrics'][k]} for k in units[0]['metrics']}
    h1=bootstrap([by['S1'],by['S2']],lambda g,i:ap_pair(g,i,individual),policy,'H1')
    h2groups=[]
    for g,key in [('S3','RICH:1000'),('S4','SPARSE:1000')]:
        h2groups.append([None if any(u['metrics'][key][m]['failure_counts'] for m in ('B1','OPERATIONAL')) else u['metrics'][key]['B1']['wrong_validation_incidence']-u['metrics'][key]['OPERATIONAL']['wrong_validation_incidence'] for u in by[g]])
    h2=bootstrap(h2groups,mean_sample,policy,'H2')
    h3={k:mq.matched(decision['S5']['RICH:1000']['ROBUST_'+k],decision['S5']['RICH:1000']['SELECTIVE_'+k[1:5]]) for k in [mq.point_name(l,m) for l in (.5,.7,.9) for m in (.05,.1,.2)]}
    e=Counter(); mutations=defaultdict(Counter); diffs=[]
    for u in by['S6']:
        x=u['explanation']; e.update(x); diffs.append(None if x.get('failed_snapshots',0) else (x.get('full_correct',0)-x.get('minimal_correct',0))/x['items'])
        for k,c in u['mutations'].items(): mutations[k].update(c)
    h4=bootstrap([diffs],mean_sample,policy,'H4')
    groups={g:[t for t in trajectories if t['pattern']==g] for g in sorted({t['pattern'] for t in trajectories})}; method='GUARDED_CUMULATIVE'
    h5values={g:[t['post_shift_brier_gain_vs_static'][method] for t in tt] for g,tt in groups.items()}; h5=bootstrap([h5values[g] for g in ('ABRUPT','GRADUAL','RECURRENT')],mean_sample,policy,'H5'); adaptive={}
    for g,tt in groups.items():
        actions=defaultdict(Counter)
        for t in tt:
            for m,c in t['actions'].items(): actions[m].update(c)
        adaptive[g]={'trajectories':len(tt),'gains':{m:equal_group([t['post_shift_brier_gain_vs_static'][m] for t in tt]) for m in ad.METHODS if m!='STATIC'},'guarded_gain_sd':rounded(stdev(h5values[g])),'guarded_gains':h5values[g],'actions':{m:dict(c) for m,c in actions.items()},'fit_failures':sum(a.get('reason')=='FIT_FAILED' for t in tt for b in t['batches'] for a in b['actions'].values())}
    sizes={'H1':size_proposal(h1,policy,'H1',2),'H2':size_proposal(h2,policy,'H2',2,True),'H3':{'status':'NOT_ESTIMABLE_ZERO_POSITIVE_COVERAGE','recommended_per_group':None},'H4':size_proposal(h4,policy,'H4',2),'H5':size_proposal(h5,policy,'H5',2)}
    # H4 any faithfulness failure or mutation miss blocks a completeness-only claim.
    return {'selected_individual':individual,'risk_by_regime':risk_summary,'nominal_consistency':nominal,'decisions':decision,'H1':h1,'H2':{**h2,'interpretation':'DESCRIPTIVE_INCIDENCE_ONLY_ZERO_OPERATIONAL_COVERAGE'},'H3':{'matched_grid':h3,'interpretation':'NO_POSITIVE_MATCHED_COVERAGE'},'H4':{**h4,'checklist':dict(e),'mutations':{k:dict(c) for k,c in mutations.items()}},'H5':{**h5,'by_pattern':adaptive},'size_proposals':sizes,'multiplicity_policy':{'method':'HOLM_FIXED_FIVE_UNAVAILABLE_AS_ONE_NO_PILOT_TESTS','alpha':policy['alpha'],'pilot_pvalues':holm(dict.fromkeys(ENDPOINTS),policy['alpha'])}}

def peak_rss():
    try:
        if os.name=='nt':
            import ctypes
            from ctypes import wintypes
            class PMC(ctypes.Structure):
                _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(n,ctypes.c_size_t) for n in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
            kernel=ctypes.windll.kernel32; kernel.GetCurrentProcess.restype=wintypes.HANDLE; fn=ctypes.windll.psapi.GetProcessMemoryInfo; fn.argtypes=[wintypes.HANDLE,ctypes.POINTER(PMC),wintypes.DWORD]; m=PMC(); m.cb=ctypes.sizeof(m)
            return int(m.PeakWorkingSetSize) if fn(kernel.GetCurrentProcess(),ctypes.byref(m),m.cb) else None
        import resource
        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)*(1 if sys.platform=='darwin' else 1024)
    except (ImportError,OSError,AttributeError): return None

def file_bytes(root): return sum(f.stat().st_size for f in root.rglob('*.json') if f.is_file())

def resource_record(units,elapsed,cpu,rss,report,stage,policy):
    groups=defaultdict(list)
    for u in units: groups[u['group']].append(u)
    stats={g:{'units':len(tt),'mean_wall_seconds':rounded(fsum(x['wall_seconds'] for x in tt)/len(tt)),'max_wall_seconds':max(x['wall_seconds'] for x in tt),'mean_bytes':rounded(fsum(x['bytes'] for x in tt)/len(tt))} for g,tt in groups.items()}
    projections={}
    for h,gs in {'H1':['S1','S2'],'H4':['S6'],'H5':['ABRUPT','GRADUAL','RECURRENT','NO_DRIFT']}.items():
        n=report['analysis']['size_proposals'][h]['diagnostic_per_group']; projections[h]=None if n is None else {'units_per_group':n,'serial_wall_seconds_upper_observed_projection':rounded(n*fsum(stats[g]['max_wall_seconds'] for g in gs)),'mean_storage_bytes_projection':ceil(n*fsum(stats[g]['mean_bytes'] for g in gs))}
    budget=policy['resource_budget']; b=file_bytes(stage); return {'version':VERSION,'report_sha256':digest(report),'platform':platform.platform(),'python':sys.version,'numpy':np.__version__,'thread_environment':{k:os.getenv(k) for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS')},'elapsed_seconds':rounded(elapsed),'cpu_seconds':rounded(cpu),'process_peak_rss_bytes':rss,'scientific_artifacts_bytes':b,'units':units,'groups':stats,'projections':projections,'budget_checks':{'pilot_time':elapsed<=budget['max_pilot_seconds'],'pilot_storage':b<=budget['max_pilot_bytes'],'projected_final_time':all(x is None or x['serial_wall_seconds_upper_observed_projection']<=budget['max_final_seconds'] for x in projections.values()),'projected_final_storage':all(x is None or x['mean_storage_bytes_projection']<=budget['max_final_bytes'] for x in projections.values())},'scope':'OBSERVED_LOCAL_RESOURCES_NOT_HARD_RUNTIME_ENFORCEMENT_OR_CROSS_ENVIRONMENT_EQUALITY'}

def compute(config,root,ph,audit,stage,measure=False):
    start=perf_counter(); cpu=process_time(); v,d,base,old=route(config,root,ph); fitted,anchor,anchors=ad.initial(audit,base,old); worlds=[]; trajectories=[]; units=[]; (stage/'worlds').mkdir(); (stage/'adaptive').mkdir()
    for a in d['worlds']:
        t=perf_counter(); worlds.append(world_unit(a,stage,v,base,fitted)); units.append({'unit_id':a['world_id'],'group':a['regime'],'wall_seconds':rounded(perf_counter()-t),'bytes':sum((stage/'worlds'/(a['world_id']+s)).stat().st_size for s in ('-predictions.json','-score.json'))})
    av={**v,'policy':v['adaptive_policy']}
    for t in d['trajectories']:
        begin=perf_counter(); trajectories.append(ad.trajectory(t,stage/'adaptive',av,base,fitted,anchor,anchors)); units.append({'unit_id':t['trajectory_id'],'group':t['pattern'],'wall_seconds':rounded(perf_counter()-begin),'bytes':file_bytes(stage/'adaptive'/t['trajectory_id'])})
    eq.write(stage/'adaptive'/'trajectories.json',trajectories)
    a=analysis(worlds,trajectories,v,fitted); report={'version':VERSION,'scope':SCOPE,'plan_sha256':ph,'design_sha256':v['design_sha256'],'initial_fit_sha256':ad.FIT_SHA,'producer':producer(),**FLAGS,'world_count':len(worlds),'trajectory_count':len(trajectories),'adaptive_world_count':sum(len(b['worlds']) for t in d['trajectories'] for b in t['batches']),'world_scores_sha256':digest(worlds),'adaptive_trajectories_sha256':digest(trajectories),'worlds':[{'world_id':x['world_id'],'regime':x['regime'],'commit_sha256':x['commit_sha256'],'score_sha256':digest(x)} for x in worlds],'analysis':a,'gates':{'G01':'REVIEW_REQUIRED_PRECISION_PROPOSALS_NOT_FINAL','G02':'REVIEW_REQUIRED_AP_POLICY_AND_REGIME_MAPPING','G03':'BLOCKED_ENRICHED_FUSION_CALIBRATION','G04':'BLOCKED_PROVENANCE_CHANNEL_AND_LIKELIHOOD_ADEQUACY','G05':'BLOCKED_NO_QUALIFIED_MATCHED_COVERAGE','G06':'REVIEW_REQUIRED_SYNTHETIC_STRUCTURAL_CHECKER','G07':'REVIEW_REQUIRED_SYNTHETIC_FEEDBACK_AND_S7_MAPPING','G08':'REVIEW_REQUIRED_FIXED_GRID_NOT_QUALIFIED','G09':'REVIEW_REQUIRED_LOCAL_RESOURCE_MEASUREMENT','G10':'REVIEW_REQUIRED_FIXED_FAMILY_AND_ANALYSIS_LOCK','G11':'REVIEW_REQUIRED_HISTORICAL_AND_FINAL_NUMERIC_POLICY','G12':'BLOCKED_INDEPENDENT_AUTHORIZATION_NOT_GRANTED'},'qualification_status':'PRECISION_PILOT_COMPLETED_NO_CONFIRMATORY_AUTHORIZATION','limitations':['S0-S7 are proposed enriched proxies; not final approved regimes.','Projected candidate counts only, not the full electoral vector.','No model reselection or second wave. No final significance tests.','H2 incidence advantage at zero coverage not useful validation; H3 undefined.','H4 checker is independently implemented, not externally authored; checklist comparison is structural by construction.','H5 complete synthetic feedback, shared frozen consensus, independent reset trajectories.','Sizing extrapolation assumes unchanged unit size and approximately inverse square-root precision; small pilot variance uncertain.']}
    eq.write(stage/'report.json',report)
    if measure: eq.write(stage/'resources.json',resource_record(units,perf_counter()-start,process_time()-cpu,peak_rss(),report,stage,v['policy']))
    return report

def summary(report,resources,verify=False):
    out={'result':'PASS','report_sha256':digest(report),'resources_sha256':digest(resources),**{k:report[k] for k in ('world_count','trajectory_count','adaptive_world_count','gates','qualification_status')},'size_proposals':report['analysis']['size_proposals'],'endpoints':{h:{k:report['analysis'][h].get(k) for k in ('estimate','half_width','undefined_draws')} for h in ('H1','H2','H4','H5')},'resource_budget_checks':resources['budget_checks'],**FLAGS}
    if verify: out['verification_status']='STATISTICAL_PILOT_REPLAY_MATCH'
    return out

def run(config,root,ph,audit,out):
    with fresh_bundle(out,(config,root,audit)) as stage: report=compute(config,root,ph,audit,stage,True); resources=parse((stage/'resources.json').read_bytes())
    return summary(report,resources)

def verify(config,root,ph,audit,run,expected,expected_resources):
    path=Path(run); report=prior.load_json(path,'report.json',expected); resources=prior.load_json(path,'resources.json',expected_resources); p.require(resources['report_sha256']==expected,'Resource report binding mismatch')
    with TemporaryDirectory() as tmp:
        stage=Path(tmp); replay=compute(config,root,ph,audit,stage); p.require(replay==report,'Statistical pilot report replay mismatch'); files={x.relative_to(stage).as_posix() for x in stage.rglob('*') if x.is_file()}; actual={x.relative_to(path).as_posix() for x in path.rglob('*') if x.is_file()}; p.require(files|{'resources.json'}==actual,'Pilot inventory mismatch')
        for name in sorted(files): p.require(safe_file(path.absolute(),name).read_bytes()==(stage/name).read_bytes(),'Pilot replay mismatch: '+name)
        p.require(resources['scientific_artifacts_bytes']==file_bytes(stage),'Resource storage count mismatch')
        v,d,_,_=route(config,root,ph); expected_units={x['world_id']:x['regime'] for x in d['worlds']}|{x['trajectory_id']:x['pattern'] for x in d['trajectories']}; p.require(len(resources['units'])==len(expected_units) and {x['unit_id']:x['group'] for x in resources['units']}==expected_units,'Resource unit binding mismatch')
        for x in resources['units']:
            uid=x['unit_id']; n=file_bytes(stage/'adaptive'/uid) if uid.startswith('HCI56-PILOT-S7-') else sum((stage/'worlds'/(uid+s)).stat().st_size for s in ('-predictions.json','-score.json')); p.require(x['bytes']==n and isfinite(x['wall_seconds']) and x['wall_seconds']>=0,'Invalid resource measurement')
        # Observations cannot be recreated; validate deterministic derived statistics.
        calculated=resource_record(resources['units'],resources['elapsed_seconds'],resources['cpu_seconds'],resources['process_peak_rss_bytes'],report,stage,v['policy']); p.require(all(resources[k]==calculated[k] for k in ('groups','projections','budget_checks','scientific_artifacts_bytes')),'Resource aggregation mismatch')
    return summary(report,resources,True)
