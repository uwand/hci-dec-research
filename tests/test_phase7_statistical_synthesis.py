"""Fixed family, absent endpoints, archived draws, and integrity/replay guards."""
import json
import sys
from pathlib import Path
from zipfile import ZipFile
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import phase7_statistical_synthesis as s


def raw(**values):
    return {h:values.get(h) for h in s.FAMILY}


def test_schema():
    x=s.schema(); assert x['family']==list(s.FAMILY) and x['draws']==9999 and len(x['archives'])==6


def test_actual_holm():
    x=s.holm(raw(H1=.2658,H5=.0003)); p=x['public']; assert x['family_size']==5
    assert p['H5']=={'raw_p':.0003,'adjusted_p':.0015,'diagnostic_below_or_equal_alpha':True}
    assert p['H1']['adjusted_p']==1 and not p['H1']['diagnostic_below_or_equal_alpha']
    assert [r['hypothesis'] for r in x['internal_computation_only']]==['H5','H1','H2','H3','H4']


@pytest.mark.parametrize('h',['H2','H3','H4'])
def test_unavailable_public_null(h):
    x=s.holm(raw(H1=.1,H5=.01)); assert all(v is None for v in x['public'][h].values())
    slot=next(r for r in x['internal_computation_only'] if r['hypothesis']==h)
    assert slot['internal_p']==1 and slot['substitution_only'] is True


def test_all_unavailable():
    x=s.holm(raw()); assert all(all(v is None for v in r.values()) for r in x['public'].values())


def test_observed_one_not_missing():
    x=s.holm(raw(H1=1)); assert x['public']['H1']['adjusted_p']==1
    assert x['internal_computation_only'][0]['substitution_only'] is False


def test_monotonic_running_max():
    p=s.holm(raw(H1=.01,H2=.011,H3=.012,H4=.013,H5=.014))['public']
    assert all(v['adjusted_p']==.05 for v in p.values())


def test_ties_deterministic():
    x=s.holm(raw(H1=.01,H5=.01)); assert x['public']['H1']['adjusted_p']==x['public']['H5']['adjusted_p']==.05
    assert x['internal_computation_only'][0]['hypothesis']=='H1'


@pytest.mark.parametrize('p',[-.01,1.01,float('nan'),float('inf'),True,'0.1'])
def test_bad_p(p):
    with pytest.raises(ValueError): s.holm(raw(H1=p))


@pytest.mark.parametrize('a',[0,1,-1,float('nan'),True])
def test_bad_alpha(a):
    with pytest.raises(ValueError): s.holm(raw(),a)


def test_missing_slot():
    x=raw(); del x['H3']
    with pytest.raises(ValueError): s.holm(x)


def test_extra_slot():
    with pytest.raises(ValueError): s.holm({**raw(),'H6':.01})


def draws():
    rows=[{'draw':i,'sample_indices_sha256':{'S1':'a'*64},'contrasts':{'P':v,'Q':v}} for i,v in enumerate([.1,.2,.3,.4])]
    c={m:{'estimate':.2,'draws':4,'defined_draws':4,'undefined_draws':0,'zero_spread':False,'interval_95_conditional_defined_draws':[.1,.4],'approximate_centered_p':.4 if m=='P' else None} for m in ('P','Q')}
    return rows,c


def test_verify_draws():
    rows,c=draws(); result=s.verify_draws(rows,c,'P',['S1'],4); assert result['P']['centered_exceedances']==1 and result['Q']['centered_exceedances'] is None


@pytest.mark.parametrize('fault',['count','order','missing_comparator','bad_hash','bad_strata','nonfinite','wrong_p','wrong_interval','secondary_p','denominator','zero_spread'])
def test_draw_guards(fault):
    r,c=draws()
    if fault=='count': r.pop()
    elif fault=='order': r[0]['draw']=3
    elif fault=='missing_comparator': del r[0]['contrasts']['Q']
    elif fault=='bad_hash': r[0]['sample_indices_sha256']['S1']='a'
    elif fault=='bad_strata': r[0]['sample_indices_sha256']['S2']='b'*64
    elif fault=='nonfinite': r[0]['contrasts']['P']=float('nan')
    elif fault=='wrong_p': c['P']['approximate_centered_p']=.2
    elif fault=='wrong_interval': c['P']['interval_95_conditional_defined_draws']=[.2,.4]
    elif fault=='secondary_p': c['Q']['approximate_centered_p']=.4
    elif fault=='denominator': c['P']['defined_draws']=3
    elif fault=='zero_spread': c['P']['zero_spread']=True
    with pytest.raises(ValueError): s.verify_draws(r,c,'P',['S1'],4)


@pytest.mark.parametrize('u',[0,99,100])
def test_undefined_draw_policy(u):
    n=9999; vv=[None]*u+[i/9999 for i in range(n-u)]
    good=vv[u:]; p=(1+u+sum(v-.3>=.3 for v in good))/(n+1) if u<=99 else None
    from math import floor,ceil
    c={'P':{'estimate':.3,'draws':n,'defined_draws':n-u,'undefined_draws':u,'zero_spread':False,'interval_95_conditional_defined_draws':[good[floor(.025*(len(good)-1))],good[ceil(.975*(len(good)-1))]] if u<=99 else None,'approximate_centered_p':p}}
    rows=[{'draw':i,'sample_indices_sha256':{'S1':'a'*64},'contrasts':{'P':v}} for i,v in enumerate(vv)]
    assert s.verify_draws(rows,c,'P',['S1'])['P']['undefined']==u


def test_degenerate():
    r,c=draws(); r=[{**row,'contrasts':{'P':.2,'Q':.2}} for row in r]
    for x in c.values(): x.update(zero_spread=True,interval_95_conditional_defined_draws=None,approximate_centered_p=None)
    assert not s.verify_draws(r,c,'P',['S1'],4)['P']['raw_p_verified']


@pytest.mark.parametrize('fault',['inventory','size','hash'])
def test_archive_inventory_guard(tmp_path,fault):
    p=tmp_path/'a.zip'; payload=b'hello'
    with ZipFile(p,'w') as z: z.writestr('member',payload); z.writestr('archive-manifest.json','{}')
    inv={'member':{'bytes':len(payload),'sha256':s.sha(payload)}}
    if fault=='inventory': inv['extra']=inv['member']
    elif fault=='size': inv['member']['bytes']=0
    else: inv['member']['sha256']='0'*64
    with ZipFile(p) as z:
        with pytest.raises(ValueError): s.inventory(z,s.L.members(z,2),{'inventory':inv})


def test_archive_pin(tmp_path):
    p=tmp_path/'a.zip'; p.write_bytes(b'bad')
    with pytest.raises(ValueError):
        with s.L.pinned_zip(p,'0'*64): pass


@pytest.mark.parametrize('fault',[None,'inventory','hash','content'])
def test_replay(tmp_path,fault):
    a=tmp_path/'a'; b=tmp_path/'b'; a.mkdir(); b.mkdir()
    for n in s.FILES|{s.MANIFEST}:
        for p in (a,b): (p/n).write_bytes(b'{}\n')
    h=s.sha(b'{}\n')
    if fault=='inventory': (b/'extra').write_text('extra')
    elif fault=='hash': h='0'*64
    elif fault=='content': (b/'synthesis-report.json').write_bytes(b'changed')
    if fault:
        with pytest.raises(ValueError): s.compare(a,b,h)
    else: s.compare(a,b,h)
