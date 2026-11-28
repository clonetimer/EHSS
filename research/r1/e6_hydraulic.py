"""Raw UCI cycle audit and comparison on the historic DOR nuisance-group split."""
import csv,hashlib,io,json,sys,zipfile
from pathlib import Path
import numpy as np
from e6_common import compare
archive=Path(sys.argv[1]);dor=Path(sys.argv[2]);out=Path(sys.argv[3]);target=sys.argv[4];method=sys.argv[5];out.mkdir(exist_ok=True,parents=True)
PINS={"pump":"311191a4f27d3040d8a2d5c9ad5cf233a113e1ac5e8d78a6fd180dae6993613c","accumulator":"e46e804802a7258903f3f2d7ed51efac0cda2ed3d21ae5da993e1e7cb693c88d"}
raw=dor/f"examples/hydraulic_{target}/hydraulic_{target}_features.csv"
assert hashlib.sha256(raw.read_bytes()).hexdigest()==PINS[target]
with raw.open() as f:rows=list(csv.DictReader(f))
assert len(rows)==1449
# Archive may contain inner zip or flat files. No path extraction.
z=zipfile.ZipFile(archive)
if not any(Path(n).name=="profile.txt" for n in z.namelist()):
    nested=[n for n in z.namelist() if n.lower().endswith(".zip")];assert len(nested)==1
    z=zipfile.ZipFile(io.BytesIO(z.read(nested[0])))
files={Path(n).name:n for n in z.namelist() if not n.endswith("/")}
def load(n):return np.loadtxt(io.BytesIO(z.read(files[n])))
prof=load("profile.txt").astype(int);assert prof.shape==(2205,5) and (prof[:,4]==0).sum()==1449
signals=["PS1","PS2","PS3","PS4","PS5","PS6","EPS1","FS1","FS2","TS1","TS2","TS3","TS4","VS1"]
features=[];means=[]
for s in signals:
    a=load(s+".txt");assert a.shape[0]==2205 and a.shape[1]%60==0 and np.isfinite(a).all()
    means.append(a.mean(1));features.append(a.reshape(2205,60,-1).mean(2))
data=np.stack(features,axis=1);means=np.stack(means,axis=1)
# Map by measured PS1/PS2/PS3/FS1 means, not labels or row order.
idxs=[0,1,2,7]; stable=np.flatnonzero(prof[:,4]==0);ids=[];used=set()
for r in rows:
    v=np.array([float(r[signals[i]+"__mean"]) for i in idxs])
    match=stable[np.all(np.isclose(means[stable][:,idxs],v,rtol=1e-6,atol=1e-8),axis=1)]
    assert len(match)==1,(r.get("sample_id"),len(match))
    k=int(match[0]);assert k not in used;used.add(k);ids.append(k)
    assert int(r["fault_label"])==prof[k,2 if target=="pump" else 3]
assert used==set(stable)
# Mapping audit includes all stable roles; model and scoring exclude historical TEST.
rows2=[(r,i) for r,i in zip(rows,ids) if r["split"]!="test"]
roles={};grole={}
for r,i in rows2:
    role=r["split"];assert role in ("train","cal","val")
    g=r["split_group"];assert grole.setdefault(g,role)==role
    roles.setdefault(role,[]).append((r,i))
for r in rows:
    assert grole.setdefault(r["split_group"],r["split"])==r["split"]
def view(a,physics):
    a=a.copy()
    if physics:
        # Engineering contrasts, not certified hydraulic topology or physical power.
        a[:,1]=a[:,0]-a[:,1];a[:,3]=a[:,2]-a[:,3];a[:,8]=a[:,7]-a[:,8];a[:,10]=a[:,9]-a[:,10]
    return np.stack([a.mean(2),a.std(2),np.sqrt((a*a).mean(2)),a[:,:,-1]-a[:,:,0]],axis=2).reshape(len(a),-1)
def role(r,physics):
    a=roles[r];return view(data[[i for _,i in a]],physics),np.array([int(z["fault_label"]) for z,_ in a]),np.array([z["split_group"] for z,_ in a])
res={};views=["raw","contrast"] if method!="flaml" else ["raw"]
for name in views:
    (X,y,g),(C,c,_),(V,Y,G)=(role(r,name=="contrast") for r in ("train","cal","val"))
    res[name]=compare(X,C,V,y,c,Y,g,G,0 if target=="pump" else 130,min(3,len(set(g))),method)
report=dict(scope="single real rig; historical nuisance-group roles, no physical-entity generalization; TEST not fitted/scored; stable only",target=target,method=method,official_archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),mapping_count=len(ids),counts={k:len(v) for k,v in roles.items()},groups={k:len({r["split_group"] for r,i in v}) for k,v in roles.items()},test_excluded=len(rows)-len(rows2),feature_channels=signals,feature_dimensions=56,validation_ids=[r["sample_id"] for r,i in roles["val"]],validation_labels=Y.tolist(),results=res)
(out/f"hydraulic_{target}_{method}.json").write_text(json.dumps(report,indent=2,allow_nan=False,default=str));print(json.dumps({k:{z:v[z] for z in ("seconds","selection","temperature")} | {"argmax":v["raw"]["argmax"],"cal_risk":v["calibrated"]["risk"],"cal_loss":v["calibrated"]["risk_loss"]} for k,v in res.items()},indent=2,default=str))
