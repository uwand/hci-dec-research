"""Planning only: no synthetic outcome generation."""
import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('diagnostic_lock',Path(__file__).resolve().parents[1]/'tools/phase6_diagnostic_lock.py')
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

@pytest.fixture(scope='module')
def historical():
    return m.historical()

@pytest.fixture
def protocol():
    return {'allocation':{'fixed_worlds':{'S0':20,'S1':201,'S2':201,'S6':447},'adaptive_trajectories':dict.fromkeys(('ABRUPT','GRADUAL','NO_DRIFT','RECURRENT'),20)}}

@pytest.fixture(scope='module')
def planned(historical):
    ids,seeds,h,v=historical
    a={'allocation':{'fixed_worlds':{'S0':20,'S1':201,'S2':201,'S6':447},'adaptive_trajectories':dict.fromkeys(('ABRUPT','GRADUAL','NO_DRIFT','RECURRENT'),20)}}
    return m.design(a,ids,seeds,h,v)


def worlds(d):
    return d['worlds']+[w for t in d['trajectories'] for b in t['batches'] for w in b['worlds']]


def test_inventory(planned):
    assert len(planned['worlds'])==869 and len(planned['trajectories'])==80
    assert len(worlds(planned))==2309 and planned['station_count']==23090


def test_ids_disjoint(planned,historical):
    ids=[w['world_id'] for w in worlds(planned)]
    assert len(set(ids))==2309 and not set(ids)&historical[0]


def test_seeds_disjoint(planned,historical):
    ss=[s for w in worlds(planned) for s in (w['seed'],*w['station_seeds'])]
    assert len(set(ss))==25399 and not set(ss)&historical[1]
    assert not set(ss)&{m.MASTER,m.ANALYSIS}


def test_no_reserved_role(planned):
    assert all(w['role'] not in ('EVALUATION','ROBUSTNESS') for w in worlds(planned))
    assert all(planned[k] is False for k in m.FLAGS)


def test_timing_and_feedback(planned):
    for t in planned['trajectories']:
        assert len(t['batches'])==6
        for i,b in enumerate(t['batches']):
            assert b['phase']==('pre_shift' if i<2 else 'post_shift')
            assert b['predict_tick']<b['release_tick']
            assert len({w['role'] for w in b['worlds']})==3
            if i<5: assert b['release_tick']<t['batches'][i+1]['predict_tick']


def test_reproducible(planned,protocol,historical):
    assert m.design(protocol,*historical)==planned


def test_collision(protocol,historical,planned):
    ids,seeds,h,v=historical
    with pytest.raises(ValueError,match='collision'):
        m.design(protocol,ids|{planned['worlds'][0]['world_id']},seeds,h,v)


def test_master_collision(protocol,historical):
    ids,seeds,h,v=historical
    with pytest.raises(ValueError,match='collision'):
        m.design(protocol,ids,seeds|{m.MASTER},h,v)


def test_wrong_allocation(protocol,historical):
    protocol['allocation']['fixed_worlds']['S0']=21
    with pytest.raises(ValueError,match='allocation'):
        m.design(protocol,*historical)


def test_wrong_parent(tmp_path):
    path=tmp_path/'parent.zip'; path.write_bytes(b'bad')
    with pytest.raises(ValueError,match='digest mismatch'):
        m.parent(tmp_path,path)


def test_atomic_creation_failure(tmp_path,monkeypatch):
    def fail(*args): raise ValueError('failed')
    monkeypatch.setattr(m,'compute',fail)
    with pytest.raises(ValueError,match='failed'):
        m.create(tmp_path/'evidence',tmp_path/'parent',tmp_path/'out')
    assert not (tmp_path/'out').exists()


@pytest.mark.parametrize('wrong',['amendment','design'])
def test_verify_wrong_digest(tmp_path,monkeypatch,wrong):
    a={'kind':'amendment'}; d={'kind':'design'}
    monkeypatch.setattr(m,'compute',lambda *args:(a,d))
    for n,o in [('amendment',a),('design',d)]: (tmp_path/(n+'.json')).write_bytes(m.canonical_bytes(o))
    ha,hd=m.digest(a),m.digest(d)
    with pytest.raises(ValueError,match='digest mismatch'):
        m.verify('evidence','parent',tmp_path,'0'*64 if wrong=='amendment' else ha,'0'*64 if wrong=='design' else hd)


def test_sanitized_source_pair_is_exact_and_path_specific():
    from tools.historical_provenance import SOURCE_PAIRS, source_matches, source_map_matches
    path='configs/step5_7_final_lock.json'
    original, clean=SOURCE_PAIRS[path]
    assert original!=clean and source_matches(path,original,clean)
    assert not source_matches(path,original,'0'*64)
    assert not source_matches('other.json',original,clean)
    assert not source_map_matches({path:original},{path:clean,'extra':'0'*64})
