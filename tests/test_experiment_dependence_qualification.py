from pathlib import Path
from itertools import product
from fractions import Fraction
import pytest
from hci_dec.experiment import dependence_models as d, dependence_qualification as q, consensus_models as m
from hci_dec.experiment.artifacts import canonical_bytes,digest

CFG=Path(__file__).resolve().parents[1]/'configs/step5_2_consensus_qualification.json'

@pytest.mark.parametrize('family',d.FAMILIES)
@pytest.mark.parametrize('point',m.GRID)
def test_exact_latent_enumeration(family,point):
    groups=((((0,1),),((1,0),)),(((0,2),),))
    vectors=((1,0),(2,0))
    p=m.distribution(d.polynomial(family,2,2,groups,*point),2,2,vectors)
    oracle=d.rational_oracle(family,2,2,groups,*point,vectors)
    for actual,expected in zip(p,oracle): assert actual==pytest.approx([float(x) for x in expected],abs=1e-12,rel=0)
    assert sum(p[0])==pytest.approx(1); assert sum(p[2])==pytest.approx(1)

@pytest.mark.parametrize('family',d.FAMILIES)
def test_normalization_including_geometric_tail(family):
    # Sum over two observed one-field reports. Truncation tail bounded by
    # 2*(1-p)^51, for n=1, p=1/3. Includes inconsistent/infeasible counts.
    for y in [(0,),(1,)]:
        mass=sum(m.at(d.polynomial(family,1,1,((((0,a),),((0,b),)),),.7,.2),y) for a,b in product(range(51),repeat=2))
        assert mass==pytest.approx(1,abs=3e-9,rel=0)

@pytest.mark.parametrize('family',d.FAMILIES)
def test_empty_masks(family):
    assert d.polynomial(family,3,2,(((),()),),.7,.2)=={():1.}

@pytest.mark.parametrize('family',d.FAMILIES)
def test_outside_only_and_exhausted(family):
    poly=d.polynomial(family,1,1,((((0,0),),),),.7,.2)
    assert m.distribution(poly,1,1,())[2]==[1.]
    assert m.distribution(poly,1,1,((0,),(1,)))[2][-1]==0

@pytest.mark.parametrize('size,count',[(0,1),(1,1),(2,2),(3,5),(4,15)])
def test_coarsenings(size,count):
    groups=tuple((str(i)+'a',str(i)+'b') for i in range(size))
    result=d.coarsenings(groups); assert len(result)==count
    for partition in result:
        assert sorted(r for g in partition for r in g)==sorted(r for g in groups for r in g)
        assert all(any(set(g)<=set(h) for h in partition) for g in groups)

def test_coarsening_budget():
    with pytest.raises(ValueError,match='budget'): d.coarsenings(tuple((str(i),) for i in range(5)))

def test_oracle_audit():
    assert d.oracle_audit()['cases']==162

def test_shared_is_distinct_but_not_duplicate_invariant():
    a=((((0,1),),((0,1),)),); b=((((0,1),),),)
    pa=m.distribution(d.polynomial('SHARED_CONTAMINATION',2,1,a,.7,.2),2,1,((1,),))[2]
    pb=m.distribution(d.polynomial('REFERENCE',2,1,a,.7,.2),2,1,((1,),))[2]
    pc=m.distribution(d.polynomial('SHARED_CONTAMINATION',2,1,b,.7,.2),2,1,((1,),))[2]
    assert pa!=pb and pa!=pc

@pytest.fixture(scope='module')
def plan(tmp_path_factory):
    path=tmp_path_factory.mktemp('consensus52')/'plan'; v=q.plan(CFG,path); return path,v['plan_sha256']

def test_plan_roles(plan):
    a=q.route(CFG,*plan,'TRAIN'); b=q.route(CFG,*plan,'QUALIFICATION')
    assert a[2]=='TRAIN' and b[2]=='DEVELOPMENT'; assert a[1]!=b[1]
    assert a[3]['world_counts']['TRAIN']==18 and b[3]['world_counts']['DEVELOPMENT']==36
    assert not set(x['seed'] for x in a[3]['allocation']) & set(x['seed'] for x in b[3]['allocation'])

@pytest.mark.parametrize('role',['EVALUATION','ROBUSTNESS','PRECISION_PILOT','DEVELOPMENT','CALIBRATION'])
def test_role_lock(plan,role,tmp_path):
    with pytest.raises(ValueError,match='role locked'): q.prepare(CFG,*plan,role,tmp_path/'forbidden')
    assert not (tmp_path/'forbidden').exists()

def test_plan_digest(plan):
    with pytest.raises(ValueError,match='digest mismatch'): q.route(CFG,plan[0],'0'*64,'TRAIN')

def test_early_release_before_access():
    with pytest.raises(ValueError,match='frozen tick'): q.score(None,None,None,None,None,None,None,None,None,1000)

def test_artifact_digest_and_contract(tmp_path):
    v=q.envelope('fit','1'*64,{}); path=tmp_path/'fit'; path.mkdir(); (path/'fit.json').write_bytes(canonical_bytes(v))
    assert q.read_artifact(path,'fit',digest(v),'1'*64)==v
    with pytest.raises(ValueError,match='digest mismatch'): q.read_artifact(path,'fit','0'*64,'1'*64)
    v['scientific_qualification']=True; (path/'fit.json').write_bytes(canonical_bytes(v))
    with pytest.raises(ValueError,match='contract'): q.read_artifact(path,'fit',digest(v),'1'*64)
