"""Frozen E4: pair-isolated source CV, untouched joint mission/severity DEV.
All comparisons use exactly the same whitelist and fixed clock window."""
import csv,hashlib,json,os,sys,time,traceback
from pathlib import Path
import numpy as np
from sklearn.metrics import f1_score,recall_score,balanced_accuracy_score,log_loss
from sklearn.model_selection import GroupKFold
from sklearn.base import clone
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression,RidgeClassifier
from scipy.optimize import minimize_scalar
from scipy.special import softmax
ROOT=Path(sys.argv[1]); OUT=Path(sys.argv[2]);OUT.mkdir(exist_ok=True,parents=True)
METHOD=sys.argv[3]
NAMES=["normal","bearing_drag","torque_authority_loss","speed_sensor_bias"]
COLS=["time_s"]+[f"adcs.rw.measured_speed_rad_s_{i}" for i in range(4)]+[f"adcs.rw.command_torque_nm_{i}" for i in range(4)]+[f"adcs.sensor.gyro_measured_body_rad_s_{x}" for x in "xyz"]+["adcs.fusion.body_rate_valid"]
rows=[]; ids=set(); configs={}; pairs={}; hashes={}; prefix={}
for k in range(8):
    root=ROOT/f"r1-e4-observable-{k}"; m=json.loads((root/"manifest.json").read_text());assert len(m)==12
    for r in m:
        assert r["id"] not in ids and r["source_commit"]=="1dc347c09fd84731aa936b84b467b3c3935fd1dd" and r["bsk"]=="2.11.0"
        ids.add(r["id"]); g=r["pair_seed"]; label=r["label"];role=r["role"];mission=r["mission"]
        assert r["coverage"]["all_required_groups_present"] and r["coverage"]["no_truth_navigation_module"]
        assert r["n_rows"]==601 and role in ("train","cal","val")
        if label:
            e=r["event_parameters"]; v=e[{"1":"drag_nms","2":"remaining_torque_ratio","3":"speed_bias_rad_s"}[str(label)]]
            if label==1: v*=200*2*np.pi/60
            lo,hi=({1:(.015,.020),2:(.25,.40),3:(25.,30.)} if role=="val" else {1:(.005,.010),2:(.50,.70),3:(15.,20.)})[label]; assert lo<=v<=hi
            assert 84<=r["event_start_s"]<=96
        assert configs.setdefault(g,r["configuration_sha256"])==r["configuration_sha256"]
        a=pairs.setdefault(g,{"role":role,"mission":mission,"labels":[]})
        assert a["role"]==role and a["mission"]==mission; a["labels"].append(label)
        p=root/r["file"];assert p.is_file() and p.resolve().is_relative_to(root.resolve())
        h=hashlib.sha256(p.read_bytes()).hexdigest();assert h==r["telemetry_sha256"] and h not in hashes;hashes[h]=r["id"]
        with p.open() as f:
            reader=csv.reader(f);assert next(reader)==COLS
            x=np.array([[float(v) for v in z] for z in reader])
        assert x.shape==(601,13) and np.isfinite(x).all()
        assert np.allclose(x[:,0],np.arange(601)*.5,rtol=0,atol=1e-8) and np.all(x[240:,-1]==1)
        # Paired common prefix audit (0..60s, before earliest event).
        pre=x[:121,1:]
        if g in prefix:
            assert np.allclose(pre,prefix[g],rtol=1e-8,atol=1e-9),"paired telemetry prefix divergence"
        else: prefix[g]=pre
        # No labels, time of fault, severity, seed, metadata, truth, current,
        # applied torque or capacity passed to any model.
        obs=x[240:,1:12].T
        rows.append((r,obs))
assert len(rows)==96 and len(pairs)==24 and all(sorted(p["labels"])==[0,1,2,3] for p in pairs.values())
assert len(set(configs.values()))==24
assert {r["mission"] for r,_ in rows if r["role"]=="train"}=={"attitude_acquisition","steady_pointing_payload"}
assert {r["mission"] for r,_ in rows if r["role"]=="val"}=={"propulsive_maneuver"}
groups={role:sorted(g for g,p in pairs.items() if p["role"]==role) for role in ("train","cal","val")}
assert [len(groups[r]) for r in groups]==[12,6,6]
def role_data(role):
    rr=[(r,x) for r,x in rows if r["role"]==role]
    return np.array([x for r,x in rr]),np.array([r["label"] for r,x in rr]),np.array([r["pair_seed"] for r,x in rr]),[r["id"] for r,x in rr]
