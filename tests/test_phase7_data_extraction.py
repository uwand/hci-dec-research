"""Extraction contract and fail-closed synthetic checks; no performance metrics."""
from contextlib import ExitStack
from pathlib import Path
import sys
from zipfile import ZipFile
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phase7_data_extraction as e


def test_schema():
    assert e.schema()['expected_rows']==e.EXPECTED
    assert e.EXPECTED['h4_mutation_cells']==447*4*15

@pytest.mark.parametrize('rows',[ [{'id':1},{'id':1}], [{'id':'a'},{'id':'a'}] ])
def test_duplicate_key(rows):
    with pytest.raises(ValueError,match='Duplicate observation'): e.index(rows,('id',))

@pytest.mark.parametrize('score,prob,alert',[(float('nan'),.5,False),(1,float('inf'),False),(1,-.01,False),(1,1.01,False),(True,.5,False),(1,.5,0),(None,.5,False)])
def test_bad_prediction(score,prob,alert):
    with pytest.raises(ValueError,match='Invalid predictive value'): e.pred_values(score,prob,alert)

@pytest.mark.parametrize('v',[True,False,-1,2,None,'1'])
def test_bad_label(v):
    with pytest.raises(ValueError,match='Invalid label'): e.label_value(v)


def grades():
    full=dict.fromkeys(e.CATEGORIES,'CORRECT'); minimal={k:'CORRECT' if k in ('scope','decision') else 'MISSING' for k in e.CATEGORIES}; return full,minimal


def test_h4_grades():
    f,m=grades(); assert e.check_grades(f,m); f['risk']='INCORRECT'; assert not e.check_grades(f,m)
    f,m=grades(); m['scope']='INCORRECT'; assert not e.check_grades(f,m)
    f,m=grades(); m['risk']='CORRECT'; assert not e.check_grades(f,m)
    assert not e.check_grades(None,m)


def test_h4_unknown_grade():
    f,m=grades(); f['risk']='UNKNOWN'
    with pytest.raises(ValueError,match='Invalid H4 grade'): e.check_grades(f,m)


def test_h4_missing_category():
    f,m=grades(); del f['risk']
    with pytest.raises(ValueError,match='Invalid H4 grade inventory'): e.check_grades(f,m)


def test_sink_preserves_rows_and_rejects_duplicate(tmp_path):
    with ExitStack() as stack:
        s=e.Sink(tmp_path,stack); row={'unit_id':'a','H4_veto':True}; s.emit('units',row)
        with pytest.raises(ValueError,match='Duplicate output key'): s.emit('units',row)
    assert (tmp_path/'units.jsonl').read_bytes()==e.canonical(row)


def test_reader_only_registered_primary(tmp_path):
    p=tmp_path/'input.zip'; raw=e.canonical({'x':1}); n='primary/data/a.json'
    with ZipFile(p,'w') as z: z.writestr(n,raw); z.writestr('replay/data/a.json',raw)
    with ZipFile(p) as z:
        m=e.lock.members(z,2); rd=e.Reader(z,m,{'inventory':{'a.json':{'sha256':e.sha(raw),'bytes':len(raw)}}})
        assert rd.read('a.json')=={'x':1} and rd.used=={'a.json'}
        assert rd.ref('a.json',0)=={'member':n,'sha256':e.sha(raw),'position':0}
        with pytest.raises(ValueError,match='Unregistered'): rd.read('replay/data/a.json')
        rd.inv['a.json']['sha256']='0'*64
        with pytest.raises(ValueError,match='SHA-256'): rd.read('a.json')


def test_compare_rejects_mutations(tmp_path):
    a=tmp_path/'a'; b=tmp_path/'b'; a.mkdir(); b.mkdir(); raw=e.canonical({'test':1})
    for p in (a,b): (p/'extraction-manifest.json').write_bytes(raw); (p/'units.jsonl').write_bytes(raw)
    e.compare(a,b,e.sha(raw))
    with pytest.raises(ValueError,match='Expected manifest'): e.compare(a,b,'0'*64)
    (a/'units.jsonl').write_bytes(b'bad')
    with pytest.raises(ValueError,match='Dataset replay mismatch'): e.compare(a,b,e.sha(raw))
    (a/'extra').touch()
    with pytest.raises(ValueError,match='inventory mismatch'): e.compare(a,b,e.sha(raw))


def test_safe_output(tmp_path,monkeypatch):
    monkeypatch.setattr(e,'ROOT',tmp_path); root=tmp_path/'outputs'; root.mkdir(); inp=root/'parent.zip'; inp.touch(); dst=root/'fresh'
    assert e.safe_output(dst,[inp],True)==dst
    with pytest.raises(ValueError,match='overlaps'): e.safe_output(inp,[inp],True)
    with pytest.raises(ValueError,match='Unsafe output'): e.safe_output(tmp_path/'bad',[inp],True)
    dst.mkdir()
    with pytest.raises(ValueError,match='fresh'): e.safe_output(dst,[inp],True)


def test_parent_archive_pin(tmp_path):
    p=tmp_path/'bad.zip'; p.write_bytes(b'not pinned')
    with pytest.raises(ValueError,match='SHA-256'): e.load_parent(p)
