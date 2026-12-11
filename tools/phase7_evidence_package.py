"""Step 7.8: deterministic publication material from the closed diagnostic evidence."""
from __future__ import annotations
import argparse
import csv
from decimal import Decimal
from html import escape
import io
import json
from pathlib import Path
import tempfile
try:
    from . import phase7_statistical_synthesis as S
except ImportError:
    import phase7_statistical_synthesis as S
L=S.L; require=L.require; sha=L.sha; canonical=L.canonical
ROOT=L.ROOT; VERSION='0.8.7'
STATUS='LOCAL_FINAL_EVIDENCE_PACKAGE_COMPLETE_NOT_CONFIRMATORY'
SCHEMA=ROOT/'analysis/phase7_evidence_schema.json'
SCHEMA_SHA='c77d2c534856f86349ef51ab581c81453d2cfe22301d461cfbe1effb3934a891'
MANIFEST='evidence-manifest.json'
KEYS=('analysis-audit','extraction-audit','h1-audit','h2-h3-audit','h4-audit','h5-audit','synthesis-audit')


def schema():
    require(L.text_sha(SCHEMA)==SCHEMA_SHA,'Evidence schema changed')
    return L.parse(SCHEMA.read_bytes())


def load(paths):
    """Authenticate all seven ancestors; reconstruct synthesis without new draws."""
    s=schema(); require(len(paths)==7,'Seven archives required')
    require(L.text_sha(S.__file__)==s['synthesis_engine_sha256'],'Frozen synthesis engine changed')
    inputs=S.load(paths[:6]); c,lock,extraction,reports,prov,checks,correction=inputs
    expected,hs,ss=S.synthesize(*inputs)
    with L.pinned_zip(paths[6],s['synthesis_archive_sha256']) as z:
        m=L.members(z,s['synthesis_members']); a=L.read(z,m,'archive-manifest.json',strict=False)
        require(a['git_commit']==s['source_commit'] and a['version']=='0.8.6' and a['scope']==L.SCOPE and a['scientific_qualification'] is False,'Synthesis archive metadata mismatch')
        inv=S.inventory(z,m,a); mf=S.records(z,m,inv,'data/','synthesis-manifest.json')
        r=L.read(z,m,'data/synthesis-report.json',s['synthesis_report_sha256']); L.flags(r)
        require(inv['data/synthesis-manifest.json']['sha256']==s['synthesis_manifest_sha256'],'Synthesis manifest pin mismatch')
        require(r==expected and z.read('data/synthesis-report.json')==canonical(expected),'Reconstructed synthesis mismatch')
        for n,rows in [('hypothesis-summary.jsonl',hs),('sensitivity-summary.jsonl',ss)]:
            require(z.read('data/'+n)==b''.join(canonical(x) for x in rows),'Synthesis summary mismatch: '+n)
        require(mf['provenance']==r['provenance']==prov and mf['gate_status']==r['gate_status']==c['gate_status'],'Synthesis provenance mismatch')
        require(r['confirmatory_inference_performed'] is False and r['qualification']=='NO_GO' and all(x['confirmatory_verdict'] is None for x in hs),'Scientific restriction mismatch')
        require(r['new_bootstrap_draws']==r['new_statistical_tests']==r['model_fits']==r['worlds_generated']==0,'Unexpected execution')
        prov={**prov,'7':{'archive_sha256':s['synthesis_archive_sha256'],'commit':s['source_commit'],'version':'0.8.6','members':len(m),'inventory_members_verified':len(inv),'records':{'data/synthesis-report.json':s['synthesis_report_sha256'],'data/synthesis-manifest.json':s['synthesis_manifest_sha256']}}}
    return s,c,lock,extraction,r,prov


def fmt(v,places=6):
    if v is None: return 'NA'
    if type(v) is int: return str(v)
    return format(Decimal(str(v)),f'.{places}f')


def pct(v): return 'NA' if v is None else fmt(Decimal(str(v))*100,2)
def interval(x): return 'NA' if x is None else '['+', '.join(fmt(v) for v in x)+']'
def table(title,cols,rows,note,source):
    require(all(len(row)==len(cols) for row in rows),'Table width mismatch')
    return {'title':title,'columns':cols,'rows':rows,'note':note,'source':source}