T,y,g,_=role_data("train"); C,c,gc,_=role_data("cal"); V,Y,G,ids_val=role_data("val")
cv=list(GroupKFold(3).split(T,y,g)); assert all(not set(g[a])&set(g[b]) and set(y[a])==set(y[b])==set(range(4)) for a,b in cv)
# Rigid balanced-wheel axial equation: J_s(dOmega/dt + g_i^T domega_B/dt) ≈ u_cmd.
# J_s=H_max/Omega_max for nominal HR16 50 Nms/6000 RPM;
# using clipped commanded torque, not fault-adjusted/applied torque.
# Nominal model mismatch and finite-difference error are explicitly retained.
AXES=np.array([[1,1,1],[1,-1,-1],[-1,1,-1],[-1,-1,1]])/np.sqrt(3)
J=50/(6000*2*np.pi/60)
def view(z,physics):
    z=z.copy()
    if physics:
        d=np.gradient(z[:,:4,:],.5,axis=2)
        db=np.gradient(z[:,8:11,:],.5,axis=2)
        z[:,4:8,:]=J*(d+np.einsum("ij,njt->nit",AXES,db))-np.clip(z[:,4:8,:],-.2,.2)
    return z
def features(z,physics=False):
    z=view(z,physics)
    return np.stack([z.mean(2),z.std(2),np.sqrt((z*z).mean(2)),z[:,:,-1]-z[:,:,0]],axis=2).reshape(len(z),-1)
def prob(m,x):
    p=m.predict_proba(x); assert p.shape==(len(x),4) and np.isfinite(p).all() and np.allclose(p.sum(1),1)
    return p
def temp(p,t):return softmax(np.log(np.maximum(p,1e-9))/t,axis=1)
def fittemp(p,y):
    res=minimize_scalar(lambda t:log_loss(y,temp(p,t),labels=np.arange(4)),bounds=(.25,8),method="bounded")
    return float(res.x) if res.fun<log_loss(y,temp(p,1.),labels=np.arange(4)) else 1.
L=np.full((4,4),2.);np.fill_diagonal(L,0); L[0,1:]=1; L[1:,0]=5
def score(y,p):
    r=recall_score(y,p,labels=np.arange(4),average=None,zero_division=0)
    return dict(macro_f1=float(f1_score(y,p,labels=np.arange(4),average="macro",zero_division=0)),balanced_accuracy=float(r.mean()),worst_class_recall=float(r.min()),per_class_recall=dict(zip(NAMES,map(float,r))),missed=int(((y!=0)&(p==0)).sum()),false_alarms=int(((y==0)&(p!=0)).sum()),wrong_fault=int(((y!=0)&(p!=0)&(p!=y)).sum()),decision_loss=float(L[y,p].sum()))
def evaluate(p):
    return {"metrics":score(Y,p),"by_pair":{str(i):score(Y[G==i],p[G==i]) for i in sorted(set(G))},"prediction":p.tolist()}
def report_prob(m,A,B):
    p,q=prob(m,A),prob(m,B); t=fittemp(p,c)
    # CAL only: predefined rejection option cost 0.75 (hypothetical).
    out={}
    for key,qq in [("raw",q),("calibrated",temp(q,t))]:
        risk=qq@L; pred=risk.argmin(1); reject=risk.min(1)>.75
        out[key]=dict(nll=float(log_loss(Y,qq,labels=np.arange(4))),brier=float(np.mean(np.sum((qq-np.eye(4)[Y])**2,axis=1))),argmax=evaluate(qq.argmax(1)),risk=evaluate(pred),rejection={"coverage":float((~reject).mean()),"unresolved_faults":int(((Y!=0)&reject).sum()),"unresolved_normals":int(((Y==0)&reject).sum()),"conditional_error":float((pred[~reject]!=Y[~reject]).mean()) if (~reject).any() else None,"assumed_total_loss":float(L[Y[~reject],pred[~reject]].sum()+.75*reject.sum()),"rejected":reject.tolist()},probabilities=qq.tolist())
    return {"temperature":t,**out}
