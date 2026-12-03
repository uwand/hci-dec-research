"""Step 4.4 likelihood normalization, outside integration and role guards."""
from itertools import product
from math import fsum
from copy import deepcopy
from pathlib import Path
import json
import shutil

import pytest

from hci_dec.experiment import consensus_models as m, consensus_training as t, protocol as p
from hci_dec.experiment.artifacts import canonical_bytes, digest
from hci_dec.hybrid.explanation import verify_explanation
from test_hybrid_risk import context, report, ev, origin
from test_experiment_supervised_data import design, bundles


def space(n,k):
    return [v for v in product(range(n+1),repeat=k) if sum(v)<=n]


@pytest.mark.parametrize('n,k',[(0,1),(1,1),(2,2),(4,3),(5,2)])
def test_simplex_count(n,k):
    vectors=space(n,k)
    assert m.feasible_count(n,k)==len(vectors)
    for v in vectors:
        for c in ((),((0,v[0]),),tuple(enumerate(v))):
            assert m.feasible_count(n,k,c)==sum(m.matches(c,y) for y in vectors)


def direct(n,k,groups,q,e,y):
    all_v=space(n,k); p0=1/(n+2)
    result=1.
    for group in groups:
        def g(z):
            r=1.
            for fields in group:
                noise=p0**len(fields)*(1-p0)**sum(v for _,v in fields)
                r*=e*noise+(1-e)*m.matches(fields,z)
            return r
        result*=q*g(y)+(1-q)*fsum(g(z) for z in all_v)/len(all_v)
    return result


@pytest.mark.parametrize('q,e',m.GRID)
@pytest.mark.parametrize('groups',[((((0,1),),((1,1),)),(((0,2),),)), ((((0,1),(1,2)),((0,2),)),), (((),),), ((((0,5),),),)])
def test_joint_and_outside_match_enumeration(q,e,groups):
    n,k=3,2; vectors=space(n,k)
    poly=m.polynomial(n,k,groups,q,e)
    direct_mass=[direct(n,k,groups,q,e,y) for y in vectors]
    assert [m.at(poly,y) for y in vectors]==pytest.approx(direct_mass,rel=1e-12,abs=1e-16)
    chosen=vectors[1:3]
    prior,likelihood,post=m.distribution(poly,n,k,chosen)
    outside=[l for v,l in zip(vectors,direct_mass) if v not in chosen]
    assert likelihood[-1]==pytest.approx(fsum(outside)/len(outside),rel=1e-12)
    assert post[-1]==pytest.approx(fsum(outside)/fsum(direct_mass),rel=1e-12)
    assert sum(prior)==pytest.approx(1.) and sum(post)==pytest.approx(1.)


def test_full_and_empty_hypothesis_spaces():
    n,k=2,2; poly=m.polynomial(n,k,(),.7,.05)
    assert m.distribution(poly,n,k,[])[2]==[1.]
    assert m.distribution(poly,n,k,space(n,k))[2][-1]==0


def test_projection_empty_mask_neutral():
    assert m.polynomial(10,2,(((),),),.7,.05)=={():1.}


def test_infeasible_claim_has_positive_noise_likelihood():
    poly=m.polynomial(2,2,((((0,8),(1,8)),),),.7,.05)
    assert all(m.at(poly,y)>0 for y in space(2,2))


def test_group_copy_dependence_changes_joint():
    fields=((0,1),(1,1)); a=m.polynomial(3,2,((fields,fields),),.7,.05); b=m.polynomial(3,2,((fields,),(fields,)),.7,.05)
    assert m.at(a,(1,1))!=m.at(b,(1,1))


def test_family_and_certificate():
    c=context(report('r1',evidence=['e1']),report('r2',evidence=['e2']),evidence=[ev('e1','r1',q=1),ev('e2','r2',q=1)])
    prep=m.prepare(c); f=m.conditional_family(c,prep)
    assert len(f.models)==18
    assert any(g.origin_groups==(('r1','r2'),) for g in f.models)
    out=m.predict_context(c,[.7,.05]); assert not out['scientific_qualification']
    assert out['explanation_certificate']['consensus']['decision_status']!='VALIDATED'
    verify_explanation(prep[0],out['explanation_certificate'],family=f)
    assert all(sum(x.values())==pytest.approx(1) for x in out['central_posteriors'].values())


def test_disclosed_group_not_split():
    c=context(report('r1'),report('r2'),origins=[origin('r1','r2')]); f=m.conditional_family(c)
    assert len(f.models)==9 and all(x.origin_groups==(('r1','r2'),) for x in f.models)


def test_outside_only_preserves_old_decision():
    c=context(); x=m.predict_context(c,[.7,.05]); assert x['family_size']==0
    assert x['central_posteriors']=={'DISCLOSED':{'OUTSIDE':1.}}
    assert x['explanation_certificate']['consensus']['acceptance_set'] is None


