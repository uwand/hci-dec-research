"""Historical evidence qualification; no fitting, truth reads or held-out enable path.

The registry pins the *previously audited* engineering snapshot, not a trust
root for arbitrary future results. All gates are conservative and versioned.
"""
from pathlib import Path, PurePosixPath
from math import isfinite, ulp, ceil
from zipfile import ZipFile
import os
import platform
import stat
import tempfile
from itertools import combinations
import numpy as np
import yaml
from . import protocol as p, evaluation_public as ep, evaluation_restricted as er
from . import risk_training as rt, consensus_training as ct
from .artifacts import canonical_bytes, digest, sha, parse, safe_file, fresh_bundle, hash_value
from .adaptive_training import _commit

VERSION = 'experimental-readiness-0.1'
SCOPE = 'ENGINEERING_READINESS_NO_HELD_OUT_AUTHORIZATION'
REGISTRY_SHA256 = '72e53bd084b8d5e43471271bd9b5baa4a2b5ba354eae035b854cbdc808d253a7'
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_ULP = 4
MAX_ABSOLUTE = 1e-15
PILOT_MIN_PER_STRATUM = 20  # proposed engineering planning floor, not final qualification


def read_registry(path):
    obj = parse(Path(path).read_bytes())
    # Source config may have CRLF on a Windows Git checkout.
    p.require(digest(obj) == REGISTRY_SHA256, 'Historical evidence registry digest mismatch')
    return obj


def read_archive(path, expected):
    """No extraction; accept Windows path separators, reject aliases/links/extras.

    Pins canonical parsed objects so BOM/CRLF in PowerShell summaries and zip
    compression metadata do not change the historical evidence identity.
    """
    out = {}
    with ZipFile(path) as z:
        infos = z.infolist()
        p.require(len(infos) <= len(expected) + 20 and sum(i.file_size for i in infos) <= MAX_ARCHIVE_BYTES, 'Audit archive budget exceeded')
        seen = set()
        for i in infos:
            name = i.filename.replace('\\', '/')
            path_parts = PurePosixPath(name).parts
            p.require(name and not name.startswith('/') and ':' not in name and '..' not in path_parts and '\x00' not in name and not stat.S_ISLNK(i.external_attr >> 16), 'Unsafe audit archive entry')
            normalized = PurePosixPath(name).as_posix()
            p.require(normalized == name.rstrip('/') and normalized not in seen, 'Duplicate or noncanonical audit entry')
            seen.add(normalized)
            if name.endswith('/'):
                p.require(any(k.startswith(normalized + '/') for k in expected), 'Unexpected audit directory')
                continue
            p.require(name in expected, 'Unexpected audit file')
            value = parse(z.read(i))
            p.require(digest(value) == expected[name], f'Historical evidence digest mismatch: {name}')
            out[name] = value
    p.require(set(out) == set(expected), 'Incomplete audit archive')
    return out


def reference_files(root, pins):
    root = Path(root).absolute()
    p.require({f.name for f in root.iterdir()} == set(pins), 'Reference inventory mismatch')
    result = {}
    for name, h in pins.items():
        raw = safe_file(root, name).read_bytes()
        p.require(sha(raw) == h, 'Linux reference digest mismatch')
        obj = parse(raw)
        p.require(raw == canonical_bytes(obj), 'Noncanonical Linux reference')
        result[name] = obj
    return result


def certificate_integrity(c):
    if c is None:
        return
    p.require(type(c) is dict and c['consensus_sha256'] == digest(c['consensus']), 'Consensus certificate inner digest mismatch')
    p.require(c['certificate_sha256'] == digest({k:v for k,v in c.items() if k != 'certificate_sha256'}), 'Certificate digest mismatch')


def numeric_path(path):
    """Allow only the probability/likelihood leaves observed in the v0.5.5 audit.

    Never relax decisions, gate flags, margins, threshold settings, identities,
    raw risk scores, evidence grades, counts, or any structural field.
    """
    if path[:2] != ('certificate','consensus'):
        return False
    tail = path[2:]
    if len(tail) == 4 and tail[0] == 'conditional_models' and type(tail[1]) is int and tail[2] in ('likelihood','posterior'):
        return True
    if len(tail) == 3 and tail[0] == 'vector_authenticity_probabilities' and tail[2] in ('lower','upper'):
        return True
    return len(tail) == 4 and tail[0] == 'hypotheses' and type(tail[1]) is int and tail[2] == 'posterior_bound' and tail[3] in ('lower','upper')