start=time.perf_counter();info={};results={}
if METHOD in ("raw","physics"):
    X,A,B=(features(z,METHOD=="physics") for z in (T,C,V))
    candidates=[("lr_C0.1",make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=3000))),("lr_C1",make_pipeline(StandardScaler(),LogisticRegression(C=1,max_iter=3000))),("rf_depth5",RandomForestClassifier(n_estimators=80,max_depth=5,random_state=17,n_jobs=1)),("rf_depthNone",RandomForestClassifier(n_estimators=80,max_depth=None,random_state=17,n_jobs=1))]
    vals=[]
    for name,m in candidates:
        p=np.empty(len(y),int)
        for a,b in cv:p[b]=clone(m).fit(X[a],y[a]).predict(X[b])
        vals.append(float(balanced_accuracy_score(y,p)))
    selected=int(np.argmax(vals));info=dict(selected=candidates[selected][0],oof=dict(zip([n for n,_ in candidates],vals)))
    for i in sorted(set([selected,0,2])):
        name,m=candidates[i];m.fit(X,y)
        results[name]=report_prob(m,A,B)
    results["selected"]=results[candidates[selected][0]]
elif METHOD=="flaml":
    from flaml import AutoML
    X,A,B=(features(z) for z in (T,C,V))
    def metric(X_val,y_val,estimator,labels,X_train,y_train,*args,**kwargs):
        l=1-balanced_accuracy_score(y_val,estimator.predict(X_val));return float(l),{"balanced_error":float(l)}
    m=AutoML();m.fit(X_train=X,y_train=y,task="classification",metric=metric,eval_method="cv",split_type="group",groups=g,n_splits=3,estimator_list=["rf","extra_tree","lgbm"],sample=False,max_iter=1000,time_budget=40,n_jobs=1,seed=17,verbose=2,log_file_name=str(OUT/"flaml.log"),log_type="all",retrain_full=True)
    info=dict(selected=m.best_estimator,best_config=m.best_config,source_loss=m.best_loss)
    results["selected"]=report_prob(m,A,B)
elif METHOD=="rocket":
    from aeon.transformations.collection.convolution_based import Rocket
    alphas=[.1,1.,10.,100.]
    def transform(A,B):
        mu=A.mean(axis=(0,2),keepdims=True);sd=A.std(axis=(0,2),keepdims=True);sd=np.where(sd>0,sd,1)
        r=Rocket(n_kernels=10000,normalise=False,n_jobs=1,random_state=17)
        A=(A-mu)/sd;B=(B-mu)/sd;r.fit(A)
        return r.transform(A),r.transform(B)
    pp=np.empty((4,len(y)),int)
    for a,b in cv:
        A,B=transform(T[a],T[b])
        for k,alpha in enumerate(alphas):pp[k,b]=make_pipeline(StandardScaler(),RidgeClassifier(alpha=alpha)).fit(A,y[a]).predict(B)
    vals=[float(balanced_accuracy_score(y,p)) for p in pp];alpha=alphas[int(np.argmax(vals))]
    A,B=transform(T,V);pred=make_pipeline(StandardScaler(),RidgeClassifier(alpha=alpha)).fit(A,y).predict(B)
    info=dict(selected_alpha=alpha,oof=dict(zip(map(str,alphas),vals)))
    results["selected"]={"argmax":evaluate(pred)}
else:raise ValueError(METHOD)
report=dict(method=METHOD,fit_predict_seconds=time.perf_counter()-start,groups=groups,scenario_count=len(rows),pair_count=len(pairs),prefix_pass=len(prefix),file_hash_count=len(hashes),feature_whitelist=COLS[1:12],feature_dimensions=44,window_s=[120,300],source_selection=info,validation_ids=ids_val,validation_labels=Y.tolist(),results=results,scope="development joint mission+severity holdout, no blind test or flight calibration; cost assumed, no actual acquisition actions")
(OUT/(METHOD+".json")).write_text(json.dumps(report,indent=2,allow_nan=False,default=str)); print(METHOD,info,flush=True)
