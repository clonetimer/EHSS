"""CHG002 resource-capped supplementary benchmark; existing DEV, not blind."""
import csv,hashlib,json,os,sys,time
from pathlib import Path
import numpy as np
from sklearn.base import clone
from sklearn.model_selection import GroupKFold
from sklearn.metrics import balanced_accuracy_score, f1_score, recall_score
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression,RidgeClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
METHOD=sys.argv[1]
OUT=Path("resource-evidence"); OUT.mkdir(exist_ok=True)
NAMES=['normal','valve_internal_leakage','valve_coil_resistance','valve_spool_friction','valve_asymmetry','cylinder_internal_leakage','cylinder_external_leakage','cylinder_friction','supply_pipe_blockage','filter_blockage','pump_vol_efficiency','pump_leakage','pump_speed_loss','pump_regulator_drift']
SENSORS=['position_m','velocity_m_s','pressure_a_pa','pressure_b_pa','temperature_a_k','temperature_b_k']
roles=['train','cal','train','val','train','cal','train','val','train','cal','train','val']
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open(newline='') as f: return list(csv.DictReader(f))
rec=[]; ids=set(); seeds=set(); hashes={}
for i,role in enumerate(roles):
    root=Path(f'data/r1-chg002-data-{i}').resolve()
    ev=Path(f'evidence/r1-chg002-evidence-{i}').resolve()
    assert (ev/'revision.txt').read_text().strip()=='b28b18d97cbe82190d2a1e69094a135fcf856b8f'
    seen=set()
    for line in (ev/'dataset.sha256').read_text().splitlines():
        h,n=line.split('  ',1); p=Path(n); assert p.parts[0]=='grouped-data' and '..' not in p.parts
        rel=Path(*p.parts[1:]); f=root/rel
        assert rel not in seen and f.is_file() and f.resolve().is_relative_to(root) and sha(f)==h
        seen.add(rel)
    assert len(seen)==93 and seen=={p.relative_to(root) for p in root.rglob('*') if p.is_file()}
    hashes[str(i)]=sha(ev/'dataset.sha256')
    idx=rows(root/'scenario_index.csv'); assert len(idx)==45 and all(r['split']==role and r['finite']=='1' and r['sample_count']=='121' for r in idx)
    for row in idx:
        sid=row['scenario_id']; seed=int(row['seed']); assert sid.startswith(f'g{i:02}__') and sid not in ids and seed not in seeds
        ids.add(sid); seeds.add(seed)
        if role=='cal': continue
        name=sid.split('__')[1]; name=name.rsplit('_s',1)[0] if name not in NAMES else name; assert name in NAMES
        f=(root/row['path']).resolve(); assert f==root/'scenarios'/sid/'timeseries.csv'
        rr=rows(f); assert len(rr)==121 and all(r['scenario_id']==sid and r['split']==role for r in rr)
        assert np.allclose([float(r['time_s']) for r in rr],np.arange(121)*.01,atol=1e-8)
        rr=rr[60:]; assert all(r['measurement_'+s+'_valid']=='1' for r in rr for s in SENSORS)
        x=np.array([[float(r['measurement_'+s]) for r in rr] for s in SENSORS]+[[float(r['command_m']) for r in rr]])
        assert np.isfinite(x).all(); rec.append((role,i,sid,NAMES.index(name),x))
assert len(ids)==len(seeds)==540
tr=[r for r in rec if r[0]=='train']; va=[r for r in rec if r[0]=='val']; assert len(tr)==270 and len(va)==135
T,V=(np.array([r[4] for r in a]) for a in (tr,va)); y,Y=(np.array([r[3] for r in a]) for a in (tr,va)); g,G=(np.array([r[1] for r in a]) for a in (tr,va)); cv=list(GroupKFold(3).split(T,y,g))
assert all(set(y[a])==set(y[b])==set(range(14)) and not set(g[a])&set(g[b]) for a,b in cv)
def stats(z,physics=False):
    z=z.copy()
    if physics:
        z[:,0]-=z[:,6]; a=z[:,2].copy(); b=z[:,3].copy(); z[:,2]=a-b; z[:,3]=(a+b)/2
    return np.stack([z.mean(2),z.std(2),np.sqrt((z*z).mean(2)),z[:,:,-1]-z[:,:,0]],axis=2).reshape(len(z),-1)