def compare_predictions(left, right):
    """Exact structural/decision comparison + narrow floating audit.

    Tolerance is a proposed *engineering comparison* only, never used by
    inference, never applied before hashing, never a proof of scientific adequacy.
    """
    p.require(type(left) is list and type(right) is list and len(left)==len(right) and len(left)>0, 'Prediction population mismatch')
    seen=set(); changed=[]; count=0; max_abs=0.; max_ulp=0.; rejected=[]
    def walk(a,b,path):
        nonlocal count,max_abs,max_ulp
        if type(a) is not type(b):
            rejected.append((path,'TYPE_MISMATCH')); return
        if isinstance(a,dict):
            if set(a)!=set(b):
                rejected.append((path,'KEY_MISMATCH')); return
            for k in sorted(a):
                if path==('certificate',) and k in ('certificate_sha256','consensus_sha256'):
                    continue  # both independently verified before comparison
                walk(a[k],b[k],path+(k,))
        elif isinstance(a,list):
            if len(a)!=len(b):
                rejected.append((path,'LENGTH_MISMATCH')); return
            for i,(x,y) in enumerate(zip(a,b)): walk(x,y,path+(i,))
        elif a!=b or (type(a) is float and a.hex()!=b.hex()):
            if type(a) is float and numeric_path(path) and isfinite(a) and isfinite(b) and 0<=a<=1 and 0<=b<=1:
                delta=abs(a-b); units=delta/min(ulp(a),ulp(b))
                count+=1; max_abs=max(max_abs,delta); max_ulp=max(max_ulp,units)
                if delta==0 or delta>MAX_ABSOLUTE or units>MAX_ULP or (a==0)!=(b==0) or (a==1)!=(b==1):
                    rejected.append((path,'NUMERIC_TOLERANCE_EXCEEDED'))
                elif any((a>=v)!=(b>=v) for v in (.5,.7,.9)):
                    rejected.append((path,'THRESHOLD_SIDE_CHANGED'))
            else:
                rejected.append((path,'NONPERMITTED_DIFFERENCE'))
    for a,b in zip(left,right):
        key=tuple(a[k] for k in ('world_id','station_id','contest_id','cutoff_minute'))
        p.require(key not in seen and key==tuple(b[k] for k in ('world_id','station_id','contest_id','cutoff_minute')), 'Prediction identity mismatch')
        seen.add(key)
        certificate_integrity(a['certificate']); certificate_integrity(b['certificate'])
        before=len(rejected); walk(a,b,())
        # Even a numerically small difference must not change ordering or ties.
        if a['certificate'] is not None and b['certificate'] is not None and len(rejected)==before:
            for i,(x,y) in enumerate(zip(a['certificate']['consensus']['conditional_models'] or [],b['certificate']['consensus']['conditional_models'] or [])):
                u,v=x['posterior'],y['posterior']
                for j,k in combinations(sorted(u),2):
                    if ((u[j]>u[k])-(u[j]<u[k])) != ((v[j]>v[k])-(v[j]<v[k])):
                        rejected.append((('certificate','consensus','conditional_models',i,'posterior'), 'POSTERIOR_ORDER_CHANGED'))
        if canonical_bytes(a)!=canonical_bytes(b):
            changed.append({'world_id':key[0],'station_id':key[1],'contest_id':key[2],'cutoff_minute':key[3], 'within_policy':len(rejected)==before})
    return {'snapshot_count':len(left),'exact_snapshot_count':len(left)-len(changed),'different_snapshot_count':len(changed), 'different_numeric_leaves':count,'max_absolute_difference':max_abs,'max_ulp_difference':max_ulp,'different_snapshots':changed,'rejected_difference_count':len(rejected),'rejected_examples':[{'path':list(x),'reason':r} for x,r in rejected[:20]],'comparison_status':'ENGINEERING_NUMERIC_EQUIVALENCE' if not rejected else 'NOT_EQUIVALENT','decisions_exact':all(a['decisions']==b['decisions'] for a,b in zip(left,right)), 'policy':{'max_absolute':MAX_ABSOLUTE,'max_ulp':MAX_ULP,'allowed_fields':'EXPLICIT_CERTIFICATE_PROBABILITY_AND_LIKELIHOOD_LEAVES_ONLY','threshold_crossing_allowed':False,'posterior_order_changes_allowed':False,'scientific_qualification':False}}


