"""R1 post-hoc descriptive group audit; frozen predictions only, no fitting.
Bootstrap resamples whole existing groups; not confirmation or fresh test.
"""
import csv, json, sys, zipfile, hashlib
from pathlib import Path
import numpy as np
from sklearn.metrics import f1_score

BASE=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parents[2]); E=BASE/'evidence'
R={}; INPUTS={}
def load(rel,member=None):
    p=E/rel; raw=p.read_bytes();INPUTS[str(rel)]=hashlib.sha256(raw).hexdigest()
    if member:
        with zipfile.ZipFile(p) as z: return json.loads(z.read(member))
    return json.loads(raw)
def pair(name,a,b,metric,unit,bootstrap=True):
    assert set(a)==set(b) and len(a)>1
    ids=sorted(a); delta=np.array([b[g]-a[g] for g in ids],float);assert np.isfinite(delta).all()
    out=dict(metric=metric,unit=unit,n_groups=len(ids),group_baseline=a,group_candidate=b,group_delta=dict(zip(ids,map(float,delta))),mean_delta=float(delta.mean()),positive=int((delta>1e-10).sum()),negative=int((delta< -1e-10).sum()),ties=int((np.abs(delta)<=1e-10).sum()),leave_one_group_out_mean={g:float(np.delete(delta,i).mean()) for i,g in enumerate(ids)})
    if bootstrap:
        rng=np.random.default_rng(20261128); idx=rng.integers(0,len(ids),size=(10000,len(ids)))
        out['descriptive_bootstrap_percentiles_2_5_97_5']=np.quantile(delta[idx].mean(axis=1),[.025,.975]).tolist()
    else:out['bootstrap_withheld']='Only one physical validation bearing per class; resampling can remove a class.'
    R[name]=out

def groups_metric(y,a,g,fn):
    y,a,g=np.asarray(y),np.asarray(a),np.asarray(g)
    assert len(y)==len(a)==len(g)
    return {str(k):float(fn(y[g==k],a[g==k])) for k in np.unique(g)}

def group_f1(y,a,g,labels):return groups_metric(y,a,g,lambda x,z:f1_score(x,z,labels=labels,average='macro',zero_division=0))
# E1: fixed risk decision predictions, initial observations and both calibration variants.
p=E/'EHSS_R1_GROUPED/results/predictions.csv'; INPUTS[str(p.relative_to(E))]=hashlib.sha256(p.read_bytes()).hexdigest()
with p.open(newline='') as f: rr=list(csv.DictReader(f))
assert len(rr)==135 and len({r['id'] for r in rr})==135
labels=sorted({r['true_label'] for r in rr}); y=[r['true_label'] for r in rr]; g=[r['group'] for r in rr]
for v in ('raw','temp'):
    a=group_f1(y,[r[f'raw/initial/{v}'] for r in rr],g,labels);b=group_f1(y,[r[f'physics/initial/{v}'] for r in rr],g,labels)
    pair('E1_initial_'+v,a,b,'candidate-minus-baseline group macro-F1','simulated parameter profile')
# E2: all archived curves against matched fixed hydraulic policy, same initial view/calibration/budget.
# Resample already allocated group losses, not reallocate global observation budgets.
d=load('EHSS_R1_GROUPED/results/results.json'); cs=d['curves']; assert len(cs)==160
lookup={(c['view'],c['calibration'],c['budget'],c['strategy'],c['seed']):c for c in cs};assert len(lookup)==160
for k,c in lookup.items():
    base=lookup[(*k[:3],'fixed:hydraulic',7)]
    a={g:v['total_loss'] for g,v in base['by_group'].items()};b={g:v['total_loss'] for g,v in c['by_group'].items()}
    pair('E2_'+'/'.join(map(str,k)),a,b,'candidate-minus-baseline total loss per group (lower better)','simulated parameter profile')
# E3: all curves against same-horizon passive continuation (zero actions).
d=load('EHSS_R1_E3/results/results.json');cs=d['curves'];assert len(cs)==36
base=next(c for c in cs if c['budget']==0 and c['policy']=='fixed_load');a={g:v['total_loss'] for g,v in base['by_group'].items()}
for c in cs:
    b={g:v['total_loss'] for g,v in c['by_group'].items()};pair(f"E3_{c['budget']}/{c['policy']}/{c['seed']}",a,b,'candidate-minus-passive total loss per group (lower better)','simulated parameter profile')
# E4: matched selected, fixed LR, fixed RF, and both strong baselines.
a=load('SAT_R1_E4/comparison/raw.json');b=load('SAT_R1_E4/comparison/physics.json');assert a['validation_ids']==b['validation_ids'] and a['validation_labels']==b['validation_labels']
y=a['validation_labels'];g=[s.rsplit('__c',1)[0] for s in a['validation_ids']];assert len(set(g))==6
for name in ('selected','lr_C0.1','rf_depth5'):
    for decision in ('argmax','risk'):
        aa=a['results'][name]['raw'][decision]['prediction'];bb=b['results'][name]['raw'][decision]['prediction'];pair('E4_'+name+'/'+decision,group_f1(y,aa,g,list(range(4))),group_f1(y,bb,g,list(range(4))),'candidate-minus-baseline group macro-F1','simulated initial-condition pair')
