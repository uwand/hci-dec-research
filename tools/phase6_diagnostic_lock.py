"""Phase 6.1: local diagnostic amendment and allocation, never authorization.
No simulator, fitting, scoring, label release or held-out access command.
"""
import argparse
try:
    from tools.historical_provenance import source_matches, source_map_matches
except ImportError:
    from historical_provenance import source_matches, source_map_matches
import json
from collections import Counter
from pathlib import Path
from hci_dec.experiment import final_lock as lock, statistical_pilot as pilot
from hci_dec.experiment import repeated_adaptation as ad, enriched_qualification as eq
from hci_dec.experiment import enriched_documents as gen, protocol as p
from hci_dec.experiment.artifacts import canonical_bytes, digest, sha, parse, fresh_bundle, safe_file

ROOT = Path(__file__).resolve().parent.parent
VERSION = 'final-local-diagnostic-design-0.1'
PARENT_PROTOCOL = '742a79bab9d348e89d18192de3ebfca26bd31ea1617713db1dff9ab8e6ab014e'
PARENT_REPORT = '578d8d6efcd7bc81bdaca185b30c81f5d644552eea26513aca0fe784bfeec23e'
PARENT_ARCHIVE = '9b71cd134b7b4b25e8f52e1085649b58abf089956ba3600b5f141b48b453c732'
MASTER = 20261208110001
ANALYSIS = 20261208110002
SCOPE = 'FINAL_DIAGNOSTIC_LOCAL_NOT_CONFIRMATORY'
FLAGS = {**lock.FLAGS, 'independent_authorization': False, 'diagnostic_execution_allowed': False, 'diagnostic_scoring_allowed': False}


def parent(evidence, audit):
    files, collisions = lock.archive(Path(audit), {'sha256': PARENT_ARCHIVE, 'members': 5})
    p.require(not collisions and set(files) == {'run/protocol.json','run/report.json','lock-summary.json','lock-verify.json','environment.txt'}, 'Parent audit inventory mismatch')
    protocol, report = lock.compute(ROOT/'configs/step5_7_final_lock.json', evidence)
    for name, expected, obj in [('protocol',PARENT_PROTOCOL,protocol),('report',PARENT_REPORT,report)]:
        raw = files['run/'+name+'.json']
        p.require(sha(raw)==expected,'Parent lock digest mismatch: '+name)
        archived=parse(raw)
        if name=='report':
            # Compare the authenticated historical record with its scientific projection.
            p.require(source_map_matches(archived['lock_producer'],obj['lock_producer']),'Parent source projection mismatch')
            p.require(archived['policy_sha256']=='b13f15a3d97dffdd329252eb35a4e60c1a86400527e51249b967da61df9dd269','Historical policy mismatch')
            p.require(set(obj)<=set(archived) and len(set(archived)-set(obj))==1,'Parent projection inventory mismatch')
            archived={k:archived[k] for k in obj}
            archived.update(policy_sha256=obj['policy_sha256'],lock_producer=obj['lock_producer'])
        p.require(canonical_bytes(archived)==canonical_bytes(obj),'Parent lock mismatch: '+name)
    for name in ('lock-summary.json','lock-verify.json'):
        s=parse(files[name].decode('utf-8-sig'))
        p.require(s['result']=='PASS' and s['decision']==lock.DECISION and s['protocol_sha256']==PARENT_PROTOCOL and s['report_sha256']==PARENT_REPORT and all(s[k] is False for k in lock.FLAGS),'Parent summary mismatch')
        if name=='lock-verify.json': p.require(s['verification_status']=='FINAL_LOCK_REPLAY_MATCH_NO_AUTHORIZATION','Parent replay missing')
    p.require(report['decision']==lock.DECISION and all(report[k] is False for k in lock.FLAGS),'Unexpected parent authorization')
    return protocol,report


