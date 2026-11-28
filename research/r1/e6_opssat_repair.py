"""Historical OPSSAT P1 VAL replay; exact channel; never score TEST."""
import csv,json,hashlib,sys,time
from pathlib import Path
import numpy as np
from sklearn.preprocessing import StandardScaler,RobustScaler
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import NearestNeighbors
from sklearn.metrics import roc_auc_score,average_precision_score,f1_score,balanced_accuracy_score
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
P=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
assert hashlib.sha256(P.read_bytes()).hexdigest()=="1539b5131796c0cb723561a8be8d1ec56ea8e4be858008ff647aef25e110a8df"
with P.open() as f:
    rd=csv.DictReader(f);fields=rd.fieldnames[7:];assert rd.fieldnames[6]=="sampling" and len(fields)==18 and fields[:3]==["mean","var","std"]
    allrows=list(rd)
assert len(allrows)==2123 and len({r["segment"] for r in allrows})==2123
assert all((r["split"]=="test")== (r["official_train_flag"]=="0") for r in allrows)
rows=[r for r in allrows if r["split"]!="test"]
assert len(rows)==1594 and all(r["fault_label"]=="0" for r in rows if r["split"] in ("train","cal"))
V=[r for r in rows if r["split"]=="val"];Y=np.array([int(r["fault_label"]) for r in V]);ids=[r["segment"] for r in V]
def mat(r):return np.array([[float(z[k]) for k in fields] for z in r])
def fit_score(A,name):
    # all imputers/scalers fit normal TRAIN only; features are official summary features.
    med=np.nanmedian(np.where(np.isfinite(A),A,np.nan),axis=0);med=np.where(np.isfinite(med),med,0)
    clean=lambda x:np.where(np.isfinite(x),x,med)
    a=clean(A)
    if name=="meanstd_max":
        mu=a[:,[0,2]].mean(0);sd=a[:,[0,2]].std(0);sd=np.where(sd>1e-20,sd,1e-20)
        return lambda x:np.abs((clean(x)[:,[0,2]]-mu)/sd).max(1)
    sc=StandardScaler().fit(a);a=sc.transform(a)
    if name.startswith("pca"):
        n=min(a.shape[1]-1,a.shape[0]-1,int(name[3:]));m=PCA(n_components=n,random_state=17).fit(a)
        return lambda x:np.mean((sc.transform(clean(x))-m.inverse_transform(m.transform(sc.transform(clean(x)))))**2,axis=1)
    if name=="iforest":
        m=IsolationForest(n_estimators=100,random_state=17,n_jobs=1).fit(a);return lambda x:-m.score_samples(sc.transform(clean(x)))
    m=NearestNeighbors(n_neighbors=min(5,len(a))).fit(a);return lambda x:m.kneighbors(sc.transform(clean(x)))[0].mean(1)
methods=["meanstd_max","pca3","pca8","iforest","knn"]
# No TRAIN anomalies, so supervised search impossible under the inherited role
# contract. Compare fixed normal-only candidates, not pick winner on VAL.
support={};res={}
for name in methods:
    start=time.perf_counter();p=np.full(len(V),np.nan);scores=np.full(len(V),np.nan)
    for ch in sorted({r["channel"] for r in rows}):
        T=[r for r in rows if r["channel"]==ch and r["split"]=="train"];C=[r for r in rows if r["channel"]==ch and r["split"]=="cal"];ix=[i for i,r in enumerate(V) if r["channel"]==ch]
        support[ch]=dict(train=len(T),cal=len(C),val=len(ix))
        if len(T)<20 or len(C)<20 or not ix:continue
        f=fit_score(mat(T),name);a=f(mat(C));v=f(mat([V[i] for i in ix]))
        assert np.isfinite(a).all() and np.isfinite(v).all()
        p[ix]=(1+(a[None]>=v[:,None]).sum(1))/(1+len(a));scores[ix]=v
    ok=np.isfinite(p);pred=(p<=.1).astype(int)
    ans=dict(seconds=time.perf_counter()-start,coverage=float(ok.mean()),roc_auc=float(roc_auc_score(Y[ok],-p[ok])),average_precision=float(average_precision_score(Y[ok],-p[ok])),f1=float(f1_score(Y[ok],pred[ok])),balanced_accuracy=float(balanced_accuracy_score(Y[ok],pred[ok])),miss=int(((Y==1)&ok&(pred==0)).sum()),false=int(((Y==0)&ok&(pred==1)).sum()),unresolved_anomalies=int(((Y==1)&~ok).sum()),unresolved_normals=int(((Y==0)&~ok).sum()),normal_fpr=float(((Y==0)&ok&(pred==1)).sum()/((Y==0)&ok).sum()),by_channel={})
    for ch in support:
        j=np.array([r["channel"]==ch for r in V]);mask=j&ok;ans["by_channel"][ch]=dict(n=int(j.sum()),supported=int(mask.sum()),miss=int((j&ok&(Y==1)&(pred==0)).sum()),false=int((j&ok&(Y==0)&(pred==1)).sum()),unresolved_anomalies=int((j&~ok&(Y==1)).sum()))
    ans["pvalues"]=[float(x) if np.isfinite(x) else None for x in p];ans["pred"]=[int(x) if v else None for x,v in zip(pred,ok)];res[name]=ans
report=dict(scope="historical VAL only; official TEST 529 excluded; normal-only candidates (no TRAIN anomaly labels); no root truth or new observations",counts={"train":876,"cal":208,"val":510,"official_test_excluded":529},feature_columns=fields,support=support,ids=ids,labels=Y.tolist(),results=res)
(out/"opssat.json").write_text(json.dumps(report,indent=2,allow_nan=False));print(json.dumps({k:{a:b for a,b in v.items() if a not in ("pvalues","pred","by_channel")} for k,v in res.items()},indent=2))
