"""Bounded conditional risk--coverage diagnostics, never operational authorization."""
from itertools import product
from . import consensus_models as m, dependence_models as dm
from hci_dec.hybrid.consensus import (ConditionalModel, ConditionalModelFamily,
    decide_hybrid_consensus, TOL)
from hci_dec.hybrid.integration import _invoke
from hci_dec.consensus.b1 import decide_b1

VERSION='risk-coverage-qualification-0.1'
GRID=tuple(product((.5,.7,.9),(.05,.1,.2)))
SELECTIVE=(.5,.7,.9)
SCENARIOS=('EXTREMES','ALL_COARSENINGS','DISCLOSED','TRUE_ORIGIN')
PRIMARY='L0.70_M0.10'


def point_name(lower,margin): return f'L{lower:.2f}_M{margin:.2f}'


def outcome(status='ABSTAIN',vector=None,failure=None):
    return {'status':status,'vector':vector,'failure':failure}


def compact(result):
    return {'mandatory_review':result['mandatory_review'],
            'default_status':result['decision_status'],
            'default_vector':result['decision']['candidate_votes'],
            'hypotheses':[{'id':h['hypothesis_id'],'vector':h['candidate_votes'],
                           'gates':h['gates'],'lower':None if h['posterior_bound'] is None else h['posterior_bound']['lower'],
                           'margin':h['robust_margin'],
                           'minimum_documented_groups':min((s['documented_complete_groups'] for s in h['support_scenarios']),default=0)}
                          for h in result['hypotheses']]}


def grid_decision(a,lower,margin):
    if a['mandatory_review']: return outcome('REVIEW')
    accepted=[h for h in a['hypotheses'] if all(v=='PASS' for v in h['gates'].values()) and h['lower'] is not None and h['margin'] is not None and h['lower']>=lower-TOL and h['margin']>=margin-min(TOL,margin/2) and h['margin']>0]
    m.require(len(accepted)<=1,'Unique robust acceptance invariant')
    if accepted: return outcome('VALIDATED',accepted[0]['vector'])
    # Preserve descriptive provisional leader even if the illustrative default
    # point validates: acceptance changes, descriptive leader does not.
    return outcome(a['fallback_status'],a['fallback_vector'])


def scenario(c,prepared,partitions,cache):
    state,base,fields,vectors,ids,_=prepared
    if not vectors:
        result=base; model_count=0
    else:
        models=[]
        for groups in partitions:
            for family in dm.FAMILIES:
                for point in m.GRID:
                    key=(family,groups,point)
                    if key not in cache:
                        prior,lik,_=m.distribution(dm.joint(family,c,fields,groups,point),c.registered_voters,len(c.candidates),vectors)
                        cache[key]=(tuple(zip(ids,prior)),tuple(zip(ids,lik)))
                    a,b=cache[key]
                    models.append(ConditionalModel(f'M-{len(models)+1:04d}',groups,a,b,'Conditional diagnostic, not qualified','Uniform feasible complement'))
        result=decide_hybrid_consensus(state,family=ConditionalModelFamily(VERSION,state.snapshot_sha256,tuple(models)))
        model_count=len(models)
    a=compact(result)
    leader=result['descriptive_leader_id']; h=next((h for h in a['hypotheses'] if h['id']==leader),None)
    a.update(fallback_status='PROVISIONAL' if h else 'ABSTAIN',fallback_vector=h['vector'] if h else None,model_count=model_count)
    a['grid']={point_name(l,t):grid_decision(a,l,t) for l,t in GRID}
    check=a['grid'][PRIMARY]
    m.require(check['status']==a['default_status'] and check['vector']==a['default_vector'],'Grid default differs from Chapter 7 operator')
    return a


def skipped(reason):
    return {'skip_reason':reason,'grid':{point_name(l,t):outcome(None,failure=reason) for l,t in GRID}}


def public_prediction(c,selected):
    prepared=m.prepare(c); state,base,fields,vectors,ids,scenarios=prepared
    observed=scenarios[0][1]; cache={}
    extremes=tuple(g for _,g in scenarios)
    diagnostics={'EXTREMES':scenario(c,prepared,extremes,cache),'DISCLOSED':scenario(c,prepared,(observed,),cache)}
    diagnostics['ALL_COARSENINGS']=scenario(c,prepared,dm.coarsenings(observed),cache) if len(observed)<=4 else skipped('COARSENING_BUDGET_EXCEEDED')
    # COMMON is always admissible under positive-only origin disclosure; no
    # documented hypothesis can have two distinct origin groups in all models.
    operational=outcome(base['decision_status'],base['decision']['candidate_votes'])
    m.require(operational['status']!='VALIDATED','Unqualified operational validation')
    forced=outcome(); confidence=None; central={}
    for family in dm.FAMILIES:
        _,_,post=m.distribution(dm.joint(family,c,fields,observed,selected[family]),c.registered_voters,len(c.candidates),vectors)
        central[family]=post
    if vectors:
        post=central['REFERENCE']; i=min(range(len(vectors)),key=lambda i:(-post[i],ids[i])); confidence=post[i]
        forced=outcome('VALIDATED',dict(zip(c.candidates,vectors[i])))
    selective={f'SELECTIVE_{t:.2f}':forced if confidence is not None and confidence>=t else outcome() for t in SELECTIVE}
    b1=_invoke(c,'B1',lambda:decide_b1(c))
    baseline=outcome(b1['decision_status'],b1['candidate_votes']) if b1['failure_kind'] is None else outcome(None,failure=b1['execution_status'])
    return {'station_id':c.station_id,'snapshot_sha256':state.snapshot_sha256,'vectors':[list(v) for v in vectors],
            'observed_groups':observed,'eligible_report_ids':sorted(fields),'operational':operational,
            'operational_validation_ceiling':0,'central':central,'forced_confidence':confidence,
            'B1':baseline,'FORCED':forced,**selective,'diagnostics':diagnostics}


def oracle_prediction(c,groups):
    prepared=m.prepare(c); observed=prepared[-1][0][1]
    if not all(any(set(g)<=set(h) for h in groups) for g in observed):
        return skipped('ORACLE_CONTRADICTS_PUBLIC_LINK')
    return scenario(c,prepared,(groups,),{})