def historical():
    c=ROOT/'configs'; v,d,base,old=pilot.compute_plan(c/'step5_6_statistical_pilot.json')
    _,a=eq.compute_plan(c/'step5_3a_enriched_documents.json')
    _,ad_design,_,_=ad.compute_plan(c/'step5_5_adaptive_trajectories.json')
    ds=[*eq.historical(c/'step5_3a_enriched_documents.json'),a,old]
    allocations=[x for obj in ds for x in obj['allocation']]
    for obj in (ad_design,d):
        allocations.extend(obj.get('worlds',[]))
        allocations.extend(x for t in obj['trajectories'] for b in t['batches'] for x in b['worlds'])
    ids={a['world_id'] for a in allocations}; seeds={a['seed'] for a in allocations}
    seeds.update(s for a in allocations for s in a.get('station_seeds',[]))
    seeds.update(p._seed(20261128,g,phase,i) for g in [f'S{j}' for j in range(8)] for phase in (('pre_shift','post_shift') if g=='S7' else (None,)) for i in (1,2))
    return ids,seeds,[digest(obj) for obj in [*ds,ad_design,d]],v


def design(protocol, ids, seeds, history, v):
    ids,seeds=set(ids),set(seeds)
    p.require(MASTER!=ANALYSIS and not seeds.intersection({MASTER,ANALYSIS}),'Master or analysis seed collision')
    seeds.update({MASTER,ANALYSIS})
    def allocate(wid,role):
        seed=gen.seed(MASTER,wid); ss=[gen.seed(seed,f'ST-{i+1:04d}') for i in range(10)]
        new={seed,*ss}
        p.require(wid not in ids and len(new)==11 and not seeds.intersection(new),'Diagnostic allocation collision')
        ids.add(wid); seeds.update(new)
        return {'world_id':wid,'role':role,'stratum':'MIXED','seed':seed,'station_seeds':ss}
    a=protocol['allocation']; fixed=a['fixed_worlds']; adaptive=a['adaptive_trajectories']; ap=v['adaptive_policy']
    p.require(fixed=={'S0':20,'S1':201,'S2':201,'S6':447} and adaptive==dict.fromkeys(('ABRUPT','GRADUAL','NO_DRIFT','RECURRENT'),20),'Unexpected allocation')
    worlds=[{**allocate(f'HCI61-DIAGNOSTIC-{g}-r{i:04d}','FINAL_DIAGNOSTIC_LOCAL'),'regime':g} for g,n in sorted(fixed.items()) for i in range(1,n+1)]
    trajectories=[]
    for pattern,n in sorted(adaptive.items()):
        for i in range(1,n+1):
            tid=f'HCI61-DIAGNOSTIC-S7-{pattern}-r{i:04d}'; batches=[]
            for j,level in enumerate(ap['levels'][pattern]):
                tick=ap['first_predict_tick']+j*ap['tick_spacing']
                batches.append({'batch':j+1,'phase':'pre_shift' if j<2 else 'post_shift','level':level,'predict_tick':tick,'release_tick':tick+ap['feedback_delay'],'worlds':[allocate(f'{tid}-b{j+1:02d}-{role}',role) for role in ap['roles']]})
            trajectories.append({'trajectory_id':tid,'pattern':pattern,'batches':batches})
    count=len(worlds)+sum(len(b['worlds']) for t in trajectories for b in t['batches'])
    p.require(count==2309 and len(trajectories)==80 and len(worlds)==869,'Diagnostic design inventory mismatch')
    return {'version':VERSION,'scope':SCOPE,'master_seed':MASTER,'analysis_seed':ANALYSIS,'seed_custody':'PUBLIC_LOCAL_PREDECLARED_NOT_INDEPENDENT_OR_SECRET','history_design_sha256':history,'worlds':worlds,'trajectories':trajectories,'world_count':count,'station_count':count*10,**FLAGS}


