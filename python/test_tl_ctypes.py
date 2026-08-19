#!/usr/bin/env python3
from pathlib import Path
import numpy as np
from ehss_ctypes import EhssThermalLiquidSession

root = Path(__file__).resolve().parents[1]
with EhssThermalLiquidSession(root / "build" / "libehss.so") as session:
    x0, z0 = session.state()
    assert x0.shape == (26,) and z0.shape == (4,)
    assert np.all(np.isfinite(x0)) and np.all(np.isfinite(z0))
    report = session.step_fixed(1e-5)
    assert report["accepted"] and report["newton_converged"]
    x1, z1 = session.state()
    assert session.time > 0.0
    assert np.all(np.isfinite(x1)) and np.all(np.isfinite(z1))
    diagnostics = session.diagnostics()
    assert diagnostics.shape == (63,) and np.all(np.isfinite(diagnostics))
    session.reset()
    assert session.time == 0.0
print("Thermal Liquid ctypes session: PASS")