def tables(c,lock,e,r):
    t={}; alloc=c['allocation']; fixed=alloc['fixed_worlds']; adaptive=alloc['adaptive_trajectories']; h=r['hypotheses']; h4=r['H4_descriptive']; hp=r['H5_patterns']; regs=r['H1_regimes']
    rows=[[k,'World',n,n,n*10, 'Final diagnostic'] for k,n in fixed.items()]
    rows += [[k,'Reset trajectory',n,n*18,n*180,'Separate control' if k=='NO_DRIFT' else 'Final diagnostic'] for k,n in adaptive.items()]
    rows += [['Total','Mixed (not pooled)',lock['campaign']['execution_units'],alloc['world_count'],alloc['station_count'],'Final diagnostic only']]
    t['T11.1']=table('Experimental populations and replication units',['Regime/pattern','Replication unit','Units','Worlds','Stations','Scope'],rows,'S7: six batches of three worlds per trajectory. H2/H3 historical worlds are excluded from these totals. Counts are not independent report-level sample sizes.','Step 7.1 allocation and analysis lock; Step 7.2 extraction manifest')
    rows=[]
    for g,x in regs.items():
        for m,y in x['methods'].items(): rows.append([g,m,x['reports'],x['positive'],fmt(y['average_precision']),y['fp'],y['fn'],fmt(y['recall']),fmt(y['probability_diagnostics']['brier'])])
    t['T11.2']=table('H1 predictive performance by regime',['Regime','Method','Reports','Positive','AP','FP','FN','Recall','Brier'],rows,'S0 has no positive cases; AP and recall are undefined. H1 pools reports within S1/S2 and weights regimes equally; world is the replication unit. No operational calibration claim.','Step 7.7 synthesis-report / H1_regimes')
    rows=[]
    for g,x in r['H2_historical']['regimes'].items():
        for m,y in x['methods'].items(): rows.append([g,m,y['stations'],y['validated'],y['wrong_validated'],pct(y['coverage']),pct(y['wrong_validation_incidence']),pct(y['conditional_error'])])
    t['T11.3']=table('H2 historical wrong-validation incidence and coverage',['Regime','Method','Stations','Validated','Wrong','Coverage (%)','Wrong incidence (%)','Conditional error (%)'],rows,'Historical only: B1 minus operational incidence = 0.325; historical interval [0.2825, 0.365]. Zero operational coverage makes conditional error undefined; no equal-coverage superiority.','Step 7.7 / H2_historical (Step 7.4)')
    rows=[[x['point'],pct(x['selective']['coverage']),pct(x['robust']['coverage']),pct(x['selective']['conditional_error']),pct(x['robust']['conditional_error']),'No'] for x in r['H3_historical']['grid']]
    t['T11.4']=table('H3 historical matched-positive-coverage assessment',['Grid point','Selective coverage (%)','Robust coverage (%)','Selective error (%)','Robust error (%)','Admissible'],rows,'Both methods must have positive coverage and absolute gap <= 0.05. No admissible point; contrast and interval undefined. The nine points reuse the same 20 worlds.','Step 7.7 / H3_historical (Step 7.4)')
    rows=[[k,x['denominator'],x['full']['CORRECT'],x['minimal']['CORRECT'],x['full']['INCORRECT'],x['minimal']['MISSING']] for k,x in h4['grades_by_category'].items()]
    t['T11.5']=table('H4 structural explanation fidelity',['Category','Snapshots','Full correct','Minimal correct','Full incorrect','Minimal missing'],rows,'447 worlds, 17,880 snapshots. Ten veto worlds retained; bounded composite 3059/4023; 26,616 executed mutations detected, 204 not applicable, none missed or unknown. No H4 test or interval; no human comprehension claim.','Step 7.7 / H4_descriptive (Step 7.5)')
    rows=[]
    for g in ('ABRUPT','GRADUAL','RECURRENT'):
        x=hp[g]; rows.append([g,x['trajectories'],x['post_train_reports'],fmt(x['mean_brier']['STATIC'],9),fmt(x['mean_brier']['GUARDED_CUMULATIVE'],9),fmt(x['mean_gain']['GUARDED_CUMULATIVE'],9)])
    primary=r['H5_primary_mean_brier']; rows.append(['Primary equal-pattern mean',sum(hp[g]['trajectories'] for g in ('ABRUPT','GRADUAL','RECURRENT')),sum(hp[g]['post_train_reports'] for g in ('ABRUPT','GRADUAL','RECURRENT')),fmt(primary['STATIC'],9),fmt(primary['GUARDED_CUMULATIVE'],9),fmt(next(v['estimate'] for v in r['contrasts'] if v['hypothesis']=='H5' and v['role']=='PRIMARY'),9)])
    x=hp['NO_DRIFT'];rows.append(['NO_DRIFT (control)',x['trajectories'],x['post_train_reports'],fmt(x['mean_brier']['STATIC'],9),fmt(x['mean_brier']['GUARDED_CUMULATIVE'],9),fmt(x['mean_gain']['GUARDED_CUMULATIVE'],9)])
    t['T11.6']=table('H5 adaptive predictive performance',['Pattern','Trajectories','Eligible reports','Static Brier','Guarded cumulative Brier','Reduction'],rows,'TRAIN_FEEDBACK batches 3–6; mean over eligible reports within each trajectory, then equal trajectories and equal primary patterns. NO_DRIFT separate; frozen consensus. Alternative policies are in S-H5 and the full-precision register.','Step 7.7 / H5_patterns, H5_primary_mean_brier and contrasts (Step 7.6 corrected)')
    rows=[[x['hypothesis'],fmt(x['estimate'],9),interval(x['interval_95_marginal']),fmt(x['raw_p'],4),fmt(x['adjusted_p'],4),x['status']] for x in h]
    t['T11.7']=table('Cross-hypothesis statistical assessment',['Hypothesis','Primary estimate','Marginal 95% interval','Raw p','Holm p','Diagnostic status'],rows,'H1: AP difference; H5: Brier reduction. Other primary estimates unavailable; historical/descriptive values are reported separately. Fixed five-slot Holm, approximate diagnostic p only; no confirmatory verdict.','Step 7.7 / hypotheses, holm')
    for hyp in ('H1','H5'):
        rows=[[x['comparator'],x['role'],fmt(x['estimate'],9),interval(x['interval_95_marginal']),fmt(x['raw_p'],4),fmt(x['adjusted_p'],4)] for x in r['contrasts'] if x['hypothesis']==hyp]
        t['S-'+hyp]=table(hyp+' primary and sensitivity contrasts',['Comparator','Role','Estimate','Marginal 95% interval','Raw p','Holm p'],rows,'Positive favors fusion (H1) or adaptation (H5). Marginal, not simultaneous; no secondary p-values. Not a direct comparison among secondary methods.','Step 7.7 / contrasts')
    rows=[]
    for g,x in hp.items():
        for b in x['batches']:
            rows.append([g,b['batch'],b['level'],b['reports'],fmt(b['mean_brier']['STATIC'],9),fmt(b['mean_brier']['GUARDED_CUMULATIVE'],9),fmt(b['mean_gain']['GUARDED_CUMULATIVE'],9)])
    t['S-H5-time']=table('H5 temporal diagnostics',['Pattern','Batch','Shift level','Reports','Static Brier','Guarded cumulative Brier','Reduction'],rows,'Batch means are descriptive; they do not replace the trajectory-level primary aggregation.','Step 7.7 / H5_patterns / batches')
    rows=[[k,v['rows'],v['bytes'],v['sha256']] for k,v in e['inventory'].items()]
    t['S-data']=table('Locked extraction inventory',['Dataset','Rows','Bytes','SHA-256'],rows,'Rows belong to distinct datasets and are not independent experimental replications.','Step 7.2 extraction manifest')
    return t


