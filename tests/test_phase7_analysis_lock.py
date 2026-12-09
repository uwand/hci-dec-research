"""Synthetic fixtures only; no metric calculation, fitting or world generation."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phase7_analysis_lock as a


def zipwrite(path, entries):
    with ZipFile(path,'w') as z:
        for name,obj in entries.items():
            # Preserve deliberately malformed raw names on every host.
            info=ZipInfo(name)
            info.filename=name
            z.writestr(info,obj if isinstance(obj,bytes) else a.canonical(obj))
    return a.sha(path.read_bytes())


def test_contract_real():
    c=a.contract(); assert c['historical_flags']==a.FLAGS and c['analysis_seed']==20261208110002
    assert c['implementation_requirements']['H4_veto_observed_technical_status']=='NO_TEST_NO_INTERVAL_WITH_VETO'
    assert c['implementation_requirements']['rng_stream_policy']['primary_keys']==['H1','H5']
    assert c['implementation_requirements']['primary_only'] and c['implementation_requirements']['replay_for_integrity_only']


def test_contract_tamper(tmp_path,monkeypatch):
    p=tmp_path/'contract.json'; p.write_text('{}'); monkeypatch.setattr(a,'CONTRACT',p)
    with pytest.raises(ValueError,match='contract digest'): a.contract()


@pytest.mark.parametrize('raw',[b'{"a":1,"a":2}',b'{"a":NaN}',b'{"a":1e999}'])
def test_strict_json(raw):
    with pytest.raises(ValueError): a.parse(raw)


@pytest.mark.parametrize('name',['../x','/x','C:/x','a/../b','a//b','a\\b','a\x00b'])
def test_unsafe_member(tmp_path,name):
    p=tmp_path/'x.zip'; zipwrite(p,{name:b'x'})
    with ZipFile(p) as z:
        info=z.infolist()[0]
        assert info.orig_filename==name
        # Exercise the normalized view even when running on POSIX.
        info.filename=name.split('\x00',1)[0].replace('\\','/')
        with pytest.raises(ValueError,match='Unsafe archive path'): a.members(z,1)


def test_case_alias(tmp_path):
    p=tmp_path/'x.zip'; zipwrite(p,{'A.json':{},'a.json':{}})
    with ZipFile(p) as z:
        with pytest.raises(ValueError,match='Duplicate'): a.members(z,2)


def test_windows_directory_records(tmp_path):
    p=tmp_path/'x.zip'; zipwrite(p,{'a/':b'','a\\b.json':{'ok':1}})
    with ZipFile(p) as z:
        assert z.infolist()[1].orig_filename=='a\\b.json'
        m=a.members(z,2,True,True); assert set(m)=={'a/b.json'}; assert a.read(z,m,'a/b.json')=={'ok':1}


def test_pin_rejects_change(tmp_path):
    p=tmp_path/'x.zip'; h=zipwrite(p,{'a.json':{}})
    with a.pinned_zip(p,h) as z: assert z.namelist()==['a.json']
    with p.open('ab') as f: f.write(b'x')
    with pytest.raises(ValueError,match='SHA-256 mismatch'):
        with a.pinned_zip(p,h): pytest.fail('modified archive accepted')


def test_inventory_detects_different_bytes(tmp_path):
    p=tmp_path/'x.zip'; zipwrite(p,{'primary/data/a':b'abc','replay/data/a':b'abd'})
    with ZipFile(p) as z:
        m=a.members(z,2); x=a.inventory(z,m,'primary/data/'); y=a.inventory(z,m,'replay/data/')
    assert x['a']['bytes']==y['a']['bytes'] and x!=y


def test_flags():
    a.flags({'scope':a.SCOPE,**a.FLAGS})
    for k in a.FLAGS:
        with pytest.raises(ValueError,match='flags'): a.flags({'scope':a.SCOPE,**a.FLAGS,k:True})


def test_lock_exclusive_and_overlap(tmp_path,monkeypatch):
    monkeypatch.setattr(a,'ROOT',tmp_path); source=tmp_path/'evidence'; source.mkdir(); out=tmp_path/'outputs/lock.json'
    a.write_lock(out,{'ok':1},[source]); assert out.read_bytes()==a.canonical({'ok':1})
    with pytest.raises(ValueError,match='fresh'): a.write_lock(out,{'ok':2},[source])
    with pytest.raises(ValueError,match='overlaps'): a.write_lock(source/'lock.json',{},[source])
    with pytest.raises(ValueError,match='under repository'): a.write_lock(tmp_path/'outside.json',{},[source])


def historical_fixture(tmp_path,monkeypatch):
    monkeypatch.setattr(a,'ROOT',tmp_path); root=tmp_path/'evidence'; root.mkdir(); (tmp_path/'configs').mkdir()
    c=a.contract(); am={'analysis':c['frozen_analysis_verbatim']}; proto={k:am['analysis'][k] for k in ('H1','H4','H5')}; proto['analysis']=am['analysis']['contract']
    objs={'step5-6-audit.zip':('run/report.json',{'analysis':{'H2':{},'H3':{},'decisions':{'S3':{'RICH:1000':{'B1':{},'OPERATIONAL':{}}},'S4':{'SPARSE:1000':{'B1':{},'OPERATIONAL':{}}}}}}),'step5-3b-audit.zip':('report/report.json',{})}
    hist={}; entries={}
    for name,(member,obj) in objs.items():
        hist[name]={'members':1,'sha256':zipwrite(root/name,{member:obj})}; entries[name]={**hist[name],'report_sha256':a.sha(a.canonical(obj))}
    c['historical_evidence']=hist; policy={'evidence':hist,'frozen_source':{}}; cfg=tmp_path/'configs/step5_7_final_lock.json'; cfg.write_bytes(a.canonical(policy))
    rep={'decision':'NO_GO_PENDING_INDEPENDENT_REDUCED_SCOPE_AUTHORIZATION',**a.FLAGS,'gates':{k:{'status':v} for k,v in a.GATES.items()},'lock_producer':{'configs/step5_7_final_lock.json':a.text_sha(cfg)},'evidence':entries}
    parent=tmp_path/'parent.zip'; ph=zipwrite(parent,{'run/protocol.json':proto,'run/report.json':rep,'x':b'','y':b'','z':b''})
    c['source_pins'].update(step5_7_archive_sha256=ph,step5_7_protocol_sha256=a.sha(a.canonical(proto)),step5_7_report_sha256=a.sha(a.canonical(rep)))
    return c,am,parent,root


def test_historical_binding_and_source_selection(tmp_path,monkeypatch):
    c,am,parent,root=historical_fixture(tmp_path,monkeypatch); result=a.history(c,am,parent,root)
    assert result['historical_archive_count']==2 and set(result['selected_H2_H3_reports'])==set(c['historical_evidence'])
    assert result['selected_H2_H3_reports']['step5-6-audit.zip']['member']=='run/report.json'


def test_history_rejects_extra_frozen_source(tmp_path,monkeypatch):
    c,am,parent,root=historical_fixture(tmp_path,monkeypatch); (tmp_path/'configs/extra.json').write_text('{}')
    with pytest.raises(ValueError,match='Frozen source inventory'): a.history(c,am,parent,root)


def test_history_rejects_missing_archive(tmp_path,monkeypatch):
    c,am,parent,root=historical_fixture(tmp_path,monkeypatch); (root/'step5-6-audit.zip').unlink()
    with pytest.raises(ValueError,match='missing file'): a.history(c,am,parent,root)


def test_build_partial_not_lock(monkeypatch):
    monkeypatch.setattr(a,'core',lambda *args: ({},{'checked':True}))
    result=a.build('a','b','c'); assert result['status']=='CORE_CHECK_PASS_HISTORY_NOT_CHECKED' and result['history'] is None
    assert result['analysis_metrics_computed']==result['worlds_generated']==result['model_fits']==0 and result['scientific_inference_performed'] is False


def test_verify_refuses_changed_lock(tmp_path,monkeypatch):
    obj={'result':'PASS'}; p=tmp_path/'lock.json'; p.write_bytes(a.canonical(obj)); h=a.sha(p.read_bytes())
    monkeypatch.setattr(a,'build',lambda *args:{'result':'DIFFERENT'})
    monkeypatch.setattr(sys,'argv',['tool','verify','--diagnostic-audit','a','--pipeline-audit','b','--campaign-audit','c','--parent-audit','d','--evidence-dir','e','--out',str(p),'--expected-lock-sha256',h])
    with pytest.raises(ValueError,match='lock replay mismatch'): a.main()
