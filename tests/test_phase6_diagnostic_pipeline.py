"""Technical contracts; fixtures do not access the reserved final population."""
import importlib
import sys
from pathlib import Path
from copy import deepcopy
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
m=importlib.import_module('phase6_diagnostic_pipeline')
e=m.engine

@pytest.fixture
def design():
    policy={'levels':{'ABRUPT':[0,0,3,3,3,3],'GRADUAL':[0,0,1,2,3,3],'RECURRENT':[0,0,3,0,3,0],'NO_DRIFT':[0]*6},'first_predict_tick':1100,'tick_spacing':100,'feedback_delay':1,'roles':['TRAIN_FEEDBACK','CALIBRATION_FEEDBACK','GUARD_FEEDBACK']}
    return {'worlds':[],'trajectories':[]},policy


def test_smoke_size(design):
    d=m.smoke_design(design[0],set(),set(),design[1]); w=m.all_worlds(d)
    assert len(w)==76 and len(d['trajectories'])==4 and d['station_count']==760
    assert all(x['world_id'].startswith('HCI62-SMOKE-') for x in w)
    assert len({s for x in w for s in [x['seed'],*x['station_seeds']]})==836
    assert all(d[k] is False for k in m.FLAGS)


def test_smoke_deterministic(design):
    assert m.smoke_design(design[0],set(),set(),design[1])==m.smoke_design(design[0],set(),set(),design[1])


@pytest.mark.parametrize('collision',['id','world_seed','station_seed','master'])
def test_collision(design,collision):
    d=m.smoke_design(design[0],set(),set(),design[1]); w=d['worlds'][0]; ids=set(); seeds=set()
    if collision=='id': ids.add(w['world_id'])
    if collision=='world_seed': seeds.add(w['seed'])
    if collision=='station_seed': seeds.add(w['station_seeds'][0])
    if collision=='master': seeds.add(m.SMOKE_SEED)
    with pytest.raises(ValueError,match='collision'): m.smoke_design(design[0],ids,seeds,design[1])


def test_final_collision(design):
    d=m.smoke_design(design[0],set(),set(),design[1]); final={'worlds':[d['worlds'][0]],'trajectories':[]}
    with pytest.raises(ValueError,match='collision'): m.smoke_design(final,set(),set(),design[1])


def test_temporal_order(design):
    d=m.smoke_design(design[0],set(),set(),design[1]);
    for t in d['trajectories']:
        for i,b in enumerate(t['batches']):
            assert b['predict_tick']<b['release_tick']
            if i<5: assert b['release_tick']<t['batches'][i+1]['predict_tick']


def good_rows():
    full=dict.fromkeys(e.checker.ITEMS,'CORRECT'); mini={k:'CORRECT' if k in ('scope','decision') else 'MISSING' for k in full}
    return [{'prediction':{'station_id':str(i),'arm':'NOISY','failure':None},'cutoff':50,'certificate':{},'grades':deepcopy(full),'minimal_grades':deepcopy(mini)} for i in range(40)]


def test_h4_bound():
    x=e.h4_world(good_rows(),{'wrong_decision':{'detected':4}})
    assert not x['veto'] and x['world_contrast']==pytest.approx(7/9) and x['mutation_not_applicable']==56


@pytest.mark.parametrize('failure',['missing','shared','incorrect','mutation','short','likelihood'])
def test_h4_veto(failure):
    rows=good_rows(); mutations={}
    if failure=='missing': rows[0]['certificate']=None
    if failure=='shared': rows[0]['minimal_grades']['scope']='INCORRECT'
    if failure=='incorrect': rows[0]['grades']['risk']='INCORRECT'
    if failure=='mutation': mutations={'wrong_decision':{'missed':1}}
    if failure=='short': rows.pop()
    if failure=='likelihood': rows[0]['prediction']['failure']='numeric'
    result=e.h4_world(rows,mutations); assert result['veto'] and result['world_contrast']==0 and result['failures']


def test_atomic_write(tmp_path):
    f=tmp_path/'commit.json'; e.write(f,{'x':1}); assert f.read_bytes()==m.canonical_bytes({'x':1})
    with pytest.raises(ValueError,match='already exists'): e.write(f,{'x':2})
    assert f.read_bytes()==m.canonical_bytes({'x':1})


