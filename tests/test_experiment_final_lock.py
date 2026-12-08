from copy import deepcopy
from math import isclose
from pathlib import Path
from zipfile import ZipFile
import pytest
from hci_dec.experiment import final_lock as q, final_lock_cli as cli, statistical_pilot as pilot
from hci_dec.experiment.artifacts import digest, sha, canonical_bytes

ROOT=Path(__file__).resolve().parents[1]
CFG=ROOT/'configs/step5_7_final_lock.json'

@pytest.fixture(scope='module')
def policy(): return q.load_policy(CFG)

@pytest.fixture
def grades():
    f=dict.fromkeys(q.checker.ITEMS,'CORRECT'); m=dict.fromkeys(q.checker.ITEMS,'MISSING'); m.update(scope='CORRECT',decision='CORRECT'); return f,m

@pytest.mark.parametrize('count',range(8))
def test_h4_range_by_construction(grades,count):
    f,m=grades; extras=sorted(set(f)-{'scope','decision'})
    for k in extras[count:]: f[k]='INCORRECT'
    assert q.h4_contrast(f,m)==count/9

@pytest.mark.parametrize('key',['scope','decision'])
def test_h4_common_grade_mismatch(grades,key):
    f,m=grades; f[key]='INCORRECT'
    with pytest.raises(ValueError,match='sealed-subset'): q.h4_contrast(f,m)

def test_h4_bad_minimal(grades):
    f,m=grades; m['posterior']='CORRECT'
    with pytest.raises(ValueError,match='sealed-subset'): q.h4_contrast(f,m)

def test_h4_missing_category(grades):
    f,m=grades; del f['scope']
    with pytest.raises(ValueError,match='inventory'): q.h4_contrast(f,m)

def test_h4_unknown_grade(grades):
    f,m=grades; f['posterior']='UNKNOWN'
    with pytest.raises(ValueError,match='Unknown'): q.h4_contrast(f,m)

def test_h4_size_and_ci():
    n=q.h4_size(); assert n==447
    r=q.h4_inference([.4]*n); assert .4-r['interval'][0]<=.05 and r['interval'][1]-.4<=.05
    assert q.h4_inference([.4]*(n-1))['interval'][1]-.4>.05
    assert r['p']<.01

@pytest.mark.parametrize('veto',[True,False])
def test_h4_veto(veto):
    r=q.h4_inference([7/9]*20,veto); assert (r['p'] is None)==veto

def test_h4_empty_and_null():
    assert q.h4_inference([])['p'] is None
    assert q.h4_inference([0]*20)['p']==1
    assert q.h4_inference([7/9]*447)['p']>0  # conservative numerical floor

@pytest.mark.parametrize('value',[-.1,.8,float('nan')])
def test_h4_out_of_range(value):
    with pytest.raises(ValueError): q.h4_inference([value])

@pytest.mark.parametrize('observed,draws,expected',[(.1,[.05,.1,.15,.25],.4),(.1,[.1,.1],None),(None,[.1,.2],None),(.1,[None,.1,.2],None),(.1,[],None),(.1,[None]+[.05]*49+[.15]*50,2/101)])
def test_centered_bootstrap(observed,draws,expected):
    assert q.centered_bootstrap_p(observed,draws)==expected

def test_policy_frozen(tmp_path,policy):
    p=tmp_path/'policy.json'; v=deepcopy(policy);v['scientific_qualification']=True;p.write_bytes(canonical_bytes(v))
    with pytest.raises(ValueError,match='policy mismatch'): q.load_policy(p)

def test_sources(policy):
    assert len(policy['frozen_source'])==105
    assert len(q.check_sources(ROOT,policy))==4

def test_archive_exact_and_case_alias(tmp_path):
    f=tmp_path/'a.zip'
    with ZipFile(f,'w') as z: z.writestr('A.json','{}');z.writestr('a.json','{}')
    d,c=q.archive(f,{'sha256':sha(f.read_bytes()),'members':2}); assert len(d)==2 and c==['a.json']
    with pytest.raises(ValueError,match='digest mismatch'): q.archive(f,{'sha256':'0'*64,'members':2})

@pytest.mark.parametrize('name',['../file','/absolute','C:/absolute'])
def test_archive_unsafe(tmp_path,name):
    f=tmp_path/'a.zip'
    with ZipFile(f,'w') as z:z.writestr(name,'{}')
    with pytest.raises(ValueError,match='Unsafe'): q.archive(f,{'sha256':sha(f.read_bytes()),'members':1})

def test_missing_archive(tmp_path):
    with pytest.raises(ValueError,match='Missing pinned archive'): q.archive(tmp_path/'x.zip',{'sha256':'0'*64,'members':0})

def test_candidate_allocation_and_flags(policy):
    v,d,b,_=pilot.compute_plan(CFG.parent/'step5_6_statistical_pilot.json'); r=q.protocol(policy,b,v)
    a=r['allocation']; assert a['fixed_total']==869 and a['trajectory_total']==80 and a['world_total']==2309 and a['station_total']==23090
    assert a['S6_snapshots']==17880 and a['new_H2_H3_worlds']==a['new_ROBUSTNESS_worlds']==0
    assert all(r[k] is False for k in q.FLAGS) and r['authorization']['decision']==q.DECISION
    assert set(r['primary_family'])==set(pilot.ENDPOINTS)
    assert a['seed_status']=='UNALLOCATED_PENDING_INDEPENDENT_CUSTODY'

def test_gate_ids_and_dispositions():
    ids=[str(i) for i in range(12)]; gates=q.gate_register(ids,{f'G{i:02d}':'old' for i in range(1,13)})
    assert {k for k,v in gates.items() if v['status']=='BLOCKED'}=={'G03','G04','G05','G12'}
    assert len(gates)==12 and all(v['status']!='QUALIFIED' for v in gates.values())

def test_writing_budget(policy):
    b=policy['writing_budget']; assert sum(b[str(x)] for x in range(11,15))==41 and b['reserve']==4 and b['maximum']==45 and b['11']==16

def test_fail_closed_lock(tmp_path):
    out=tmp_path/'lock'; evidence=tmp_path/'archives';evidence.mkdir()
    with pytest.raises(ValueError,match='Missing pinned archive'): q.lock(CFG,evidence,out)
    assert not out.exists()

def test_cli_rejects_enable():
    import argparse
    parser=argparse.ArgumentParser();cli.register(parser.add_subparsers(dest='command'))
    with pytest.raises(SystemExit): parser.parse_args(['experiment-final-lock','--config','x','--evidence-dir','y','--out','z','--authorize'])
