"""Step 6.3: local diagnostic campaign; never confirmatory authorization.
Trusted single operator, no automatic retry or replacement of reserved worlds.
"""
from __future__ import annotations
import argparse
try:
    from tools.historical_provenance import source_matches, source_map_matches
except ImportError:
    from historical_provenance import source_matches, source_map_matches
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter, sleep, process_time
from zipfile import ZipFile
import phase6_diagnostic_pipeline as q

p, engine, audit = q.p, q.engine, q.audit
sha, digest, parse = q.sha, q.digest, q.parse
AUDIT62 = '8ef67a0ed4fcc7e08d71cf8d309c3aa728735d1c403b8685efd28a6dbe5738d0'
SCOPE = q.plan.SCOPE
BUDGET = {'max_seconds': 86400, 'max_bytes': 10737418240}
FLAGS = q.FLAGS.copy()
GATES = {f'G{i:02d}': 'BLOCKED' if i in (3,4,5,12) else 'REVIEW_REQUIRED' for i in range(1,13)}
ACK = 'LOCAL_DIAGNOSTIC_ONLY_NO_SCIENTIFIC_AUTHORIZATION'
REGISTRY = q.ROOT / 'outputs' / 'step6-3-campaign'


def parent62(path):
    """Exact archive pin; Windows directory records are not data files."""
    path = Path(path)
    p.require(path.is_file() and not path.is_symlink() and sha(path.read_bytes()) == AUDIT62, 'Step 6.2 archive digest mismatch')
    with ZipFile(path) as z:
        infos = z.infolist()
        p.require(len(infos) == 262 and z.testzip() is None, 'Step 6.2 archive inventory/CRC mismatch')
        files = {i.filename.replace('\\','/'): z.read(i) for i in infos if not i.filename.replace('\\','/').endswith('/')}
    report = parse(files['smoke/data/report.json']); res = parse(files['smoke/data/resources.json'])
    status = parse(files['smoke/status.json']); c = parse(files['smoke/data/execution-contract.json'])
    s = parse(files['smoke-summary.json'].decode('utf-8-sig')); v = parse(files['smoke-verify.json'].decode('utf-8-sig'))
    actual = {n.removeprefix('smoke/data/'): {'sha256':sha(raw),'bytes':len(raw)} for n,raw in files.items() if n.startswith('smoke/data/') and n not in ('smoke/data/report.json','smoke/data/resources.json')}
    p.require(actual == report['inventory'], 'Step 6.2 data inventory mismatch')
    for obj in (report,status,c,s,v):
        p.require(obj['scope']==q.SCOPE and all(obj[k] is False for k in FLAGS), 'Step 6.2 scope mismatch')
    for obj in (s,v,status):
        p.require(obj['report_sha256']==digest(report) and obj['resources_sha256']==digest(res), 'Step 6.2 summary binding mismatch')
    p.require(s['result']==v['result']=='PASS' and status['status']=='COMPLETE' and v['verification_status']=='TECHNICAL_SMOKE_REPLAY_MATCH_NO_FINAL_EXECUTION' and report['final_worlds_generated']==0 and report['world_count']==76 and report['status_counts']=={'COMPLETED':8}, 'Step 6.2 not qualified')
    p.require(source_map_matches(c['producer'],q.producer(),prefix='tools/') and c['final_design_sha256']==q.DESIGN and c['amendment_sha256']==q.AMENDMENT and c['parent_audit_sha256']==q.AUDIT61 and c['gate_status']==GATES, 'Step 6.2 producer or parent mismatch')
    p.require(sha(files['smoke/data/report.json'])==digest(report) and sha(files['smoke/data/resources.json'])==digest(res),'Step 6.2 canonical digest mismatch')
    return c,res