def csv_bytes(t):
    f=io.StringIO(newline=''); w=csv.writer(f,lineterminator='\n'); w.writerow(t['columns']); w.writerows(t['rows']); return f.getvalue().encode('utf-8')


def md_tables(ts):
    out=['# Scientific tables — diagnostic evidence only','NA = unavailable or undefined; percentages and estimates rounded for display only. Full precision is in the evidence register.']
    for k,t in ts.items():
        out+=['## '+k+' — '+t['title'],'| '+' | '.join(t['columns'])+' |\n| '+' | '.join(['---']*len(t['columns']))+' |\n'+'\n'.join('| '+' | '.join(str(v) for v in row)+' |' for row in t['rows']),t['note'],'Source: '+t['source']+'.']
    return ('\n\n'.join(out)+'\n').encode()


# Use integer coordinates after Decimal scaling. No system fonts are embedded.
def coord(v,lo,hi,x,w):
    d=Decimal(str(v)); a=Decimal(str(lo)); b=Decimal(str(hi)); require(a<b and a<=d<=b,'Figure value outside axis'); return x+int(((d-a)/(b-a)*w).to_integral_value())

def txt(x,y,s,size=16,anchor='start',weight='normal'):
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}">{escape(str(s))}</text>'

def line(x1,y1,x2,y2,color='#64748b',width=1,dash=''):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"'+(f' stroke-dasharray="{dash}"' if dash else '')+'/>'

def svg(title,desc,body,w=1000,h=400):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">\n<title>{escape(title)}</title><desc>{escape(desc)}</desc>\n<rect width="{w}" height="{h}" fill="white"/>\n<g font-family="Arial, Liberation Sans, sans-serif" fill="#172638">\n'+txt(24,32,title,22,weight='bold')+'\n'+'\n'.join(body)+'\n</g></svg>\n').encode()


