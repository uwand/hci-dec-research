"""Step 4.7 independent audit contracts, not tests of favorable hypotheses."""
from copy import deepcopy
from math import nextafter, inf
from pathlib import Path
from zipfile import ZipFile, ZipInfo
import stat
import pytest
from hci_dec.experiment import readiness as r, protocol as p, evaluation_public as ep
from hci_dec.experiment.artifacts import canonical_bytes, digest, sha


def sign(row):
    c=row['certificate']; c.pop('certificate_sha256',None)
    c['consensus_sha256']=digest(c['consensus']); c['certificate_sha256']=digest(c)
    return row


def row(prob=.4):
    return sign({'world_id':'w','station_id':'s','contest_id':'c','cutoff_minute':1000,
        'snapshot_sha256':'1'*64,'decisions':{'HCI-DEC':{'status':'ABSTAIN','vector':None,'failure':None}},
        'reports':[{'raw_score':.4}], 'certificate':{'consensus':{'conditional_models':[{'likelihood':{'H-0001':.4,'OUTSIDE':.6},'posterior':{'H-0001':prob,'OUTSIDE':1-prob}}], 'vector_authenticity_probabilities':{'H-0001':{'lower':prob,'upper':.8}},'hypotheses':[{'posterior_bound':{'lower':prob,'upper':.8}}], 'decision':{'status':'ABSTAIN'}, 'decision_rule':{'minimum_lower_probability':.7}}}})


def test_exact():
    a=row(); x=r.compare_predictions([a],[deepcopy(a)]); assert x['exact_snapshot_count']==1 and x['different_numeric_leaves']==0 and x['decisions_exact']


@pytest.mark.parametrize('leaf',['posterior','likelihood','bounds','hypothesis'])
def test_small_allowed_numeric(leaf):
    a=row(); b=deepcopy(a); c=b['certificate']['consensus']
    if leaf in ('posterior','likelihood'): d=c['conditional_models'][0][leaf]; key='H-0001'
    elif leaf=='bounds': d=c['vector_authenticity_probabilities']['H-0001']; key='lower'
    else: d=c['hypotheses'][0]['posterior_bound']; key='upper'
    d[key]=nextafter(d[key],inf); sign(b); x=r.compare_predictions([a],[b]); assert x['comparison_status']=='ENGINEERING_NUMERIC_EQUIVALENCE' and x['different_numeric_leaves']==1 and x['different_snapshot_count']==1


@pytest.mark.parametrize('kind',['large','rank','threshold','zero','one','signed_zero','decision','raw_score','policy','integer_type','new_key'])
def test_non_equivalence(kind):
    a=row(.5 if kind=='rank' else .4); b=deepcopy(a); c=b['certificate']['consensus']; d=c['conditional_models'][0]['posterior']
    if kind=='large': d['H-0001']+=1e-8
    elif kind=='rank': d['H-0001']=nextafter(.5,inf)
    elif kind=='threshold':
        a=row(.7); b=deepcopy(a); b['certificate']['consensus']['vector_authenticity_probabilities']['H-0001']['lower']=nextafter(.7,0.)
    elif kind in ('zero','one','signed_zero'):
        v=0.0 if kind!='one' else 1.0; a['certificate']['consensus']['conditional_models'][0]['likelihood']['H-0001']=v; sign(a)
        b=deepcopy(a); b['certificate']['consensus']['conditional_models'][0]['likelihood']['H-0001']=-0.0 if kind=='signed_zero' else nextafter(v,1-v)
    elif kind=='decision': b['decisions']['HCI-DEC']['status']='VALIDATED'
    elif kind=='raw_score': b['reports'][0]['raw_score']=nextafter(.4,inf)
    elif kind=='policy': c['decision_rule']['minimum_lower_probability']=nextafter(.7,inf)
    elif kind=='integer_type': b['cutoff_minute']=1000.0
    else: c['unexpected']=True
    sign(b); x=r.compare_predictions([a],[b]); assert x['comparison_status']=='NOT_EQUIVALENT' and x['rejected_difference_count']>=1 and x['different_snapshot_count']==1


@pytest.mark.parametrize('kind',['inner','outer','tampered'])
def test_certificates_not_blindly_ignored(kind):
    a=row(); b=deepcopy(a)
    if kind=='inner': b['certificate']['consensus_sha256']='0'*64
    elif kind=='outer': b['certificate']['certificate_sha256']='0'*64
    else: b['certificate']['consensus']['conditional_models'][0]['posterior']['H-0001']=.4000000000000001
    with pytest.raises(ValueError,match='digest mismatch'): r.compare_predictions([a],[b])


@pytest.mark.parametrize('kind',['empty','different_size','identity','duplicate'])
def test_population_mismatch(kind):
    a=row(); b=deepcopy(a)
    if kind=='empty': left=right=[]
    elif kind=='different_size': left=[a];right=[]
    elif kind=='identity': b['station_id']='other';left=[a];right=[b]
    else: left=right=[a,a]
    with pytest.raises(ValueError,match='mismatch'): r.compare_predictions(left,right)