for name in ('flaml','rocket'):
    c=load(f'SAT_R1_E4/comparison/{name}.json');assert c['validation_ids']==a['validation_ids'] and c['validation_labels']==y
    z=c['results']['selected'];pred=(z['raw'] if 'raw' in z else z)['argmax']['prediction']
    pair('E4_'+name+'_vs_raw_search',group_f1(y,a['results']['selected']['raw']['argmax']['prediction'],g,list(range(4))),group_f1(y,pred,g,list(range(4))),'candidate-minus-baseline group macro-F1','simulated initial-condition pair')
# E5: static graph vs each candidate, root-set accuracy on known and path Jaccard on all.
d=load('EUV_R1_E5/comparison/results.json');y=np.array(d['validation_labels']);g=np.array([str(r['group']) for r in d['validation']]);ok=~np.array(d['unknown']);assert len(y)==45 and ok.sum()==35
fn=lambda x,z:np.all(x==z,axis=1).mean();z=d['results'];base=z['static_graph']['prediction'];a=groups_metric(y[ok],np.array(base)[ok],g[ok],fn)
for name,r in z.items():
    pred=np.array(r.get('threshold_half',r)['prediction']);pair('E5_'+name+'_root',a,groups_metric(y[ok],pred[ok],g[ok],fn),'candidate-minus-static exact-set rate','simulated parameter profile')
path={};idgroup={r['id']:str(r['group']) for r in d['validation']}
for r in d['path_rows']:path.setdefault(r['method'],{}).setdefault(idgroup[r['id']],[]).append(r['jaccard'])
path={n:{g:float(np.mean(v)) for g,v in q.items()} for n,q in path.items()}
for name,b in path.items():pair('E5_'+name+'_path',path['static_graph'],b,'candidate-minus-static observable-segment Jaccard','simulated parameter profile')
# E6: matched historical hydraulic nuisance groups; stored group macro-F1, not pooled F1.
for target in ('pump','accumulator'):
    for method in ('search','rf5'):
        d=load('REAL_R1_E6/HYDRAULIC/original-ci.zip',f'hydraulic_{target}_{method}.json');r=d['results'];a={g:v['macro_f1'] for g,v in r['raw']['groups'].items()};b={g:v['macro_f1'] for g,v in r['contrast']['groups'].items()};pair(f'E6_uci_{target}_{method}',a,b,'candidate-minus-baseline group macro-F1','nuisance operating-condition group of ONE rig')
# E6: bearing entity accuracy, not macro-F1 of single-class entities. Withhold bootstrap: one bearing/class.
for method in ('search','rf5'):
    d=load('REAL_R1_E6/PADERBORN/comparison-ci.zip',f'bearing_{method}.json'); y=np.array(d['validation_labels']);g=np.array(d['validation_bearings']);r=d['results'];cond=np.array(d['validation_conditions']);assert len(set(g))==3
    for tag,mask in [('all',np.ones(len(y),bool)),('1500',np.char.startswith(cond,'N15')),('900',np.char.startswith(cond,'N09'))]:
        a=groups_metric(y[mask],np.array(r['raw']['raw']['pred'])[mask],g[mask],lambda x,z:(x==z).mean());b=groups_metric(y[mask],np.array(r['order']['raw']['pred'])[mask],g[mask],lambda x,z:(x==z).mean());pair(f'E6_bearing_{method}_{tag}',a,b,'candidate-minus-baseline per-bearing recording accuracy','physical bearing, one per class',False)
# OPSSAT is one satellite with nine channels; not independent satellites. Report channel eligibility, no entity-level interval.
d=load('REAL_R1_E6/OPSSAT/opssat.json')
report=dict(scope='Post-hoc descriptive reanalysis of already seen frozen development predictions. No refit, threshold change, independent blind test, population CI, or claim of significance. Equal group weighting; positive delta is higher metric except loss metrics where lower is better. Global action allocations are fixed, not resampled/reallocated. 10,000 whole-group bootstrap resamples with seed 20261128; percentile ranges descriptive, especially n=3/5/6. E6 bearing bootstrap withheld; OPSSAT channels are not independent spacecraft.',input_sha256=INPUTS,comparisons=R,opssat_channel_support=d['support'])
out=BASE/'evidence/R1_CLOSEOUT/group_stability_audit.json';out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(len(R),'paired group contrasts; input files',len(INPUTS))
for name in ['E1_initial_raw','E1_initial_temp','E2_raw/temp/68/gain/7','E3_9/fixed_supply/7','E3_36/positive_gain/7','E4_selected/argmax','E4_rf_depth5/argmax','E5_topology_temporal_root','E5_topology_temporal_path','E6_uci_pump_search','E6_uci_accumulator_search','E6_bearing_search_900']:
    q=R[name];print(name,'n=',q['n_groups'],'delta=',round(q['mean_delta'],5),'ranges=',q.get('descriptive_bootstrap_percentiles_2_5_97_5'), 'groups=',q['group_delta'])
