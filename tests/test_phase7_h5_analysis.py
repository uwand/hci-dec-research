"""Step 7.6 numerical and provenance controls."""
import io,json,sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phase7_h5_analysis as h
from hci_dec.experiment import enriched_documents, final_lock

def row(y=1,p=.8):
    return {'label':y,'methods':{m:{'score':0.,'probability':p if m!='STATIC' else .5,'alert':False} for m in h.METHODS}}

def test_schema_seed():
    h.schema(); assert h.seed()==enriched_documents.seed(h.SEED,'H5')

@pytest.mark.parametrize('g',h.PATTERNS)
@pytest.mark.parametrize('batch',[1,2,3,6])
def test_eligibility(g,batch):
    assert h.eligible({'pattern':g,'batch':batch,'role':h.ROLE})==(g!='NO_DRIFT' and batch>=3)

@pytest.mark.parametrize('role',['CALIBRATION_FEEDBACK','GUARD_FEEDBACK'])
def test_roles(role): assert not h.eligible({'pattern':'ABRUPT','batch':4,'role':role})

def test_brier_pair():
    bs=h.losses([row(1,.8),row(0,.1)]); assert bs['STATIC']==.25; assert bs[h.PRIMARY]==pytest.approx(.025); assert h.gains(bs)[h.PRIMARY]==pytest.approx(.225)

def test_one_class_valid(): assert h.losses([row(0,.1)])[h.PRIMARY]==pytest.approx(.01)

def test_empty_rejected():
    with pytest.raises(ValueError): h.losses([])

@pytest.mark.parametrize('p',[-.1,1.1,float('nan'),float('inf')])
def test_invalid_probability(p):
    with pytest.raises(ValueError): h.losses([row(1,p)])

def test_unpaired_rejected():
    r=row(); del r['methods'][h.PRIMARY]
    with pytest.raises(ValueError): h.losses([r])

def test_bad_label():
    with pytest.raises(ValueError): h.losses([row(True)])

def test_comparison_sink():
    s=h.CompareSink({'x':[{'a':1}]}); s.emit('x',{'a':1}); s.finish(); assert s.counts['x']==1

def test_comparison_mismatch():
    s=h.CompareSink({'x':[{'a':1}]})
    with pytest.raises(ValueError): s.emit('x',{'a':2})

def test_comparison_missing():
    s=h.CompareSink({'x':[{'a':1}]})
    with pytest.raises(ValueError): s.finish()

def test_bootstrap_stream(monkeypatch):
    monkeypatch.setattr(h,'B',13)
    groups={g:[{'gains_vs_static':{m:float(i+j+k) for k,m in enumerate(h.COMPARATORS)}} for i in range(20)] for j,g in enumerate(h.STRATA)}
    f=io.BytesIO(); draws=h.bootstrap(groups,f); rng=np.random.Generator(np.random.PCG64(h.seed()))
    for j,r in enumerate(map(json.loads,f.getvalue().splitlines())):
        ids={g:rng.integers(0,20,size=20).tolist() for g in h.STRATA}
        assert r['sample_indices_sha256']=={g:h.sha(h.canonical(v)) for g,v in ids.items()}
        for m in h.COMPARATORS:
            val=sum(sum(groups[g][i]['gains_vs_static'][m] for i in ids[g])/20 for g in h.STRATA)/3
            assert draws[m][j]==pytest.approx(val)

@pytest.mark.parametrize('u',[0,99,100])
def test_inference_contract(u):
    ds=[None]*u+[i/9999 for i in range(9999-u)]; r=h.h1.infer(.3,ds)
    assert r['approximate_centered_p']==final_lock.centered_bootstrap_p(.3,ds)
    assert (r['interval_95_conditional_defined_draws'] is not None)==(u<=99)

def test_degenerate(): assert h.h1.infer(.2,[.2]*9999)['approximate_centered_p'] is None

def test_secondary_no_p(): assert h.h1.infer(.1,[.1,.2],False)['approximate_centered_p'] is None

def test_replay(tmp_path):
    a=tmp_path/'a'; b=tmp_path/'b'; a.mkdir(); b.mkdir()
    for n in h.FILES|{'h5-manifest.json'}:
        for p in (a,b): (p/n).write_bytes(b'{}\n')
    digest=h.sha(b'{}\n'); h.compare(a,b,digest)
    (b/'h5-report.json').write_bytes(b'changed')
    with pytest.raises(ValueError): h.compare(a,b,digest)


def test_square_uses_binary64_multiplication():
    # libm pow can differ from the correctly rounded product.
    from fractions import Fraction
    for p,y in [(0.1,0),(0.8,1),(0.31500001017570933,0),(0.7,1)]:
        d=p-y
        assert h.squared_error(p,y)==float(Fraction.from_float(d)**2)

@pytest.mark.parametrize('values',[[1e16,1.,-1e16],[1.,2.**-53,2.**-54],[-1.,-2.**-53,-2.**-54],[2.**-1074,2.**-1074],[0.,-0.]])
def test_exact_sum_binary64(values):
    from fractions import Fraction
    expected=float(sum(map(Fraction.from_float,values)))
    assert h.exact_sum(values)==expected
    assert h.exact_sum(list(reversed(values)))==expected
    assert h.mean(values)==expected/len(values)

@pytest.mark.parametrize('bad',[float('inf'),float('-inf'),float('nan')])
def test_nonfinite_sum(bad):
    with pytest.raises(ValueError): h.exact_sum([bad])
