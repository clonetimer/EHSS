"""R1 exploratory extension: official FLAML and aeon ROCKET on verified motion development artifact.
Frozen after first pilot, before these baseline outputs; no new blind claims.
"""
import csv,hashlib,json,sys,time,traceback
from pathlib import Path
import numpy as np
from sklearn.base import clone
from sklearn.metrics import f1_score,balanced_accuracy_score,recall_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression,RidgeClassifier

ROOT=Path('motion-data').resolve()
EV=Path('motion-evidence').resolve()
OUT=Path('baseline-evidence')
OUT.mkdir(exist_ok=True)
EXPECTED='d3d6eacb78e06aa511dee5b6b2e0743c45dae4bbda929742720a301354231400'
CLASSES=['normal','valve_internal_leakage','valve_coil_resistance','valve_spool_friction','valve_asymmetry','cylinder_internal_leakage','cylinder_external_leakage','cylinder_friction','supply_pipe_blockage','filter_blockage','pump_vol_efficiency','pump_leakage','pump_speed_loss','pump_regulator_drift']
SENSORS=['position_m','velocity_m_s','pressure_a_pa','pressure_b_pa','temperature_a_k','temperature_b_k']
N=len(CLASSES)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(EV/'dataset.sha256')==EXPECTED
manifest={}
for line in (EV/'dataset.sha256').read_text().splitlines():
    digest, name=line.split('  ',1); p=Path(name)
    assert p.parts[0]=='ehss-motion-source' and '..' not in p.parts
    rel=Path(*p.parts[1:]); assert rel not in manifest
    f=ROOT/rel; assert f.is_file() and f.resolve().is_relative_to(ROOT) and sha(f)==digest
    manifest[rel]=digest
assert len(manifest)==243 and set(manifest)=={p.relative_to(ROOT) for p in ROOT.rglob('*') if p.is_file()}
with (ROOT/'scenario_index.csv').open() as f: idx=list(csv.DictReader(f))
assert len(idx)==120 and len({r['scenario_id'] for r in idx})==len({r['seed'] for r in idx})==120
assert all(r['experiment_id']=='motion' and r['task_id']=='step' and r['split'] in ('train','val') and r['finite']=='1' and r['sample_count']=='121' for r in idx)
def read(r):
    sid=r['scenario_id']; name=sid.split('_e_motion_')[0]; name=name.rsplit('_s',1)[0] if name not in CLASSES else name
    assert name in CLASSES
    rep=int(sid.rsplit('_r',1)[1]); assert rep in ([0,1] if r['split']=='train' else [2])
    path=ROOT/'scenarios'/sid/'timeseries.csv'; assert (ROOT/r['path']).resolve()==path.resolve()
    with path.open() as f: rows=list(csv.DictReader(f))
    assert len(rows)==121 and all(z['scenario_id']==sid and z['split']==r['split'] for z in rows)
    assert np.allclose([float(z['time_s']) for z in rows],np.arange(121)*.01,atol=1e-8)
    rows=rows[60:121]
    assert all(z['measurement_'+s+'_valid']=='1' for z in rows for s in SENSORS)
    x=np.array([[float(z['measurement_'+s]) for z in rows] for s in SENSORS]+[[float(z['command_m']) for z in rows]])
    assert np.isfinite(x).all()
    return x, CLASSES.index(name),rep,sid
tr=[read(r) for r in idx if r['split']=='train']; va=[read(r) for r in idx if r['split']=='val']
assert len(tr)==80 and len(va)==40
T=np.array([x[0] for x in tr]); V=np.array([x[0] for x in va]); y=np.array([x[1] for x in tr]); Y=np.array([x[1] for x in va]); g=np.array([x[2] for x in tr]); ids=[x[3] for x in va]
cv=list(GroupKFold(2).split(T,y,g)); assert all(set(y[a])==set(y[b])==set(range(N)) for a,b in cv)
def stats(z):
    return np.stack([z.mean(2),z.std(2),np.sqrt((z*z).mean(2)),z[:,:,-1]-z[:,:,0]],axis=2).reshape(len(z),-1)
X=stats(T); W=stats(V)
L=np.full((N,N),2.); np.fill_diagonal(L,0); L[0,1:]=1; L[1:,0]=5
def measure(pred):
    rec=recall_score(Y,pred,labels=np.arange(N),average=None,zero_division=0)
    return dict(macro_f1=float(f1_score(Y,pred,labels=np.arange(N),average='macro',zero_division=0)),balanced_accuracy=float(rec.mean()),worst_class_recall=float(rec.min()),per_class_recall=dict(zip(CLASSES,map(float,rec))),missed=int(((Y!=0)&(pred==0)).sum()),false_alarms=int(((Y==0)&(pred!=0)).sum()),wrong_fault=int(((Y!=0)&(pred!=0)&(Y!=pred)).sum()),prediction=pred.tolist())