def preflight(evidence,parent61,parent57,parent62path):
    q.check_threads()
    c,res = parent62(parent62path)
    p.require(q.environment()==res['environment'], 'Use the exact audited Windows Python/NumPy/PyYAML environment')
    a,d,_,_,v,base,old=q.load_contract(evidence,parent61,parent57)
    p.require(a['gate_status']==GATES and digest(d)==q.DESIGN and d['scope']==SCOPE and all(d[k] is False for k in FLAGS), 'Final design scope mismatch')
    p.require(a['resources']['budget']=={'max_final_seconds':BUDGET['max_seconds'],'max_final_bytes':BUDGET['max_bytes']},'Budget mismatch')
    p.require(len(d['worlds'])==869 and len(d['trajectories'])==80 and len(q.all_worlds(d))==2309 and d['station_count']==23090,'Allocation mismatch')
    # Reconstruct historical anchors only, never final worlds.
    fit,anchor,anchors=q.ad.initial(Path(evidence)/'step5-3b-audit.zip',base,old)
    p.require(digest(anchor)==c['initial_state_sha256'] and {k:len(x) for k,x in anchors.items()}==c['anchor_counts'],'Initial state differs from audited smoke')
    binding={'version':'0.7.2','scope':SCOPE,'design_sha256':q.DESIGN,'amendment_sha256':q.AMENDMENT,'parent57_sha256':q.plan.PARENT_ARCHIVE,'parent61_sha256':q.AUDIT61,'parent62_sha256':AUDIT62,'producer':q.producer(),'launcher_sha256':sha(Path(__file__).read_text(encoding='utf-8').encode()),'environment':q.environment(),'gate_status':GATES,'budget':BUDGET,'initial_state_sha256':digest(anchor),'initial_fit_sha256':q.ad.FIT_SHA,'anchor_counts':c['anchor_counts'],**FLAGS}
    return binding,d,v,base,fit,anchor,anchors


def check_authorization(auth,binding):
    p.require(auth=={'binding':binding,'acknowledgment':ACK,'local_diagnostic_execution_authorized':True,'scientific_inference_allowed':False}, 'Authorization missing, stale or invalid')


def registry():
    REGISTRY.mkdir(parents=True,exist_ok=True)
    p.require(REGISTRY.resolve()==REGISTRY.absolute() and not REGISTRY.is_symlink(),'Unsafe registry path')
    return REGISTRY


def authorize(common,ack):
    p.require(ack==ACK,'Explicit local diagnostic acknowledgment required')
    binding,*_=preflight(*common)
    r=registry(); p.require(not (r/'primary').exists(),'Primary attempt already reserved')
    auth={'binding':binding,'acknowledgment':ACK,'local_diagnostic_execution_authorized':True,'scientific_inference_allowed':False}
    engine.write(r/'authorization.json',auth)
    return {'result':'PASS','authorization_sha256':digest(auth),'registry':str(r),**FLAGS}


def worker(common,out,auth):
    start=perf_counter(); cpu=process_time(); binding,d,v,base,fit,anchor,anchors=preflight(*common)
    check_authorization(auth,binding)
    root=Path(out); p.require(root.is_dir() and not list(root.iterdir()),'Worker requires empty output')
    def checkpoint():
        p.require(perf_counter()-start<=BUDGET['max_seconds'] and q.bytes_on_disk(root)<=BUDGET['max_bytes'],'Worker budget exceeded')
    context={**v,'scope':SCOPE,'source_role':'FINAL_DIAGNOSTIC_LOCAL','design_sha256':q.DESIGN,'parent_amendment_sha256':q.AMENDMENT,'parent_design_sha256':q.DESIGN}
    checkpoint(); engine.write(root/'design.json',d)
    engine.write(root/'execution-contract.json',{**binding,'operator_context':context,'authorization_sha256':digest(auth)})
    measurements=[]; records=q.execute_units(root,d,context,base,fit,anchor,anchors,checkpoint,measurements)
    manifest=q.inventory(root)
    report={'scope':SCOPE,'result':'PASS','status':'FINAL_DIAGNOSTIC_COMPLETE_NOT_CONFIRMATORY','world_count':2309,'station_count':23090,'fixed_world_count':869,'trajectory_count':80,'batch_count':480,'S6_snapshots':17880,'records':records,'status_counts':dict(Counter(x['status'] for x in records)),'gate_status':GATES,'design_sha256':q.DESIGN,'execution_contract_sha256':manifest['execution-contract.json']['sha256'],'inventory':manifest,'scientific_inference_performed':False,'local_diagnostic_execution_authorized':True,**FLAGS}
    engine.write(root/'report.json',report); checkpoint()
    engine.write(root/'resources.json',{'report_sha256':digest(report),'scientific_bytes':q.bytes_on_disk(root),'elapsed_seconds':perf_counter()-start,'cpu_seconds':process_time()-cpu,'peak_rss_bytes':q.pilot.peak_rss(),'units':measurements,'environment':q.environment(),'budget':BUDGET,'monitoring':'Polling/checkpoints; transient overshoot possible; not a filesystem quota.'}); checkpoint()