X,W=stats(T,METHOD=='physics'),stats(V,METHOD=='physics')
def score(Y,p):
    r=recall_score(Y,p,labels=np.arange(14),average=None,zero_division=0)
    return dict(macro_f1=float(f1_score(Y,p,labels=np.arange(14),average='macro',zero_division=0)),balanced_accuracy=float(r.mean()),normal_recall=float(r[0]),worst_recall=float(r.min()),missed=int(((Y!=0)&(p==0)).sum()),false_alarms=int(((Y==0)&(p!=0)).sum()),wrong_fault=int(((Y!=0)&(p!=0)&(Y!=p)).sum()))
start=time.perf_counter(); info={}
if METHOD in ('raw','physics'):
    models=[('lr_C0.1',make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=3000))),('lr_C1',make_pipeline(StandardScaler(),LogisticRegression(C=1,max_iter=3000))),('rf_depth5',RandomForestClassifier(n_estimators=80,max_depth=5,random_state=17,n_jobs=1)),('rf_depthNone',RandomForestClassifier(n_estimators=80,max_depth=None,random_state=17,n_jobs=1))]
    vals=[]
    for name,m in models:
        p=np.empty(len(y),int)
        for a,b in cv: p[b]=clone(m).fit(X[a],y[a]).predict(X[b])
        vals.append(float(balanced_accuracy_score(y,p)))
    i=int(np.argmax(vals)); name,m=models[i]; m.fit(X,y); pred=m.predict(W)
    info=dict(selected=name,source_oof_scores=dict(zip([n for n,_ in models],vals)))
elif METHOD=='flaml':
    from flaml import AutoML
    def metric(X_val,y_val,estimator,labels,X_train,y_train,*args,**kwargs):
        l=1-balanced_accuracy_score(y_val,estimator.predict(X_val)); return float(l),{'balanced_error':float(l)}
    m=AutoML(); m.fit(X_train=X,y_train=y,task='classification',metric=metric,eval_method='cv',split_type='group',groups=g,n_splits=3,estimator_list=['rf','extra_tree','lgbm'],sample=False,max_iter=1000,time_budget=40,n_jobs=1,seed=17,verbose=2,log_file_name=str(OUT/'flaml.log'),log_type='all',retrain_full=True)
    pred=m.predict(W); info=dict(selected=m.best_estimator,best_config=m.best_config,source_loss=m.best_loss)
elif METHOD=='rocket':
    from aeon.transformations.collection.convolution_based import Rocket
    alphas=[.1,1.,10.,100.]
    def transform(A,B):
        mu=A.mean(axis=(0,2),keepdims=True); s=A.std(axis=(0,2),keepdims=True); s=np.where(s>0,s,1)
        A=(A-mu)/s; B=(B-mu)/s
        r=Rocket(n_kernels=10000,normalise=False,n_jobs=1,random_state=17); r.fit(A); return r.transform(A),r.transform(B)
    pp=np.empty((len(alphas),len(y)),int)
    for a,b in cv:
        A,B=transform(T[a],T[b])
        for k,alpha in enumerate(alphas): pp[k,b]=make_pipeline(StandardScaler(),RidgeClassifier(alpha=alpha)).fit(A,y[a]).predict(B)
    vals=[float(balanced_accuracy_score(y,p)) for p in pp]; alpha=alphas[int(np.argmax(vals))]
    A,B=transform(T,V); pred=make_pipeline(StandardScaler(),RidgeClassifier(alpha=alpha)).fit(A,y).predict(B); info=dict(selected_alpha=alpha,source_oof_scores=dict(zip(map(str,alphas),vals)))
else: raise ValueError(METHOD)
pred=np.asarray(pred,int)
out=dict(method=METHOD,fit_predict_seconds=time.perf_counter()-start,source_group_count=6,val_group_count=3,manifest_hashes=hashes,source_selection=info,metrics=score(Y,pred),by_group={str(i):score(Y[G==i],pred[G==i]) for i in sorted(set(G))},validation_ids=[r[2] for r in va],validation_labels=Y.tolist(),predictions=pred.tolist(),scope='existing grouped DEV; 60s process ceiling; one thread; not equal consumed time; argmax only')
(OUT/(METHOD+'.json')).write_text(json.dumps(out,indent=2,allow_nan=False,default=str))
print(METHOD,out['metrics'],flush=True)
