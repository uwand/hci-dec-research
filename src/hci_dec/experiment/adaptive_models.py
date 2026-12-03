"""Report-level adaptation over authorized feedback, with no filesystem access.

Engineering instantiation of Chapters 8/10: fixed feature basis, same initial
fit and calibration, one candidate per update. No electoral posterior changes.
"""
from copy import deepcopy
from math import fsum
from . import risk_models as r
from .artifacts import digest, identity, predictor_values
from .protocol import require

VERSION = 'prequential-risk-0.1'
METHODS = ('STATIC', 'SCHEDULED', 'GUARDED')
POLICY = {'loss':'BRIER', 'feature_shift_threshold':0.10, 'loss_shift_threshold':0.03,
          'guard_min_brier_gain':0.001, 'guard_max_probability_change':0.20,
          'rollback_min_brier_gain':0.01, 'scheduled_interval_batches':1,
          'max_rows_per_fit':100000, 'max_batches':16,
          'preprocessing':'FIXED_INITIAL_TRAIN', 'fit_window':'INITIAL_PLUS_ALL_RELEASED_TRAIN',
          'calibration_window':'INITIAL_PLUS_ALL_RELEASED_CALIBRATION',
          'guard_population':'CURRENT_DISJOINT_DEVELOPMENT_WORLD_BOTH_CLASSES',
          'threshold':'FIXED_INITIAL_CALIBRATED_OPERATING_POINT',
          'trigger_reference':'FIRST_WORLD_FIXED_REFERENCE_DESCRIPTIVE_NOT_STATISTICAL_TEST',
          'final_batch_update':False, 'consensus':'FROZEN_STEP_4_4_NO_RISK_TO_TRUTH_MAPPING'}


def state(model, mapping, threshold, revision=0):
    return {'revision':revision, 'model':deepcopy(model), 'mapping':deepcopy(mapping),
            'alert_probability_threshold':threshold}


def predict(s, vectors):
    ranks=r.scores('HCI-DEC',vectors,s['model'])
    probs=[r.calibrated_probability(x,s['mapping']) for x in ranks]
    threshold=s['alert_probability_threshold']
    return [{'raw_score':x,'probability':p,'alert':threshold is not None and p>=threshold}
            for x,p in zip(ranks,probs)]


def metrics(labels, predictions):
    require(len(labels)==len(predictions)>0,'Empty or mismatched feedback population')
    probs=[p['probability'] for p in predictions]
    d=r.calibration_metrics(labels,probs)
    positives=sum(labels)
    return {**{k:d[k] for k in ('rows','positive','brier','log_loss','ece_10_bins')},
            'missed_manipulation_rate':r.rounded(sum(y==1 and not p['alert'] for y,p in zip(labels,predictions))/positives) if positives else None,
            'alert_count':sum(p['alert'] for p in predictions)}


def feature_summary(vectors):
    require(len(vectors)>0,'Empty feature window')
    rows=[r.vector(v) for v in vectors]; n=len(rows)
    # Missing values are separate bounded indicators, not zero disagreement.
    # Means use only available observations and null if no observations.
    cols=[[v[j] for v in rows if v[j] is not None] for j in range(4)]
    return {'means':[r.rounded(fsum(c)/len(c)) if c else None for c in cols],
            'missing_fractions':[r.rounded(1-len(c)/n) for c in cols]}


def drift(reference, recent, reference_loss, recent_loss):
    ds=[abs(x-y) for x,y in zip(reference['means'],recent['means']) if x is not None and y is not None]
    ds += [abs(x-y) for x,y in zip(reference['missing_fractions'],recent['missing_fractions'])]
    shift=r.rounded(max(ds)); loss=r.rounded(recent_loss-reference_loss)
    return {'max_feature_shift':shift,'prequential_brier_increase':loss,
            'feature_alert':shift>=POLICY['feature_shift_threshold'],
            'loss_alert':loss>=POLICY['loss_shift_threshold'],
            'triggered':shift>=POLICY['feature_shift_threshold'] or loss>=POLICY['loss_shift_threshold']}