def scores(model,W):
    pred=np.asarray(model.predict(W),int); out=dict(argmax=measure(pred))
    if hasattr(model,'predict_proba'):
        p=model.predict_proba(W); assert p.shape==(len(W),N) and np.isfinite(p).all() and np.allclose(p.sum(1),1)
        out['risk']=measure((p@L).argmin(1))
    return out
def reference():
    ans={}
    for name,raw in [('raw',True),('physics',False)]:
        def view(z):
            z=z.copy()
            if not raw:
                z[:,0]-=z[:,6]; a=z[:,2].copy(); b=z[:,3].copy(); z[:,2]=a-b; z[:,3]=(a+b)/2
            return stats(z)
        A,B=view(T),view(V)
        models=[('lr_C0.1',make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=3000))),('lr_C1',make_pipeline(StandardScaler(),LogisticRegression(C=1,max_iter=3000))),('rf_depth5',RandomForestClassifier(n_estimators=80,max_depth=5,random_state=17,n_jobs=1)),('rf_depthNone',RandomForestClassifier(n_estimators=80,max_depth=None,random_state=17,n_jobs=1))]
        start=time.perf_counter(); all_scores=[]
        for k,m in models:
            p=np.empty(len(y),int)
            for a,b in cv: p[b]=clone(m).fit(A[a],y[a]).predict(A[b])
            all_scores.append(float(balanced_accuracy_score(y,p)))
        i=int(np.argmax(all_scores)); k,m=models[i]; m.fit(A,y)
        ans[name]=dict(selected=k,candidates=dict(zip([n for n,_ in models],all_scores)),seconds=time.perf_counter()-start,**scores(m,B))
    return ans
def flaml():
    from flaml import AutoML
    def metric(X_val,y_val,estimator,labels,X_train,y_train,*args,**kwargs):
        loss=1-balanced_accuracy_score(y_val,estimator.predict(X_val))
        return float(loss),{'balanced_error':float(loss)}
    start=time.perf_counter(); m=AutoML()
    m.fit(X_train=X,y_train=y,task='classification',metric=metric,eval_method='cv',split_type='group',groups=g,n_splits=2,estimator_list=['rf','extra_tree','lgbm'],sample=False,max_iter=4,time_budget=60,n_jobs=1,seed=17,verbose=2,log_file_name=str(OUT/'flaml.log'),log_type='all',retrain_full=True)
    result=dict(seconds=time.perf_counter()-start,best_estimator=m.best_estimator,best_config=m.best_config,best_loss=m.best_loss,**scores(m,W))
    return result
def rocket():
    from aeon.transformations.collection.convolution_based import Rocket
    alphas=[.1,1.,10.,100.]; start=time.perf_counter()
    def transform(A,B):
        # Fit per-channel scaling on source fold only, retaining absolute levels.
        mu=A.mean(axis=(0,2),keepdims=True); std=A.std(axis=(0,2),keepdims=True); std=np.where(std>0,std,1.)
        A=(A-mu)/std; B=(B-mu)/std
        r=Rocket(n_kernels=10000,normalise=False,n_jobs=1,random_state=17)
        r.fit(A)
        return r.transform(A),r.transform(B)
    preds=np.empty((len(alphas),len(y)),int)
    for a,b in cv:
        A,B=transform(T[a],T[b])
        for i,alpha in enumerate(alphas):
            m=make_pipeline(StandardScaler(),RidgeClassifier(alpha=alpha)); m.fit(A,y[a]); preds[i,b]=m.predict(B)
    bacc=[float(balanced_accuracy_score(y,p)) for p in preds]
    alpha=alphas[int(np.argmax(bacc))]
    A,B=transform(T,V); m=make_pipeline(StandardScaler(),RidgeClassifier(alpha=alpha)); m.fit(A,y)
    return dict(seconds=time.perf_counter()-start,source_oof_scores=dict(zip(map(str,alphas),bacc)),selected_alpha=alpha,**scores(m,B))
out={'scope':'development extension on same 40 VAL, no new blind test; shared source group folds and observation window, max 4 candidates/trials, unequal compute explicitly recorded; ROCKET risk not reported without probabilities','data_manifest_sha256':EXPECTED,'label_order':CLASSES,'validation_ids':ids,'validation_labels':Y.tolist(),'results':{},'failures':{}}
for k,f in [('reference',reference),('flaml',flaml),('rocket',rocket)]:
    try:
        out['results'][k]=f()
    except Exception:
        out['failures'][k]=traceback.format_exc()
        print(out['failures'][k],flush=True)
    (OUT/'results.json').write_text(json.dumps(out,indent=2,allow_nan=False,default=str))
    print(k,'finished',flush=True)
sys.exit(bool(out['failures']))
