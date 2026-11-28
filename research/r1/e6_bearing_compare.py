"""Paderborn physical-bearing and speed holdout. Same raw waveform; separate bearing diagnosis."""
import json,sys,time
from pathlib import Path
import numpy as np
from e6_common import compare
D=Path(sys.argv[1]);O=Path(sys.argv[2]);O.mkdir(exist_ok=True,parents=True)
method=sys.argv[3]
R=[r for p in sorted(D.glob("r1-e6-bearing-*/features.json")) for r in json.loads(p.read_text())]
assert len(R)==480 and len({r["id"] for r in R})==len({r["raw_file_sha256"] for r in R})==480
g={}
for r in R:assert g.setdefault(r["bearing"],r["role"])==r["role"]
assert {k:sum(v==k for v in g.values()) for k in ("train","cal","val")}=={"train":6,"cal":3,"val":3}
# Paired source folds: GroupKFold may omit a class given equal group size.
# Use explicit stratified physical folds by ordinal through group IDs in common
# helper's GroupKFold; verify every source fold has all 3 classes.
T=[r for r in R if r["role"]=="train" and r["condition"].startswith("N15")]
C=[r for r in R if r["role"]=="cal" and r["condition"].startswith("N15")]
V=[r for r in R if r["role"]=="val"]
# Only 900 rpm target unseen speed; report same-speed results separately.
assert len(T)==180 and len(C)==90 and len(V)==120
# assign explicit sorted paired group fold IDs to two disjoint sets of 3 bearings
trainfold={"K001":0,"KA04":0,"KI04":0,"K002":1,"KA15":1,"KI14":1}
def arr(rows,key):return np.array([r[key] for r in rows])
Y=arr(V,"label");G=arr(V,"bearing")
res={}
for view in (["raw","order"] if method!="flaml" else ["raw"]):
    # Two fold groups are fixed sets of three disjoint specimens; fold scores
    # and final metrics use one whole recording, not windows.
    ans=compare(arr(T,view),arr(C,view),arr(V,view),arr(T,"label"),arr(C,"label"),Y,np.array([trainfold[r["bearing"]] for r in T]),G,0,2,method)
    from e6_common import metric
    classes=np.arange(3)
    for key in ("raw","calibrated"):
        pred=np.array(ans[key]["pred"]);risk=np.array(ans[key]["risk_pred"])
        ans[key]["by_speed"]={s:dict(argmax=metric(Y[m],pred[m],classes,0),risk=metric(Y[m],risk[m],classes,0)) for s,m in (("same_1500",np.array([r["condition"].startswith("N15") for r in V])),("held_900",np.array([r["condition"].startswith("N09") for r in V])))}
    res[view]=ans
report=dict(scope="official raw vibration_1 MAT records; 12 physical bearings 6/3/3; 10 recordings per bearing/condition, no overlapping cuts; historical public data not blind; 3 held specimens only",counts={"train":len(T),"cal":len(C),"val":len(V),"not_used_source_900":90},specimen_roles=g,validation_ids=arr(V,"id").tolist(),validation_labels=Y.tolist(),validation_bearings=G.tolist(),validation_conditions=arr(V,"condition").tolist(),method=method,results=res)
(O/f"bearing_{method}.json").write_text(json.dumps(report,indent=2,allow_nan=False,default=str));print(json.dumps({k:{"argmax":v["raw"]["argmax"],"speed":v["raw"]["by_speed"],"seconds":v["seconds"]} for k,v in res.items()},indent=2,default=str))
