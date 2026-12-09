"""Step 7.1: read-only diagnostic analysis input lock; no inference or simulation."""
from __future__ import annotations
import argparse
try:
    from .historical_provenance import source_matches
except ImportError:
    from historical_provenance import source_matches
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
from importlib.metadata import version, PackageNotFoundError
import os
from pathlib import Path
import platform
import stat
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
CONTRACT=ROOT/'analysis/phase7_analysis_contract.json'
CONTRACT_SHA='2890db2cf1a2c2bdd912389153feaab99889c92f2894579d6d525d4b03613716'
SCOPE='FINAL_DIAGNOSTIC_LOCAL_NOT_CONFIRMATORY'
FLAGS=dict.fromkeys(('scientific_qualification','held_out_generation_allowed','held_out_evaluation_allowed','independent_authorization','diagnostic_execution_allowed','diagnostic_scoring_allowed'),False)
GATES={f'G{i:02d}':'BLOCKED' if i in (3,4,5,12) else 'REVIEW_REQUIRED' for i in range(1,13)}
COUNTS={'COMPLETED':939,'COMPLETED_WITH_RECORDED_FAILURES':10}
CHECKS={'H4_snapshots':17880,'adaptive_batches':480,'adaptive_labels':72151,'fixed_snapshots':22100,'frozen_predictions':4800,'mutations':26616,'risk_labels':21358,'state_links':400}
VETO=[f'HCI61-DIAGNOSTIC-S6-r{i:04d}' for i in (18,64,65,201,301,332,333,365,372,413)]


def require(ok,msg):
    if not ok: raise ValueError(msg)