def candidate(initial, train, calibration):
    x,y=train; cx,cy=calibration
    require(0<len(x)==len(y)<=POLICY['max_rows_per_fit'] and 0<len(cx)==len(cy)<=POLICY['max_rows_per_fit'],'Fit row budget exceeded')
    require(set(y)=={0,1} and set(cy)=={0,1},'Update needs both classes in fit and calibration')
    m=initial['model']
    fitted=r.fit_candidate(x,y,'HCI-DEC',m['ridge'],m['positive_weight'],m['preprocessor'])
    mapping=r.fit_calibrator(r.scores('HCI-DEC',cx,fitted),cy)
    return state(fitted,mapping,initial['alert_probability_threshold'])


def compare(incumbent, proposal, guard, *, rollback=False):
    x,y=guard
    require(len(x)==len(y)>0,'Empty guard population')
    a,b=predict(incumbent,x),predict(proposal,x)
    old,new=metrics(y,a),metrics(y,b)
    change=r.rounded(max(abs(u['probability']-v['probability']) for u,v in zip(a,b)))
    checks={'both_classes':set(y)=={0,1},
            'brier_gain':r.rounded(old['brier']-new['brier']) >= POLICY['rollback_min_brier_gain' if rollback else 'guard_min_brier_gain'],
            'log_loss_nonincrease':new['log_loss']<=old['log_loss'],
            'missed_manipulation_nonincrease':old['missed_manipulation_rate'] is not None and new['missed_manipulation_rate']<=old['missed_manipulation_rate'],
            'trust_region':change<=POLICY['guard_max_probability_change'],
            'fixed_preprocessor':incumbent['model']['preprocessor']==proposal['model']['preprocessor'],
            'fixed_threshold':incumbent['alert_probability_threshold']==proposal['alert_probability_threshold']}
    return {'incumbent':old,'proposal':new,'max_probability_change':change,'checks':checks,'accepted':all(checks.values())}


def next_revision(incumbent, proposal):
    return state(proposal['model'],proposal['mapping'],proposal['alert_probability_threshold'],incumbent['revision']+1)


def feedback_pairs(features, releases, commit, release_tick):
    """The same exact committed population is required in all three branches."""
    require(len(features)==len(releases)>0,'Incomplete feedback population')
    result={p:([],[]) for p in ('TRAIN','DEVELOPMENT','CALIBRATION')}
    seen=set()
    for f,l in zip(features,releases):
        key=identity(f)
        require(key not in seen and f['partition'] in result,'Invalid feedback identity or role')
        seen.add(key)
        require(set(l)=={'design_sha256','world_id','report_id','partition','feature_sha256','prediction_commit_sha256','release_tick','label'},'Invalid release fields')
        require(identity(l)==key and l['partition']==f['partition'] and l['feature_sha256']==digest(f),'Feedback feature binding mismatch')
        require(l['prediction_commit_sha256']==commit and type(l['release_tick']) is int and l['release_tick']==release_tick,'Feedback commitment or timing mismatch')
        require(type(l['label']) is int and l['label'] in (0,1),'Invalid feedback label')
        x,y=result[f['partition']]; x.append(predictor_values(f)); y.append(l['label'])
    require(all(x for x,_ in result.values()),'Missing feedback role')
    return result


def guarded_transition(incumbent, proposal, guard, *, rollback=False):
    """Apply an accepted guard decision as a new revision, never rewrite history."""
    check=compare(incumbent,proposal,guard,rollback=rollback)
    different=any(incumbent[k]!=proposal[k] for k in ('model','mapping','alert_probability_threshold'))
    if check['accepted'] and different:
        return next_revision(incumbent,proposal), 'ROLLBACK' if rollback else 'COMMIT', check
    return deepcopy(incumbent), 'REJECT', check
