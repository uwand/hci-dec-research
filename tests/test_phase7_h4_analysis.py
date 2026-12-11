"""Constructed cases only: no real source archives required for unit tests."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
from zipfile import ZipFile
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import phase7_h4_analysis as a


def row():
    return {'full_grades':dict.fromkeys(a.CATEGORIES,'CORRECT'),
            'minimal_grades':{k:'CORRECT' if k in a.SHARED else 'MISSING' for k in a.CATEGORIES},
            'certificate_sha256':'a'*64,'failure':None,'snapshot_failure':False}


def mutation(status='DETECTED'):
    x={'arm':'NOISY','cutoff':50,'mutation':'wrong_decision','target':'decision','status':status}
    x['record']={**{k:x[k] for k in ('arm','cutoff','mutation','target')},'station_id':'ST-0001','grade':'CORRECT' if status=='MISSED' else 'INCORRECT'} if status in ('DETECTED','MISSED') else None
    return x


def test_schema(): a.schema()


def test_grade_pair_and_bounded_world():
    info=a.snapshot_info(row()); assert info['raw_delta_ninths']==7 and not info['failed']
    assert a.bounded_world([info]*40,0)==(False,Fraction(7,9))


@pytest.mark.parametrize('cat',a.CATEGORIES)
def test_full_noncorrect_veto(cat):
    x=row(); x['full_grades'][cat]='INCORRECT'; x['snapshot_failure']=True
    if cat in a.SHARED: x['minimal_grades'][cat]='INCORRECT'
    info=a.snapshot_info(x); assert info['failed'] and info['full_noncorrect']==[cat]
    assert info['raw_delta_ninths']==(7 if cat in a.SHARED else 6)
    assert a.bounded_world([a.snapshot_info(row())]*39+[info],0)==(True,Fraction(0))


def test_shared_mismatch():
    x=row(); x['minimal_grades']['decision']='INCORRECT'; x['snapshot_failure']=True
    i=a.snapshot_info(x); assert i['shared_mismatch']==['decision'] and i['raw_delta_ninths'] is None


def test_minimal_extra_not_sealed():
    x=row(); x['minimal_grades']['risk']='CORRECT'; x['snapshot_failure']=True
    assert not a.snapshot_info(x)['sealed_subset_ok']


@pytest.mark.parametrize('field',['full_grades','minimal_grades','certificate_sha256','failure'])
def test_unavailable_or_failure(field):
    x=row(); x[field]='FAILED' if field=='failure' else None; x['snapshot_failure']=True
    assert a.snapshot_info(x)['failed']


@pytest.mark.parametrize('grade',['UNKNOWN',None,True])
def test_invalid_grade(grade):
    x=row(); x['full_grades']['scope']=grade
    with pytest.raises(ValueError,match='Invalid grade'): a.snapshot_info(x)


def test_missing_category():
    x=row(); del x['full_grades']['scope']
    with pytest.raises(ValueError,match='Invalid grade'): a.snapshot_info(x)


def test_unreported_veto():
    x=row(); x['full_grades']['decision']='INCORRECT'
    with pytest.raises(ValueError,match='Snapshot failure mismatch'): a.snapshot_info(x)


@pytest.mark.parametrize('status,absent',[('DETECTED',False),('MISSED',False),('NOT_APPLICABLE',False),('UNEXERCISED_UNKNOWN',True)])
def test_mutation_status(status,absent): assert a.mutation_status(mutation(status),absent)==status


def test_not_applicable_not_detection():
    x=mutation('NOT_APPLICABLE'); x['status']='DETECTED'
    with pytest.raises(ValueError,match='Mutation status mismatch'): a.mutation_status(x,False)


def test_missing_cert_not_nonapplicable():
    with pytest.raises(ValueError,match='Mutation status mismatch'): a.mutation_status(mutation('NOT_APPLICABLE'),True)


def test_invalid_mutation_target():
    x=mutation(); x['target']='scope'
    with pytest.raises(ValueError,match='Mutation target'): a.mutation_status(x,False)


def test_mutation_miss_veto(): assert a.bounded_world([a.snapshot_info(row())]*40,1)==(True,Fraction(0))


def test_world_denominator():
    with pytest.raises(ValueError,match='Snapshot denominator'): a.bounded_world([a.snapshot_info(row())]*39,0)


def test_exact_composite(): assert a.exact(Fraction(437*7,447*9))=={'numerator':3059,'denominator':4023,'value':3059/4023}


def test_zero_denominator(): assert a.fraction(0,0) is None


def test_duplicate_observation():
    with pytest.raises(ValueError,match='Duplicate observation'): a.e.index([{'id':1},{'id':1}],('id',))


def test_pinned_archive(tmp_path):
    p=tmp_path/'a.zip'
    with ZipFile(p,'w') as z: z.writestr('x','y')
    with pytest.raises(ValueError,match='Archive SHA-256 mismatch'):
        with a.L.pinned_zip(p,'0'*64): pass


def test_source_ref():
    r={'inventory':{'a.json':{'sha256':'a'*64}}}; ref={'member':'primary/data/a.json','sha256':'a'*64}
    a.raw_ref(r,ref,'a.json'); ref['sha256']='b'*64
    with pytest.raises(ValueError,match='Source lineage'): a.raw_ref(r,ref,'a.json')


def test_replay(tmp_path):
    x=tmp_path/'a'; y=tmp_path/'b'; x.mkdir(); y.mkdir()
    for n in a.FILES|{'h4-manifest.json'}:
        (x/n).write_bytes(b'x'); (y/n).write_bytes(b'x')
    a.compare(x,y,a.sha(b'x'))
    (y/'h4-report.json').write_bytes(b'y')
    with pytest.raises(ValueError,match='H4 replay mismatch'): a.compare(x,y,a.sha(b'x'))


def test_replay_expected_manifest(tmp_path):
    x=tmp_path/'a'; y=tmp_path/'b'; x.mkdir(); y.mkdir()
    for n in a.FILES|{'h4-manifest.json'}:
        (x/n).write_bytes(b'x'); (y/n).write_bytes(b'x')
    with pytest.raises(ValueError,match='Expected H4 manifest mismatch'): a.compare(x,y,'0'*64)


def test_replay_extra(tmp_path):
    x=tmp_path/'a'; y=tmp_path/'b'; x.mkdir(); y.mkdir()
    with pytest.raises(ValueError,match='H4 inventory mismatch'): a.compare(x,y,'0'*64)