def precision_plan(strata, target_half_width):
    """Proposed balanced allocation for a stratified mean of independent pairs.

    Normal approximation, conditional on pilot variance; never auto-freezes N.
    Incomplete/undersized pilot does not yield a sample-size recommendation.
    """
    p.require(type(target_half_width) in (int,float) and isfinite(target_half_width) and 0<target_half_width<1, 'Invalid precision target')
    p.require(type(strata) is dict and bool(strata), 'Missing pilot strata')
    for vals in strata.values():
        p.require(type(vals) is list and all(x is None or (type(x) in (float,int) and isfinite(x)) for x in vals), 'Invalid pilot contrast')
    counts={g:{'total':len(v),'defined':sum(x is not None for x in v)} for g,v in strata.items()}
    result={'target_half_width':target_half_width,'pilot_counts':counts,'proposed_pilot_floor':PILOT_MIN_PER_STRATUM,'balanced_worlds_per_stratum':None,'qualified':False}
    if any(c['defined']!=c['total'] or c['total']<PILOT_MIN_PER_STRATUM for c in counts.values()):
        return result|{'status':'INSUFFICIENT_OR_INCOMPLETE_INDEPENDENT_PILOT'}
    variance=sum(0.0 if all(x==v[0] for x in v) else float(np.var(v,ddof=1)) for v in strata.values())
    p.require(isfinite(variance), 'Nonfinite pilot variance')
    if variance==0:
        return result|{'status':'ZERO_PILOT_VARIANCE_REQUIRES_REVIEW'}
    n=max(PILOT_MIN_PER_STRATUM,ceil(1.96**2*variance/(len(strata)**2*target_half_width**2)))
    return result|{'status':'PROVISIONAL_NORMAL_APPROXIMATION_ONLY','balanced_worlds_per_stratum':n}