def compute(evidence,audit):
    protocol,report=parent(evidence,audit)
    ids,seeds,hist,v=historical(); d=design(protocol,ids,seeds,hist,v)
    amendment={'version':VERSION,'scope':SCOPE,'decision':'OPTION_B_LOCAL_DIAGNOSTIC_PLAN_ONLY','parent':{'protocol_sha256':PARENT_PROTOCOL,'report_sha256':PARENT_REPORT,'audit_sha256':PARENT_ARCHIVE,'decision':lock.DECISION},'design_sha256':digest(d),'producer_sha256':sha(Path(__file__).read_text(encoding='utf-8').encode()),'gate_status':{k:g['status'] for k,g in report['gates'].items()},'allocation':{'fixed_worlds':protocol['allocation']['fixed_worlds'],'adaptive_trajectories':protocol['allocation']['adaptive_trajectories'],'world_count':2309,'station_count':23090,'S6_snapshots':17880},'history':{'distinct_world_ids':len(ids),'distinct_explicit_seed_values_including_smoke':len(seeds),'design_count':len(hist),'coverage':'known reconstructed legacy world seeds and explicitly allocated enriched world/station seeds; not a guarantee about unknown external simulations or all legacy internal RNG states'},'analysis':{'H1':protocol['H1'],'H4':protocol['H4'],'H5':protocol['H5'],'H2':'historical diagnostic only, no useful coverage claim','H3':'NOT_ESTIMABLE under retained family','contract':protocol['analysis'],'reporting':'Effects and marginal diagnostic intervals; approximate p-values if later implemented may be reported as descriptive reference only, five-slot Holm retained, no confirmatory rejection or SUPPORTED verdict; do not pool pilots; no inference yet.'},'model':protocol['model'],'coherence':{'S0_S1':'both strictly >80%; failures reported; no seed substitution','S2':'predeclared stress exception to nominal criterion; report observed rates even below 80%'},'reproducibility':{'reference':'one local Windows environment, record actual Python, NumPy, PyYAML and thread settings; replay on same environment','numeric_policy':protocol['numeric_policy'],'historical_reservations':report['historical_reservations'],'no_cross_environment_qualification_claim':True},'resources':{'budget':protocol['resource_budget'],'projection':report['resource_projection'],'execution_requirements':'before any generation, implement runtime and disk bounds, record failures and all denominators, document local trust boundary; no outcome-driven rerun'},'CDOP':report['CDOP'],'limitations':['No independent reviewer or seed custodian; public seeds allow reconstruction; integrity is not a security boundary.','No new EVALUATION or ROBUSTNESS population, no gate cleared.','No world generation, truth, prediction, fitting, scoring or hypothesis test in this tool.','Next diagnostic runner must be implemented and audited separately before execution.'],**FLAGS}
    return amendment,d


def summary(a,d,verified=False):
    s={'result':'PASS','decision':a['decision'],'scope':SCOPE,'amendment_sha256':digest(a),'design_sha256':digest(d),'allocation':a['allocation'],'history':a['history'],'gate_counts':dict(Counter(a['gate_status'].values())),**FLAGS}
    if verified:s['verification_status']='LOCAL_DIAGNOSTIC_PLAN_REPLAY_MATCH_NO_EXECUTION'
    return s


def create(evidence,audit,out):
    with fresh_bundle(out,(evidence,audit)) as stage:
        a,d=compute(evidence,audit)
        (stage/'amendment.json').write_bytes(canonical_bytes(a)); (stage/'design.json').write_bytes(canonical_bytes(d))
    return summary(a,d)


def verify(evidence,audit,run,expected_amendment,expected_design):
    root=Path(run).absolute(); p.require({x.name for x in root.iterdir()}=={'amendment.json','design.json'},'Unexpected diagnostic plan inventory')
    a,d=compute(evidence,audit)
    for name,obj,h in [('amendment.json',a,expected_amendment),('design.json',d,expected_design)]:
        raw=safe_file(root,name).read_bytes(); p.require(sha(raw)==h and raw==canonical_bytes(obj),'Diagnostic plan replay or digest mismatch: '+name)
    return summary(a,d,True)


def main():
    parser=argparse.ArgumentParser(description=__doc__); subs=parser.add_subparsers(dest='command',required=True)
    for name in ('plan','verify'):
        sub=subs.add_parser(name); sub.add_argument('--evidence-dir',required=True); sub.add_argument('--parent-audit',required=True)
        if name=='plan':sub.add_argument('--out',required=True)
        else:
            for key in ('run','expected-amendment','expected-design'):sub.add_argument('--'+key,required=True)
    a=parser.parse_args()
    result=create(a.evidence_dir,a.parent_audit,a.out) if a.command=='plan' else verify(a.evidence_dir,a.parent_audit,a.run,a.expected_amendment,a.expected_design)
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))

if __name__=='__main__':main()
