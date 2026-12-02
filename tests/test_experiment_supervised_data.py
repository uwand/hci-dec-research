"""Step 4.2: independent source paths, scoped joins and delayed label release."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from hci_dec.consensus.contracts import build_consensus_context
from hci_dec.consensus.runner import load_public_context
from hci_dec.experiment import protocol as p, features as f, labels as l, dataset as d
from hci_dec.experiment import artifacts as a
from hci_dec.hybrid.explanation import canonical_bytes, digest
from hci_dec.hybrid.contracts import build_hybrid_input
from hci_dec.hybrid.risk import screen_report_risk
from hci_dec.simulation.event_emulator import replay, order_events
from test_hybrid_risk import context, report, ev, origin

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    path.write_bytes(canonical_bytes(value))


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture(scope='module')
def design(tmp_path_factory):
    root = tmp_path_factory.mktemp('supervised')
    raw = read(ROOT/'configs/step4_1_protocol_smoke.json')
    raw['study_id'] = 'HCI4-SUPERVISED-TEST'
    raw['replicates'] = dict.fromkeys(p.PARTITIONS, 1)
    raw['base_config']['stations']['count'] = 4
    write(root/'protocol.json', raw)
    lock = root/'design.json'
    h = p.freeze_protocol(root/'protocol.json', lock)['design_sha256']
    return root, lock, h


@pytest.fixture(scope='module')
def bundles(design):
    root, lock, h = design
    result = {}
    for part in p.OPEN_PARTITIONS:
        run = root/part
        ph = p.generate_partition(lock,h,part,run)['plan_manifest_sha256']
        features = root/f'{part}-features'
        fh = f.build_features(lock,h,part,run,features)['manifest_sha256']
        labels = root/f'{part}-labels'
        lh = l.release_labels(lock,h,part,run,ph,features,fh,1001,1002,labels)['manifest_sha256']
        dataset = root/f'{part}-dataset'
        dh = d.build_dataset(lock,h,part,features,fh,labels,lh,1002,dataset)['manifest_sha256']
        result[part] = (lock,h,part,run,ph,features,fh,labels,lh,dataset,dh)
    return result


@pytest.fixture
def train(bundles):
    return bundles['TRAIN']


def mutate_bundle(source, dest, kind, mutate):
    shutil.copytree(source,dest)
    m = read(dest/'manifest.json')
    rows = [json.loads(line) for line in (dest/a.FILES[kind]).read_bytes().splitlines()]
    mutate(m,rows)
    data = b''.join(canonical_bytes(r) for r in rows)
    m['rows_sha256'] = a.sha(data)
    (dest/a.FILES[kind]).write_bytes(data)
    write(dest/'manifest.json',m)
    return digest(m)


@pytest.mark.parametrize('part', p.OPEN_PARTITIONS)
def test_full_pipeline_and_roles(bundles,part):
    lock,h,part,run,ph,features,fh,labels,lh,ds,dh = bundles[part]
    x = f.verify_features(lock,h,part,run,features,fh)
    y = l.verify_release(lock,h,part,run,ph,features,fh,1001,1002,labels,lh)
    z = d.verify_dataset(lock,h,part,features,fh,labels,lh,1002,ds,dh)
    assert x['verification_status']=='PUBLIC_FEATURE_REPLAY_MATCH'
    assert y['verification_status']=='AUTHORIZED_LABEL_RELEASE_REPLAY_MATCH'
    assert z['verification_status']=='SUPERVISED_DATASET_REPLAY_MATCH'
    assert x['snapshot_count']==36
    assert x['row_count']==y['row_count']==z['row_count']>0
    assert z['class_counts']==y['class_counts']
    rows = d.load_dataset(lock,h,part,ds,dh,purpose=p.ROLES[part],as_of_minute=1002)
    assert len(rows)==z['row_count'] and all(len(v)==4 for _,v,_ in rows)
    for other in p.OPEN_PARTITIONS:
        if other!=part:
            with pytest.raises(ValueError,match='use not permitted'):
                d.load_dataset(lock,h,part,ds,dh,purpose=p.ROLES[other],as_of_minute=1002)


def test_mechanism_labels_not_electoral_correctness(train):
    lock,h,part,run,ph,features,fh,labels,lh,ds,dh = train
    _, rows = a.read_bundle(ds,'DATASET',dh)
    design = p.load_frozen(lock,h)
    truth = {}
    for world in design['allocation']:
        if world['partition']==part:
            path = run/world['relative_path'].split('/',1)[1]/'restricted'/'hidden_labels.json'
            for hidden in read(path):
                truth[(world['world_id'],hidden['report_id'])]=hidden
    assert all(r['label']==int(truth[(r['world_id'],r['report_id'])]['is_manipulated']) for r in rows)
    assert any(not truth[(r['world_id'],r['report_id'])]['is_manipulated'] and truth[(r['world_id'],r['report_id'])]['matches_authentic_report'] is False for r in rows)
    assert all(r['label']==0 for r in rows if '-S0-' in r['world_id'])
    assert any(r['label']==1 for r in rows)


def test_scoped_identity_and_disjoint_partitions(bundles):
    seen = set()
    for lock,h,part,run,ph,features,fh,labels,lh,ds,dh in bundles.values():
        _,rows=a.read_bundle(ds,'DATASET',dh)
        keys={a.identity(r) for r in rows}
        assert len(keys)==len(rows)>len({r['report_id'] for r in rows})
        assert not keys & seen
        seen |= keys


def test_only_public_files_required_for_feature_replay(train,tmp_path):
    lock,h,part,run,ph,features,fh,*_=train
    public=tmp_path/'public-only'
    for source in run.rglob('public'):
        if source.is_dir(): shutil.copytree(source,public/source.relative_to(run))
    assert f.verify_features(lock,h,part,public,features,fh)['result']=='PASS'
    assert not list(public.rglob('restricted'))


def test_no_store_access_for_learner(train,monkeypatch):
    lock,h,part,run,ph,features,fh,labels,lh,ds,dh=train
    old=Path.read_bytes
    def guarded(path):
        assert not path.is_relative_to(run), f'Learner accessed source world: {path}'
        return old(path)
    monkeypatch.setattr(Path,'read_bytes',guarded)
    assert d.verify_dataset(lock,h,part,features,fh,labels,lh,1002,ds,dh)['result']=='PASS'
    assert d.load_dataset(lock,h,part,ds,dh,purpose=p.ROLES[part],as_of_minute=1002)


def test_feature_matches_existing_screening(train):
    lock,h,part,run,ph,features,fh,*_=train
    _,rows=a.read_bundle(features,'FEATURES',fh)
    row=rows[0]
    allocation=next(w for w in p.load_frozen(lock,h)['allocation'] if w['world_id']==row['world_id'])
    ctx=load_public_context(run/allocation['relative_path'].split('/',1)[1]/'public',row['station_id'],row['cutoff_minute'])
    state=build_hybrid_input(ctx,model_version='risk-screen-0.1')
    x=next(r for r in screen_report_risk(state).reports if r.report_id==row['report_id'])
    assert row['values']=={v.feature_id:v.value for v in x.features}
    assert row['snapshot_sha256']==state.snapshot_sha256
    assert row['report_sha256']==digest(asdict(next(r for r in ctx.reports if r.report_id==row['report_id'])))


def test_nullable_features_eligibility_and_no_imputation():
    rows=list(f.extract_context(context(report('R1',{'A':10,'B':20}),report('R2',eligible=False))))
    assert len(rows)==1 and rows[0]['report_id']=='R1'
    values=rows[0]['values']
    assert values['candidate_missing_fraction']==pytest.approx(1/3)
    assert values['integrity_violation_fraction']==0
    assert values['documentary_quality_deficit'] is None and values['cross_component_disagreement'] is None
    assert a.predictor_values(rows[0])==(0,pytest.approx(1/3),None,None)
    assert list(f.extract_context(context()))==[]


def test_future_events_redelivery_and_corrected_report_revision():
    original=report('R1',{'A':10,'B':20}, evidence=('E1',))
    corrected=deepcopy(original);corrected['claimed_candidate_votes']['C']=30;corrected['capture_minute']=12;corrected['submission_minute']=12
    events=order_events([
        {'visible_minute':4,'station_id':'ST-X','type':'REPORT_DELIVERED','payload':original},
        {'visible_minute':6,'station_id':'ST-X','type':'REPORT_REDELIVERED','payload':{'report_id':'R1'}},
        {'visible_minute':10,'station_id':'ST-X','type':'EVIDENCE_DELIVERED','payload':ev('E1','R1',q=.5)},
        {'visible_minute':12,'station_id':'ST-X','type':'REPORT_CORRECTED','payload':{'report_id':'R1','revision_id':'REV1','supersedes_revision_id':'ORIGINAL','correction_reason':'CONTRIBUTOR_RECHECK','corrected_report':corrected}},
    ])
    def row(cutoff,source=events):
        ctx=build_consensus_context(public_contest={'contest_id':'CON-X','rule_set':'single_choice','candidates':['A','B','C']},public_station={'station_id':'ST-X','contest_id':'CON-X','region_id':'R','department_id':'D','constituency_id':'C','polling_center_id':'P','registered_voters':130},observable_snapshot=replay(source,'ST-X',cutoff))
        rows=list(f.extract_context(ctx));assert len(rows)==1;return rows[0]
    assert row(5,events[:1])==row(5)
    assert row(5)['values']==row(6)['values']
    assert row(5)['report_sha256']==row(6)['report_sha256']==row(10)['report_sha256']
    assert row(5)['values']['documentary_quality_deficit'] is None
    assert row(10)['values']['documentary_quality_deficit']==.5
    assert row(12)['report_sha256']!=row(10)['report_sha256']
    assert row(12)['values']['candidate_missing_fraction']==0


def test_future_origin_does_not_change_earlier_features():
    r=[report(f'R{i}') for i in range(3)]
    before=list(f.extract_context(context(*r)))
    after=list(f.extract_context(context(*r,origins=(origin('R1','R2'),))))
    assert before[0]['values']['cross_component_disagreement']==0
    assert after[0]['values']['cross_component_disagreement'] is None


@pytest.mark.parametrize('value',[True,-1,1.1,float('nan'),float('inf'),'0'])
def test_invalid_feature_values(value):
    row={'values':dict.fromkeys(a.FEATURE_IDS,0)};row['values'][a.FEATURE_IDS[0]]=value
    with pytest.raises(ValueError):a.predictor_values(row)


@pytest.mark.parametrize('part',['EVALUATION','ROBUSTNESS','UNKNOWN'])
def test_reserved_partitions_rejected_before_world_access(design,part,tmp_path):
    _,lock,h=design;missing=tmp_path/'missing'
    with pytest.raises(ValueError,match='Held-out'):f.build_features(lock,h,part,missing,tmp_path/'out')
    with pytest.raises(ValueError,match='Held-out'):l.release_labels(lock,h,part,missing,'0'*64,missing,'0'*64,1001,1001,tmp_path/'out')
    with pytest.raises(ValueError,match='Held-out'):d.build_dataset(lock,h,part,missing,'0'*64,missing,'0'*64,1001,tmp_path/'out')
    assert not (tmp_path/'out').exists()


@pytest.mark.parametrize('release,asof',[(1000,1001),(999,1001),(1002,1001),(True,1001),(1001,False),(-1,1001)])
def test_invalid_feedback_clock_precedes_restricted_reads(train,monkeypatch,tmp_path,release,asof):
    lock,h,part,run,ph,features,fh,*_=train
    def forbidden(*args,**kw):pytest.fail('Restricted authority opened before time guard')
    monkeypatch.setattr(l,'verify_partition',forbidden)
    with pytest.raises(ValueError):l.release_labels(lock,h,part,run,ph,features,fh,release,asof,tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_cross_partition_feature_release_rejected(bundles,monkeypatch,tmp_path):
    lock,h,part,run,ph,features,fh,*_=bundles['TRAIN']
    dev=bundles['DEVELOPMENT'];monkeypatch.setattr(l,'verify_partition',lambda *args,**kw:pytest.fail('Restricted read'))
    with pytest.raises(ValueError,match='partition/design/cutoff'):
        l.release_labels(lock,h,part,run,ph,dev[5],dev[6],1001,1002,tmp_path/'out')


def test_cross_partition_dataset_rejected(bundles,tmp_path):
    lock,h,part,run,ph,features,fh,*_=bundles['TRAIN'];dev=bundles['DEVELOPMENT']
    with pytest.raises(ValueError,match='partition/design/cutoff'):
        d.build_dataset(lock,h,part,features,fh,dev[7],dev[8],1002,tmp_path/'out')


def test_wrong_world_partition_root_rejected(bundles,tmp_path):
    lock,h,part,run,ph,features,fh,*_=bundles['TRAIN'];dev=bundles['DEVELOPMENT']
    with pytest.raises(ValueError):l.release_labels(lock,h,part,dev[3],dev[4],features,fh,1001,1002,tmp_path/'out')


def test_wrong_partition_anchor_rejected(train,tmp_path):
    lock,h,part,run,ph,features,fh,*_=train
    with pytest.raises(ValueError,match='External partition manifest digest mismatch'):
        l.release_labels(lock,h,part,run,'0'*64,features,fh,1001,1002,tmp_path/'out')


@pytest.mark.parametrize('cutoff',[999,1000,1001])
def test_unavailable_label_batch_not_joined(train,tmp_path,cutoff):
    lock,h,part,run,ph,features,fh,labels,lh,ds,dh=train
    with pytest.raises(ValueError,match='not yet authorized'):
        d.build_dataset(lock,h,part,features,fh,labels,lh,cutoff,tmp_path/'out')
    with pytest.raises(ValueError,match='not yet available'):
        d.load_dataset(lock,h,part,ds,dh,purpose=p.ROLES[part],as_of_minute=cutoff)


def test_feature_tamper_even_if_rehashed(train,tmp_path,monkeypatch):
    lock,h,part,run,ph,features,fh,*_=train
    bad=tmp_path/'bad'
    def modify(m,rows):rows[0]['values']['candidate_missing_fraction']=.123
    bh=mutate_bundle(features,bad,'FEATURES',modify)
    with pytest.raises(ValueError,match='deterministic replay'):f.verify_features(lock,h,part,run,bad,bh)
    monkeypatch.setattr(l,'verify_partition',lambda *args,**kw:pytest.fail('Restricted read before feature replay'))
    with pytest.raises(ValueError,match='deterministic replay'):l.release_labels(lock,h,part,run,ph,bad,bh,1001,1002,tmp_path/'out')


def test_label_flip_rehashed_detected_by_authority(train,tmp_path):
    lock,h,part,run,ph,features,fh,labels,lh,*_=train
    def modify(m,rows):
        rows[0]['label']=1-rows[0]['label'];m['class_counts']=a.class_counts(rows)
    bad=tmp_path/'bad';bh=mutate_bundle(labels,bad,'LABELS',modify)
    with pytest.raises(ValueError,match='deterministic replay'):l.verify_release(lock,h,part,run,ph,features,fh,1001,1002,bad,bh)
    with pytest.raises(ValueError,match='manifest digest mismatch'):d.build_dataset(lock,h,part,features,fh,bad,lh,1002,tmp_path/'out')


@pytest.mark.parametrize('mode',['different-feature','wrong-report','wrong-world','duplicate','missing','extra-field','future','bool-label'])
def test_join_rejects_rehashed_invalid_releases(train,tmp_path,mode):
    lock,h,part,run,ph,features,fh,labels,lh,*_=train
    def modify(m,rows):
        if mode=='different-feature': rows[0]['feature_sha256']='0'*64
        elif mode=='wrong-report':rows[0]['report_id']='NONEXISTENT';rows.sort(key=a.identity)
        elif mode=='wrong-world':rows[0]['world_id']='OTHER';rows.sort(key=a.identity)
        elif mode=='duplicate':rows.append(deepcopy(rows[0]));rows.sort(key=a.identity)
        elif mode=='missing':rows.pop()
        elif mode=='extra-field':rows[0]['true_origin_group']='SECRET'
        elif mode=='future':rows[0]['release_minute']=1003
        elif mode=='bool-label':rows[0]['label']=True
        m['row_count']=len(rows);m['class_counts']=a.class_counts(rows)
    bad=tmp_path/'bad';bh=mutate_bundle(labels,bad,'LABELS',modify)
    with pytest.raises(ValueError):d.build_dataset(lock,h,part,features,fh,bad,bh,1002,tmp_path/'out')
    assert not (tmp_path/'out').exists()


def test_report_revision_binding_rejects_changed_feature(train,tmp_path):
    lock,h,part,run,ph,features,fh,labels,lh,*_=train
    changed=tmp_path/'features';ch=mutate_bundle(features,changed,'FEATURES',lambda m,r:r[0].update(report_sha256='0'*64))
    bad=tmp_path/'labels';bh=mutate_bundle(labels,bad,'LABELS',lambda m,r:m.update(feature_manifest_sha256=ch))
    with pytest.raises(ValueError,match='exact feature row'):d.build_dataset(lock,h,part,changed,ch,bad,bh,1002,tmp_path/'out')


def test_dataset_replay_rejects_rehashed_tampering(train,tmp_path):
    lock,h,part,run,ph,features,fh,labels,lh,ds,dh=train
    bad=tmp_path/'bad';bh=mutate_bundle(ds,bad,'DATASET',lambda m,r:r[0].update(release_sha256='0'*64))
    with pytest.raises(ValueError,match='deterministic replay'):d.verify_dataset(lock,h,part,features,fh,labels,lh,1002,bad,bh)


@pytest.mark.parametrize('corrupt',['extra','bytes','pretty','duplicate-key','missing'])
def test_bundle_integrity(train,tmp_path,corrupt):
    lock,h,part,run,ph,features,fh,*_=train
    bad=tmp_path/'bad';shutil.copytree(features,bad)
    path=bad/'features.jsonl';m=read(bad/'manifest.json')
    if corrupt=='extra':(bad/'hidden_labels.json').write_bytes(b'{}')
    elif corrupt=='bytes':path.write_bytes(path.read_bytes()+b'\n')
    elif corrupt=='missing':path.unlink()
    else:
        lines=path.read_bytes().splitlines();r=json.loads(lines[0]);lines[0]=json.dumps(r).encode() if corrupt=='pretty' else lines[0][:-1]+b',"report_id":"duplicate"}'
        data=b'\n'.join(lines)+b'\n';path.write_bytes(data);m['rows_sha256']=a.sha(data);write(bad/'manifest.json',m);fh=digest(m)
    with pytest.raises((ValueError,FileNotFoundError)):a.read_bundle(bad,'FEATURES',fh)


def test_public_hidden_field_injection(train,tmp_path):
    lock,h,part,run,ph,features,fh,*_=train
    public=tmp_path/'copy';shutil.copytree(run,public)
    path=next(public.rglob('events.jsonl'));events=[json.loads(v) for v in path.read_bytes().splitlines()]
    events[0]['payload']['is_manipulated']=True;path.write_bytes(b''.join(canonical_bytes(e) for e in events))
    with pytest.raises(ValueError,match='event payload'):f.build_features(lock,h,part,public,tmp_path/'out')


def test_symlink_escape_rejected(train,tmp_path):
    lock,h,part,run,ph,features,fh,*_=train
    copy=tmp_path/'copy';shutil.copytree(run,copy)
    path=next(copy.rglob('contest.json'));external=tmp_path/'outside.json';external.write_bytes(path.read_bytes());path.unlink()
    try:path.symlink_to(external)
    except OSError:pytest.skip('Symlinks unavailable')
    with pytest.raises(ValueError,match='Unsafe input path'):f.build_features(lock,h,part,copy,tmp_path/'out')


def test_exclusive_publication_and_no_overlap(train,tmp_path):
    lock,h,part,run,ph,features,fh,labels,lh,ds,dh=train
    before=(ds/'manifest.json').read_bytes()
    with pytest.raises(ValueError,match='fresh'):d.build_dataset(lock,h,part,features,fh,labels,lh,1002,ds)
    assert (ds/'manifest.json').read_bytes()==before
    with pytest.raises(ValueError,match='overlaps'):d.build_dataset(lock,h,part,features,fh,labels,lh,1002,features/'nested')
    assert not (features/'nested').exists()


def test_empty_fixed_cutoff_dataset(design,tmp_path):
    root,lock,h=design;raw=read(root/'protocol.json');raw['study_id']='HCI4-EMPTY';raw['fixed_cutoff']=0
    source=tmp_path/'protocol.json';write(source,raw);lock=tmp_path/'design.json';h=p.freeze_protocol(source,lock)['design_sha256']
    run=tmp_path/'TRAIN';ph=p.generate_partition(lock,h,'TRAIN',run)['plan_manifest_sha256']
    feature=tmp_path/'features';fh=f.build_features(lock,h,'TRAIN',run,feature)['manifest_sha256']
    label=tmp_path/'labels';lh=l.release_labels(lock,h,'TRAIN',run,ph,feature,fh,1,1,label)['manifest_sha256']
    ds=tmp_path/'dataset';result=d.build_dataset(lock,h,'TRAIN',feature,fh,label,lh,1,ds)
    assert result['row_count']==0 and result['class_counts']=={'positive':0,'negative':0}
    assert d.load_dataset(lock,h,'TRAIN',ds,result['manifest_sha256'],purpose=p.ROLES['TRAIN'],as_of_minute=1)==()


def test_cli_roundtrip(train,tmp_path):
    lock,h,part,run,ph,features,fh,labels,lh,ds,dh=train
    common=[sys.executable,'-m','hci_dec.cli'];args=['--design',str(lock),'--expected-design',h,'--partition',part]
    fargs=['--features',str(features),'--expected-features',fh]
    largs=['--labels',str(labels),'--expected-labels',lh]
    checks=[('experiment-features-verify',args+['--run',str(run)]+fargs,'PUBLIC_FEATURE_REPLAY_MATCH'),
            ('experiment-labels-verify',args+['--run',str(run),'--expected-partition',ph,'--release-minute','1001','--as-of','1002']+fargs+largs,'AUTHORIZED_LABEL_RELEASE_REPLAY_MATCH'),
            ('experiment-dataset-verify',args+fargs+largs+['--as-of','1002','--dataset',str(ds),'--expected-dataset',dh],'SUPERVISED_DATASET_REPLAY_MATCH')]
    for command,argv,status in checks:
        output=subprocess.check_output(common+[command]+argv,cwd=ROOT)
        assert json.loads(output)['verification_status']==status