def test_release_rejects_uncommitted(tmp_path):
    f=tmp_path/'commit.json'; f.write_bytes(b'{}'); b={'predict_tick':1100,'release_tick':1101}
    with pytest.raises(ValueError,match='commitment mismatch'): e.ad.release(f,'0'*64,[],b,{})


def test_release_rejects_early(tmp_path):
    with pytest.raises(ValueError,match='Premature'): e.ad.release(tmp_path/'missing','0'*64,[],{'predict_tick':1100,'release_tick':1100},{})


def test_wrong_parent(tmp_path):
    f=tmp_path/'bad.zip'; f.write_bytes(b'bad')
    with pytest.raises(ValueError,match='digest mismatch'): m.pinned_archive(f,m.AUDIT61,5)


def test_wrong_json_hash():
    with pytest.raises(ValueError,match='Pinned JSON mismatch'): m.pinned_json({'x':b'{}'},'x','0'*64)


def test_worker_failure_ledger(tmp_path,monkeypatch):
    def fail(*a): raise ValueError('deliberate failure')
    monkeypatch.setattr(e,'world_unit',fail)
    d={'worlds':[{'world_id':'unit','regime':'S0'},{'world_id':'unstarted','regime':'S1'}],'trajectories':[]}
    with pytest.raises(ValueError,match='deliberate'): m.execute_units(tmp_path,d,{},None,None,None,None,lambda:None)
    assert (tmp_path/'ledger/unit-started.json').exists() and (tmp_path/'ledger/unit-failed.json').exists()
    assert not (tmp_path/'ledger/unstarted-started.json').exists()


def test_recorded_failure_not_abstention(tmp_path,monkeypatch):
    monkeypatch.setattr(e,'world_unit',lambda *a:{'prediction_failures':1})
    d={'worlds':[{'world_id':'unit','regime':'S0'}],'trajectories':[]}
    r=m.execute_units(tmp_path,d,{},None,None,None,None,lambda:None)
    assert r[0]['status']=='COMPLETED_WITH_RECORDED_FAILURES'


@pytest.mark.parametrize('budget,expected',[({'max_seconds':-1,'max_bytes':10**8},'time'),({'max_seconds':60,'max_bytes':-1},'storage')])
def test_supervisor_enforcement(tmp_path,monkeypatch,budget,expected):
    for k in m.THREADS: monkeypatch.setenv(k,'1')
    out=tmp_path/'out'
    with pytest.raises((TimeoutError,RuntimeError),match=expected): m.supervise(tmp_path/'input',tmp_path/'p61',tmp_path/'p57',out,budget)
    assert m.parse((out/'status.json').read_bytes())['status']=='FAILED'
    with pytest.raises(ValueError,match='fresh'): m.supervise(tmp_path/'input',tmp_path/'p61',tmp_path/'p57',out)


def test_thread_limits(monkeypatch):
    for k in m.THREADS: monkeypatch.setenv(k,'1')
    monkeypatch.setenv(m.THREADS[0],'2')
    with pytest.raises(ValueError,match='thread limits'): m.check_threads()


def test_output_overlap(tmp_path,monkeypatch):
    for k in m.THREADS: monkeypatch.setenv(k,'1')
    with pytest.raises(ValueError,match='overlaps'): m.supervise(tmp_path/'inputs',tmp_path/'p61',tmp_path/'p57',tmp_path/'inputs/out')


def test_audit_duplicate_identity():
    with pytest.raises(ValueError,match='Duplicate scientific identity'):
        m.audit.index([{'id':'x'},{'id':'x'}],('id',))


def test_audit_noncanonical(tmp_path):
    (tmp_path/'a.json').write_text('{ "a" : 1 }',encoding='utf-8')
    with pytest.raises(ValueError,match='Noncanonical'):
        m.audit.read(tmp_path,'a.json')


def test_incomplete_panel_not_claimed_inapplicable():
    rows=good_rows(); rows[0]['certificate']=None
    result=e.h4_world(rows,{})
    assert result['veto'] and result['mutation_not_applicable'] is None and result['mutation_unexercised_cells']==60