def test_archive_accepts_windows_separator_and_bom(tmp_path):
    f=tmp_path/'audit.zip'; obj={'a':1}
    with ZipFile(f,'w') as z: z.writestr('fixed\\summary.json',b'\xef\xbb\xbf{\r\n "a":1\r\n}\r\n')
    assert r.read_archive(f,{'fixed/summary.json':digest(obj)})=={'fixed/summary.json':obj}


@pytest.mark.parametrize('kind',['missing','extra','tampered','duplicate','traversal','absolute','symlink','alias','drive','oversize'])
def test_archive_guards(kind,tmp_path,monkeypatch):
    f=tmp_path/'audit.zip'; obj={'a':1}; expected={'a/b.json':digest(obj)}
    with ZipFile(f,'w') as z:
        if kind!='missing': z.writestr('a/b.json',canonical_bytes({'a':2} if kind=='tampered' else obj))
        if kind=='extra': z.writestr('extra.json','{}')
        if kind=='duplicate': z.writestr('a\\b.json',canonical_bytes(obj))
        if kind=='traversal': z.writestr('../a.json','{}')
        if kind=='absolute': z.writestr('/a.json','{}')
        if kind=='drive': z.writestr('C:/a.json','{}')
        if kind=='alias': z.writestr('a/./b.json','{}')
        if kind=='symlink':
            i=ZipInfo('sym.json');i.create_system=3;i.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(i,'a/b.json')
    if kind=='oversize': monkeypatch.setattr(r,'MAX_ARCHIVE_BYTES',1)
    with pytest.raises(ValueError): r.read_archive(f,expected)


@pytest.mark.parametrize('values,status',[([.1,.2],'INSUFFICIENT_OR_INCOMPLETE_INDEPENDENT_PILOT'),([.1]*20,'ZERO_PILOT_VARIANCE_REQUIRES_REVIEW'),([.1,None]*20,'INSUFFICIENT_OR_INCOMPLETE_INDEPENDENT_PILOT'),([-.2,.2]*10,'PROVISIONAL_NORMAL_APPROXIMATION_ONLY')])
def test_precision_plan(values,status):
    x=r.precision_plan({'S1':values},.05); assert x['status']==status and not x['qualified']
    if status.startswith('PROVISIONAL'): assert x['balanced_worlds_per_stratum']>=20
    else: assert x['balanced_worlds_per_stratum'] is None


@pytest.mark.parametrize('target',[0,-.1,1,True,float('inf'),float('nan')])
def test_bad_precision_target(target):
    with pytest.raises(ValueError): r.precision_plan({'S1':[0,1]},target)


def test_balanced_replication_formula():
    x=r.precision_plan({'A':[-.2,.2]*10,'B':[-.2,.2]*10},.05)
    assert x['balanced_worlds_per_stratum']==33


def test_registry_is_pinned(tmp_path):
    path=Path(__file__).resolve().parents[1]/'configs/step4_7_evidence_registry.json'
    reg=r.read_registry(path); assert sum(len(x) for x in reg['archives'].values())==55
    reg['design_sha256']='0'*64; bad=tmp_path/'registry.json';bad.write_bytes(canonical_bytes(reg))
    with pytest.raises(ValueError,match='registry digest'): r.read_registry(bad)


def test_reference_digest(tmp_path):
    f=tmp_path/'f.json';f.write_bytes(canonical_bytes({'a':1})); pins={'f.json':sha(f.read_bytes())}; assert r.reference_files(tmp_path,pins)=={'f.json':{'a':1}}
    f.write_bytes(canonical_bytes({'a':2}))
    with pytest.raises(ValueError,match='reference digest'): r.reference_files(tmp_path,pins)


@pytest.mark.parametrize('partition',['EVALUATION','ROBUSTNESS'])
def test_heldout_still_locked(partition,tmp_path):
    out=tmp_path/'forbidden'
    with pytest.raises(ValueError,match='Held-out generation'): p.generate_partition('missing','x',partition,out)
    assert not out.exists()
    with pytest.raises(ValueError,match='Held-out evaluation'): ep.engineering_design('missing','x',partition)


def test_bundle_replay_and_tamper(tmp_path,monkeypatch):
    report={'decision':'NO_GO','blocked_gate_count':12,'endpoints':{},'numerical_comparison':{}}
    monkeypatch.setattr(r,'compute',lambda *a:deepcopy(report)); monkeypatch.setattr(ep,'producer',lambda:{'a':'x'})
    args=tuple(tmp_path/f'input-{i}' for i in range(5)); out=tmp_path/'out'
    result=r.build(*args,out=out); assert result['decision']=='NO_GO' and not result['held_out_evaluation_allowed']
    assert r.verify(*args,run=out,expected=result['manifest_sha256'])['verification_status']=='READINESS_EVIDENCE_REPLAY_MATCH'
    with pytest.raises(ValueError,match='manifest digest'): r.verify(*args,run=out,expected='0'*64)
    # Even a consistently rehashed report cannot turn a replay into authorization.
    from hci_dec.experiment.artifacts import parse
    m=parse((out/'manifest.json').read_bytes()); rr=report|{'decision':'GO'}
    (out/'report.json').write_bytes(canonical_bytes(rr));m['report_sha256']=digest(rr);m['decision']='GO';(out/'manifest.json').write_bytes(canonical_bytes(m))
    with pytest.raises(ValueError,match='replay mismatch'): r.verify(*args,run=out,expected=digest(m))
