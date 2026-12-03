"""Step 4.5: engineering stream chronology, role guards and replay."""
from copy import deepcopy
from pathlib import Path
import shutil
import json
import pytest
from hci_dec.experiment import adaptive_models as m, adaptive_training as t, risk_models as r
from hci_dec.experiment import protocol as p, artifacts as a, consensus_training as ct
from test_experiment_supervised_data import design, bundles
from test_experiment_risk_models import inputs, fitted, X, Y


def read(path): return a.parse(path.read_bytes())


def write(path,value): path.write_bytes(a.canonical_bytes(value))


@pytest.fixture(scope='module')
def initial():
    fitted=r.fit_candidate(X,Y,'HCI-DEC',.1,1.)
    cal=r.fit_calibrator(r.scores('HCI-DEC',X,fitted),Y)
    cal['intercept']=0.; cal['slope']=.01
    return m.state(fitted,cal,.5)


def test_feature_summary_missing_not_zero():
    assert m.feature_summary([(0,None,1,None),(1,0,1,None)])=={'means':[.5,0.,1.,None],'missing_fractions':[0.,.5,0.,1.]}


@pytest.mark.parametrize('shift,loss,expected',[(0.,0.,False),(.1,0.,True),(.099,0.,False),(0.,.03,True),(0.,.029,False),(0.,-.2,False)])
def test_trigger(shift,loss,expected):
    x={'means':[0.,None,0.,0.],'missing_fractions':[0.,1.,0.,0.]}; y=deepcopy(x);y['means'][0]=shift
    assert m.drift(x,y,0.,loss)['triggered']==expected


def test_fit_fixed_preprocessor_and_threshold(initial):
    x=m.candidate(initial,(X,Y),(X,Y))
    assert x['model']['preprocessor']==initial['model']['preprocessor']
    assert x['alert_probability_threshold']==initial['alert_probability_threshold']
    assert x==m.candidate(initial,(X,Y),(X,Y))


@pytest.mark.parametrize('role', ['fit','calibration'])
def test_fit_single_class_rejected(initial,role):
    train=(X,[0]*4 if role=='fit' else Y); cal=(X,[0]*4 if role=='calibration' else Y)
    with pytest.raises(ValueError,match='both classes'): m.candidate(initial,train,cal)


def test_budget(initial,monkeypatch):
    monkeypatch.setitem(m.POLICY,'max_rows_per_fit',3)
    with pytest.raises(ValueError,match='budget'): m.candidate(initial,(X,Y),(X,Y))


def test_guard_accept_reject_and_rollback(initial):
    proposal=deepcopy(initial); proposal['mapping']['slope']=.35
    before=deepcopy(initial)
    approved,action,check=m.guarded_transition(initial,proposal,(X,Y))
    assert action=='COMMIT' and approved['revision']==1 and check['accepted'] and initial==before
    rejected,action,check=m.guarded_transition(approved,initial,(X,Y))
    assert action=='REJECT' and rejected==approved and not check['accepted']
    # Constructed reversed relationship: prior (near-constant) state now wins.
    restored,action,check=m.guarded_transition(approved,initial,(X,[1-y for y in Y]),rollback=True)
    assert action=='ROLLBACK' and restored['revision']==2 and check['accepted']
    assert restored['model']==initial['model'] and restored['mapping']==initial['mapping']


@pytest.mark.parametrize('change', ['missing_class','threshold','preprocessor','trust_region'])
def test_guard_rejects_protected_constraint(initial,change):
    proposal=deepcopy(initial); proposal['mapping']['slope']=.35; labels=Y
    if change=='missing_class': labels=[0]*4; expected='both_classes'
    elif change=='threshold': proposal['alert_probability_threshold']=.9; expected='fixed_threshold'
    elif change=='preprocessor': proposal['model']['preprocessor']['mean'][0]+=.01; expected='fixed_preprocessor'
    else: proposal['mapping']['slope']=100.; expected='trust_region'
    restored,action,check=m.guarded_transition(initial,proposal,(X,labels))
    assert action=='REJECT' and restored==initial and not check['checks'][expected]


def test_no_positive_loss_defined(initial):
    d=m.metrics([0]*4,m.predict(initial,X)); assert d['brier']>=0 and d['missed_manipulation_rate'] is None


def pairs_fixture():
    fs=[];ls=[];commit='f'*64
    for role in t.ROLES:
        f={'design_sha256':'a'*64,'world_id':role,'report_id':'R-1','partition':role,'values':dict(zip(a.FEATURE_IDS,X[0]))}
        fs.append(f);ls.append({k:f[k] for k in ('design_sha256','world_id','report_id','partition')}|{'feature_sha256':a.digest(f),'prediction_commit_sha256':commit,'release_tick':1101,'label':0})
    return fs,ls,commit