def forest(rows,title,desc,lo,hi,ticks,axis,places):
    x=340; w=620; height=120+65*len(rows); base=height-67; b=[]
    for t in ticks:
        p=coord(t,lo,hi,x,w); b += [line(p,60,p,base,'#d9e1e8' if t else '#334155',1,'4 3' if t==0 else ''),txt(p,base+24,fmt(t,places),14,'middle')]
    for i,row in enumerate(rows):
        y=83+65*i; color='#176b87' if row['role']=='PRIMARY' else '#64748b'; l,u=row['interval_95_marginal']; v=row['estimate']; a,z,p=[coord(q,lo,hi,x,w) for q in (l,u,v)]
        b += [txt(24,y+4,row['comparator'],17,weight='bold' if row['role']=='PRIMARY' else 'normal'),txt(24,y+24,row['role'].title(),13),line(a,y,z,y,color,3),line(a,y-7,a,y+7,color,2),line(z,y-7,z,y+7,color,2),f'<circle cx="{p}" cy="{y}" r="6" fill="{color}"/>']
    b += [line(x,base,x+w,base),txt(x+w//2,height-12,axis,16,'middle')]; return svg(title,desc,b,h=height)


def coverage(r):
    vals=[]
    for k,v in r['H2_historical']['regimes'].items():
        for m,y in v['methods'].items(): vals.append((k+' '+m,y['coverage'],y['wrong_validation_incidence']))
    b=[txt(330,58,'Coverage',16,weight='bold'),txt(675,58,'Wrong-validation incidence',16,weight='bold')]
    for i,(n,c,e) in enumerate(vals):
        y=95+i*62;b.append(txt(24,y+5,n,17))
        for start,v,color in [(330,c,'#176b87'),(675,e,'#9b5c32')]:
            w=coord(v,0,1,0,230);b += [f'<rect x="{start}" y="{y-15}" width="230" height="23" fill="#eef2f6"/>',f'<rect x="{start}" y="{y-15}" width="{w}" height="23" fill="{color}"/>',txt(start+235,y+3,pct(v)+'%',15)]
    b += [txt(24,350,'Historical only. Zero operational coverage; conditional error undefined.',17)]
    return svg('H2 — Coverage and wrong-validation incidence','Both measures use all stations as denominator; operational coverage and incidence are zero.',b,h=375)


def fidelity(r):
    h=r['H4_descriptive']; b=[txt(265,60,'FULL correct / total',17,weight='bold'),txt(650,60,'MINIMAL correct / total',17,weight='bold')]
    for i,(k,x) in enumerate(h['grades_by_category'].items()):
        y=94+35*i; b.append(txt(25,y,k.title()))
        for start,mode,color in [(265,'full','#176b87'),(650,'minimal','#64748b')]:
            n=x[mode]['CORRECT']; d=x['denominator']; w=coord(Decimal(n)/Decimal(d),0,1,0,155)
            b += [f'<rect x="{start}" y="{y-15}" width="155" height="17" fill="#eef2f6"/>',f'<rect x="{start}" y="{y-15}" width="{w}" height="17" fill="{color}"/>',txt(start+165,y,str(n)+' / '+str(d),15)]
    b += [txt(25,430,'10 veto worlds retained; no test or interval.',17,weight='bold'),txt(25,457,'26,616 exercised mutations detected; 204 not applicable.',16)]
    return svg('H4 — Structural checklist fidelity','Counts, not human comprehension or a universal error rate.',b,h=480)


def temporal(r):
    b=[]; hp=r['H5_patterns']; x0=72; y0=75; ww=370; hh=140
    for i,(g,d) in enumerate(hp.items()):
        x=x0+(i%2)*480; y=y0+(i//2)*235; b.append(txt(x,y-12,g,18,weight='bold'))
        for q in [0,.05,.10,.15,.20]:
            yy=y+hh-coord(q,0,.2,0,hh);b += [line(x,yy,x+ww,yy,'#dce4eb'),txt(x-8,yy+4,fmt(q,2),13,'end')]
        for m,color,dash in [('STATIC','#64748b','5 4'),('GUARDED_CUMULATIVE','#176b87','')]:
            pts=[(x+(v['batch']-1)*74,y+hh-coord(v['mean_brier'][m],0,.2,0,hh)) for v in d['batches']]
            b += [f'<polyline points="'+ ' '.join(f'{a},{z}' for a,z in pts)+f'" fill="none" stroke="{color}" stroke-width="3" stroke-dasharray="{dash}"/>']
            for a,z in pts:b.append(f'<circle cx="{a}" cy="{z}" r="3" fill="{color}"/>')
        for v in d['batches']: b += [txt(x+(v['batch']-1)*74,y+hh+22,str(v['batch']),14,'middle'),txt(x+(v['batch']-1)*74,y+hh+40,'L'+str(v['level']),12,'middle')]
    b += [line(80,537,130,537,'#64748b',3,'5 4'),txt(140,542,'Static'),line(330,537,380,537,'#176b87',3),txt(390,542,'Guarded cumulative'),txt(730,542,'Batch / shift level',15)]
    return svg('H5 — Temporal Brier loss by pattern','Common vertical scale 0–0.20; descriptive equal-trajectory batch means. NO_DRIFT separate.',b,h=565)


def holm_figure(r):
    b=[]; x=250; w=680; lo=-4; hi=0
    # Decimal.log10 avoids libm-dependent coordinate rounding.
    def pos(p):return coord(Decimal(str(p)).log10(),lo,hi,x,w)
    for p in ['0.0001','0.001','0.01','0.05','1']:
        q=pos(p);b += [line(q,70,q,235,'#334155' if p=='0.05' else '#dce4eb',1,'5 3' if p=='0.05' else ''),txt(q,258,p,14,'middle')]
    for i,h in enumerate(['H5','H1']):
        v=r['holm']['public'][h]['adjusted_p'];y=105+i*90;q=pos(v);b += [txt(25,y+5,h,20,weight='bold'),f'<circle cx="{q}" cy="{y}" r="7" fill="#176b87"/>',txt(q,y-17,fmt(v,4),17,'end' if h=='H1' else 'middle')]
    b += [txt(25,294,'H2, H3 and H4: unavailable (not plotted). Diagnostic only.',16),txt(590,281,'Adjusted p (log scale)',16,'middle')]
    return svg('Fixed five-slot Holm adjustment','H5 adjusted 0.0015; H1 adjusted 1.0. No confirmatory rejection.',b,h=320)


def figures(r):
    return {'F11.1':forest([x for x in r['contrasts'] if x['hypothesis']=='H1'],'H1 — Fusion minus comparator','Marginal bootstrap intervals, no secondary tests.',-.02,.10,[-.02,0,.02,.04,.06,.08,.10],'Average precision difference',2),
        'F11.2':coverage(r),'F11.3':fidelity(r),
        'F11.4':forest([x for x in r['contrasts'] if x['hypothesis']=='H5'],'H5 — Static minus adaptive policy','Marginal bootstrap intervals, no secondary tests.',0,.0012,[0,.0002,.0004,.0006,.0008,.001,.0012],'Brier loss reduction',4),
        'F11.5':temporal(r),'F11.6':holm_figure(r)}


def claims(r):
    """Editorial claims explicitly separated from original numeric records."""
    items=[
      ('C01','H1','DIAGNOSTIC_INCONCLUSIVE','11.3; 12.2','The incremental AP advantage of fusion over enriched logistic regression is inconclusive.','Do not claim equivalence, universal dominance or calibrated field probabilities.','H1_regimes; hypotheses[H1]; contrasts[H1]'),
      ('C02','H1','DESCRIPTIVE_SENSITIVITY','11.3; 12.2','Fusion has higher mean AP than the legacy proxy in the retained regimes; the enriched logistic baseline accounts arithmetically for most of the observed gap.','Not a causal component attribution; no secondary p-value or post hoc comparator replacement.','H1_regimes; contrasts[H1]'),
      ('C03','H2','HISTORICAL_ONLY','11.4; 12.2','Historical wrong-validation incidence is lower for the operational method than B1, at zero operational coverage.','No conditional error estimate at zero coverage; no useful-coverage or equal-coverage superiority. No pooling with final diagnostic worlds.','H2_historical'),
      ('C04','H3','NOT_ESTIMABLE','11.5; 12.4','None of the nine retained historical operating points has positive matched coverage.','Do not replace missing conditional errors by zero, claim equivalence, or select a new threshold.','H3_historical'),
      ('C05','H2/H3','MODEL_SPECIFIC_ANALYTICAL_CONTEXT','11.9; 12.4','Under the retained uniform-prior mixture channel, the COMMON_UPSTREAM posterior is bounded by q + (1-q)/|Omega|; the retained bound is below the minimum grid threshold.','The bound is conditional on this model and grid, not an impossibility theorem for all HCI-DEC instantiations. The full proof belongs in 12.4.','H2_H3_structural_context.structural_ceiling'),
      ('C06','H4','DESCRIPTIVE_WITH_VETO','11.6; 12.2','The full checklist has high descriptive fidelity and all exercised certificate mutations were detected; ten veto worlds remain.','No inferential estimate, test, confidence interval, universal mutation detection rate or human comprehension claim. Targeted FORCED rechecks do not remove the veto.','H4_descriptive'),
      ('C07','H5','DIAGNOSTIC_FAVORABLE','11.7; 11.8; 12.2','Guarded cumulative adaptation reduces mean predictive Brier loss relative to STATIC, with favorable diagnostic evidence after the fixed five-slot Holm adjustment.','Small effect; not every trajectory benefits. No confirmatory rejection, operational calibration or improved consensus claim.','hypotheses[H5]; H5_patterns; holm'),
      ('C08','H5','DESCRIPTIVE_SENSITIVITY','11.7; 12.2','All retained alternative policies reduce mean Brier loss relative to STATIC; scheduled sliding-window adaptation has the largest observed mean reduction.','No direct inferential comparison among adaptive policies; no post hoc change of the primary comparator.','contrasts[H5]; H5_primary_mean_brier'),
      ('C09','H5','DESCRIPTIVE_UPDATE_POLICY','11.7; 13.3','Guarded policies replace the model less frequently than scheduled policies across all 80 trajectories.','A rejected candidate may still require training. No proportional compute-saving or drift-detection accuracy claim.','H5_patterns.action_reasons'),
      ('C10','ALL','DIAGNOSTIC_SYNTHESIS','11.8; 14.2','The fixed five-slot Holm adjustment preserves H5 favorable diagnostic evidence and H1 inconclusive status; H2–H4 have no empirical p-values.','Approximate diagnostic p-values and marginal intervals; no confirmatory familywise error guarantee, no aggregate cross-endpoint score.','hypotheses; holm; interpretation_constraints'),
      ('C11','ALL','REPRODUCIBILITY_RESERVATION','12.5; 13.5','Local replay and analytical identity are documented; the H5 arithmetic correction preserves the four contrasts and the bootstrap file.','G11 remains unresolved; corrected Linux H5 reference is extracted-data recalculation, not full CLI replay. No universal cross-environment qualification.','reproducibility; H5_arithmetic_incident'),
      ('C12','CDOP','ANALYTICAL_FUTURE_DIRECTION','11.9; 13.4; 14.4','CDOP is an analytical specialization motivating alternative probabilistic instantiations.','Not implemented or empirically qualified here. For this specialization, both final result board and official polling-station minutes must corroborate the result; two objects do not imply independent origins. Authentic public verdict is distinct from material ballot truth; do not impose Y=U universally.','interpretation_constraints; agreed writing plan'),
    ]
    return [dict(zip(('id','hypothesis','evidence_level','thesis_sections','admissible_claim','restriction','source_pointer'),x)) for x in items]


CAPTIONS={
 'F11.1':('11.3','H1 primary and sensitivity AP contrasts. Points are differences of equally weighted S1/S2 pooled AP; bars are marginal 95% bootstrap intervals. Whole-world paired resampling. Secondary contrasts have no p-values.'),
 'F11.2':('11.4','Historical H2 coverage and wrong-validation incidence, both per station. Operational coverage is zero; conditional error is undefined. Not a final-campaign comparison.'),
 'F11.3':('11.6','H4 full and minimal checklist correct grades, with shared decision errors and ten retained veto worlds. Missing minimal categories are intentional. No test, interval or human comprehension claim.'),
 'F11.4':('11.7','H5 primary and sensitivity Brier reductions relative to STATIC. Points use equally weighted primary patterns and trajectories; bars are marginal 95% bootstrap intervals. NO_DRIFT excluded. Secondary contrasts have no p-values.'),
 'F11.5':('11.7','Descriptive batch-level Brier loss under each shift pattern, including separate NO_DRIFT control. L denotes programmed shift level. Each batch averages trajectories equally; not the primary post-shift aggregate.'),
 'F11.6':('11.8','Approximate diagnostic Holm-adjusted p-values on a logarithmic axis; the dashed line is 0.05. H2, H3 and H4 are unavailable, not empirical p=1. No confirmatory rejection.'),
}


def mapping():
    return {'chapter_budgets':{'11':16,'12':9,'13':12,'14':4,'target':41,'reserve':4,'maximum':45},'chapter_11_strict_maximum':16,'reserve_policy':'Primarily Chapter 13 mathematical development; never extend Chapter 11 above 16 pages. Actual pagination must be checked after typesetting.', 'sections':[
        {'section':'11.2','pages':1.5,'evidence':['T11.1','S-data'],'purpose':'Execution and population; distinguish independent units and repeated observations.'},
        {'section':'11.3','pages':2.5,'evidence':['T11.2','F11.1','S-H1','C01','C02'],'purpose':'H1 primary contrast; sensitivity and threshold tradeoffs.'},
        {'section':'11.4','pages':1.5,'evidence':['T11.3','F11.2','C03'],'purpose':'Historical incidence and zero coverage.'},
        {'section':'11.5','pages':2,'evidence':['T11.4','C04'],'purpose':'No positive matched point; do not equate undefined error with zero.'},
        {'section':'11.6','pages':2,'evidence':['T11.5','F11.3','C06'],'purpose':'Structural fidelity and retained veto.'},
        {'section':'11.7','pages':2,'evidence':['T11.6','F11.4','F11.5','S-H5','S-H5-time','C07','C08','C09'],'purpose':'Adaptation, sensitivities, frozen consensus.'},
        {'section':'11.8','pages':1.5,'evidence':['T11.7','F11.6','C10'],'purpose':'Five distinct evidence statuses, Holm, diagnostic scope.'},
        {'section':'11.9','pages':2,'evidence':['C05','C12'],'purpose':'Observed structural ceiling and introduction of CDOP (0.5–1 page within section); refer proof to Chapter 12.'},
        {'section':'12.2','pages':2,'evidence':['C01','C02','C03','C04','C06','C07','C08'],'purpose':'Interpret findings without repeating all tables.'},
        {'section':'12.4','pages':2,'evidence':['C05'],'purpose':'Complete conditional mathematical proof of the retained mixture ceiling.'},
        {'section':'12.5','pages':1.5,'evidence':['C11','reproducibility.json'],'purpose':'Validity and generalizability; gates and numerical reservations.'},
        {'section':'13.3','pages':1.5,'evidence':['C02','C06','C07','C09'],'purpose':'Algorithmic and experimental contributions with limitations.'},
        {'section':'13.4','pages':6,'evidence':['C05','C12'],'purpose':'Analytical alternative instantiations, not retroactive implementation. Distinguish feasible and observed hypothesis spaces, OUTSIDE, multiplicities, dependence, and conditions for confidence accumulation; prove conditional properties rather than conjectures.'},
        {'section':'14.2–14.4','evidence':['C10','C11','C12'],'purpose':'Summarize established contributions, limits and future qualification; no new results.'}],
        'editorial_note':'All tables and figures are candidates; select compact subsets for the manuscript. Numbering is provisional. Other sections retain the agreed plan. No bibliography or thesis chapter is generated by this package.'}


def make_files(s,c,lock,e,r,prov):
    ts=tables(c,lock,e,r); fs=figures(r); cs=claims(r); mp=mapping()
    out={'tables/'+k+'.csv':csv_bytes(t) for k,t in ts.items()}
    out.update({'figures/'+k+'.svg':v for k,v in fs.items()})
    out['tables/scientific-tables.md']=md_tables(ts)
    out['figures/captions.md']=('# Figure captions — provisional numbering\n\n'+'\n\n'.join('**'+k+' (Section '+sec+').** '+caption for k,(sec,caption) in CAPTIONS.items())+'\n').encode()
    out['scientific-claims.jsonl']=b''.join(canonical(x) for x in cs)
    out['evidence-to-thesis.json']=canonical(mp)
    out['reproducibility.json']=canonical({'scope':L.SCOPE,'qualification':'NO_GO','gate_status':r['gate_status'],'campaign':lock['campaign'],'historical_reservations':r['reproducibility'],'H4_veto_ids':r['H4_descriptive']['veto_ids'],'H4_forensic_summary':r['H4_descriptive']['forensic_summary'],'H5_arithmetic_incident':r['H5_arithmetic_incident'],'synthesis_archived_bootstrap_verification':r['archived_bootstrap_verification'],'scope_note':'Authenticated phase 7 evidence; no reopening of raw campaign or historical source archives at this step. No new execution, model fit, test or random draw.'})
    out['evidence-register.json']=canonical({'version':VERSION,'scope':L.SCOPE,'source_commit':s['source_commit'],'qualification':'NO_GO','confirmatory_inference_performed':False,'source_provenance':prov,'source_contract':c,'source_lock':lock,'source_extraction_manifest':e,'source_synthesis_report':r,'writing_plan_sha256':s['writing_plan_sha256'],'table_metadata':{k:{x:t[x] for x in ('title','note','source')} for k,t in ts.items()},'figure_metadata':{k:{'section':v[0],'caption':v[1]} for k,v in CAPTIONS.items()},'claim_count':len(cs),'new_statistical_tests':0,'new_bootstrap_draws':0,'model_fits':0,'worlds_generated':0})
    out['README.md']=('''# HCI-DEC final scientific evidence package (v0.8.7)

**Scope: FINAL_DIAGNOSTIC_LOCAL_NOT_CONFIRMATORY. Qualification: NO-GO.**

This package consolidates the seven closed Phase 7 archives. H1 is inconclusive; H2 historical only; H3 not estimable; H4 retains its veto; H5 has favorable diagnostic evidence after five-slot Holm adjustment. No confirmatory verdict is issued. H2/H3 remain separate historical observations. Missing empirical p-values and estimates remain null in the source register (NA in tables).

## Use in the thesis

- `tables/`: seven candidate Chapter 11 tables plus four supplemental tables, CSV and a readable Markdown compilation.
- `figures/`: six self-contained SVG figures and English captions. SVG files contain no external resources. Their scales and captions are part of the evidence; do not remove the diagnostic restrictions.
- `evidence-register.json`: exact source synthesis, analysis contract, lock, extraction manifest and traceable archive pins, preserving unrounded values.
- `scientific-claims.jsonl`: admissible statements paired with restrictions and source pointers.
- `evidence-to-thesis.json`: provisional allocation within the agreed 41-page target and 45-page maximum; Chapter 11 never exceeds 16 pages. Actual pagination remains a typesetting task.
- `reproducibility.json`: historical numerical reservations, H4 veto, H5 incident and retained gates.
- `evidence-manifest.json`: exact output inventory and environment.

No new simulation, model fit, bootstrap sample or statistical test. Step 7.7 synthesis is reconstructed as an integrity check only. The raw campaign and the historical source archives are not reopened here. CDOP remains an analytical future direction, not an empirically validated implementation. Select rather than insert all candidate figures and tables.
''').encode()
    return out


def generate(paths,out):
    s,c,lock,e,r,prov=load(paths); files=make_files(s,c,lock,e,r,prov)
    for n,b in sorted(files.items()):
        p=out/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(b)
    inv={n:{'bytes':len(b),'sha256':sha(b)} for n,b in sorted(files.items())}
    require(len([n for n in files if n.endswith('.csv')])==11 and len([n for n in files if n.endswith('.svg')])==6,'Evidence output count mismatch')
    mf={'version':VERSION,'result':'PASS','status':STATUS,'scope':L.SCOPE,**L.FLAGS,'gate_status':r['gate_status'],'qualification':'NO_GO','confirmatory_inference_performed':False,'new_statistical_tests':0,'new_bootstrap_draws':0,'worlds_generated':0,'model_fits':0,'source_commit':s['source_commit'],'synthesis_report_sha256':s['synthesis_report_sha256'],'synthesis_manifest_sha256':s['synthesis_manifest_sha256'],'source_provenance':prov,'schema_sha256':L.text_sha(SCHEMA),'generator_sha256':L.text_sha(__file__),'writing_plan_sha256':s['writing_plan_sha256'],'environment':L.environment(),'inventory':inv,'counts':{'tables':11,'figures':6,'claims':12,'hypotheses':5,'contrasts':7},'source_scientific_inference_performed':True,'new_scientific_inference_performed':False}
    with (out/MANIFEST).open('xb') as f:f.write(canonical(mf))
    return mf


def file_set(root):
    require(root.is_dir() and root.resolve()==root.absolute(),'Unsafe output directory')
    names=set(); dirs=set()
    for p in root.rglob('*'):
        require(not p.is_symlink() and p.resolve()==p.absolute(),'Unsafe output member')
        if p.is_file():names.add(p.relative_to(root).as_posix())
        else:
            require(p.is_dir(),'Unexpected output member');dirs.add(p.relative_to(root).as_posix())
    require(dirs=={q.as_posix() for n in names for q in Path(n).parents if q!=Path('.')},'Evidence replay inventory mismatch: unexpected empty directory')
    return names


def compare(original,replay,expected):
    require(sha(L.safe_file(original/MANIFEST).read_bytes())==expected,'Expected evidence manifest mismatch')
    names=file_set(replay); require(file_set(original)==names,'Evidence replay inventory mismatch')
    for n in sorted(names):require(L.safe_file(original/n).read_bytes()==L.safe_file(replay/n).read_bytes(),'Evidence replay mismatch: '+n)


def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('package','verify'):
        a=sub.add_parser(cmd)
        for k in (*KEYS,'out'):a.add_argument('--'+k,required=True)
        if cmd=='verify':a.add_argument('--expected-manifest-sha256',required=True)
    a=p.parse_args(); paths=tuple(getattr(a,k.replace('-','_')) for k in KEYS); out=S.e.safe_output(a.out,paths,a.command=='package')
    if a.command=='package':
        out.parent.mkdir(parents=True,exist_ok=True);out.mkdir(); mf=generate(paths,out)
    else:
        with tempfile.TemporaryDirectory(prefix='phase78-replay-',dir=out.parent) as tmp:
            mf=generate(paths,Path(tmp));compare(out,Path(tmp),a.expected_manifest_sha256)
    result={'result':'PASS','version':VERSION,'status':STATUS,'manifest_sha256':sha(canonical(mf)),'evidence_register_sha256':mf['inventory']['evidence-register.json']['sha256'],'file_count':len(mf['inventory'])+1,'counts':mf['counts'],'new_statistical_tests':0,'new_bootstrap_draws':0,'scientific_qualification':False,'confirmatory_inference_performed':False}
    if a.command=='verify':result['verification_status']='LOCAL_EVIDENCE_PACKAGE_REPLAY_MATCH_NOT_CONFIRMATORY'
    print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))

if __name__=='__main__':main()