def checks(reg, archives, ref, lock, candidate):
    a,b,c,d=(archives[str(n)] for n in range(3,7)); h=reg['design_sha256']
    selection=a['selection.json']; calibration=a['calibration.json']; model=b['model.json']; am=c['run/manifest.json']; h5=d['h5-audit.json']
    rt.validate_artifact(selection,'RISK_SELECTION'); rt.validate_artifact(calibration,'RISK_CALIBRATION'); ct.validate_fit(model)
    artifacts={'selection':digest(selection),'calibration':digest(calibration),'consensus':digest(model)}
    p.require(selection['design_sha256']==calibration['design_sha256']==model['design_sha256']==h and calibration['selection_sha256']==artifacts['selection'], 'Historical model binding mismatch')
    for report,value,status in [(a['selection-verify.json'],selection,'RISK_SELECTION_REPLAY_MATCH'),(a['calibration-verify.json'],calibration,'RISK_CALIBRATION_REPLAY_MATCH'),(b['fit-verify.json'],model,'CONSENSUS_LIKELIHOOD_FIT_REPLAY_MATCH')]:
        p.require(report['result']=='PASS' and report['artifact_sha256']==digest(value) and report['verification_status']==status and report['external_artifact_checked'] is True, 'Historical model verification mismatch')
    p.require(am['initial_design_sha256']==h and all(am['initial_artifacts'][k]==v for k,v in artifacts.items()), 'Historical adaptive binding mismatch')
    p.require(c['run-verify.json']['manifest_sha256']==digest(am) and c['run-verify.json']['verification_status']=='ADAPTIVE_PREQUENTIAL_REPLAY_MATCH', 'Historical adaptive verification mismatch')
    p.require(set(am['files_sha256'])=={k.removeprefix('run/') for k in c if k.startswith('run/') and k!='run/manifest.json'}, 'Historical adaptive inventory mismatch')
    for k,v in am['files_sha256'].items(): p.require(digest(c['run/'+k])==v,'Historical adaptive file binding mismatch')
    p.require(h5['adaptive_manifest_sha256']==digest(am) and h5['result']=='PASS', 'H5 evidence binding mismatch')
    # Rescore the authorized, previously committed feedback. No new label
    # release or model fitting. Write only validated archive members to a
    # private temporary directory (never use extractall).
    with tempfile.TemporaryDirectory(prefix='readiness-h5-') as tmp:
        tmp=Path(tmp); design=tmp/'design.json'; stream=tmp/'stream.json'; run=tmp/'run'
        design.write_bytes(canonical_bytes(lock)); stream.write_bytes(canonical_bytes(c['stream-design.json'])); run.mkdir()
        for name in {'manifest.json'}|set(am['files_sha256']):
            (run/name).write_bytes(canonical_bytes(c['run/'+name]))
        replay=er.adaptive_audit(design,h,stream,digest(c['stream-design.json']),run,digest(am),artifacts['selection'],artifacts['calibration'],artifacts['consensus'])
        p.require(replay==h5,'Historical H5 metric replay mismatch')
    summaries={}; old_producer=None
    for mode in ('fixed','sequential'):
        get=lambda name:d[f'{mode}/{name}.json']
        pm,rm,s=get('public-manifest'),get('restricted-manifest'),get('restricted-summary')
        pc,sc=get('commit-verify'),get('score-verify')
        p.require(pm['model_artifacts']==artifacts and pm['design_sha256']==rm['design_sha256']==s['design_sha256']==h and pm['partition']==s['partition']=='DEVELOPMENT' and pm['mode']==s['mode']==mode,'Historical evaluation binding mismatch')
        p.require(rm['public_manifest_sha256']==digest(pm) and rm['files_sha256']['summary.json']==digest(s),'Historical score binding mismatch')
        p.require(pc['manifest_sha256']==digest(pm) and pc['predictions_sha256']==pm['predictions_sha256'] and pc['verification_status']=='PUBLIC_EVALUATION_REPLAY_MATCH' and pc['result']=='PASS','Historical public verification mismatch')
        p.require(sc['manifest_sha256']==digest(rm) and sc['summary_sha256']==digest(s) and sc['verification_status']=='RESTRICTED_SCORE_REPLAY_MATCH' and sc['result']=='PASS','Historical restricted verification mismatch')
        p.require(sc['endpoints']=={k:{a:b for a,b in v.items() if a!='pairs'} for k,v in s['endpoints'].items()},'Historical endpoint summary mismatch')
        p.require(pm['scientific_qualification'] is rm['scientific_qualification'] is s['scientific_qualification'] is False,'Unexpected qualification claim')
        if old_producer is None: old_producer=pm['producer']
        p.require(pm['producer']==old_producer,'Historical producer mismatch')
        summaries[mode]=s
    p.require(summaries['fixed']['endpoints']==summaries['sequential']['endpoints'],'Fixed/sequential endpoint mismatch')
    pm=d['fixed/public-manifest.json']; windows=d['fixed/predictions.json']; linux=ref['linux-fixed-predictions.json']; env=ref['environment.json']
    p.require(digest(windows)==pm['predictions_sha256'] and len(windows)==pm['snapshot_count'],'Historical fixed prediction binding mismatch')
    p.require(env['predictions_sha256']==digest(linux) and env['source_producer']==old_producer and env['design_sha256']==h and env['model_artifacts']==artifacts and env['public_sources']==pm['public_sources'],'Reference provenance mismatch')
    now=ep.producer(); changed=[k for k,v in old_producer.items() if now.get(k)!=v]; added=sorted(set(now)-set(old_producer))
    p.require(set(changed)=={'cli.py'} and set(added)=={'experiment/readiness.py','experiment/readiness_cli.py'},'Unexpected change to historical inference/evaluator source')
    comparison=compare_predictions(windows,linux)
    comparison.update(windows_predictions_sha256=digest(windows),linux_predictions_sha256=digest(linux))
    s=summaries['fixed']; ep_ = s['endpoints']; by={x['regime']:x for x in s['regime_metrics']}
    def totals(regimes,method):
        return {k:sum(by[g]['station'][method][k] for g in regimes) for k in ('stations','validated','wrong_validated')}
    h2=totals(('S3','S4'),'HCI-DEC'); h3=totals(('S5',),'HCI-DEC')
    # Legacy descriptive_mcse estimates replication standard error, not the numerical error of the bootstrap.
    endpoints={k:{'difference':v['equal_regime_mean'],'world_counts':v['world_counts'],'complete_world_population':v['complete_world_population'],'descriptive_bootstrap_95':v['descriptive_bootstrap_95'],'world_replication_standard_error':v['descriptive_mcse'],'bootstrap_simulation_mcse':None} for k,v in ep_.items()}
    endpoints['H1']['pooled_regime_difference']=ep_['H1']['equal_regime_pooled_ap_difference']
    endpoints['H2'].update(h2); endpoints['H3'].update(h3)
    endpoints['H4']['full_checklist']=by['S6']['explanations']['full']
    endpoints['H5']={'difference':h5['post_shift_report_weighted_static_minus_guarded'],'scheduled_difference':h5['post_shift_report_weighted_static_minus_scheduled'],'independent_trajectories':1,'post_shift_world_count':h5['post_shift_world_count'],'uncertainty_status':h5['uncertainty_status']}
    planning={k:precision_plan({g:[x['difference'] for x in ep_[k]['pairs'] if x['regime']==g] for g in ep_[k]['world_counts']},.05) for k in ('H1','H2','H3','H4')}
    blockers={
      p.PENDING[0]:'No independent precision pilot; provisional candidate allocation is not final.',
      p.PENDING[1]:'H1 has an undefined world AP; pooled and complete-pair estimands differ. Final estimand not frozen.',
      p.PENDING[2]:'Risk calibration fitted but not independently qualified; negative development contrast is retained, not a gate requiring a positive effect.',
      p.PENDING[3]:'Conditional likelihood family is not qualified; common-origin scenario prevents the two-group gate.',
      p.PENDING[4]:'HCI-DEC coverage is zero in S3/S4 and S5; H3 comparison undefined. Meaningful coverage protocol not qualified.',
      p.PENDING[5]:'Seven-item engineering checker uses exact model replay; no independent explanation qualification.',
      p.PENDING[6]:'One dependent adaptive trajectory; descriptive thresholds and feedback schedule not final.',
      p.PENDING[7]:'Final sensitivity grid, ablations and oracle diagnostics not executed/locked.',
      p.PENDING[8]:'No qualified actual resource budgets, timeout supervision or final failure estimand.',
      p.PENDING[9]:'No frozen final inference/p-value method or complete qualified H1-H5 multiplicity analysis.',
      'CROSS_ENVIRONMENT_NUMERIC_QUALIFICATION':'Fixed replay compared under proposed engineering policy; Step 4.5 four complete certificates and sequential certificate population not compared; boundary stress qualification outstanding.',
      'INDEPENDENT_EVALUATOR_AND_AUTHORIZATION':'Trusted local operator and persistent hashes are not independently authenticated authorization; held-out evaluator remains locked.'}
    gates=[{'id':k,'status':'BLOCKED','reason':v} for k,v in blockers.items()]
    p.require(lock['held_out_generation_allowed'] is candidate['held_out_generation_allowed'] is False and set(lock['pending_final_qualification'])==set(p.PENDING)==set(candidate['pending_final_qualification']),'Unexpected design qualification state')
    return {'result':'PASS','version':VERSION,'kind':'EXPERIMENTAL_READINESS_REPORT','scope':SCOPE,'decision':'NO_GO','scientific_qualification':False,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'engineering_evidence_verified':True,'verified_evidence':{'registry_sha256':REGISTRY_SHA256,'archive_counts':{n:len(v) for n,v in archives.items()},'total_archive_members':sum(len(v) for v in archives.values()),'h5_rescore_exact':True},'gates':gates,'blocked_gate_count':len(gates),'design_sha256':h,'candidate_design_sha256':reg['candidate_design_sha256'],'candidate_world_counts':candidate['world_counts'],'candidate_station_counts':candidate['station_counts'],'historical_model_artifacts':artifacts,'historical_adaptive_manifest_sha256':digest(am),'historical_evaluation_summaries':{mode:digest(x) for mode,x in summaries.items()},'endpoints':endpoints,'precision_planning_diagnostics':planning,'numerical_comparison':comparison,'historical_source_migration':{'changed':changed,'added':added,'legacy_exact_replay_requires_version':'0.5.5'},'reference_environment':{k:env[k] for k in ('system','machine','python','numpy','pyyaml')},'current_environment':environment(),'audit_limitations':['Pinned historical evidence, not new model-fit or restricted truth-store replay; H5 authorized history rescored.','Sequential predictions and scored truth objects absent from submitted archives; their historical manifests and summaries are pinned.','No held-out stores read or generated.','Prior test counts are reported by the operator, not inferred from hashes.','No gate can be cleared by changing an engineering metric or an input flag in this version.']}


