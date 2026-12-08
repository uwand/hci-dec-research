"""Step 5.7: deterministic evidence dossier. Deliberately no authorization path.

No held-out allocations, truth stores, simulator invocation or final hypothesis
scores are produced. The proposed amendment is frozen for external review.
"""
from collections import Counter
from math import ceil, exp, fsum, isfinite, log, ulp
from pathlib import Path, PurePosixPath
from sys import float_info
from zipfile import ZipFile
from . import protocol as p, statistical_pilot as pilot, explanation_checker as checker
from .artifacts import canonical_bytes, digest, sha, parse, safe_file, fresh_bundle

VERSION = 'final-experimental-lock-0.1'
POLICY_SHA = 'b13f15a3d97dffdd329252eb35a4e60c1a86400527e51249b967da61df9dd269'
FLAGS = {'scientific_qualification':False,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False}
DECISION = 'NO_GO_PENDING_INDEPENDENT_REDUCED_SCOPE_AUTHORIZATION'
REPORT_PATHS = {
    'step4-7-audit.zip':'report.json',
    **{f'step5-{s}-audit.zip':'report/report.json' for s in ('1','2','3','3a-revised','3b')},
    **{f'step5-{s}-audit.zip':'run/report.json' for s in ('4','5','6')},
    'HCI_DEC_Step5_6_Linux_reference.zip':'run/report.json',
}


def load_policy(config):
    config=Path(config); policy=parse(config.read_bytes())
    p.require(digest(policy)==POLICY_SHA,'Frozen final-lock policy mismatch')
    return policy


def check_sources(root,policy):
    """Check normalized text content, not Git line-ending conventions."""
    expected=policy['frozen_source']
    paths={f.relative_to(root).as_posix() for f in [*root.glob('src/hci_dec/**/*.py'),*root.glob('configs/**/*.json'),*root.glob('configs/**/*.yaml')]}
    added={'src/hci_dec/cli.py','src/hci_dec/experiment/final_lock.py','src/hci_dec/experiment/final_lock_cli.py','configs/step5_7_final_lock.json'}
    p.require(paths==set(expected)|added,'Frozen source inventory mismatch')
    for name,h in expected.items():
        f=safe_file(root,name)
        p.require(sha(f.read_text(encoding='utf-8').encode())==h,f'Frozen source mismatch: {name}')
    return {n:sha(safe_file(root,n).read_text(encoding='utf-8').encode()) for n in sorted(added)}


def archive(path,spec):
    """Exact byte pins protect historic archives, including known case aliases.
    Never extract; report case-fold collisions instead of rewriting history.
    """
    p.require(path.is_file() and not path.is_symlink(),f'Missing pinned archive: {path.name}')
    p.require(sha(path.read_bytes())==spec['sha256'],f'Historical archive digest mismatch: {path.name}')
    with ZipFile(path) as z:
        infos=z.infolist(); p.require(len(infos)==spec['members'] and sum(i.file_size for i in infos)<=100*1024*1024,'Archive inventory or size mismatch')
        names={}; folded=Counter()
        for i in infos:
            name=i.filename.replace('\\','/'); parts=PurePosixPath(name).parts
            p.require(parts and not name.startswith('/') and not any(x in ('..','.') or ':' in x for x in parts) and name not in names,'Unsafe or duplicate archive path')
            p.require(not i.is_dir() and (i.external_attr>>16)&0o170000 != 0o120000,'Unexpected archive directory or link')
            names[name]=z.read(i); folded[name.casefold()]+=1
        p.require(z.testzip() is None,'Archive CRC failure')
    return names, sorted(k for k,v in folded.items() if v>1)


