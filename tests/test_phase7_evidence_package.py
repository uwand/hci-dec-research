"""Deterministic rendering, source pins and evidence/replay safeguards."""
import csv
import io
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phase7_evidence_package as P


def test_schema():
    s=P.schema(); assert s['version']==P.VERSION and s['budget']=={'11':16,'12':9,'13':12,'14':4,'reserve':4,'maximum':45}
    assert s['synthesis_members']==12 and len(s['synthesis_archive_sha256'])==64
    assert s['source_commit']=='3773b93837e3cea46b3f00e1dc6b501d3d0eda44'


def test_schema_tamper(tmp_path,monkeypatch):
    p=tmp_path/'schema.json';p.write_text('{}');monkeypatch.setattr(P,'SCHEMA',p)
    with pytest.raises(ValueError,match='schema changed'):P.schema()


@pytest.mark.parametrize('v,places,expected',[(None,6,'NA'),(3,6,'3'),(.000506704998,9,'0.000506705'),(-.006921346,6,'-0.006921'),(.0015,4,'0.0015'),(1.0,4,'1.0000')])
def test_fmt(v,places,expected):assert P.fmt(v,places)==expected


@pytest.mark.parametrize('v,expected',[(None,'NA'),(0.0,'0.00'),(.905,'90.50'),(.314917127072,'31.49')])
def test_pct(v,expected):assert P.pct(v)==expected


def test_interval_unavailable():assert P.interval(None)=='NA'
def test_interval_signed():assert P.interval([-.01,.02])=='[-0.010000, 0.020000]'


def test_csv_roundtrip():
    t=P.table('Test',['Method','Interval'],[['A','[0.1, 0.2]'],['B','NA']],'note','source')
    b=P.csv_bytes(t);assert b'\r' not in b
    assert list(csv.reader(io.StringIO(b.decode())))==[['Method','Interval'],['A','[0.1, 0.2]'],['B','NA']]


def test_table_width():
    with pytest.raises(ValueError,match='width'):P.table('bad',['a'],[[1,2]],'','')


def test_markdown_preserves_note():
    t=P.table('Title',['a'],[['NA']],'Undefined is not zero','source')
    b=P.md_tables({'T':t});assert b'Undefined is not zero' in b and b'| NA |' in b


@pytest.mark.parametrize('v,expected',[(0,100),(.25,150),(.5,200),(1,300)])
def test_coord(v,expected):assert P.coord(v,0,1,100,200)==expected


@pytest.mark.parametrize('v,lo,hi',[(-.01,0,1),(1.01,0,1),(0,0,0),(1,2,0)])
def test_coord_rejects(v,lo,hi):
    with pytest.raises(ValueError,match='outside axis'):P.coord(v,lo,hi,0,100)


def test_svg_xml_escaping():
    b=P.svg('A < B & C','Description & details',[P.txt(5,5,'a < b')]);r=ET.fromstring(b)
    assert r[0].text=='A < B & C' and r[1].text=='Description & details'
    assert b'http://' in b and b'href=' not in b and b'<script' not in b


def test_forest_deterministic():
    rows=[{'comparator':'A','role':'PRIMARY','estimate':.05,'interval_95_marginal':[-.01,.08]},{'comparator':'B','role':'SENSITIVITY','estimate':.03,'interval_95_marginal':[.01,.05]}]
    args=(rows,'Title','Description',-.1,.1,[-.1,0,.1],'Difference',2)
    b=P.forest(*args);assert b==P.forest(*args);ET.fromstring(b);assert b'Primary' in b and b'Sensitivity' in b


def test_holm_figure_only_available():
    b=P.holm_figure({'holm':{'public':{'H1':{'adjusted_p':1.0},'H5':{'adjusted_p':.0015}}}})
    r=ET.fromstring(b);ns={'s':'http://www.w3.org/2000/svg'};assert len(r.findall('.//s:circle',ns))==2 and b'0.0015' in b and b'unavailable' in b


def test_claims_restrictions():
    cs=P.claims({}); assert len(cs)==12 and len({x['id'] for x in cs})==12
    assert all(x['restriction'] and x['source_pointer'] for x in cs)
    assert 'Not implemented' in cs[-1]['restriction'] and 'no confirmatory' in cs[9]['restriction'].lower()


def test_mapping():
    x=P.mapping();assert x['chapter_11_strict_maximum']==16 and x['chapter_budgets']['maximum']==45
    assert next(y for y in x['sections'] if y['section']=='13.4')['pages']==6
    assert sum(x['chapter_budgets'][str(i)] for i in range(11,15))==41


def test_caption_coverage():
    assert set(P.CAPTIONS)=={f'F11.{i}' for i in range(1,7)}
    assert 'not empirical p=1' in P.CAPTIONS['F11.6'][1]


def fixture(tmp_path):
    a=tmp_path/'a';b=tmp_path/'b';a.mkdir();b.mkdir()
    for root in (a,b):
        (root/'figures').mkdir();(root/'figures'/'f.svg').write_bytes(b'<svg/>');(root/P.MANIFEST).write_bytes(b'{}\n')
    return a,b,P.sha(b'{}\n')


def test_replay_exact(tmp_path):P.compare(*fixture(tmp_path))


def test_replay_wrong_manifest(tmp_path):
    a,b,_=fixture(tmp_path)
    with pytest.raises(ValueError,match='manifest mismatch'):P.compare(a,b,'0'*64)


def test_replay_modified_file(tmp_path):
    a,b,h=fixture(tmp_path);(b/'figures'/'f.svg').write_bytes(b'<svg></svg>')
    with pytest.raises(ValueError,match='replay mismatch'):P.compare(a,b,h)


@pytest.mark.parametrize('action',['extra','missing'])
def test_replay_inventory(tmp_path,action):
    a,b,h=fixture(tmp_path)
    if action=='extra':(a/'extra').write_bytes(b'x')
    else:(a/'figures'/'f.svg').unlink()
    with pytest.raises(ValueError,match='inventory mismatch'):P.compare(a,b,h)


def test_wrong_parent_count():
    with pytest.raises(ValueError,match='Seven archives'):P.load([])


def test_engine_pin(monkeypatch):
    s=P.schema();s['synthesis_engine_sha256']='0'*64;monkeypatch.setattr(P,'schema',lambda:s)
    with pytest.raises(ValueError,match='Frozen synthesis engine changed'):P.load(['unused']*7)