def test_feedback_matched_roles():
    f,l,c=pairs_fixture(); x=m.feedback_pairs(f,l,c,1101); assert all(x[k]==([X[0]],[0]) for k in t.ROLES)


@pytest.mark.parametrize('mutation',['identity','partition','feature_sha256','prediction_commit_sha256','release_tick','label','extra','duplicate','missing','reorder','reserved'])
def test_feedback_rejects_tampering(mutation):
    f,l,c=pairs_fixture()
    if mutation=='identity': l[0]['report_id']='R-2'
    elif mutation=='partition': l[0]['partition']='CALIBRATION'
    elif mutation in ('feature_sha256','prediction_commit_sha256'): l[0][mutation]='b'*64
    elif mutation=='release_tick': l[0][mutation]=1102
    elif mutation=='label': l[0][mutation]=True
    elif mutation=='extra': l[0]['truth']=[1,2,3]
    elif mutation=='duplicate': f.append(f[0]); l.append(l[0])
    elif mutation=='missing': l.pop()
    elif mutation=='reorder': l.reverse()
    else: f[0]['partition']='EVALUATION'
    with pytest.raises(ValueError): m.feedback_pairs(f,l,c,1101)


@pytest.fixture(scope='module')
def stream_inputs(design,bundles,inputs,fitted):
    root,lock,h=design; _,_,_,paths=inputs
    d=p.load_frozen(lock,h); raw=deepcopy(d['protocol']); raw['study_seed']+=51;raw['study_id']='HCI45-STREAM-TEST'; raw['replicates']=dict.fromkeys(p.PARTITIONS,2)
    write(root/'stream-protocol.json',raw); sl=root/'stream-design.json'; sh=p.freeze_protocol(root/'stream-protocol.json',sl)['design_sha256']
    runs={}; hashes={}
    for role in t.ROLES:
        runs[role]=root/f'stream-{role}';hashes[role]=p.generate_partition(sl,sh,role,runs[role])['plan_manifest_sha256']
    _,_,_,train,th,*_=bundles['TRAIN']; co=root/'adaptive-consensus';coh=ct.fit(lock,h,train,th,1001,co)['artifact_sha256']
    sel,selh,cal,calh=fitted
    return (lock,h,sl,sh,*paths['TRAIN'],*paths['CALIBRATION'],sel,selh,cal,calh,co,coh,runs,hashes)


@pytest.fixture(scope='module')
def executed(stream_inputs):
    root=stream_inputs[0].parent/'adaptive-run'; result=t.run(*stream_inputs,out=root)
    return root,result


def test_allocation_and_timing(stream_inputs):
    d,h,s,sh,*_=stream_inputs; original=p.load_frozen(d,h); stream=p.load_frozen(s,sh); batches=t.schedule(original,stream)
    assert [b['phase'] for b in batches]==['pre_shift']*2+['post_shift']*2
    assert [b['predict_tick'] for b in batches]==[1100,1102,1104,1106]
    assert len({a['world_id'] for b in batches for a in b['worlds'].values()})==12
    assert all(b['release_tick']==b['predict_tick']+1 for b in batches)


@pytest.mark.parametrize('mutation',['same','seed','purpose','factor','replication'])
def test_stream_lock_rejects_overlap_or_unmatched_protocol(stream_inputs,mutation):
    d,h,s,sh,*_=stream_inputs; initial=p.load_frozen(d,h); stream=p.load_frozen(s,sh)
    if mutation=='same': stream=initial
    elif mutation=='seed': stream['allocation'][0]['seed']=initial['allocation'][0]['seed']
    elif mutation=='purpose': stream['protocol']['purpose']='CANDIDATE_STUDY'
    elif mutation=='factor': stream['protocol']['fixed_cutoff']+=1
    else: stream['protocol']['replicates']['CALIBRATION']=1
    with pytest.raises(ValueError): t.schedule(initial,stream)


def test_full_replay_and_matched_initial(stream_inputs,executed):
    root,s=executed
    assert t.verify(*stream_inputs,run_dir=root,expected=s['manifest_sha256'])['verification_status']=='ADAPTIVE_PREQUENTIAL_REPLAY_MATCH'
    p1=read(root/'batch-0001-predictions.json'); assert all(x==p1['states']['STATIC'] for x in p1['states'].values())
    assert all(len({a.digest(v) for v in row['methods'].values()})==1 for row in p1['predictions'])
    assert s['fit_attempts']['STATIC']==s['revision_counts']['STATIC']==0
    assert s['fit_attempts']['SCHEDULED']==3 and s['revision_counts']['SCHEDULED']==3
    assert s['scientific_qualification'] is False