def h4_contrast(full, minimal):
    """Paired sealed-subset contrast; fail closed if shared grades disagree.

    For a failed world the registered endpoint is zero plus a failure veto;
    no claim is tested on a dataset with any veto. This defines a bounded
    random variable even when a future certificate cannot be generated.
    """
    p.require(set(full)==set(minimal)==set(checker.ITEMS),'H4 checklist inventory mismatch')
    p.require(all(x in ('CORRECT','MISSING','INCORRECT') for x in [*full.values(),*minimal.values()]),'Unknown H4 grade')
    common={'scope','decision'}; extra=set(checker.ITEMS)-common
    p.require(all(full[k]==minimal[k] for k in common) and all(minimal[k]=='MISSING' for k in extra),'H4 sealed-subset contract violation')
    return sum(full[k]=='CORRECT' for k in extra)/len(checker.ITEMS)


def h4_size(half_width=.05,alpha=.05):
    p.require(0<half_width<=1 and 0<alpha<1,'Invalid H4 precision contract')
    return ceil((7/9)**2*log(2/alpha)/(2*half_width**2))


def h4_inference(differences, failure_veto=False,alpha=.05):
    """Distribution-free marginal interval and conservative one-sided p bound.
    Helper tested on constructed inputs only; not called on the pilot.
    """
    p.require(0<alpha<1 and type(failure_veto) is bool,'Invalid H4 inference settings')
    p.require(all(type(x) in (int,float) and isfinite(x) and 0<=x<=7/9 for x in differences),'H4 contrast outside proved range')
    if not differences or failure_veto: return {'estimate':None,'interval':None,'p':None}
    n=len(differences); mean=fsum(differences)/n; width=(7/9)*(log(2/alpha)/(2*n))**.5
    return {'estimate':mean,'interval':[max(0,mean-width),min(7/9,mean+width)],'p':max(float_info.min,exp(-2*n*mean**2/(7/9)**2))}


def centered_bootstrap_p(observed,draws,max_undefined=.01):
    """Approximate one-sided centered-bootstrap test (external review pending).
    Undefined draws count against rejection; no redraw or empirical p for a
    missing/degenerate endpoint. This helper never resamples pilot evidence.
    """
    p.require(0<=max_undefined<1,'Invalid undefined draw policy')
    p.require(all(x is None or (type(x) in (int,float) and isfinite(x)) for x in draws),'Invalid bootstrap draw')
    if observed is None or not draws: return None
    p.require(type(observed) in (int,float) and isfinite(observed),'Invalid estimate')
    good=[x for x in draws if x is not None]; bad=len(draws)-len(good)
    if not good or bad/len(draws)>max_undefined or min(good)==max(good): return None
    return (1+bad+sum(x-observed>=observed for x in good))/(len(draws)+1)


def check_h4_pilot(files):
    total=Counter(); contrasts=[]
    for n in sorted(files):
        if 'HCI56-PILOT-S6-' not in n or not n.endswith('-predictions.json'): continue
        obj=parse(files[n]); values=[]
        for row in obj['rows']:
            cert=row['certificate']; p.require(cert is not None and set(cert['items'])==set(checker.ITEMS) and digest(cert['items'])==cert['certificate_sha256'],'Invalid S6 pilot certificate')
            values.append(h4_contrast(row['grades'],row['minimal_grades']))
            total['certificates']+=1; total['shared_grade_pairs']+=2
            total['full_correct']+=sum(x=='CORRECT' for x in row['grades'].values()); total['minimal_correct']+=sum(x=='CORRECT' for x in row['minimal_grades'].values())
        p.require(len(values)==40,'S6 pilot world size mismatch'); contrasts.append(fsum(values)/len(values))
    p.require(len(contrasts)==20 and total['certificates']==800,'S6 pilot inventory mismatch')
    return {**dict(total),'worlds':len(contrasts),'all_contrasts_7_over_9':all(abs(x-7/9)<1e-15 for x in contrasts),'bounded_range':[0,7/9],'nominal_95_half_width':.05,'proposed_worlds':h4_size(),'prior_diagnostic_worlds':2952,'status':'MATHEMATICAL_REFINEMENT_PENDING_INDEPENDENT_REVIEW'}


