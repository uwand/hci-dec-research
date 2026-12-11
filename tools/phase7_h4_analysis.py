"""Step 7.5: pinned structural fidelity diagnostics; archived veto is binding."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
import json
import math
import tempfile
try:
    from . import phase7_data_extraction as e
    from . import phase7_h1_analysis as h1
except ImportError:
    import phase7_data_extraction as e
    import phase7_h1_analysis as h1

L=e.lock; require=L.require; canonical=L.canonical; sha=L.sha; ROOT=L.ROOT
SCHEMA=ROOT/'analysis/phase7_h4_analysis_schema.json'
COMMIT74='fc6c463075da5a5f2e71a3f55723f0d0f95fde51'
AUDIT74='4e092260e6f5c38e6b3804e4fd208f23e7ac0d61dd6e561f6cb6bda350254cdb'
AUDIT63='052eef59a85784c2657c6df3b79ef650d89821eb2ad226e6782b68f57d770407'
AUDIT53B='a9ced693c12c45846ea2e3f32791221a3d08bab0de2a2e4a4ed583c9f3fb117d'
FIT='17c7996146385b15426b7389262ba8834e4ef54a9f7c28c0c060ccfa099db5dd'
CATEGORIES=e.CATEGORIES; SHARED=('scope','decision'); EXTRA=tuple(k for k in CATEGORIES if k not in SHARED)
ARMS=('NOISY','LATE'); CUTOFFS=(50,1000); STATIONS=tuple(f'ST-{i:04d}' for i in range(1,11))
GRADES=('CORRECT','INCORRECT','MISSING','UNAVAILABLE')
STATUSES=('DETECTED','MISSED','NOT_APPLICABLE','UNEXERCISED_UNKNOWN')
WORLDS=tuple(f'HCI61-DIAGNOSTIC-S6-r{i:04d}' for i in range(1,448))
TABLES=('h4_worlds','h4_snapshots','h4_mutation_cells','units','worlds')
FILES={'h4-report.json','h4-world-diagnostics.jsonl','h4-failure-details.jsonl'}
STATUS='LOCAL_H4_STRUCTURAL_ASSESSMENT_COMPLETE_VETO_NO_INFERENCE'

def schema_value():
    return {'version':'0.8.4','scope':L.SCOPE,'arms':list(ARMS),'cutoffs':list(CUTOFFS),'categories':list(CATEGORIES),'shared_categories':list(SHARED),'mutations':e.MUTATIONS,'worlds':447,'snapshots_per_world':40,'mutation_cells_per_world':60,'veto_policy':'ZERO_WHOLE_FAILED_WORLD_FOR_DESCRIPTIVE_COMPOSITE_ONLY_NO_TEST_NO_INTERVAL','files':sorted(FILES),'forensic_policy':'post-execution targeted checker replay on archived failed snapshots only; never replaces archived grades'}

def schema():
    require(L.parse(SCHEMA.read_bytes())==schema_value(),'H4 schema mismatch')

def fraction(a,b): return a/b if b else None

def exact(x): return {'numerator':x.numerator,'denominator':x.denominator,'value':float(x)}

def grade_pair(full,mini):
    # Unavailable is separate from a recorded MISSING grade.
    for g in (full,mini):
        if g is not None:
            require(set(g)==set(CATEGORIES) and all(v in GRADES[:3] for v in g.values()),'Invalid grade inventory/value')
    if full is None or mini is None: return None,[],False
    shared=[k for k in SHARED if full[k]!=mini[k]]
    sealed=all(mini[k]=='MISSING' for k in EXTRA)
    delta=sum(v=='CORRECT' for v in full.values())-sum(v=='CORRECT' for v in mini.values())
    return delta if not shared and sealed else None,shared,sealed

def snapshot_info(x):
    full=x['full_grades']; mini=x['minimal_grades']; delta,shared,sealed=grade_pair(full,mini)
    absent=x['certificate_sha256'] is None or full is None or mini is None
    bad=[k for k in CATEGORIES if full is not None and full[k]!='CORRECT']
    failed=absent or bool(shared) or not sealed or bool(bad) or x['failure'] is not None
    require(type(x['snapshot_failure']) is bool and x['snapshot_failure']==failed,'Snapshot failure mismatch')
    return {'missing_certificate':x['certificate_sha256'] is None,'unavailable_grades':full is None or mini is None,'shared_mismatch':shared,'sealed_subset_ok':sealed,'full_noncorrect':bad,'raw_delta_ninths':delta,'failed':failed}

def mutation_status(x,missing_certificate):
    require(x['mutation'] in e.MUTATIONS and x['target']==e.MUTATIONS[x['mutation']],'Mutation target mismatch')
    r=x['record']
    if r is None: status='UNEXERCISED_UNKNOWN' if missing_certificate else 'NOT_APPLICABLE'
    else:
        require(all(r[k]==x[k] for k in ('arm','cutoff','mutation','target')) and r['station_id'] in STATIONS and r['grade'] in GRADES[:3],'Mutation record mismatch')
        status='MISSED' if r['grade']=='CORRECT' else 'DETECTED'
    require(x['status']==status,'Mutation status mismatch'); return status

def bounded_world(infos,missed):
    require(len(infos)==40,'Snapshot denominator mismatch')
    veto=any(x['failed'] for x in infos) or missed>0
    if veto: return veto,Fraction(0)
    require(all(x['raw_delta_ninths']==7 for x in infos),'Veto-free contrast mismatch')
    return veto,Fraction(sum(x['raw_delta_ninths'] for x in infos),9*40)

def load(analysis_audit,extraction_audit):
    c,a=e.load_parent(analysis_audit); h=c['frozen_analysis_verbatim']['H4']; req=c['implementation_requirements']
    require(h['arms']==list(ARMS) and h['cutoffs']==list(CUTOFFS) and h['range']==[0,7/9] and h['unit']=='world; average all 40 snapshots' and c['allocation']['fixed_worlds']['S6']==447 and req['H4_snapshot_categories']==list(CATEGORIES) and req['H4_shared_categories']==list(SHARED) and req['H4_veto_observed_technical_status']=='NO_TEST_NO_INTERVAL_WITH_VETO','H4 contract mismatch')
    with L.pinned_zip(extraction_audit,h1.AUDIT72) as z:
        m=L.members(z,19); am=L.read(z,m,'archive-manifest.json',strict=False); inv=am['inventory']
        require(set(inv)==set(m)-{'archive-manifest.json'},'Archive inventory mismatch')
        for n,info in inv.items():
            require(m[n].file_size==info['bytes'],'Archive member size mismatch: '+n)
            with z.open(m[n]) as f: require(L.stream_sha(f)==info['sha256'],'Archive member digest mismatch: '+n)
        require(am['git_commit']==h1.COMMIT72 and am['extraction_manifest_sha256']==h1.MANIFEST72 and am['analysis_lock_sha256']==e.LOCK71 and am['step7_1_archive_sha256']==e.AUDIT71,'Extraction archive binding mismatch')
        mf=L.read(z,m,'data/extraction-manifest.json',h1.MANIFEST72); L.flags(mf)
        require(mf['result']=='PASS' and mf['status']=='LOCAL_DIAGNOSTIC_DATASETS_VALIDATED_NO_INFERENCE' and mf['analysis_population']=='PRIMARY_ONLY' and mf['gate_status']==L.GATES and mf['analysis_lock_sha256']==e.LOCK71 and mf['step6_3_archive_sha256']==AUDIT63==c['source_pins']['step6_3_archive_sha256'] and mf['scientific_inference_performed'] is False and mf['analysis_metrics_computed']==0 and mf['H4']=='VETO_NO_TEST_NO_INTERVAL','Extraction scope mismatch')
        require(L.text_sha(e.SCHEMA)==mf['schema_sha256'] and L.source_matches('tools/phase7_data_extraction.py',mf['extractor_sha256'],L.text_sha(e.__file__)),'Extraction source mismatch')
        require(mf['rows']==e.EXPECTED and mf['H4_veto_ids']==a['campaign']['H4_veto_ids']==L.VETO,'Population binding mismatch')
        for n,info in mf['inventory'].items(): require({k:info[k] for k in ('sha256','bytes')}==inv['data/'+n],'Dataset inventory mismatch')
        tables={n:h1.read_table(z,m,mf,n+'.jsonl') for n in TABLES}
    return c,a,mf,tables

def verify_predecessor(path):
    with L.pinned_zip(path,AUDIT74) as z:
        m=L.members(z,10); a=L.read(z,m,'archive-manifest.json',strict=False)
        require(a['git_commit']==COMMIT74 and set(a['inventory'])==set(m)-{'archive-manifest.json'},'Step 7.4 binding mismatch')
        for n,info in a['inventory'].items():
            raw=z.read(m[n]); require(info=={'bytes':len(raw),'sha256':sha(raw)},'Step 7.4 member mismatch: '+n)
        r=L.read(z,m,'data/h2-h3-report.json','cda1dbeca6c9e2e4bfabf433f2e4d1673daaa613e36261f66be4b4c4530c77ec'); L.flags(r)
        require(r['H2']['status']=='HISTORICAL_ONLY' and r['H3']['status']=='NOT_ESTIMABLE','Predecessor status mismatch')

def grouped(rows,field='world_id'):
    d=defaultdict(list)
    for row in rows: d[row[field]].append(row)
    return d

def indexed_worlds(t):
    h=e.index(t['h4_worlds'],('world_id',)); u=e.index([x for x in t['units'] if x['group']=='S6'],('unit_id',)); w=e.index([x for x in t['worlds'] if x['group']=='S6'],('world_id',))
    require(set(h)==set(u)==set(w)=={(wid,) for wid in WORLDS},'S6 world inventory mismatch')
    for wid in WORLDS:
        x=w[(wid,)]; r=u[(wid,)]; q=h[(wid,)]
        require(x['unit_id']==wid and x['station_count']==10 and x['role']=='FINAL_DIAGNOSTIC_LOCAL' and x['batch'] is None and r['kind']=='FIXED' and r['fit_failures']==r['prediction_failures']==0 and type(q['veto']) is bool and r['H4_veto'] is q['veto'] and r['status']==('COMPLETED_WITH_RECORDED_FAILURES' if q['veto'] else 'COMPLETED'),'S6 unit binding mismatch')
    return h,u,w

def raw_ref(report,ref,expected):
    require(ref['member']== 'primary/data/'+expected and ref['sha256']==report['inventory'][expected]['sha256'],'Source lineage mismatch: '+expected)

def check_certificate(cert,pred,row):
    require((None if cert is None else e.digest(cert))==row['certificate_sha256'],'Certificate hash mismatch')
    if cert is None: return False
    body=cert['items']; seal=set(cert)=={'items','certificate_sha256'} and cert['certificate_sha256']==e.digest(body) and set(body)==set(CATEGORIES)
    # Preserve invalid certificates as failures, never silently repair.
    require(seal or row['snapshot_failure'],'Unrecorded invalid certificate')
    if seal:
        require(body['scope']['snapshot_sha256']==row['snapshot_sha256'] and body['scope']['station_id']==row['station_id'] and body['scope']['world_id']==row['world_id'] and body['scope']['arm']==row['arm'] and body['scope']['cutoff']==row['cutoff'],'Certificate scope binding mismatch')
        require(all(pred[k]==v for k,v in body['decision'].items()),'Certificate/prediction decision mismatch')
    return seal

def forensic_inputs(path,contract,execution):
    with L.pinned_zip(path,AUDIT53B) as z:
        m=L.members(z,89,windows=True); fit=L.read(z,m,'fitted/fit.json',FIT); base=L.read(z,m,'plan/plan.json',execution['operator_context']['base_plan_sha256'])
    require(contract['historical_evidence']['step5-3b-audit.zip']['sha256']==AUDIT53B and execution['initial_fit_sha256']==FIT,'Historical fit binding mismatch')
    # Only the historical checker and its representation helper are invoked, no fit/generator.
    from hci_dec.experiment import explanation_checker as checker, statistical_pilot as pilot
    source_dir=Path(checker.__file__).parent
    for n,pin in execution['operator_context']['producer'].items(): require(L.text_sha(source_dir/n)==pin,'Frozen producer changed: '+n)
    return checker,pilot.representation(base,execution['operator_context']['policy'],'S6'),base['policy'],fit['body']

def forensic(checker,rep,policy,fit,public,raw):
    cert=raw['certificate']; pred=raw['prediction']
    if cert is None: return {'status':'CERTIFICATE_ABSENT'}
    scope=cert['items']['scope']; binding={k:scope[k] for k in ('world_id','stratum','plan_sha256','fit_sha256','public_manifest_sha256','explanation_version','source_role','model_available_before_station_replay')}
    station=next(s for s in public['stations'] if s['station_id']==pred['station_id'])
    expected=checker.expected(station,raw['cutoff'],pred['arm'],rep,policy,fit,binding); grades=checker.checklist(cert,expected)
    mini={'items':{k:cert['items'][k] for k in SHARED}}; mini['certificate_sha256']=e.digest(mini['items']); minigrades=checker.checklist(mini,expected)
    d=cert['items']['decision']; b=expected['decision']; keys=[k for k in sorted(d) if k!='forced_confidence' and d[k]!=b[k]]
    probs=pred['central']['COMMON_UPSTREAM']; ranked=sorted(probs[:-1],reverse=True); gap=ranked[0]-ranked[1] if len(ranked)>1 else None
    return {'status':'TARGETED_CHECKER_REPLAY_POST_EXECUTION','full_grades':grades,'minimal_grades':minigrades,'archived_grades_reproduced':grades==raw['grades'] and minigrades==raw['minimal_grades'],'exact_decision_differences':{k:{'archived':d[k],'checker':b[k]} for k in keys},'forced_confidence_within_checker_tolerance':checker.approx(d['forced_confidence'],b['forced_confidence']),'archived_candidate_vectors':pred['vectors'],'archived_common_upstream_candidate_probabilities':probs[:-1],'archived_top_two_gap':gap,'archived_top_two_gap_ulps':gap/math.ulp(ranked[0]) if gap is not None else None,'operational_decision_equal':d['OPERATIONAL']==b['OPERATIONAL'],'robust_grid_equal':d['grid']==b['grid']}

def counts_summary(counts,denom):
    return {k:{'full':{g:counts['full',k,g] for g in GRADES},'minimal':{g:counts['minimal',k,g] for g in GRADES},'denominator':denom} for k in CATEGORIES}

def mutation_summary(counts):
    out={}
    for name in e.MUTATIONS:
        c={s:counts[name,s] for s in STATUSES}; executed=c['DETECTED']+c['MISSED']; out[name]={'target':e.MUTATIONS[name],**c,'executed':executed,'detection_fraction_executed':fraction(c['DETECTED'],executed)}
    return out

def analyze(analysis_audit,extraction_audit,campaign_audit,context_audit,predecessor_audit,out):
    schema(); c,a,mf,t=load(analysis_audit,extraction_audit); verify_predecessor(predecessor_audit)
    h,u,w=indexed_worlds(t); snaps=grouped(t['h4_snapshots']); muts=grouped(t['h4_mutation_cells']); require(set(snaps)==set(muts)==set(WORLDS),'H4 group mismatch')
    grade_counts=Counter(); groups=defaultdict(Counter); mutation_counts=Counter(); mutation_groups=defaultdict(Counter); group_n=Counter(); group_bad=Counter(); composite=[]; veto_ids=[]; failed=[]; raw_delta=[]; cert_counts=Counter(); diagnostic_counts=Counter()
    with L.pinned_zip(campaign_audit,AUDIT63) as z, (out/'h4-world-diagnostics.jsonl').open('xb') as fw, (out/'h4-failure-details.jsonl').open('xb') as ff:
        m=L.members(z,19564); report=L.read(z,m,'primary/data/report.json',c['source_pins']['primary_report_sha256']); require(report['records'] and report['S6_snapshots']==17880,'Campaign binding mismatch')
        er=report['inventory']['execution-contract.json']; execution=L.read(z,m,'primary/data/execution-contract.json',er['sha256']); L.flags(execution)
        checker,rep,policy,fit=forensic_inputs(context_audit,c,execution)
        records=e.index([x for x in report['records'] if x['group']=='S6'],('unit_id',)); require(set(records)==set(h),'Campaign world mismatch')
        for wid in WORLDS:
            q=h[(wid,)]; unit=u[(wid,)]; world=w[(wid,)]; rec=records[(wid,)]; require(all(rec[k]==unit[k] for k in ('H4_veto','score_sha256','status','fit_failures','prediction_failures')),'Campaign ledger mismatch')
            pn=f'worlds/{wid}-predictions.json'; sn=f'worlds/{wid}-score.json'; pubn=f'public/{wid}.json'
            raw_ref(report,q['score_source'],sn); raw_ref(report,world['score_source'],sn)
            score=L.read(z,m,'primary/data/'+sn,report['inventory'][sn]['sha256']); raw=L.read(z,m,'primary/data/'+pn,report['inventory'][pn]['sha256'])
            require(raw['world_id']==score['world_id']==wid and raw['regime']==score['regime']=='S6' and score['commit_sha256']==e.digest(raw) and score['prediction_failures']==0 and all(q[k]==score['H4'][k] for k in ('veto','failures','snapshots','mutation_applicable','mutation_missed','mutation_not_applicable','mutation_unexercised_cells')),'Original score binding mismatch')
            by=e.index(snaps[wid],('station_id','arm','cutoff')); expected={(sid,arm,tick) for sid in STATIONS for arm in ARMS for tick in CUTOFFS}; require(set(by)==expected and len(raw['rows'])==40,'Snapshot inventory mismatch')
            infos=[]; world_grade=Counter(); seen=set(); world_fail=[]; world_mut=Counter(); public=None
            for i,r in enumerate(raw['rows']):
                p=r['prediction']; key=(p['station_id'],p['arm'],r['cutoff']); require(key in by and key not in seen and p['world_id']==wid,'Original snapshot identity mismatch'); seen.add(key); x=by[key]; raw_ref(report,x['prediction_source'],pn)
                require(x['prediction_source']['position']=={'rows':i} and x['group']=='S6' and x['world_veto'] is q['veto'] and x['snapshot_sha256']==p['snapshot_sha256'] and x['failure']==p['failure'] and x['full_grades']==r['grades'] and x['minimal_grades']==r['minimal_grades'],'Snapshot extraction mismatch')
                seal=check_certificate(r['certificate'],p,x); info=snapshot_info(x); infos.append(info); cert_counts['present' if r['certificate'] is not None else 'absent']+=1; cert_counts['valid_seal' if seal else 'absent_or_invalid_seal']+=1
                group=(key[1],key[2]); group_n[group]+=1; group_bad[group]+=int(info['failed']); diagnostic_counts['shared_mismatch_snapshots']+=int(bool(info['shared_mismatch'])); diagnostic_counts['full_noncorrect_snapshots']+=int(bool(info['full_noncorrect'])); diagnostic_counts['prediction_failure_snapshots']+=int(x['failure'] is not None)
                for format_,g in [('full',r['grades']),('minimal',r['minimal_grades'])]:
                    for cat in CATEGORIES:
                        grade='UNAVAILABLE' if g is None else g[cat]; k=(format_,cat,grade); grade_counts[k]+=1; groups[group][k]+=1; world_grade[k]+=1
                if info['raw_delta_ninths'] is not None: raw_delta.append(info['raw_delta_ninths'])
                if info['failed']:
                    if public is None:
                        raw_ref(report,world['public'],pubn); public=L.read(z,m,'primary/data/'+pubn,raw['public_sha256'])
                    diag=forensic(checker,rep,policy,fit,public,r); detail={**x,**info,'certificate_seal_valid':seal,'forensic':diag}; ff.write(canonical(detail)); failed.append(detail); world_fail.append(list(key))
            require(seen==expected,'Snapshot coverage mismatch')
            panel=e.index(raw['mutation_panel'],('arm','cutoff','mutation')); cells=e.index(muts[wid],('arm','cutoff','mutation')); expected_cells={(arm,tick,name) for arm in ARMS for tick in CUTOFFS for name in e.MUTATIONS}; require(set(cells)==expected_cells and set(panel)<=expected_cells,'Mutation cell inventory mismatch')
            missing=any(x['missing_certificate'] for x in infos)
            for key,x in sorted(cells.items()):
                raw_ref(report,x['prediction_source'],pn); require(x['record']==panel.get(key),'Mutation extraction mismatch'); status=mutation_status(x,missing); world_mut[status]+=1; mutation_counts[key[2],status]+=1; mutation_groups[key[:2]][key[2],status]+=1
            applied=world_mut['DETECTED']+world_mut['MISSED']; require(applied==q['mutation_applicable']==len(panel) and world_mut['MISSED']==q['mutation_missed'] and 60-applied==q['mutation_unexercised_cells'] and q['mutation_not_applicable']==(None if missing else world_mut['NOT_APPLICABLE']),'Mutation denominator mismatch')
            veto,value=bounded_world(infos,world_mut['MISSED']); require(veto==q['veto'] and float(value)==score['H4']['world_contrast'],'Archived composite/veto mismatch')
            require(sorted(world_fail)==sorted(f['snapshot'] for f in q['failures'] if 'snapshot' in f),'Failure list mismatch')
            require(bool(q['failures'])==veto,'Failure registry mismatch'); composite.append(value)
            if veto: veto_ids.append(wid)
            fw.write(canonical({'world_id':wid,'veto':veto,'bounded_composite':exact(value),'raw_grades':counts_summary(world_grade,40),'snapshot_failures':world_fail,'archived_failures':q['failures'],'mutation_status_counts':{s:world_mut[s] for s in STATUSES},'score_source':q['score_source'],'prediction_source':{'member':'primary/data/'+pn,'sha256':report['inventory'][pn]['sha256']}}))
    require(veto_ids==a['campaign']['H4_veto_ids']==L.VETO and len(composite)==447 and len(failed)==10 and sum(group_n.values())==17880,'Final H4 allocation/veto mismatch')
    mc={s:sum(mutation_counts[n,s] for n in e.MUTATIONS) for s in STATUSES}; require(mc['DETECTED']+mc['MISSED']==26616 and sum(mc.values())==26820,'Mutation total mismatch')
    mean=sum(composite,Fraction(0))/len(composite); full_correct=sum(grade_counts['full',k,'CORRECT'] for k in CATEGORIES); minimal_correct=sum(grade_counts['minimal',k,'CORRECT'] for k in CATEGORIES)
    result={'version':'0.8.4','result':'PASS','status':STATUS,'scope':L.SCOPE,**L.FLAGS,'gate_status':L.GATES,'analysis_population':'PRIMARY_ONLY','source_commit':COMMIT74,'step7_4_archive_sha256':AUDIT74,'step7_2_archive_sha256':h1.AUDIT72,'extraction_manifest_sha256':h1.MANIFEST72,'step7_1_archive_sha256':e.AUDIT71,'analysis_lock_sha256':e.LOCK71,'step6_3_archive_sha256':AUDIT63,'primary_report_sha256':c['source_pins']['primary_report_sha256'],'historical_fit_archive_sha256':AUDIT53B,'initial_fit_sha256':FIT,'dataset_sha256':{n:mf['inventory'][n+'.jsonl']['sha256'] for n in TABLES},'H4':'VETO_NO_TEST_NO_INTERVAL','estimate':None,'interval':None,'raw_p':None,'adjusted_p':None,'holm_slot':None,'worlds':447,'snapshots':17880,'veto_worlds':len(veto_ids),'veto_ids':veto_ids,'veto_world_fraction':fraction(len(veto_ids),447),'snapshot_failures':len(failed),'snapshot_failure_fraction':fraction(len(failed),17880),'certificate_counts':dict(cert_counts),'diagnostic_counts':dict(diagnostic_counts),'full_checklist':{'correct':full_correct,'denominator':17880*9,'fraction':fraction(full_correct,17880*9)},'minimal_checklist':{'correct':minimal_correct,'denominator':17880*9,'fraction':fraction(minimal_correct,17880*9)},'grades_by_category':counts_summary(grade_counts,17880),'raw_snapshot_difference_descriptive':exact(Fraction(sum(raw_delta),9*len(raw_delta))) if raw_delta else None,'raw_snapshot_difference_defined':len(raw_delta),'bounded_composite_descriptive':exact(mean),'bounded_composite_policy':'equal world weight; zero entire veto world; not inferential estimate','by_arm_cutoff':[{'arm':g[0],'cutoff':g[1],'snapshots':group_n[g],'snapshot_failures':group_bad[g],'grades':counts_summary(groups[g],group_n[g]),'mutations':mutation_summary(mutation_groups[g])} for g in sorted(group_n)],'mutation_status_counts':mc,'mutation_executed':mc['DETECTED']+mc['MISSED'],'mutation_detection_fraction_executed':fraction(mc['DETECTED'],mc['DETECTED']+mc['MISSED']),'mutations_by_type':mutation_summary(mutation_counts),'forensic_summary':{'targeted_snapshots':len(failed),'archived_grades_reproduced':sum(x['forensic'].get('archived_grades_reproduced') is True for x in failed),'forced_only_exact_decision_mismatch':sum(set(x['forensic'].get('exact_decision_differences',{}))=={'FORCED'} for x in failed),'operational_decision_equal':sum(x['forensic'].get('operational_decision_equal') is True for x in failed),'robust_grid_equal':sum(x['forensic'].get('robust_grid_equal') is True for x in failed),'maximum_archived_top_two_gap_ulps':max(x['forensic']['archived_top_two_gap_ulps'] for x in failed),'policy':'targeted post-execution recheck, never replaces archived grades or expands inference'},'scientific_inference_performed':False,'confirmatory_inference_performed':False,'new_statistical_tests':0,'new_bootstrap_draws':0,'worlds_generated':0,'model_fits':0,'limitations':['Structural checklist against independently implemented, not independently authored, checker; no human comprehension study.','Mutation detection is conditional on the exercised panel, not a population error bound.','Raw grade counts and bounded composite are descriptive; veto forbids H4 test, interval and p-value.','Targeted forensic replay is post-execution and covers only the ten recorded failed snapshots; no producer re-execution, no change to tie-breaking or tolerance.','No new model fit, no held-out access, no CDOP implementation; G11 remains unresolved.']}
    (out/'h4-report.json').write_bytes(canonical(result)); inv={}
    for n in sorted(FILES):
        p=out/n
        with p.open('rb') as f: inv[n]={'bytes':p.stat().st_size,'sha256':L.stream_sha(f)}
    manifest={'version':'0.8.4','result':'PASS','status':STATUS,'scope':L.SCOPE,**L.FLAGS,'gate_status':L.GATES,'source_commit':COMMIT74,'step7_4_archive_sha256':AUDIT74,'step7_2_archive_sha256':h1.AUDIT72,'step7_1_archive_sha256':e.AUDIT71,'step6_3_archive_sha256':AUDIT63,'analysis_lock_sha256':e.LOCK71,'extraction_manifest_sha256':h1.MANIFEST72,'historical_fit_archive_sha256':AUDIT53B,'schema_sha256':L.text_sha(SCHEMA),'analyzer_sha256':L.text_sha(__file__),'environment':L.environment(),'inventory':inv,'H4':result['H4'],'scientific_inference_performed':False,'confirmatory_inference_performed':False}
    (out/'h4-manifest.json').write_bytes(canonical(manifest)); return result,manifest

def compare(original,replay,expected):
    names=FILES|{'h4-manifest.json'}; require({p.name for p in original.iterdir()}==names and {p.name for p in replay.iterdir()}==names,'H4 inventory mismatch')
    require(sha(L.safe_file(original/'h4-manifest.json').read_bytes())==expected,'Expected H4 manifest mismatch')
    for n in sorted(names):
        with L.safe_file(original/n).open('rb') as a,(replay/n).open('rb') as b: require(L.stream_sha(a)==L.stream_sha(b),'H4 replay mismatch: '+n)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('analyze','verify'):
        s=sub.add_parser(cmd)
        for k in ('analysis-audit','extraction-audit','campaign-audit','context-audit','predecessor-audit','out'): s.add_argument('--'+k,required=True)
        if cmd=='verify': s.add_argument('--expected-manifest-sha256',required=True)
    a=p.parse_args(); inputs=(a.analysis_audit,a.extraction_audit,a.campaign_audit,a.context_audit,a.predecessor_audit); out=e.safe_output(a.out,inputs,a.command=='analyze')
    if a.command=='analyze':
        out.parent.mkdir(parents=True,exist_ok=True); out.mkdir(); report,manifest=analyze(*inputs,out)
    else:
        with tempfile.TemporaryDirectory(prefix='phase75-replay-',dir=out.parent) as tmp:
            report,manifest=analyze(*inputs,Path(tmp)); compare(out,Path(tmp),a.expected_manifest_sha256)
    result={k:report[k] for k in ('result','status','version','H4','worlds','snapshots','veto_worlds','snapshot_failures','bounded_composite_descriptive','mutation_status_counts','forensic_summary','estimate','interval','raw_p','adjusted_p','scientific_inference_performed','confirmatory_inference_performed','scientific_qualification')}
    result.update(manifest_sha256=sha(canonical(manifest)),report_sha256=manifest['inventory']['h4-report.json']['sha256'])
    if a.command=='verify': result['verification_status']='LOCAL_H4_REPLAY_MATCH_VETO_NO_INFERENCE'
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))

if __name__=='__main__': main()
