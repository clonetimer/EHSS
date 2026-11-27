"""R1 E4: execute the exact public SatAgentSimulation native whole-spacecraft adapter.
Only approved observable telemetry is serialized. Metadata is isolated from feature arrays."""
import csv, hashlib, json, math, os, random, sys, time
from pathlib import Path
from importlib.metadata import version
import numpy as np
import Basilisk
import generate_whole_spacecraft_adcs_eps_dataset as src

SAT="1dc347c09fd84731aa936b84b467b3c3935fd1dd"
BASE=202611270
NAMES=("nominal","adcs_rw_bearing_seizure","adcs_rw_torque_authority_loss","adcs_rw_speed_sensor_fault")
COLS=["time_s"]+[f"adcs.rw.measured_speed_rad_s_{i}" for i in range(4)]+[f"adcs.rw.command_torque_nm_{i}" for i in range(4)]+[f"adcs.sensor.gyro_measured_body_rad_s_{x}" for x in "xyz"]+["adcs.fusion.body_rate_valid"]
ROLES=[(0,"train",0),(0,"train",3),(0,"cal",6),(1,"train",0),(1,"train",3),(1,"cal",6),(2,"val",0),(2,"val",3)]
assert version("bsk")=="2.11.0", version("bsk")
assert src.validate_timing_settings(300.,.1,.5)["expected_row_count"]==601
shard=int(sys.argv[1]); out=Path(sys.argv[2]); out.mkdir(parents=True,exist_ok=False)
mi,role,offset=ROLES[shard]
mission=src.MISSIONS[mi]
conditions={c.condition_id:c for c in src.CONDITIONS}
adapter=src.get_adapter_for_capability(src.CAPABILITY_ID)
cap=src.get_capability(src.CAPABILITY_ID).data
manifest=[]
for j in range(offset,offset+3):
    pair={}
    for label,name in enumerate(NAMES):
        spec,md=src.build_task_spec(mission,conditions[name],sample_index=j,base_seed=BASE,duration_s=300.,step_s=.1,sample_s=.5)
        # Independent amplitude bands, chosen before new results. Fixed
        # design envelope inside the repository's documented ranges.
        if label:
            rng=random.Random(md["pair_seed"]+51000000+label)
            ep=md["event_parameters"]
            ep["wheel_index"]=(j+mi)%4  # do not export as feature
            if label==1:
                ep["drag_nms"]=rng.uniform(*((.015,.020) if role=="val" else (.005,.010)))/src.RW_FRICTION_REFERENCE_SPEED_RAD_S
            elif label==2:
                ep["remaining_torque_ratio"]=rng.uniform(*((.25,.40) if role=="val" else (.50,.70)))
            elif label==3:
                ep["speed_bias_rad_s"]=rng.uniform(*((25.,30.) if role=="val" else (15.,20.)))
        assert spec["simulation"]["backend"]=="basilisk" and not spec["assurance"]["allow_proxy"]
        issues=adapter.validate(spec,cap)
        errors=[str(x) for x in issues if x.severity=="error"]
        if errors: raise ValueError(errors)
        # Paired config identity, including orbit/initial pointing and noise seed.
        phys=json.dumps(md["spacecraft_parameters"],sort_keys=True,separators=(",",":"))
        assert all(pair.get(k,phys)==phys for k in pair)
        pair[label]=phys
        t=time.monotonic()
        result=adapter.run(spec,cap)
        coverage=src._module_coverage(result.metadata)
        assert coverage["all_required_groups_present"] and coverage["no_truth_navigation_module"],coverage
        rows=result.trace_rows
        a=np.array([[float(r[c]) for c in COLS] for r in rows])
        assert a.shape==(601,len(COLS)) and np.isfinite(a).all()
        assert np.allclose(a[:,0],np.arange(601)*.5,rtol=0,atol=1e-8)
        assert np.all(a[a[:,0]>=120.,-1]==1),"invalid fused rate in frozen window"
        # Deliberate: status and failure labels are metadata, never features.
        # All executions retained; no filtering on mission success or fault response.
        sid=f"{mission.mission_id}__p{j:02d}__c{label}"
        path=out/(sid+".csv")
        with path.open("w",newline="") as f:
            w=csv.writer(f);w.writerow(COLS);w.writerows(a.tolist())
        rec=dict(id=sid,pair_id=md["pair_id"],pair_seed=md["pair_seed"],mission=md["mission_id"],role=role,label=label,condition=name,event_start_s=md["event_start_s"],event_parameters=md["event_parameters"],configuration_sha256=hashlib.sha256(phys.encode()).hexdigest(),telemetry_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),file=path.name,n_rows=len(rows),simulation_seconds=time.monotonic()-t,execution_status=result.summary.get("execution_status"),mission_status=result.summary.get("mission_status"),overall_status=result.summary.get("overall_status"),coverage=coverage,source_commit=SAT,bsk=version("bsk"))
        manifest.append(rec)
        (out/"manifest.json").write_text(json.dumps(manifest,indent=2,default=str))
        print(sid,role,"native",rec["execution_status"],rec["simulation_seconds"],flush=True)
assert len(manifest)==12