def numeric_reservation(win,linux):
    path='run/worlds/HCI56-PILOT-S1-r0007-predictions.json'
    def row(files):
        return next(r['prediction'] for r in parse(files[path])['rows'] if r['prediction']['station_id']=='ST-0006')
    a,b=row(win),row(linux); x,y=a['bounds'][0]['margin'],b['bounds'][0]['margin']; d=abs(x-y); u=d/min(ulp(x),ulp(y))
    decisions=('B1','FORCED','OPERATIONAL','SELECTIVE_0.50','SELECTIVE_0.70','SELECTIVE_0.90','documentary_only','grid')
    p.require(u==8 and d<=1e-15 and all(a[k]==b[k] for k in decisions),'Expected numeric reservation not reproduced')
    return {'world_id':a['world_id'],'station_id':a['station_id'],'arm':a['arm'],'cutoff':1000,'field':'bounds[0].margin','windows':x,'linux':y,'absolute_difference':d,'ulp_difference':u,'four_ulp_compliant':False,'decisions_exact':True}


def resource_projection(policy,resources):
    allocations=policy['fixed_worlds']|policy['adaptive_trajectories']; groups={}
    for g,n in allocations.items():
        wall=max(r['groups'][g]['max_wall_seconds'] for r in resources); size=max(r['groups'][g]['mean_bytes'] for r in resources)
        groups[g]={'units':n,'projected_seconds':round(n*wall,9),'projected_bytes':ceil(n*size)}
    seconds=round(fsum(x['projected_seconds'] for x in groups.values()),9); size=sum(x['projected_bytes'] for x in groups.values())
    budget=policy['resource_budget']
    return {'groups':groups,'total_projected_seconds':seconds,'total_projected_bytes':size,'within_time':seconds<=budget['max_final_seconds'],'within_storage':size<=budget['max_final_bytes'],'scope':'PILOT_MAX_OBSERVED_UNIT_TIME_NOT_RUNTIME_GUARANTEE; EXCLUDES FINAL INFERENCE_AND_EXTERNAL_EVALUATOR'}


def gate_register(ids, pilot_gates):
    reasons=[
        'Precision proposal H1 201/group, H4 447 by narrower proved range, H5 20/pattern; independent approval pending; no power guarantee.',
        'Tie-group pooled AP, both-class rule, paired whole-world bootstrap and partial S1/S2 mapping proposed; review required.',
        'Nominal calibration failed. Relative discrimination and predictive loss only via explicit amendment; no probability qualification.',
        'Unqualified provenance/likelihood families; projected OUTSIDE only. No operational authorization.',
        'Zero robust positive coverage; H2 descriptive only and H3 not estimable.',
        'Separate checker, fresh S6 pilot and mutation panel; independence and narrowed contrast require approval.',
        'Synthetic complete feedback, repeated trajectories and partial S7 mapping; relative Brier only.',
        'Retain 27 likelihoods, nine grid points, sensitivity windows; no model selection or additional robustness corpus authorized.',
        'Projected resources within budget; execution environment and runtime enforcement still require review.',
        'Five-slot Holm and bounded/approximate inference proposed; final evaluator implementation and review pending.',
        '4 ULP contract violated by one 8 ULP margin; historic and opaque consensus hash reservations. No retrospective relaxation.',
        'No authenticated independent reviewer, no final seed escrow or approved execution/evaluation contract. No held-out access.'
    ]
    return {f'G{i:02d}':{'id':ids[i-1],'status':'BLOCKED' if i in (3,4,5,12) else 'REVIEW_REQUIRED','prior_status':pilot_gates[f'G{i:02d}'],'reason':reasons[i-1]} for i in range(1,13)}