@pytest.mark.parametrize('n,k,groups',[(1000001,2,()),(10,9,()),(10,2,tuple(((),) for _ in range(33)))])
def test_limits(n,k,groups):
    with pytest.raises(ValueError,match='budget'): m.polynomial(n,k,groups,.7,.05)


def test_bad_grid_and_hypotheses():
    with pytest.raises(ValueError): m.polynomial(1,2,(),.2,.1)
    with pytest.raises(ValueError): m.distribution({():1.},1,2,[(2,0)])


@pytest.fixture(scope='module')
def fitted(bundles):
    lock,h,_,run,ph,*_=bundles['TRAIN']; root=lock.parent/'consensus-fit'
    result=t.fit(lock,h,run,ph,1001,root)
    return lock,h,root,result['artifact_sha256'],run,ph


def test_fit_replay(fitted):
    lock,h,model,mh,run,ph=fitted
    assert t.verify_fit(lock,h,run,ph,1001,model,mh)['verification_status']=='CONSENSUS_LIKELIHOOD_FIT_REPLAY_MATCH'


def test_no_hidden_store_needed_for_public_prediction(fitted,tmp_path):
    lock,h,model,mh,run,ph=fitted
    public=tmp_path/'public-only'; shutil.copytree(run,public,ignore=shutil.ignore_patterns('restricted','run_manifest.json','plan_manifest.json','scenario.yaml'))
    a=next(x for x in p.load_frozen(lock,h)['allocation'] if x['partition']=='TRAIN')
    x=t.predict(lock,h,'TRAIN',public,a['world_id'],'ST-0001',model,mh,1001)
    y=t.predict(lock,h,'TRAIN',run,a['world_id'],'ST-0001',model,mh,1001)
    assert x==y


def test_development_diagnostics(fitted,bundles):
    lock,h,model,mh,_,_=fitted; _,_,_,run,ph,*_=bundles['DEVELOPMENT']
    x=t.diagnostics(lock,h,run,ph,model,mh,1001)
    assert x==t.diagnostics(lock,h,run,ph,model,mh,1001)
    assert sum(x['status_counts'].values())==x['snapshot_count']==36
    assert x['status_counts'].get('VALIDATED',0)==0
    assert x['central_diagnostics']['DISCLOSED']['count']==36
    assert x['central_diagnostics']['DISCLOSED_PAIRED']['count']==x['central_diagnostics']['COMMON']['count']


def test_wrong_role_and_early_truth(fitted,bundles,tmp_path):
    lock,h,model,mh,train,ph=fitted; _,_,_,dev,dh,*_=bundles['DEVELOPMENT']
    with pytest.raises(ValueError,match='follow public observation'): t.fit(lock,h,train,ph,1000,tmp_path/'early')
    with pytest.raises(ValueError): t.fit(lock,h,dev,dh,1001,tmp_path/'wrong')
    with pytest.raises(ValueError,match='Held-out'): t.predict(lock,h,'EVALUATION',train,'x','ST-0001',model,mh,1001)
    assert not (tmp_path/'early').exists() and not (tmp_path/'wrong').exists()


def test_tampering_and_rehashed_replay(fitted,tmp_path):
    lock,h,model,mh,run,ph=fitted; dest=tmp_path/'forged'; shutil.copytree(model,dest)
    x=json.loads((dest/'model.json').read_bytes()); x['grid_results'][0]['mean_negative_log_likelihood']+=1
    (dest/'model.json').write_bytes(canonical_bytes(x))
    with pytest.raises(ValueError,match='digest'): t.read_fit(dest,mh)
    with pytest.raises(ValueError,match='replay'): t.verify_fit(lock,h,run,ph,1001,dest,digest(x))


def test_changed_public_data_rejected(fitted,tmp_path):
    lock,h,model,mh,run,ph=fitted; dest=tmp_path/'modified'; shutil.copytree(run,dest)
    f=next(dest.rglob('public/contest.json')); f.write_bytes(f.read_bytes()+b'\n')
    a=next(x for x in p.load_frozen(lock,h)['allocation'] if x['partition']=='TRAIN')
    with pytest.raises(ValueError,match='public source mismatch'): t.predict(lock,h,'TRAIN',dest,a['world_id'],'ST-0001',model,mh,1001)


def test_fit_artifact_validation(fitted):
    _,_,model,mh,_,_=fitted; v=t.read_fit(model,mh)
    for change in ('scientific_qualification','selected_grid_point','source'):
        x=deepcopy(v); x[change]=True if change=='scientific_qualification' else [0.2,0.1] if change=='selected_grid_point' else {}
        with pytest.raises(ValueError): t.validate_fit(x)
