from pathlib import Path
from ehss_ctypes import (
    EhssThermalLiquidSession, FaultEvent, FaultMode, FaultProfile,
    FaultTarget, TlParameter,
)

library = Path(__file__).resolve().parents[1] / "build" / "libehss.so"
with EhssThermalLiquidSession(library) as session:
    session.set_parameter(TlParameter.ACTUATOR_INTERNAL_LEAKAGE, 2e-12)
    session.add_fault(FaultEvent(
        id="cylinder_leakage_ramp",
        target=FaultTarget.ACTUATOR,
        mode=FaultMode.INTERNAL_LEAKAGE,
        profile=FaultProfile.RAMP,
        start_time_s=0.05,
        end_time_s=-1.0,
        severity=0.6,
    ))
    while session.time < 0.2:
        session.step_fixed(1e-5)
    x, z = session.state()
    print({"time": session.time, "active_faults": session.active_fault_ids,
           "position_m": x[12], "pressure_a_pa": x[8], "pressure_b_pa": x[9]})