def environment():
    return {'system':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'numpy':np.__version__,'pyyaml':yaml.__version__,'logical_cpu_count':os.cpu_count()}


def compute(registry, evidence, design, candidate_config, reference):
    reg=read_registry(registry); lock=p.load_frozen(design,reg['design_sha256']); candidate=p.build_design(p._load(candidate_config))
    p.require(digest(candidate)==reg['candidate_design_sha256'],'Candidate design digest mismatch')
    evidence=Path(evidence)
    archives={n:read_archive(evidence/f'step4-{n}'/f'step4-{n}-audit.zip',pins) for n,pins in reg['archives'].items()}
    ref=reference_files(reference,reg['reference'])
    return checks(reg,archives,ref,lock,candidate)


def summary(report, manifest_sha256):
    return {'result':'PASS','scope':SCOPE,'decision':report['decision'],'scientific_qualification':False,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False,'manifest_sha256':manifest_sha256,'report_sha256':digest(report),'blocked_gate_count':report['blocked_gate_count'],'numerical_comparison':{k:v for k,v in report['numerical_comparison'].items() if k not in ('different_snapshots','rejected_examples')},'endpoints':report['endpoints']}


def build(*args,out):
    report=compute(*args)
    archives=tuple(Path(args[1])/f'step4-{n}'/f'step4-{n}-audit.zip' for n in range(3,7))
    with fresh_bundle(out,(args[0],args[2],args[3],args[4],*archives)) as stage:
        rh=_commit(stage/'report.json',report)
        mh=_commit(stage/'manifest.json',{'kind':'READINESS_REPORT_MANIFEST','version':VERSION,'scope':SCOPE,'registry_sha256':REGISTRY_SHA256,'report_sha256':rh,'producer':ep.producer(),'decision':'NO_GO','scientific_qualification':False,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False})
    return summary(report,mh)


def verify(*args,run,expected):
    hash_value(expected,'readiness manifest'); root=Path(run).absolute()
    raw=safe_file(root,'manifest.json').read_bytes(); m=parse(raw)
    p.require(raw==canonical_bytes(m) and sha(raw)==expected,'Readiness manifest digest mismatch')
    p.require({x.name for x in root.iterdir()}=={'manifest.json','report.json'},'Readiness bundle inventory mismatch')
    data=safe_file(root,'report.json').read_bytes(); r=parse(data)
    p.require(data==canonical_bytes(r) and sha(data)==m['report_sha256'],'Readiness report digest mismatch')
    replay=compute(*args)
    expected_manifest={'kind':'READINESS_REPORT_MANIFEST','version':VERSION,'scope':SCOPE,'registry_sha256':REGISTRY_SHA256,'report_sha256':digest(replay),'producer':ep.producer(),'decision':'NO_GO','scientific_qualification':False,'held_out_generation_allowed':False,'held_out_evaluation_allowed':False}
    p.require(m==expected_manifest and data==canonical_bytes(replay),'Readiness replay mismatch')
    return summary(replay,expected)|{'verification_status':'READINESS_EVIDENCE_REPLAY_MATCH','external_manifest_checked':True}