def validate(out,binding,auth):
    root=Path(out)/'data'; report=audit.read(root,'report.json'); res=audit.read(root,'resources.json'); c=audit.read(root,'execution-contract.json')
    p.require({k:c[k] for k in binding}==binding and c['authorization_sha256']==digest(auth),'Execution binding mismatch')
    p.require(report['scope']==SCOPE and report['result']=='PASS' and report['status']=='FINAL_DIAGNOSTIC_COMPLETE_NOT_CONFIRMATORY' and report['scientific_inference_performed'] is False and report['local_diagnostic_execution_authorized'] is True and report['gate_status']==GATES and all(report[k] is False for k in FLAGS),'Report scope mismatch')
    p.require(report['design_sha256']==q.DESIGN and digest(audit.read(root,'design.json'))==q.DESIGN,'Final design mismatch')
    p.require([report[k] for k in ('world_count','station_count','fixed_world_count','trajectory_count','batch_count','S6_snapshots')]==[2309,23090,869,80,480,17880],'Report denominator mismatch')
    actual=q.inventory(root); rh=actual.pop('report.json'); rr=actual.pop('resources.json')
    p.require(actual==report['inventory'] and rh['sha256']==digest(report) and rr['sha256']==digest(res),'Artifact inventory mismatch')
    p.require(0<=res['cpu_seconds'] and (res['peak_rss_bytes'] is None or type(res['peak_rss_bytes']) is int and res['peak_rss_bytes']>0),'Invalid resource measures')
    p.require(res['report_sha256']==digest(report) and res['scientific_bytes']==sum(x['bytes'] for x in actual.values())+rh['bytes'] and res['environment']==binding['environment'] and res['budget']==BUDGET and 0<=res['elapsed_seconds']<=BUDGET['max_seconds'] and 0<=res['scientific_bytes']<=BUDGET['max_bytes'],'Resource binding mismatch')
    units=res['units']; records=report['records']
    p.require(len(units)==len(records)==949 and [(x['unit_id'],x['kind'],x['group']) for x in units]==[(x['unit_id'],x['kind'],x['group']) for x in records],'Unit resource identity mismatch')
    p.require(all(0<=x['wall_seconds']<=res['elapsed_seconds'] and x['bytes']==q.unit_size(root,x['unit_id'],x['kind']) for x in units) and q.fsum(x['wall_seconds'] for x in units)<=res['elapsed_seconds'],'Unit resource mismatch')
    checks=audit.check(root,report)
    p.require(checks['H4_snapshots']==17880 and checks['adaptive_batches']==480 and checks['state_links']==400 and checks['fixed_snapshots']==22100 and checks['frozen_predictions']==4800,'Structural denominator mismatch')
    return {'result':'PASS','scope':SCOPE,'report_sha256':digest(report),'resources_sha256':digest(res),'structural_checks':checks,'status_counts':report['status_counts'],**FLAGS}


