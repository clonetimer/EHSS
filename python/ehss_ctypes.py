"""Minimal ctypes wrapper for the EHSS C ABI reusable model handle."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
import numpy as np


class FaultTarget(IntEnum):
    DIRECTIONAL_VALVE=0; SUPPLY_PIPE=1; RETURN_PIPE=2; A_PIPE=3; B_PIPE=4; ACTUATOR=5
    RELIEF_VALVE=6; MAKEUP_A=7; MAKEUP_B=8; PRESSURE_SOURCE=9; SUPPLY_FILTER=10
    SUPPLY_ACCUMULATOR=11; FLUID=12; POSITION_SENSOR=13; VELOCITY_SENSOR=14
    PRESSURE_A_SENSOR=15; PRESSURE_B_SENSOR=16; TEMPERATURE_A_SENSOR=17; TEMPERATURE_B_SENSOR=18
    SUPPLY_PUMP=19; PUMP_MOTOR=20; PUMP_REGULATOR=21; SUPPLY_PRESSURE_SENSOR=22
    SUPPLY_FLOW_SENSOR=23; VALVE_SPOOL_SENSOR=24; VALVE_CURRENT_SENSOR=25; PUMP_SPEED_SENSOR=26

class FaultMode(IntEnum):
    INTERNAL_LEAKAGE=0; EXTERNAL_LEAKAGE=1; DEADZONE_INCREASE=2; BANDWIDTH_LOSS=3
    GAIN_LOSS=4; STUCK=5; BLOCKAGE=6; FRICTION_INCREASE=7; SETPOINT_DRIFT=8
    CAPACITY_LOSS=9; SUPPLY_PRESSURE_LOSS=10; AIR_INGRESS=11; PRECHARGE_LOSS=12
    BIAS=13; SCALE=14; NOISE=15; DROPOUT=16; DELAY=17; QUANTIZATION=18; DRIFT=19
    VOLUMETRIC_EFFICIENCY_LOSS=20; MECHANICAL_EFFICIENCY_LOSS=21; SPEED_LOSS=22
    LEAKAGE_INCREASE=23; COIL_RESISTANCE_INCREASE=24; HYSTERESIS_INCREASE=25
    SPRING_DRIFT=26; ASYMMETRY_INCREASE=27; SPOOL_FRICTION_INCREASE=28; REGULATOR_DRIFT=29

class FaultProfile(IntEnum):
    STEP=0; RAMP=1; EXPONENTIAL=2; PULSE=3; INTERMITTENT=4

class TlParameter(IntEnum):
    VALVE_LEAKAGE_AREA=0; VALVE_DEADZONE_CURRENT=1; VALVE_NATURAL_FREQUENCY=2
    VALVE_DC_GAIN=3; VALVE_MAX_SPOOL=4; SUPPLY_PIPE_DIAMETER=5; RETURN_PIPE_DIAMETER=6
    A_PIPE_DIAMETER=7; B_PIPE_DIAMETER=8; ACTUATOR_INTERNAL_LEAKAGE=9
    ACTUATOR_COULOMB_FRICTION=10; ACTUATOR_BREAKAWAY_FRICTION=11
    ACTUATOR_VISCOUS_FRICTION=12; RELIEF_CRACKING_PRESSURE=13; RELIEF_MAXIMUM_AREA=14
    MAKEUP_MAXIMUM_AREA=15; SUPPLY_PRESSURE_BEFORE=16; SUPPLY_PRESSURE_AFTER=17
    POSITION_CONTROLLER_GAIN=18; VALVE_NODE_VOLUME=19; VALVE_AREA_GRADIENT=20
    ACTUATOR_AREA_A=21; ACTUATOR_AREA_B=22; ACTUATOR_MASS=23
    ACTUATOR_EXTERNAL_LEAKAGE_A=24; ACTUATOR_EXTERNAL_LEAKAGE_B=25
    ENTRAINED_AIR_FRACTION=26; FILTER_ENABLED=27; FILTER_CLEAN_PRESSURE_DROP=28
    FILTER_NOMINAL_FLOW=29; ACCUMULATOR_ENABLED=30; ACCUMULATOR_PRECHARGE_PRESSURE=31
    ACCUMULATOR_GAS_VOLUME=32; ACCUMULATOR_MAX_FLUID_VOLUME=33
    ACCUMULATOR_PORT_RESISTANCE=34; ACCUMULATOR_MAXIMUM_FLOW=35
    PUMP_ENABLED=36; PUMP_DISPLACEMENT=37; PUMP_NOMINAL_SPEED=38
    PUMP_VOLUMETRIC_EFFICIENCY=39; PUMP_MECHANICAL_EFFICIENCY=40
    PUMP_INTERNAL_LEAKAGE=41; PUMP_OUTLET_VOLUME=42; PUMP_REGULATOR_GAIN=43
    VALVE_DETAILED_DYNAMICS_ENABLED=44; VALVE_COIL_RESISTANCE=45
    VALVE_COIL_INDUCTANCE=46; VALVE_FORCE_CONSTANT=47; VALVE_SPOOL_MASS=48
    VALVE_CENTERING_SPRING=49; VALVE_SPOOL_FRICTION=50; VALVE_OVERLAP_PA=51
    VALVE_OVERLAP_PB=52; VALVE_OVERLAP_AT=53; VALVE_OVERLAP_BT=54


@dataclass(frozen=True)
class FaultEvent:
    id: str
    target: FaultTarget
    mode: FaultMode
    profile: FaultProfile = FaultProfile.STEP
    start_time_s: float = 0.0
    end_time_s: float = -1.0
    severity: float = 1.0
    value: float = 0.0
    time_constant_s: float = 0.25
    period_s: float = 0.25
    duty_cycle: float = 0.5
    seed: int = 0


class EhssModel:
    def __init__(self, library: str | Path, configuration: int):
        self._lib = ctypes.CDLL(str(Path(library).resolve()))
        ptr = ctypes.POINTER(ctypes.c_double)
        self._lib.ehss_last_error.restype = ctypes.c_char_p
        self._lib.ehss_model_create.argtypes = [ctypes.c_int]
        self._lib.ehss_model_create.restype = ctypes.c_void_p
        self._lib.ehss_model_destroy.argtypes = [ctypes.c_void_p]
        self._lib.ehss_model_initial_state.argtypes = [ctypes.c_void_p, ptr]
        self._lib.ehss_model_rhs.argtypes = [ctypes.c_void_p, ptr, ptr, ptr]
        self._lib.ehss_model_rk4_step.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_double, ptr, ptr, ptr]
        self._handle = self._lib.ehss_model_create(configuration)
        if not self._handle:
            raise RuntimeError(self._error())

    def _error(self) -> str:
        raw = self._lib.ehss_last_error()
        return raw.decode("utf-8", errors="replace") if raw else "unknown EHSS error"

    @staticmethod
    def _array(values, size: int) -> np.ndarray:
        array = np.asarray(values, dtype=np.float64)
        if array.shape != (size,):
            raise ValueError(f"expected shape ({size},), got {array.shape}")
        return np.ascontiguousarray(array)

    def initial_state(self) -> np.ndarray:
        state = np.empty(6, dtype=np.float64)
        code = self._lib.ehss_model_initial_state(self._handle, state.ctypes.data_as(ctypes.POINTER(ctypes.c_double)))
        if code != 0:
            raise RuntimeError(self._error())
        return state

    def rhs(self, state, external_input) -> np.ndarray:
        state = self._array(state, 6)
        external_input = self._array(external_input, 4)
        derivative = np.empty(6, dtype=np.float64)
        code = self._lib.ehss_model_rhs(
            self._handle,
            state.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            external_input.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            derivative.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        )
        if code != 0:
            raise RuntimeError(self._error())
        return derivative

    def step(self, time: float, dt: float, state, external_input) -> np.ndarray:
        state = self._array(state, 6)
        external_input = self._array(external_input, 4)
        next_state = np.empty(6, dtype=np.float64)
        code = self._lib.ehss_model_rk4_step(
            self._handle,
            float(time),
            float(dt),
            state.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            external_input.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            next_state.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        )
        if code != 0:
            raise RuntimeError(self._error())
        return next_state

    def close(self):
        if self._handle:
            self._lib.ehss_model_destroy(self._handle)
            self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


class _TlStepReport(ctypes.Structure):
    _fields_ = [
        ("accepted", ctypes.c_int),
        ("attempted_step", ctypes.c_double),
        ("suggested_step", ctypes.c_double),
        ("error_norm", ctypes.c_double),
        ("newton_converged", ctypes.c_int),
        ("newton_iterations", ctypes.c_size_t),
        ("newton_residual_norm", ctypes.c_double),
    ]


class _FaultEventC(ctypes.Structure):
    _fields_ = [
        ("id", ctypes.c_char * 64),
        ("target", ctypes.c_int),
        ("mode", ctypes.c_int),
        ("profile", ctypes.c_int),
        ("start_time_s", ctypes.c_double),
        ("end_time_s", ctypes.c_double),
        ("severity", ctypes.c_double),
        ("value", ctypes.c_double),
        ("time_constant_s", ctypes.c_double),
        ("period_s", ctypes.c_double),
        ("duty_cycle", ctypes.c_double),
        ("seed", ctypes.c_ulonglong),
    ]

    @classmethod
    def from_python(cls, event: FaultEvent):
        if not 0.0 <= event.severity <= 1.0:
            raise ValueError("fault severity must be in [0,1]")
        encoded = event.id.encode("utf-8")
        if len(encoded) >= 64:
            raise ValueError("fault id must be shorter than 64 UTF-8 bytes")
        result = cls()
        result.id = encoded
        result.target = int(event.target)
        result.mode = int(event.mode)
        result.profile = int(event.profile)
        result.start_time_s = float(event.start_time_s)
        result.end_time_s = float(event.end_time_s)
        result.severity = float(event.severity)
        result.value = float(event.value)
        result.time_constant_s = float(event.time_constant_s)
        result.period_s = float(event.period_s)
        result.duty_cycle = float(event.duty_cycle)
        result.seed = int(event.seed)
        return result


class EhssThermalLiquidSession:
    """ctypes wrapper for the componentized Thermal Liquid DAE session."""

    differential_count = 26
    algebraic_count = 4
    input_count = 4
    diagnostic_count = 63
    diagnostic_names = ("q_pa","q_pb","q_at","q_bt","q_p_total","q_a_line","q_b_line","q_t_total",
        "p_valve_p","p_valve_t","p_valve_a","p_valve_b","relief_flow","makeup_a","makeup_b","return_makeup",
        "external_leak_a","external_leak_b","filter_dp","filter_bypass","accumulator_flow","accumulator_gas_pressure",
        "accumulator_fluid_volume","air_fraction","bulk_a","bulk_b","hydraulic_force","friction_force","hard_stop_force",
        "valve_residual","manifold_storage_flow","thermal_energy","compressive_energy","accumulator_energy",
        "mechanical_energy","total_energy","hydraulic_input_power","load_power","friction_power","leakage_power","wall_heat_flow",
        "area_pa","area_pb","area_at","area_bt","pump_outlet_pressure","pump_delivered_flow","pump_geometric_flow",
        "pump_leakage_flow","pump_hydraulic_torque","pump_motor_torque","pump_swashplate","pump_speed","pump_efficiency",
        "valve_coil_current","valve_coil_temperature","valve_drive_voltage","valve_flow_force","valve_spool_friction",
        "valve_spool_stop","pump_rotational_energy","pump_shaft_power","valve_electrical_power")

    def __init__(self, library: str | Path):
        self._lib = ctypes.CDLL(str(Path(library).resolve()))
        ptr = ctypes.POINTER(ctypes.c_double)
        self._lib.ehss_last_error.restype = ctypes.c_char_p
        self._lib.ehss_tl_session_create.argtypes = []
        self._lib.ehss_tl_session_create.restype = ctypes.c_void_p
        self._lib.ehss_tl_session_destroy.argtypes = [ctypes.c_void_p]
        self._lib.ehss_tl_session_reset.argtypes = [ctypes.c_void_p]
        self._lib.ehss_tl_session_time.argtypes = [ctypes.c_void_p]
        self._lib.ehss_tl_session_time.restype = ctypes.c_double
        self._lib.ehss_tl_session_suggested_step.argtypes = [ctypes.c_void_p]
        self._lib.ehss_tl_session_suggested_step.restype = ctypes.c_double
        self._lib.ehss_tl_session_get_state.argtypes = [ctypes.c_void_p, ptr, ptr]
        self._lib.ehss_tl_session_get_input.argtypes = [ctypes.c_void_p, ptr]
        self._lib.ehss_tl_session_get_diagnostics.argtypes = [ctypes.c_void_p, ptr]
        self._lib.ehss_tl_session_step_adaptive.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.POINTER(_TlStepReport)]
        self._lib.ehss_tl_session_step_fixed.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.POINTER(_TlStepReport)]
        self._lib.ehss_tl_session_set_parameter.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_double]
        self._lib.ehss_tl_session_get_parameter.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_double)]
        self._lib.ehss_tl_session_add_fault.argtypes = [ctypes.c_void_p, ctypes.POINTER(_FaultEventC)]
        self._lib.ehss_tl_session_clear_faults.argtypes = [ctypes.c_void_p]
        self._lib.ehss_tl_session_fault_count.argtypes = [ctypes.c_void_p]
        self._lib.ehss_tl_session_fault_count.restype = ctypes.c_size_t
        self._lib.ehss_tl_session_active_fault_count.argtypes = [ctypes.c_void_p]
        self._lib.ehss_tl_session_active_fault_count.restype = ctypes.c_size_t
        self._lib.ehss_tl_session_get_active_fault_ids.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        self._handle = self._lib.ehss_tl_session_create()
        if not self._handle:
            raise RuntimeError(self._error())

    def _error(self) -> str:
        raw = self._lib.ehss_last_error()
        return raw.decode("utf-8", errors="replace") if raw else "unknown EHSS error"

    def _check(self, code: int) -> None:
        if code != 0:
            raise RuntimeError(self._error())

    @property
    def time(self) -> float:
        return float(self._lib.ehss_tl_session_time(self._handle))

    @property
    def suggested_step(self) -> float:
        return float(self._lib.ehss_tl_session_suggested_step(self._handle))

    def reset(self) -> None:
        self._check(self._lib.ehss_tl_session_reset(self._handle))

    def state(self) -> tuple[np.ndarray, np.ndarray]:
        differential = np.empty(self.differential_count, dtype=np.float64)
        algebraic = np.empty(self.algebraic_count, dtype=np.float64)
        self._check(self._lib.ehss_tl_session_get_state(
            self._handle,
            differential.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            algebraic.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        ))
        return differential, algebraic

    def input(self) -> np.ndarray:
        value = np.empty(self.input_count, dtype=np.float64)
        self._check(self._lib.ehss_tl_session_get_input(
            self._handle, value.ctypes.data_as(ctypes.POINTER(ctypes.c_double))))
        return value

    def diagnostics(self) -> np.ndarray:
        value = np.empty(self.diagnostic_count, dtype=np.float64)
        self._check(self._lib.ehss_tl_session_get_diagnostics(
            self._handle, value.ctypes.data_as(ctypes.POINTER(ctypes.c_double))))
        return value

    @staticmethod
    def _report(report: _TlStepReport) -> dict:
        return {
            "accepted": bool(report.accepted),
            "attempted_step": float(report.attempted_step),
            "suggested_step": float(report.suggested_step),
            "error_norm": float(report.error_norm),
            "newton_converged": bool(report.newton_converged),
            "newton_iterations": int(report.newton_iterations),
            "newton_residual_norm": float(report.newton_residual_norm),
        }

    def step_adaptive(self, maximum_advance: float) -> dict:
        report = _TlStepReport()
        self._check(self._lib.ehss_tl_session_step_adaptive(
            self._handle, float(maximum_advance), ctypes.byref(report)))
        return self._report(report)

    def step_fixed(self, step_size: float) -> dict:
        report = _TlStepReport()
        self._check(self._lib.ehss_tl_session_step_fixed(
            self._handle, float(step_size), ctypes.byref(report)))
        return self._report(report)

    def set_parameter(self, parameter: TlParameter, value: float) -> None:
        self._check(self._lib.ehss_tl_session_set_parameter(self._handle, int(parameter), float(value)))

    def get_parameter(self, parameter: TlParameter) -> float:
        value = ctypes.c_double()
        self._check(self._lib.ehss_tl_session_get_parameter(self._handle, int(parameter), ctypes.byref(value)))
        return float(value.value)

    def add_fault(self, event: FaultEvent) -> None:
        raw = _FaultEventC.from_python(event)
        self._check(self._lib.ehss_tl_session_add_fault(self._handle, ctypes.byref(raw)))

    def clear_faults(self) -> None:
        self._check(self._lib.ehss_tl_session_clear_faults(self._handle))

    @property
    def fault_count(self) -> int:
        return int(self._lib.ehss_tl_session_fault_count(self._handle))

    @property
    def active_fault_ids(self) -> list[str]:
        buffer = ctypes.create_string_buffer(4096)
        self._check(self._lib.ehss_tl_session_get_active_fault_ids(self._handle, buffer, len(buffer)))
        text = buffer.value.decode("utf-8")
        return [] if not text else text.split(";")

    def close(self):
        if self._handle:
            self._lib.ehss_tl_session_destroy(self._handle)
            self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