def protocol(policy,base,v):
    n=sum(policy['fixed_worlds'].values()); t=sum(policy['adaptive_trajectories'].values()); worlds=n+t*18
    return {'status':'FROZEN_PROPOSAL_NOT_APPROVED','amendment_required':True,'primary_family':['H1','H2','H3','H4','H5'],
            'H1':{'status':'CANDIDATE_DISCRIMINATION_ONLY','contrast':'ENRICHED_FUSION_MINUS_ENRICHED_LOGIT','regimes':['S1','S2'],'scores':'raw scores; tie-group pooled AP, equal regime weight','class_policy':'keep all worlds; both classes required in each pooled regime; no dropped reports or failed invocations','test':'one-sided centered paired stratified whole-world bootstrap, approximate','sensitivity':['LEGACY_PROXY_LOGIT','ENRICHED_SVM'],'controls':['S0 false alert incidence; AP and recall undefined without positives']},
            'H2':{'status':'DIAGNOSTIC_ONLY_NOT_AUTHORIZED','contrast':'B1_MINUS_OPERATIONAL_WRONG_VALIDATION_INCIDENCE','reason':'zero operational coverage, cannot establish useful resistance'},
            'H3':{'status':'NOT_ESTIMABLE_NOT_AUTHORIZED','contrast':'conditional error at prespecified positive matched coverage','reason':'COMMON_UPSTREAM q=0.40 ceiling and unqualified operational likelihood'},
            'H4':{'status':'CANDIDATE_STRUCTURAL_ONLY','contrast':'full minus sealed scope/decision subset; nine fixed categories','regimes':['S6'],'arms':['NOISY','LATE'],'cutoffs':[50,1000],'unit':'world; average all 40 snapshots','range':[0,7/9],'test':'one-sided Hoeffding p upper bound; marginal 95% Hoeffding interval','veto':'any missing/invalid certificate, shared-grade mismatch, full checklist failure or applicable mutation missed => no H4 support/test; record all failures; failed unit assigned zero for bounded composite only','not_claimed':'human comprehension or general zero failure probability'},
            'H5':{'status':'CANDIDATE_RELATIVE_PREDICTIVE_LOSS_ONLY','contrast':'STATIC_MINUS_GUARDED_CUMULATIVE','unit':'independent reset trajectory','primary_patterns':['ABRUPT','GRADUAL','RECURRENT'],'control':'NO_DRIFT','post_batches':[3,4,5,6],'loss':'Brier over same TRAIN_FEEDBACK cases; equal trajectory and pattern weight','test':'one-sided centered paired stratified trajectory bootstrap, approximate','sensitivity':['SCHEDULED_CUMULATIVE','SCHEDULED_SLIDING_2','GUARDED_SLIDING_2'],'guard':'same preprocessor, threshold, feedback timing and anchored initial fit; no terminal update','not_claimed':'operationally calibrated probabilities or improved consensus'},
            'allocation':{'fixed_worlds':policy['fixed_worlds'],'adaptive_trajectories':policy['adaptive_trajectories'],'fixed_total':n,'trajectory_total':t,'adaptive_worlds':t*18,'world_total':worlds,'station_total':worlds*policy['stations_per_world'],'S6_snapshots':policy['fixed_worlds']['S6']*40,'new_H2_H3_worlds':0,'new_ROBUSTNESS_worlds':0,'seed_status':'UNALLOCATED_PENDING_INDEPENDENT_CUSTODY','seed_contract':'External evaluator commits private master and analysis seeds, verifies disjoint world and station seeds against all historical plans and reserved allocations, publishes only commitment before inference; seeds disclosed after authorized scoring. No allocation issued here.'},
            'model':{'initial_fit_sha256':pilot.ad.FIT_SHA,'base_plan_sha256':digest(base),'risk_and_likelihood_policy':base['policy'],'representation':base['representation'],'adaptive_policy':v['adaptive_policy'],'pilot_regime_mapping':v['policy']['regimes'],'mapping_scope':'projected three-candidate vectors; synthetic document surrogates; S4/S5 diagnostic only; no full revisions, no temporary/misleading S7 drift; no claims for omitted interventions'},
            'analysis':{'alpha':policy['alpha'],'bootstrap_draws':policy['bootstrap_draws'],'bootstrap':'with replacement within group, same sampled world/trajectory indices across methods; equal groups; NumPy PCG64, independently committed seed; retain undefined draws, no redraw; percentile order statistics as pilot; both classes required for H1 pooled draws','undefined_draw_policy':'above 1% no inferential p or CI; otherwise conditional-defined marginal CI, all undefined draws count against rejection in centered bootstrap p; zero-spread bootstrap => no test, except H4 separate bound','multiplicity':'fixed five-slot Holm, unavailable p treated as 1 internally; no fabricated raw or adjusted p; no pilot p-values','direction':'positive effects favorable; one-sided superiority versus zero; report two-sided marginal 95% intervals, not simultaneous intervals','failure_policy':'retain all eligible units; separate numerical errors/timeouts/missing/invalid/abstain/review; missing primary data prevents a confirmatory test, no selective deletion or replacement; H4 explicit veto','precision':'H1/H5 heuristics not power guarantees; H4 nominal marginal bound; no sample extension based on effect or significance','verdicts':['SUPPORTED','NOT_SUPPORTED','CONTRADICTED','INCONCLUSIVE','NOT_ESTIMABLE'],'confirmatory_status':'REQUIRES_APPROVED_FINAL_EVALUATOR_AND_INFERENCE_CONTRACT'},
            'coherence_contract':'strict >80% intrinsic and observable in nominal S0/S1; S2 stress exception proposed explicitly, not applied retroactively; no S5 nominal claim; external approval required',
            'numeric_policy':policy['numeric_policy'],'resource_budget':policy['resource_budget'],
            'authorization':{'decision':DECISION,'independent_review':'not received','requirements':['Approve explicit Chapter 10 reduced-scope amendment and each included endpoint','Authenticate reviewer and approval against this exact dossier digest using independent channel','Resolve G11 or explicitly restrict the approved claim and environment; no retroactive tolerance expansion','Freeze independent evaluation/analysis code, pre-release access boundary, runtime limits and failure policy','Commit fresh disjoint seed allocations under independent custody','Issue separately versioned authorization; this code has no enable route']},**FLAGS}