def supervise(common,out,auth,binding,mode):
    out=Path(out); start=perf_counter(); proc=None
    # Exclusive reservation, including interrupted attempts. No retry route.
    out.mkdir(); (out/'data').mkdir()
    try:
        engine.write(out/'attempt.json',{'mode':mode,'authorization_sha256':digest(auth),'scope':SCOPE})
        with (out/'worker.log').open('xb') as log:
            proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'_worker',*cli_common(common),'--mode',mode],stdout=log,stderr=subprocess.STDOUT)
            while proc.poll() is None:
                p.require(perf_counter()-start<=BUDGET['max_seconds'] and q.bytes_on_disk(out)<=BUDGET['max_bytes'],'Supervisor budget exceeded'); sleep(.5)
            p.require(proc.returncode==0,'Worker failed; see worker.log')
        result=validate(out,binding,auth)
        p.require(perf_counter()-start<=BUDGET['max_seconds'] and q.bytes_on_disk(out)<=BUDGET['max_bytes'],'Supervisor final budget exceeded')
        engine.write(out/'status.json',{'status':'COMPLETE','mode':mode,'summary':result})
        return result
    except BaseException as exc:
        if proc is not None and proc.poll() is None: proc.kill(); proc.wait()
        engine.write(out/'status.json',{'status':'FAILED','mode':mode,'error':str(exc),'error_type':type(exc).__name__,**FLAGS})
        raise


def cli_common(common):
    return [s for k,v in zip(('evidence-dir','diagnostic-audit','parent-audit','pipeline-audit'),common) for s in ('--'+k,str(v))]


def run(common,mode):
    binding,*_=preflight(*common); r=registry(); auth=audit.read(r,'authorization.json'); check_authorization(auth,binding)
    p.require(shutil.disk_usage(r).free>=BUDGET['max_bytes'],'Insufficient free disk for campaign budget')
    for source in common:
        source=Path(source).resolve(); p.require(not r.is_relative_to(source) and not source.is_relative_to(r),'Registry overlaps input')
    if mode=='primary': return supervise(common,r/'primary',auth,binding,mode)
    primary=r/'primary'; status=audit.read(primary,'status.json'); first=validate(primary,binding,auth)
    p.require(status=={'status':'COMPLETE','mode':'primary','summary':first},'Primary campaign not complete')
    second=supervise(common,r/'replay',auth,binding,'replay')
    a=q.inventory(primary/'data'); b=q.inventory(r/'replay/data'); a.pop('resources.json'); b.pop('resources.json')
    p.require(a==b and first['report_sha256']==second['report_sha256'],'Final diagnostic replay mismatch; preserve both attempts')
    result={**first,'verification_status':'FINAL_DIAGNOSTIC_REPLAY_MATCH_NOT_CONFIRMATORY','replay_resources_sha256':second['resources_sha256']}
    engine.write(r/'verification.json',result); return result


def main():
    parser=argparse.ArgumentParser(description=__doc__); subs=parser.add_subparsers(dest='command',required=True)
    for name in ('preflight','authorize','run','verify','_worker'):
        sub=subs.add_parser(name)
        for key in ('evidence-dir','diagnostic-audit','parent-audit','pipeline-audit'): sub.add_argument('--'+key,required=True,type=lambda x:str(Path(x).absolute()))
        if name=='authorize': sub.add_argument('--ack',required=True)
        if name=='_worker': sub.add_argument('--mode',choices=('primary','replay'),required=True)
    a=parser.parse_args(); common=(a.evidence_dir,a.diagnostic_audit,a.parent_audit,a.pipeline_audit)
    if a.command=='_worker':
        r=registry(); auth=audit.read(r,'authorization.json'); attempt=audit.read(r/a.mode,'attempt.json')
        p.require(attempt=={'mode':a.mode,'authorization_sha256':digest(auth),'scope':SCOPE} and not (r/a.mode/'status.json').exists(),'Worker lacks reserved attempt')
        worker(common,r/a.mode/'data',auth); return
    if a.command=='preflight': result={'result':'PASS','binding':preflight(*common)[0],'final_worlds_generated':0}
    elif a.command=='authorize': result=authorize(common,a.ack)
    else: result=run(common,'primary' if a.command=='run' else 'replay')
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))

if __name__=='__main__': main()