def test_hash_chain_and_population(executed):
    root,s=executed; previous=s['start_sha256']; seen=set(); initial=None
    for i in range(1,5):
        stem=f'batch-{i:04d}'; f=read(root/f'{stem}-features.json'); pr=read(root/f'{stem}-predictions.json'); l=read(root/f'{stem}-feedback.json'); u=read(root/f'{stem}-update.json')
        assert u['previous_sha256']==pr['previous_sha256']==previous
        assert u['prediction_commit_sha256']==a.digest(pr) and u['feedback_sha256']==a.digest(l) and u['feature_commit_sha256']==a.digest(f)
        assert all(v['prediction_commit_sha256']==a.digest(pr) for v in l)
        assert not seen.intersection(a.identity(v) for v in f); seen.update(a.identity(v) for v in f)
        if initial is None: initial=pr['states']['STATIC']
        assert pr['states']['STATIC']==u['next_states']['STATIC']==initial
        if i<4: assert read(root/f'batch-{i+1:04d}-predictions.json')['states']==u['next_states']
        assert u['protected_consensus_sha256']==s['consensus_sha256']
        previous=a.digest(u)
    assert previous==s['head_sha256']
    assert sum(s['shared_consensus_status_counts'].values())==16


def test_release_early_and_forged_commit(stream_inputs,executed):
    root,_=executed; d,h,s,sh,*_=stream_inputs; b=t.schedule(p.load_frozen(d,h),p.load_frozen(s,sh))[0]
    f=read(root/'batch-0001-features.json'); file=root/'batch-0001-predictions.json'; commit=a.sha(file.read_bytes())
    with pytest.raises(ValueError,match='authorized'): t._release(file,commit,f,b,{}, {},b['predict_tick'])
    with pytest.raises(ValueError,match='commitment mismatch'): t._release(file,'a'*64,f,b,{}, {},b['release_tick'])


def test_restricted_read_only_after_matching_prediction(stream_inputs,tmp_path,monkeypatch):
    # Actual filesystem reads in the operator: no future-world restricted
    # store may be read, even inside verify_run, before the matching commit.
    old_bytes=Path.read_bytes;old_text=Path.read_text; release=t._release; active={}
    def checked(path):
        if 'restricted' in path.parts:
            assert active and path.parent.parent.resolve() in active['worlds']
            assert active['commit'].is_file()
    def read_bytes(path): checked(path);return old_bytes(path)
    def read_text(path,*args,**kw): checked(path);return old_text(path,*args,**kw)
    def wrapper(path,commit,features,batch,runs,index,asof):
        active.update(commit=path,worlds={Path(runs[role]).resolve()/w['relative_path'].split('/',1)[1] for role,w in batch['worlds'].items()})
        try: return release(path,commit,features,batch,runs,index,asof)
        finally: active.clear()
    monkeypatch.setattr(Path,'read_bytes',read_bytes); monkeypatch.setattr(Path,'read_text',read_text);monkeypatch.setattr(t,'_release',wrapper)
    assert t.run(*stream_inputs,out=tmp_path/'checked')['result']=='PASS'


@pytest.mark.parametrize('mutation',['digest','role','initial_dataset','overlap','reserved'])
def test_run_fails_closed(stream_inputs,tmp_path,mutation):
    args=list(stream_inputs)
    if mutation=='digest': args[15]=args[15]|{'TRAIN':'a'*64}
    elif mutation=='role': args[14]=args[14]|{'TRAIN':args[14]['DEVELOPMENT']};args[15]=args[15]|{'TRAIN':args[15]['DEVELOPMENT']}
    elif mutation=='initial_dataset': args[4:6]=args[6:8]
    elif mutation=='overlap': args[2:4]=args[0:2]
    else: args[14]=args[14]|{'EVALUATION':tmp_path}
    out=tmp_path/'forbidden'
    with pytest.raises(ValueError): t.run(*args,out=out)
    assert not out.exists()


def test_forged_rehashed_artifact_rejected(stream_inputs,executed,tmp_path):
    root,s=executed; dest=tmp_path/'forged';shutil.copytree(root,dest)
    path=dest/'summary.json'; val=read(path); val['rollback_count']=99;write(path,val)
    man=read(dest/'manifest.json');man['files_sha256']['summary.json']=a.digest(val);write(dest/'manifest.json',man)
    with pytest.raises(ValueError,match='digest'): t.verify(*stream_inputs,run_dir=dest,expected=s['manifest_sha256'])
    with pytest.raises(ValueError,match='replay mismatch'): t.verify(*stream_inputs,run_dir=dest,expected=a.digest(man))


def test_existing_output_preserved(stream_inputs,executed):
    root,s=executed
    with pytest.raises(ValueError,match='fresh'): t.run(*stream_inputs,out=root)
    assert a.sha((root/'manifest.json').read_bytes())==s['manifest_sha256']