def compute(config,evidence_dir):
    config=Path(config).absolute(); root=config.parent.parent; policy=load_policy(config); added=check_sources(root,policy)
    v,d,base,old=pilot.compute_plan(config.parent/'step5_6_statistical_pilot.json')
    evidence={}; reports={}; archives={}; directory=Path(evidence_dir)
    for name,spec in sorted(policy['evidence'].items()):
        files,collisions=archive(directory/name,spec); archives[name]=files
        entry={**spec,'casefold_collisions':collisions}
        if name in REPORT_PATHS:
            raw=files[REPORT_PATHS[name]]; report=parse(raw); p.require(raw==canonical_bytes(report),'Noncanonical historical report')
            p.require(all(report[k] is False for k in FLAGS),'Unexpected authorization in historical evidence'); reports[name]=report; entry['report_sha256']=sha(raw)
        evidence[name]=entry
    w=archives['step5-6-audit.zip']; l=archives['HCI_DEC_Step5_6_Linux_reference.zip']; wr=reports['step5-6-audit.zip']; lr=reports['HCI_DEC_Step5_6_Linux_reference.zip']
    p.require(wr['analysis']==lr['analysis'],'Pilot analysis cross-environment mismatch')
    for f in (w,l):
        p.require(parse(f['plan/plan.json'])==v and parse(f['plan/design.json'])==d,'Pilot plan or design binding mismatch')
    ver=parse(w['run-verify.json'].decode('utf-8-sig').encode()); p.require(ver['result']=='PASS' and ver['verification_status']=='STATISTICAL_PILOT_REPLAY_MATCH' and ver['report_sha256']==digest(wr) and ver['resources_sha256']==sha(w['run/resources.json']),'Windows pilot verification binding mismatch')
    p.require(all(ver[k] is False for k in FLAGS),'Unexpected replay authorization')
    fit=parse(archives['step5-3b-audit.zip']['fitted/fit.json']); p.require(digest(fit)==pilot.ad.FIT_SHA==wr['initial_fit_sha256']==lr['initial_fit_sha256'],'Frozen model binding mismatch')
    resources=[parse(f['run/resources.json']) for f in (w,l)]; p.require(all(r['report_sha256']==digest(report) for r,report in zip(resources,(wr,lr))),'Resource binding mismatch')
    seq=archives['step4-6-sequential-supplement.zip']; p.require(sha(seq['predictions.json'])=='e0698734638d029b2ad8ec47c20e3f1014523a8df06f9e11c3d67a811c9ae0a0','Sequential supplement mismatch')
    ids=[g['id'] for g in reports['step4-7-audit.zip']['gates']]; p.require(len(ids)==12,'Gate identity mismatch')
    h4=check_h4_pilot(w); p.require(h4['proposed_worlds']==policy['fixed_worlds']['S6']<=policy['unit_cap'],'H4 proposal mismatch')
    locked=protocol(policy,base,v)
    report={'version':VERSION,'scope':policy['scope'],'result':'PASS','decision':DECISION,'scientific_qualification':False,**FLAGS,'policy_sha256':digest(policy),'protocol_sha256':digest(locked),'evidence':evidence,'frozen_source':policy['frozen_source'],'lock_producer':added,'gates':gate_register(ids,wr['gates']),'H4_bound_review':h4,'numeric_reservation':numeric_reservation(w,l),'resource_projection':resource_projection(policy,resources),'pilot_endpoints':{k:wr['analysis'][k]['estimate'] for k in ('H1','H2','H4','H5')}|{'H3':None},'pilot_size_proposals':wr['analysis']['size_proposals'],'historical_reservations':['Step 5.1 case-collision/missing supplement and two divergent worlds unresolved','Step 4.5 four divergent adaptive certificates unavailable','Step 4.6 original sequential supplement recovered; historical comparator rejects two margins','Steps 5.5/5.6 four opaque frozen consensus prediction hashes each; numerical cause not proven','Step 5.6 eight-ULP margin fails frozen four-ULP limit'],'review_status':'NO_INDEPENDENT_AUTHORIZATION_RECEIVED','writing_budget':policy['writing_budget'],'CDOP':'Deferred special-case theory; canonical shared origin, final tally board AND official record mandatory corroboration, distinct objects not independent origins; no changes to current general models; introduced before final evaluation.','limitations':['Pinned evidence and consistency checks, not re-execution of all historical runs','No final data generated, no held-out labels, no confirmatory p-values','Local verification is not independent scientific authorization']}
    return locked,report


