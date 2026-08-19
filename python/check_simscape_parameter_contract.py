#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, math
from pathlib import Path
from ehss_ctypes import EhssThermalLiquidSession, TlParameter

MAP = {
    "valve_deadzone_current_a": TlParameter.VALVE_DEADZONE_CURRENT,
    "valve_natural_frequency_rad_s": TlParameter.VALVE_NATURAL_FREQUENCY,
    "valve_dc_gain_m_a": TlParameter.VALVE_DC_GAIN,
    "valve_max_spool_m": TlParameter.VALVE_MAX_SPOOL,
    "supply_pipe_diameter_m": TlParameter.SUPPLY_PIPE_DIAMETER,
    "return_pipe_diameter_m": TlParameter.RETURN_PIPE_DIAMETER,
    "a_pipe_diameter_m": TlParameter.A_PIPE_DIAMETER,
    "b_pipe_diameter_m": TlParameter.B_PIPE_DIAMETER,
    "actuator_internal_leakage_m3_s_pa": TlParameter.ACTUATOR_INTERNAL_LEAKAGE,
    "actuator_coulomb_force_n": TlParameter.ACTUATOR_COULOMB_FRICTION,
    "actuator_breakaway_force_n": TlParameter.ACTUATOR_BREAKAWAY_FRICTION,
    "actuator_viscous_n_s_m": TlParameter.ACTUATOR_VISCOUS_FRICTION,
    "relief_cracking_pressure_pa": TlParameter.RELIEF_CRACKING_PRESSURE,
    "relief_maximum_area_m2": TlParameter.RELIEF_MAXIMUM_AREA,
    "makeup_maximum_area_m2": TlParameter.MAKEUP_MAXIMUM_AREA,
    "supply_pressure_before_pa": TlParameter.SUPPLY_PRESSURE_BEFORE,
    "supply_pressure_after_pa": TlParameter.SUPPLY_PRESSURE_AFTER,
    "position_controller_a_per_m": TlParameter.POSITION_CONTROLLER_GAIN,
    "valve_area_gradient_m": TlParameter.VALVE_AREA_GRADIENT,
    "actuator_area_m2": TlParameter.ACTUATOR_AREA_A,
    "actuator_mass_kg": TlParameter.ACTUATOR_MASS,
}

def main() -> int:
    ap=argparse.ArgumentParser(); ap.add_argument('--library',required=True,type=Path); ap.add_argument('--contract',required=True,type=Path); ap.add_argument('--output',type=Path)
    args=ap.parse_args(); contract=json.loads(args.contract.read_text()); expected=contract['exact_parameter_parity']; rows=[]; ok=True
    with EhssThermalLiquidSession(args.library) as session:
        for name,param in MAP.items():
            actual=session.get_parameter(param); target=float(expected[name]); passed=math.isclose(actual,target,rel_tol=1e-12,abs_tol=1e-15); ok &= passed
            rows.append({'parameter':name,'expected':target,'actual':actual,'passed':passed})
    report={'schema_version':'ehss-simscape-parameter-check/1.0','passed':ok,'results':rows,'not_checked_by_c_api':[]}
    text=json.dumps(report,indent=2)
    if args.output: args.output.parent.mkdir(parents=True,exist_ok=True); args.output.write_text(text)
    print(text); return 0 if ok else 2
if __name__=='__main__': raise SystemExit(main())
