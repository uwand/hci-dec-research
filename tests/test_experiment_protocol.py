"""Step 4.1 operator-side allocation checks; no H1--H5 inference."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

import pytest

from hci_dec.experiment import protocol as p
from hci_dec.hybrid.explanation import canonical_bytes, digest
from hci_dec.hybrid.integration import compare_public_snapshot
from hci_dec.simulation.scenario_plan import _seed

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT/'configs/step4_1_protocol_smoke.json'
CANDIDATE = ROOT/'configs/step4_1_protocol_candidate.json'


@pytest.fixture
def raw():
    return json.loads(SMOKE.read_bytes())


@pytest.fixture
def frozen(tmp_path, raw):
    # One small world per slot; genuinely generate, not mocked partitions.
    raw['study_id'] = 'HCI4-TEST'
    raw['replicates'] = {k: 1 for k in p.PARTITIONS}
    raw['base_config']['stations']['count'] = 3
    source = tmp_path/'protocol.json'
    source.write_bytes(canonical_bytes(raw))
    lock = tmp_path/'design.json'
    summary = p.freeze_protocol(source, lock)
    return lock, summary['design_sha256']


def test_reference_counts():
    a, b = [p.build_design(json.loads(path.read_bytes())) for path in (SMOKE, CANDIDATE)]
    assert a['world_counts'] == dict(zip(p.PARTITIONS, [18,18,18,18,6]))
    assert b['world_counts'] == dict(zip(p.PARTITIONS, [180,90,90,900,60]))
    assert sum(b['station_counts'].values()) == 330000
    assert not ({r['seed'] for r in a['allocation']} & {r['seed'] for r in b['allocation']})
    assert not ({r['world_id'] for r in a['allocation']} & {r['world_id'] for r in b['allocation']})


def test_deterministic_design(raw):
    a = p.build_design(raw)
    assert canonical_bytes(a) == canonical_bytes(p.build_design(deepcopy(raw)))
    assert len({r['seed'] for r in a['allocation']}) == len(a['allocation'])
    assert len({r['world_id'] for r in a['allocation']}) == len(a['allocation'])
    assert len({r['relative_path'] for r in a['allocation']}) == len(a['allocation'])
    assert a['identity_scope'] == ['DESIGN_SHA256','WORLD_ID','LOCAL_ID']
    assert a['independent_replication_unit'] == 'WORLD'
    assert a['held_out_generation_allowed'] is False
    assert set(a['endpoints']) == {'H1','H2','H3','H4','H5'}
    assert a['analysis_commitments']['multiplicity_when_testing'] == 'HOLM'


def test_phase3_seeds_excluded(raw):
    a = p.build_design(raw)
    old = {_seed(20261128,r,t,i) for r in [f'S{j}' for j in range(8)] for t in (('pre_shift','post_shift') if r=='S7' else (None,)) for i in (1,2)}
    assert not old.intersection(r['seed'] for r in a['allocation'])


def test_same_factors_distinct_partitions(raw):
    a = p.build_design(raw)
    signatures = {part:{r['factor_sha256'] for r in a['allocation'] if r['partition']==part} for part in p.PARTITIONS}
    assert all(signatures[part] == signatures['TRAIN'] for part in p.PARTITIONS[:4])
    assert not signatures['ROBUSTNESS'].intersection(signatures['TRAIN'])
    assert all(len({r['config_sha256'] for r in a['allocation'] if r['partition']==part}) == a['world_counts'][part] for part in p.PARTITIONS)


@pytest.mark.parametrize('key,value', [('protocol_version','1.0'),('study_id','../bad'),('study_seed',True),('study_seed',-1),('purpose','FINAL'),('fixed_cutoff',False),('fixed_cutoff',999),('sequential_cutoffs',[0,20,20,1000]),('sequential_cutoffs',[1000,0]),('sequential_cutoffs',[0,True,1000]),('sequential_cutoffs',[1000]),('core_regimes',[]),('robustness_regimes',[]),('replicates',{'TRAIN':1})])
def test_invalid_protocol(raw,key,value):
    raw[key]=value
    with pytest.raises(ValueError):
        p.build_design(raw)


@pytest.mark.parametrize('count',[0,-1,True,100001,10000])
def test_replication_limits(raw,count):
    raw['replicates']['TRAIN']=count
    with pytest.raises(ValueError): p.build_design(raw)


def test_nonadversarial_control(raw):
    raw['core_regimes'][0]['overrides']['reporting']['manipulated_report_probability']=.1
    with pytest.raises(ValueError,match='S0'): p.build_design(raw)


def test_robustness_cannot_duplicate_core(raw):
    raw['robustness_regimes']=[deepcopy(raw['core_regimes'][2])]
    with pytest.raises(ValueError,match='duplicates a core'): p.build_design(raw)


def test_seed_collision(raw, monkeypatch):
    monkeypatch.setattr(p,'_partition_seed',lambda *args: 20261128)
    with pytest.raises(ValueError,match='collision|reuse'): p.build_design(raw)


def test_freeze_verify_exclusive(frozen,tmp_path):
    lock, h = frozen
    assert p.verify_design(lock,h)['verification_status']=='DESIGN_REPLAY_MATCH'
    before = lock.read_bytes()
    with pytest.raises(FileExistsError): p.freeze_protocol(tmp_path/'protocol.json',lock)
    assert lock.read_bytes()==before
    with pytest.raises(ValueError,match='digest mismatch'): p.verify_design(lock,'0'*64)


def test_tampering_even_if_rehashed(frozen):
    lock,h=frozen
    a=json.loads(lock.read_bytes())
    a['allocation'][0]['partition']='EVALUATION'
    lock.write_bytes(canonical_bytes(a))
    with pytest.raises(ValueError,match='deterministic allocation'): p.verify_design(lock,digest(a))


def test_forged_endpoint_even_if_rehashed(frozen):
    lock,h=frozen
    a=json.loads(lock.read_bytes());a['endpoints']['H1']['contrast']='WIN'
    lock.write_bytes(canonical_bytes(a))
    with pytest.raises(ValueError,match='deterministic allocation'): p.verify_design(lock,digest(a))


def test_noncanonical_lock(frozen):
    lock,h=frozen
    lock.write_text(json.dumps(json.loads(lock.read_bytes()),indent=2),encoding='utf-8')
    with pytest.raises(ValueError,match='Noncanonical'):p.verify_design(lock,h)


@pytest.mark.parametrize('bad',[b'{"a":1,"a":2}',b'{"a":NaN}',b'{"a":Infinity}'])
def test_strict_json(tmp_path,bad):
    path=tmp_path/'bad.json';path.write_bytes(bad)
    with pytest.raises(ValueError): p.inspect_protocol(path)


@pytest.mark.parametrize('part',['EVALUATION','ROBUSTNESS','UNKNOWN'])
def test_held_out_generation_denied(frozen,tmp_path,part):
    lock,h=frozen;out=tmp_path/'forbidden'
    with pytest.raises(ValueError,match='locked'):p.generate_partition(lock,h,part,out)
    assert not out.exists()
    with pytest.raises(ValueError,match='locked'):p.verify_partition(lock,h,part,out)


@pytest.fixture(scope='module')
def generated(tmp_path_factory):
    root=tmp_path_factory.mktemp('exp-partitions')
    raw=json.loads(SMOKE.read_bytes());raw['study_id']='HCI4-TEST-GEN'
    raw['replicates']={k:1 for k in p.PARTITIONS};raw['base_config']['stations']['count']=3
    source=root/'protocol.json';source.write_bytes(canonical_bytes(raw));lock=root/'design.json'
    h=p.freeze_protocol(source,lock)['design_sha256']
    results={part:p.generate_partition(lock,h,part,root/part) for part in p.OPEN_PARTITIONS}
    return root,lock,h,results


@pytest.mark.parametrize('part',p.OPEN_PARTITIONS)
def test_generate_verify_each_partition(generated,part):
    root,lock,h,results=generated
    result=p.verify_partition(lock,h,part,root/part,expected_manifest=results[part]['plan_manifest_sha256'])
    assert result['worlds']==9 and result['stations']==27
    assert result['external_manifest_checked'] is True
    assert result['verification_status']=='PARTITION_ALLOCATION_AND_INTEGRITY_MATCH'
    assert not (root/'EVALUATION').exists() and not (root/'ROBUSTNESS').exists()


def test_cross_partition_rejection(generated):
    root,lock,h,_=generated
    with pytest.raises(ValueError,match='plan differs'):p.verify_partition(lock,h,'TRAIN',root/'DEVELOPMENT')


def test_wrong_external_manifest(generated):
    root,lock,h,_=generated
    with pytest.raises(ValueError,match='External partition manifest'):p.verify_partition(lock,h,'TRAIN',root/'TRAIN',expected_manifest='0'*64)


def test_no_overwrite(generated):
    root,lock,h,_=generated
    with pytest.raises(ValueError,match='fresh'):p.generate_partition(lock,h,'TRAIN',root/'TRAIN')


def test_compatible_public_pipeline(generated):
    root,lock,h,_=generated
    result=compare_public_snapshot(root/'TRAIN/S4/replicate-0001/public','ST-0001',1000)
    assert result['result']=='PASS'
    assert len(result['decisions'])==5


def test_extra_file_rejected(generated,tmp_path):
    from shutil import copytree
    root,lock,h,_=generated;target=tmp_path/'copy';copytree(root/'TRAIN',target)
    (target/'extra.json').write_text('{}')
    with pytest.raises(ValueError,match='inventory'):p.verify_partition(lock,h,'TRAIN',target)


def test_index_tamper_rejected(generated,tmp_path):
    from shutil import copytree
    root,lock,h,_=generated;target=tmp_path/'copy';copytree(root/'TRAIN',target)
    file=target/'plan_manifest.json';a=json.loads(file.read_bytes());a['worlds'][0]['relative_path']='../DEVELOPMENT'
    file.write_bytes(canonical_bytes(a))
    with pytest.raises(ValueError,match='allocation mismatch'):p.verify_partition(lock,h,'TRAIN',target)


def test_world_seed_tamper_rejected(generated,tmp_path):
    from shutil import copytree
    root,lock,h,_=generated;target=tmp_path/'copy';copytree(root/'TRAIN',target)
    file=target/'S0/replicate-0001/run_manifest.json';a=json.loads(file.read_bytes());a['seed']+=1
    file.write_bytes(canonical_bytes(a))
    with pytest.raises(ValueError,match='identity mismatch'):p.verify_partition(lock,h,'TRAIN',target)


def test_public_byte_tampering_rejected(generated,tmp_path):
    from shutil import copytree
    root,lock,h,_=generated;target=tmp_path/'copy';copytree(root/'TRAIN',target)
    file=target/'S0/replicate-0001/public/events.jsonl';file.write_bytes(file.read_bytes()+b'\n')
    with pytest.raises(ValueError,match='checksum'):p.verify_partition(lock,h,'TRAIN',target)


def test_cli_frozen_replay(frozen):
    lock,h=frozen
    result=subprocess.run([sys.executable,'-m','hci_dec.cli','experiment-design-verify','--design',str(lock),'--expected-design',h],capture_output=True,text=True,check=True)
    assert json.loads(result.stdout)['verification_status']=='DESIGN_REPLAY_MATCH'


def test_generator_source_version_bound(frozen,monkeypatch):
    lock,h=frozen
    monkeypatch.setattr(p,'_generator_sources',lambda:{'generate.py':'0'*64})
    with pytest.raises(ValueError,match='deterministic allocation'):p.verify_design(lock,h)


def test_failed_generation_not_published(frozen,tmp_path,monkeypatch):
    lock,h=frozen
    def fail(plan,root):
        root.mkdir();(root/'partial').write_text('partial');raise RuntimeError('injected')
    monkeypatch.setattr(p,'generate_plan',fail)
    out=tmp_path/'new'
    with pytest.raises(RuntimeError,match='injected'):p.generate_partition(lock,h,'TRAIN',out)
    assert not out.exists() and not list(tmp_path.glob('.partition-*'))


def test_partition_symlink_rejected(generated,tmp_path):
    from shutil import copytree
    root,lock,h,_=generated;target=tmp_path/'copy';copytree(root/'TRAIN',target)
    file=target/'S0/replicate-0001/public/contest.json';file.unlink()
    try:
        file.symlink_to(root/'DEVELOPMENT/S0/replicate-0001/public/contest.json')
    except OSError:
        pytest.skip('Symlinks unavailable')
    with pytest.raises(ValueError,match='Unsafe partition path'):p.verify_partition(lock,h,'TRAIN',target)