def summary(locked,report):
    return {'result':'PASS','decision':DECISION,'protocol_sha256':digest(locked),'report_sha256':digest(report),'gate_counts':dict(Counter(g['status'] for g in report['gates'].values())),'allocation':locked['allocation'],'H4_bound_review':report['H4_bound_review'],'resource_projection':report['resource_projection'],**FLAGS}


def lock(config,evidence,out):
    with fresh_bundle(out,(config,evidence)) as stage:
        a,b=compute(config,evidence); (stage/'protocol.json').write_bytes(canonical_bytes(a)); (stage/'report.json').write_bytes(canonical_bytes(b))
    return summary(a,b)


def verify(config,evidence,run,expected_report,expected_protocol):
    root=Path(run); p.require({f.name for f in root.iterdir()}=={'protocol.json','report.json'},'Unexpected lock inventory')
    a,b=compute(config,evidence)
    for name,obj,expected in [('protocol.json',a,expected_protocol),('report.json',b,expected_report)]:
        raw=safe_file(root,name).read_bytes(); p.require(sha(raw)==expected and raw==canonical_bytes(obj),'Final lock replay or digest mismatch')
    return {**summary(a,b),'verification_status':'FINAL_LOCK_REPLAY_MATCH_NO_AUTHORIZATION'}
