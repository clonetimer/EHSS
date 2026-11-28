"""Extract one physical Paderborn bearing's official MAT recordings. No raw data in artifact."""
import csv,hashlib,json,re,subprocess,sys,time
from pathlib import Path
import numpy as np
from scipy.io import loadmat
from scipy.signal import welch,butter,sosfiltfilt,hilbert
from scipy.stats import kurtosis,skew
B=sys.argv[1];root=Path(sys.argv[2]);out=Path(sys.argv[3]);out.mkdir(exist_ok=True,parents=True)
# Four bearings/class, separate roles fixed before source access.
ROSTER={"K001":(0,"train"),"K002":(0,"train"),"K003":(0,"cal"),"K004":(0,"val"),"KA04":(1,"train"),"KA15":(1,"train"),"KA16":(1,"cal"),"KA22":(1,"val"),"KI04":(2,"train"),"KI14":(2,"train"),"KI16":(2,"cal"),"KI18":(2,"val")}
label,role=ROSTER[B];FS=64000
def bands(f,p,edges):
    return [float(np.log10(max(np.sum(p[(f>=a)&(f<b)]),1e-30))) for a,b in zip(edges[:-1],edges[1:])]
def clock(root,x,channel):
    # Prefer the actual associated MATLAB X axis. A missing or non-time axis
    # is explicitly recorded; the nominal 64 kHz source specification remains
    # an assumption in that case. Never choose an axis using class labels.
    xs=root.get("X",[])
    if isinstance(xs,dict):xs=[xs]
    choices=[]
    for k,item in enumerate(xs):
        if not isinstance(item,dict):continue
        try:t=np.asarray(item.get("Data",[]),dtype=float).squeeze()
        except (ValueError,TypeError):continue
        if t.ndim!=1 or len(t)!=len(x) or not np.isfinite(t).all():continue
        dt=np.diff(t)
        if not (dt>0).all():continue
        step=float(np.median(dt))
        rate=1./step
        if not (.98*FS<=rate<=1.02*FS):continue
        if np.max(np.abs(dt-step))>max(1e-9,step*.01):continue
        choices.append((k,rate,float(t[-1]-t[0])))
    if choices:
        # Multiple matching time axes must agree; otherwise stop.
        assert np.ptp([a[1] for a in choices])<FS*.0001, choices
        k,rate,duration=choices[0]
        return rate,duration,"matched_mat_time_axis",k
    return float(FS),float((len(x)-1)/FS),"nominal_rate_unverified",None
def extract(x,rpm,fs):
    # A full finite one-dimensional waveform with enough samples for the
    # frozen Welch segment. Duration is audited, not used to exclude long
    # records or as a feature; no padding, cropping, or window duplication.
    assert x.ndim==1 and len(x)>=32768 and np.isfinite(x).all(), (x.shape,int(np.isfinite(x).sum()))
    x=x-x.mean();rms=np.sqrt(np.mean(x*x));assert rms>0
    env=np.abs(hilbert(sosfiltfilt(butter(4,[2000,20000],btype="bandpass",fs=fs,output="sos"),x)))
    env=env-env.mean()
    f,p=welch(env,fs,nperseg=32768,noverlap=16384)
    stats=[np.log10(rms),np.log10(np.max(np.abs(x))),float(kurtosis(x)),float(skew(x)),float(np.max(np.abs(x))/rms),float(np.mean(np.abs(x))/rms)]
    # Identical signal preprocessing, envelope and number of spectral bins.
    # Fixed Hz at 1500 rpm source versus shaft-order bands across speeds.
    edges=np.array([0,1.5,3,4.5,6,8,12,20,40,80,160,320,640])*25.
    raw=stats+bands(f,p,edges);order=stats+bands(f,p,edges*(rpm/1500.))
    return raw,order
records=[]
for path in sorted(root.rglob("*.mat")):
    m=re.fullmatch(r"(N\d\d_M\d\d_F\d\d)_(K[AIB]?\d\d\d)_(\d+)\.mat",path.name)
    # Paderborn damaged IDs KA04 / KI04 are two digits, healthy K001 three.
    if m is None:m=re.fullmatch(r"(N\d\d_M\d\d_F\d\d)_(K(?:[AI]\d\d|\d\d\d))_(\d+)\.mat",path.name)
    assert m and m[2]==B,path.name
    cond=m[1];rep=int(m[3]);assert cond in ("N15_M07_F10","N09_M07_F10","N15_M01_F10","N15_M07_F04") and 1<=rep<=20
    # Fixed first ten complete recordings per setting; never cut across roles.
    if rep>10:continue
    h=hashlib.sha256(path.read_bytes()).hexdigest()
    mat=loadmat(path,simplify_cells=True);key=path.stem;assert key in mat
    entries=mat[key]["Y"];assert isinstance(entries,(list,np.ndarray))
    candidates=[e for e in entries if isinstance(e,dict) and str(e.get("Name","")).strip().lower()=="vibration_1"]
    assert len(candidates)==1,[(str(e.get("Name")),np.asarray(e.get("Data")).shape) for e in entries if isinstance(e,dict)]
    x=np.asarray(candidates[0]["Data"],dtype=float).squeeze()
    assert x.ndim==1 and len(x)>=32768
    fs,duration,clock_status,axis_index=clock(mat[key],x,candidates[0])
    raw,order=extract(x,1500 if cond.startswith("N15") else 900,fs)
    records.append(dict(id=key,bearing=B,role=role,label=label,condition=cond,repeat=rep,sample_count=len(x),duration_s=duration,sampling_hz=fs,clock_status=clock_status,axis_index=axis_index,raw_file_sha256=h,raw=raw,order=order))
assert len(records)==40 and len({r["id"] for r in records})==40 and len({r["raw_file_sha256"] for r in records})==40
assert {(r["condition"],r["repeat"]) for r in records}=={(c,i) for c in ("N15_M07_F10","N09_M07_F10","N15_M01_F10","N15_M07_F04") for i in range(1,11)}
(out/"features.json").write_text(json.dumps(records,indent=2,allow_nan=False));print(B,len(records),"actual MAT records")