def canonical(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf-8')


def parse(raw):
    def unique(pairs):
        out={}
        for k,v in pairs:
            require(k not in out,'Duplicate JSON key: '+k); out[k]=v
        return out
    obj=json.loads(raw,object_pairs_hook=unique); canonical(obj); return obj


def sha(raw): return sha256(raw).hexdigest()


def stream_sha(f):
    h=sha256()
    for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def text_sha(path): return sha(Path(path).read_text(encoding='utf-8').encode())


def safe_file(path):
    p=Path(path).absolute(); require(p.is_file() and not p.is_symlink() and p.resolve()==p,'Unsafe or missing file: '+str(p)); return p


@contextmanager
def pinned_zip(path,expected):
    with safe_file(path).open('rb') as f:
        require(stream_sha(f)==expected,'Archive SHA-256 mismatch: '+str(path)); f.seek(0)
        with ZipFile(f) as z: yield z


def members(z,count,windows=False,dirs=False):
    require(len(z.infolist())==count,'Archive member count mismatch'); out={}; seen=set()
    for i in z.infolist():
        # ZipInfo.filename may already be normalized (notably on Windows).
        # Apply the archive policy to the original member name instead.
        raw=i.orig_filename
        require('\x00' not in raw,'Unsafe archive path: '+repr(raw))
        n=raw.replace('\\','/') if windows else raw
        key=n.rstrip('/').casefold(); isdir=n.endswith('/')
        require(all(x not in ('','.','..') and ':' not in x and '\\' not in x for x in n.rstrip('/').split('/')),'Unsafe archive path: '+n)
        require(key not in seen and not stat.S_ISLNK(i.external_attr>>16) and (dirs or not isdir),'Duplicate, link or unexpected directory: '+n)
        seen.add(key)
        if not isdir: out[n]=i
    return out


def read(z,m,n,pin=None,strict=True):
    require(n in m,'Missing member: '+n); raw=z.read(m[n]); obj=parse(raw)
    require(pin is None or sha(raw)==pin,'Member SHA-256 mismatch: '+n)
    require(not strict or raw==canonical(obj),'Noncanonical JSON: '+n); return obj


def flags(obj): require(obj.get('scope')==SCOPE and all(obj.get(k) is False for k in FLAGS),'Scientific flags/scope changed')


def contract():
    require(text_sha(CONTRACT)==CONTRACT_SHA,'Analysis contract digest mismatch'); c=parse(CONTRACT.read_bytes())
    require(c['historical_flags']==FLAGS and c['gate_status']==GATES and c['scope']==SCOPE,'Contract scope mismatch'); return c


def plan(z,c):
    p=c['source_pins']; m=members(z,5,True)
    require(set(m)=={'plan/amendment.json','plan/design.json','plan-summary.json','plan-verify.json','environment.txt'},'Plan inventory mismatch')
    a=read(z,m,'plan/amendment.json',p['amendment_sha256']); d=read(z,m,'plan/design.json',p['design_sha256']); flags(a); flags(d)
    for ck,ak in [('frozen_analysis_verbatim','analysis'),('allocation','allocation'),('gate_status','gate_status'),('coherence','coherence')]: require(c[ck]==a[ak],'Amendment transcription mismatch: '+ck)
    require(all(c['reproducibility'][k]==v for k,v in a['reproducibility'].items()),'Reproducibility transcription mismatch')
    require(a['design_sha256']==p['design_sha256'] and d['analysis_seed']==c['analysis_seed'] and d['seed_custody']==c['seed_custody'],'Design binding mismatch')
    require(a['parent']=={'audit_sha256':p['step5_7_archive_sha256'],'protocol_sha256':p['step5_7_protocol_sha256'],'report_sha256':p['step5_7_report_sha256'],'decision':'NO_GO_PENDING_INDEPENDENT_REDUCED_SCOPE_AUTHORIZATION'},'Parent 5.7 binding mismatch')
    for n in ('plan-summary.json','plan-verify.json'):
        s=read(z,m,n,strict=False); flags(s); require(s['result']=='PASS' and s['amendment_sha256']==p['amendment_sha256'] and s['design_sha256']==p['design_sha256'],'Plan summary mismatch')
    require(s['verification_status']=='LOCAL_DIAGNOSTIC_PLAN_REPLAY_MATCH_NO_EXECUTION','Plan replay missing'); require(z.testzip() is None,'Plan CRC failure'); return a,d


def population(d,r):
    expected=[(w['world_id'],'FIXED',w['regime']) for w in d['worlds']]+[(t['trajectory_id'],'ADAPTIVE',t['pattern']) for t in d['trajectories']]
    records=r['records']; actual=[(x['unit_id'],x['kind'],x['group']) for x in records]
    require(len(expected)==len(set(expected))==949 and actual==expected,'Unit identity/order mismatch')
    require([r[k] for k in ('world_count','station_count','fixed_world_count','trajectory_count','batch_count','S6_snapshots')]==[2309,23090,869,80,480,17880],'Denominator mismatch')
    require(Counter(w['regime'] for w in d['worlds'])=={'S0':20,'S1':201,'S2':201,'S6':447},'Fixed allocation mismatch')
    require(Counter(t['pattern'] for t in d['trajectories'])==dict.fromkeys(('ABRUPT','GRADUAL','NO_DRIFT','RECURRENT'),20),'Trajectory allocation mismatch')
    worlds=d['worlds']+[w for t in d['trajectories'] for b in t['batches'] for w in b['worlds']]
    require(len(worlds)==len({w['world_id'] for w in worlds})==2309 and all(len(w['station_seeds'])==10 for w in worlds),'World allocation mismatch')
    for t in d['trajectories']:
        require([b['batch'] for b in t['batches']]==list(range(1,7)) and all([w['role'] for w in b['worlds']]==['TRAIN_FEEDBACK','CALIBRATION_FEEDBACK','GUARD_FEEDBACK'] for b in t['batches']),'Batch allocation mismatch')
    require(Counter(x['status'] for x in records)==r['status_counts']==COUNTS and [x['unit_id'] for x in records if x['H4_veto']]==VETO,'Failure registry mismatch')
    require(all(x['prediction_failures']==x['fit_failures']==0 and type(x['H4_veto']) is bool and x['status']==('COMPLETED_WITH_RECORDED_FAILURES' if x['H4_veto'] else 'COMPLETED') for x in records),'Unexpected failure status')


def inventory(z,m,prefix):
    out={}
    for n,i in sorted(m.items()):
        if n.startswith(prefix):
            with z.open(i) as f: h=stream_sha(f)
            out[n[len(prefix):]]={'sha256':h,'bytes':i.file_size}
    return out


def campaign(z,c,d):
    p=c['source_pins']; m=members(z,19564); top={'authorization.json','verification.json'}|{f'{mode}/{n}' for mode in ('primary','replay') for n in ('attempt.json','status.json','worker.log')}
    require({n for n in m if not n.startswith(('primary/data/','replay/data/'))}==top,'Registry inventory mismatch')
    auth=read(z,m,'authorization.json',p['authorization_sha256']); v=read(z,m,'verification.json',p['verification_sha256']); b=auth['binding']; flags(b); flags(v)
    require(auth=={'binding':b,'acknowledgment':'LOCAL_DIAGNOSTIC_ONLY_NO_SCIENTIFIC_AUTHORIZATION','local_diagnostic_execution_authorized':True,'scientific_inference_allowed':False},'Authorization mismatch')
    require(b['gate_status']==GATES and b['version']==c['source_version'] and b['budget']=={'max_bytes':10737418240,'max_seconds':86400},'Binding mismatch')
    for k,ref in [('amendment_sha256','amendment_sha256'),('design_sha256','design_sha256'),('parent57_sha256','step5_7_archive_sha256'),('parent61_sha256','step6_1_archive_sha256'),('parent62_sha256','step6_2_archive_sha256')]: require(b[k]==p[ref],'Parent binding mismatch: '+k)
    require(set(b['producer'])=={'phase6_diagnostic_audit.py','phase6_diagnostic_engine.py','phase6_diagnostic_pipeline.py'},'Producer inventory mismatch')
    for n,h in b['producer'].items(): require(source_matches('tools/'+n,h,text_sha(ROOT/'tools'/n)),'Producer changed: '+n)
    require(source_matches('tools/phase6_diagnostic_campaign.py',b['launcher_sha256'],text_sha(ROOT/'tools/phase6_diagnostic_campaign.py')),'Campaign launcher changed')
    invs={}; summaries={}
    for mode in ('primary','replay'):
        prefix=mode+'/data/'; r=read(z,m,prefix+'report.json',p['primary_report_sha256']); flags(r); population(d,r)
        require(r['result']=='PASS' and r['status']=='FINAL_DIAGNOSTIC_COMPLETE_NOT_CONFIRMATORY' and r['scientific_inference_performed'] is False and r['local_diagnostic_execution_authorized'] is True and r['gate_status']==GATES and r['design_sha256']==p['design_sha256'],'Report scope mismatch')
        require(read(z,m,prefix+'design.json',p['design_sha256'])==d,'Archived design mismatch')
        ec=read(z,m,prefix+'execution-contract.json',r['execution_contract_sha256']); require({k:ec[k] for k in b}==b and ec['authorization_sha256']==p['authorization_sha256'],'Execution contract mismatch')
        res_hash=p[mode+'_resources_sha256']; res=read(z,m,prefix+'resources.json',res_hash)
        inv=inventory(z,m,prefix); require(len(inv)==9778,'Data file count mismatch'); inv.pop('resources.json'); report=inv.pop('report.json')
        require(inv==r['inventory'] and len(inv)==9776,'Data inventory mismatch')
        require(res['report_sha256']==p['primary_report_sha256'] and res['scientific_bytes']==sum(x['bytes'] for x in inv.values())+report['bytes'] and res['environment']==b['environment'] and res['budget']==b['budget'] and 0<=res['elapsed_seconds']<=b['budget']['max_seconds'] and 0<=res['scientific_bytes']<=b['budget']['max_bytes'],'Resource binding mismatch')
        require([(x['unit_id'],x['kind'],x['group']) for x in res['units']]==[(x['unit_id'],x['kind'],x['group']) for x in r['records']],'Resource unit identities mismatch')
        summary={'result':'PASS','scope':SCOPE,'report_sha256':p['primary_report_sha256'],'resources_sha256':res_hash,'status_counts':COUNTS,'structural_checks':CHECKS,**FLAGS}
        require(read(z,m,mode+'/status.json')=={'mode':mode,'status':'COMPLETE','summary':summary},'Attempt status mismatch')
        require(read(z,m,mode+'/attempt.json')=={'mode':mode,'authorization_sha256':p['authorization_sha256'],'scope':SCOPE},'Attempt binding mismatch')
        with z.open(m[mode+'/worker.log']) as f: stream_sha(f)
        invs[mode]={**inv,'report.json':report}; summaries[mode]=summary
    require(invs['primary']==invs['replay'],'Scientific replay inventory mismatch')
    require(v=={**summaries['primary'],'verification_status':'FINAL_DIAGNOSTIC_REPLAY_MATCH_NOT_CONFIRMATORY','replay_resources_sha256':p['replay_resources_sha256']},'Verification summary mismatch')
    return {'archive_members':len(m),'identical_data_files':len(invs['primary']),'excluded_from_equality':['resources.json'],'execution_units':949,'H4_veto_units':10,'H4_veto_ids':VETO,'structural_checks_reported':CHECKS,'execution_environment':b['environment']}


def core(c,diagnostic,pipeline,final):
    p=c['source_pins']
    with pinned_zip(diagnostic,p['step6_1_archive_sha256']) as z: a,d=plan(z,c)
    with pinned_zip(pipeline,p['step6_2_archive_sha256']) as z:
        m=members(z,262,True,True); s=read(z,m,'smoke-verify.json',strict=False)
        require(s['result']=='PASS' and s['verification_status']=='TECHNICAL_SMOKE_REPLAY_MATCH_NO_FINAL_EXECUTION' and all(s.get(k) is False for k in FLAGS),'Step 6.2 replay mismatch'); require(z.testzip() is None,'Step 6.2 CRC failure')
    with pinned_zip(final,p['step6_3_archive_sha256']) as z: result=campaign(z,c,d)
    return a,result


def history(c,a,parent,evidence):
    p=c['source_pins']; root=Path(evidence).absolute(); require(root.is_dir() and root.resolve()==root and not root.is_symlink(),'Unsafe evidence directory')
    with pinned_zip(parent,p['step5_7_archive_sha256']) as z:
        m=members(z,5,True); proto=read(z,m,'run/protocol.json',p['step5_7_protocol_sha256']); r=read(z,m,'run/report.json',p['step5_7_report_sha256'])
        require(r['decision']=='NO_GO_PENDING_INDEPENDENT_REDUCED_SCOPE_AUTHORIZATION' and all(r[k] is False for k in ('scientific_qualification','held_out_generation_allowed','held_out_evaluation_allowed')),'Historical decision mismatch')
        require({k:g['status'] for k,g in r['gates'].items()}==GATES and all(proto[k]==a['analysis'][k] for k in ('H1','H4','H5')) and proto['analysis']==a['analysis']['contract'],'Historical analysis mismatch'); require(z.testzip() is None,'Step 5.7 CRC failure')
    policy=parse((ROOT/'configs/step5_7_final_lock.json').read_bytes()); require(policy['evidence']==c['historical_evidence'],'Historical evidence registry mismatch')
    expected={**policy['frozen_source'],**r['lock_producer']}; actual={f.relative_to(ROOT).as_posix() for f in [*ROOT.glob('src/hci_dec/**/*.py'),*ROOT.glob('configs/**/*.json'),*ROOT.glob('configs/**/*.yaml')]}
    require(set(expected)==actual,'Frozen source inventory mismatch')
    for n,h in expected.items(): require(source_matches(n,h,text_sha(ROOT/n)),'Frozen source mismatch: '+n)
    chosen={'step5-6-audit.zip':'run/report.json','step5-3b-audit.zip':'report/report.json'}; sources={}
    for n,spec in sorted(c['historical_evidence'].items()):
        entry=r['evidence'][n]; require(all(entry[k]==spec[k] for k in ('sha256','members')),'Parent evidence pin mismatch: '+n)
        with pinned_zip(root/n,spec['sha256']) as z:
            require(len(z.infolist())==spec['members'],'Historical member count mismatch: '+n)
            if n in chosen:
                m=members(z,spec['members'],True); obj=read(z,m,chosen[n],entry['report_sha256'])
                if n=='step5-6-audit.zip':
                    aa=obj['analysis']; require('H2' in aa and 'H3' in aa and all(all(method in aa['decisions'][g][arm] for method in ('B1','OPERATIONAL')) for g,arm in [('S3','RICH:1000'),('S4','SPARSE:1000')]),'Historical H2/H3 fields missing')
                sources[n]={'member':chosen[n],'sha256':entry['report_sha256']}
    return {'historical_archive_count':len(c['historical_evidence']),'selected_H2_H3_reports':sources,'frozen_source_count':len(expected)}


def environment():
    versions={}
    for name in ('numpy','PyYAML'):
        try: versions[name]=version(name)
        except PackageNotFoundError: versions[name]=None
    return {'python':sys.version,'platform':platform.platform(),'packages':versions,'threads':{k:os.environ.get(k) for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS')}}


def build(diagnostic,pipeline,final,parent=None,evidence=None):
    c=contract(); a,result=core(c,diagnostic,pipeline,final); h=history(c,a,parent,evidence) if parent is not None else None
    return {'result':'PASS','status':'LOCAL_ANALYSIS_CONTRACT_LOCKED_NOT_CONFIRMATORY' if h is not None else 'CORE_CHECK_PASS_HISTORY_NOT_CHECKED','version':'0.8.0','scope':SCOPE,'contract_sha256':CONTRACT_SHA,'verifier_sha256':text_sha(__file__),'source_commit':c['source_commit'],'source_pins':c['source_pins'],'gate_status':GATES,'campaign':result,'history':h,'analysis_seed':c['analysis_seed'],'rng_stream_policy':c['implementation_requirements']['rng_stream_policy'],'analysis_population':'PRIMARY_ONLY','H2':'HISTORICAL_ONLY','H3':'NOT_ESTIMABLE','H4':'VETO_NO_TEST_NO_INTERVAL','analysis_metrics_computed':0,'worlds_generated':0,'model_fits':0,'scientific_inference_performed':False,'analysis_environment':environment(),**FLAGS}


def write_lock(path,obj,inputs):
    path=Path(path).absolute(); resolved=path.resolve(); require(path==resolved and not path.exists() and not path.is_symlink(),'Choose a fresh safe lock path')
    for source in inputs:
        s=Path(source).resolve(); require(not resolved.is_relative_to(s) and not s.is_relative_to(resolved),'Lock output overlaps input')
    require(resolved.is_relative_to(ROOT/'outputs'),'Lock output must be under repository outputs/')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f: f.write(canonical(obj))


def main():
    parser=argparse.ArgumentParser(description=__doc__); subs=parser.add_subparsers(dest='command',required=True)
    for cmd in ('check','lock','verify'):
        sub=subs.add_parser(cmd)
        for key in ('diagnostic-audit','pipeline-audit','campaign-audit'): sub.add_argument('--'+key,required=True)
        if cmd!='check':
            for key in ('parent-audit','evidence-dir','out'): sub.add_argument('--'+key,required=True)
        if cmd=='verify': sub.add_argument('--expected-lock-sha256',required=True)
    args=parser.parse_args(); c=(args.diagnostic_audit,args.pipeline_audit,args.campaign_audit)
    if args.command=='check': result=build(*c)
    else:
        result=build(*c,args.parent_audit,args.evidence_dir)
        if args.command=='lock': write_lock(args.out,result,(*c,args.parent_audit,args.evidence_dir,CONTRACT))
        else:
            raw=safe_file(args.out).read_bytes(); require(sha(raw)==args.expected_lock_sha256 and raw==canonical(result),'Analysis lock replay mismatch')
        result={**result,'lock_sha256':sha(canonical(result))}
        if args.command=='verify': result['verification_status']='LOCAL_ANALYSIS_LOCK_REPLAY_MATCH_NO_INFERENCE'
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))


if __name__=='__main__': main()
