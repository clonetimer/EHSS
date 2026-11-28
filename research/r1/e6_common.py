"""Frozen E6 shared supervised baseline. Source group folds; CAL-only scaling."""
import numpy as np, time
from sklearn.base import clone
from sklearn.metrics import f1_score,recall_score,balanced_accuracy_score,log_loss
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from scipy.special import softmax
from scipy.optimize import minimize_scalar
def model(k):
    if k.startswith("lr"):return make_pipeline(StandardScaler(),LogisticRegression(C=float(k[2:]),max_iter=3000))
    return RandomForestClassifier(n_estimators=100,max_depth=5 if k=="rf5" else None,random_state=17,n_jobs=1)
def select(X,y,g,folds):
    ks=("lr0.1","lr1.0","rf5","rfNone")
    cv=list(GroupKFold(folds).split(X,y,g))
    assert all(not set(g[a])&set(g[b]) and set(y[a])==set(np.unique(y)) for a,b in cv)
    scores=[]
    for k in ks:
        p=np.empty(len(y),int)
        for a,b in cv:p[b]=model(k).fit(X[a],y[a]).predict(X[b])
        scores.append(float(f1_score(y,p,labels=np.unique(y),average="macro",zero_division=0)))
    k=ks[int(np.argmax(scores))];return model(k).fit(X,y),dict(selected=k,source_oof=dict(zip(ks,scores)),folds=folds)
def probs(m,X,classes):
    p=m.predict_proba(X);assert np.array_equal(m.classes_,classes) and np.isfinite(p).all()
    return p
def calibrate(p,y,classes):
    z=np.log(np.maximum(p,1e-9))
    obj=lambda t:log_loss(y,softmax(z/t,axis=1),labels=classes)
    r=minimize_scalar(obj,bounds=(.25,8),method="bounded")
    return float(r.x) if r.fun<obj(1.) else 1.
def metric(y,p,classes,normal):
    rr=recall_score(y,p,labels=classes,average=None,zero_division=0)
    return dict(n=len(y),macro_f1=float(f1_score(y,p,labels=classes,average="macro",zero_division=0)),balanced_accuracy=float(rr.mean()),worst_recall=float(rr.min()),per_class_recall=dict(zip(map(str,classes),map(float,rr))),miss=int(((y!=normal)&(p==normal)).sum()),false=int(((y==normal)&(p!=normal)).sum()),wrong=int(((y!=normal)&(p!=normal)&(y!=p)).sum()))
def report(p,y,classes,normal):
    L=np.full((len(classes),len(classes)),2.);np.fill_diagonal(L,0)
    i=list(classes).index(normal);L[i,:]=1;L[:,i]=5;L[i,i]=0
    pred=classes[p.argmax(1)]; risk=p@L;d=classes[risk.argmin(1)];reject=risk.min(1)>.75
    idx=np.searchsorted(classes,y);di=np.searchsorted(classes,d)
    one=np.eye(len(classes))[idx]
    return dict(nll=float(log_loss(y,p,labels=classes)),brier=float(np.mean(np.sum((p-one)**2,axis=1))),argmax=metric(y,pred,classes,normal),risk=metric(y,d,classes,normal),risk_loss=float(L[idx,di].sum()),rejection=dict(coverage=float((~reject).mean()),unresolved_faults=int(((y!=normal)&reject).sum()),unresolved_normals=int(((y==normal)&reject).sum()),accepted_error=float((y[~reject]!=d[~reject]).mean()) if (~reject).any() else None,assumed_loss=float(L[idx[~reject],di[~reject]].sum()+.75*reject.sum())),pred=pred.tolist(),risk_pred=d.tolist(),rejected=reject.tolist(),prob=p.tolist())
def compare(X,C,V,y,c,Y,g,groups,normal,folds,method):
    start=time.perf_counter();classes=np.unique(y)
    assert set(c)==set(Y)==set(classes)
    if method=="search":m,info=select(X,y,g,folds)
    elif method=="flaml":
        from flaml import AutoML
        def objective(X_val,y_val,estimator,labels,X_train,y_train,*a,**kw):
            loss=1-f1_score(y_val,estimator.predict(X_val),labels=classes,average="macro",zero_division=0)
            return float(loss),{"macro_error":float(loss)}
        m=AutoML();m.fit(X_train=X,y_train=y,task="classification",metric=objective,eval_method="cv",split_type="group",groups=g,n_splits=folds,estimator_list=["rf","extra_tree","lgbm"],sample=False,max_iter=1000,time_budget=30,n_jobs=1,seed=17,verbose=0,retrain_full=True)
        info=dict(selected=m.best_estimator,best_config=m.best_config,source_loss=m.best_loss)
    else:m=model(method).fit(X,y);info=dict(selected=method)
    p=probs(m,C,classes);q=probs(m,V,classes);t=calibrate(p,c,classes)
    qq=softmax(np.log(np.maximum(q,1e-9))/t,axis=1)
    return dict(selection=info,seconds=time.perf_counter()-start,temperature=t,raw=report(q,Y,classes,normal),calibrated=report(qq,Y,classes,normal),groups={str(i):metric(Y[groups==i],classes[q[groups==i].argmax(1)],classes,normal) for i in np.unique(groups)})
