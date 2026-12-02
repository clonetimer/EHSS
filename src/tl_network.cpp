#include "ehss/tl_network.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <limits>
#include <stdexcept>

namespace ehss::tl {

double tl_parameter_value(const NetworkParameters& p, int id) {
    switch (id) {
        case 0: return p.valve.leakage_area_m2;
        case 1: return p.valve_deadzone_current_a;
        case 2: return p.valve_wn_rad_s;
        case 3: return p.valve_dc_gain_m_a;
        case 4: return p.valve.max_spool_m;
        case 5: return p.supply_pipe.diameter_m;
        case 6: return p.return_pipe.diameter_m;
        case 7: return p.a_pipe.diameter_m;
        case 8: return p.b_pipe.diameter_m;
        case 9: return p.actuator.leakage_m3_per_s_pa;
        case 10: return p.actuator.coulomb_force_n;
        case 11: return p.actuator.breakaway_force_n;
        case 12: return p.actuator.viscous_n_s_m;
        case 13: return p.relief.cracking_pressure_pa;
        case 14: return p.relief.maximum_area_m2;
        case 15: return p.makeup.maximum_area_m2;
        case 16: return p.supply_before_absolute_pa;
        case 17: return p.supply_after_absolute_pa;
        case 18: return p.position_controller_a_per_m;
        case 19: return p.valve_node_volume_m3;
        case 20: return p.valve.area_gradient_m;
        case 21: return p.actuator.area_a_m2;
        case 22: return p.actuator.area_b_m2;
        case 23: return p.actuator.mass_kg;
        case 24: return p.actuator.external_leakage_a_m3_per_s_pa;
        case 25: return p.actuator.external_leakage_b_m3_per_s_pa;
        case 26: return p.entrained_air_fraction_ref;
        case 27: return p.supply_filter.enabled ? 1.0 : 0.0;
        case 28: return p.supply_filter.clean_pressure_drop_pa;
        case 29: return p.supply_filter.nominal_flow_m3_s;
        case 30: return p.supply_accumulator.enabled ? 1.0 : 0.0;
        case 31: return p.supply_accumulator.precharge_pressure_pa;
        case 32: return p.supply_accumulator.gas_volume_m3;
        case 33: return p.supply_accumulator.maximum_fluid_volume_m3;
        case 34: return p.supply_accumulator.port_resistance_pa_s_m3;
        case 35: return p.supply_accumulator.maximum_flow_m3_s;
        case 36: return p.pump_station.enabled ? 1.0 : 0.0;
        case 37: return p.pump_station.displacement_m3_per_rev;
        case 38: return p.pump_station.nominal_speed_rad_s;
        case 39: return p.pump_station.volumetric_efficiency;
        case 40: return p.pump_station.mechanical_efficiency;
        case 41: return p.pump_station.internal_leakage_m3_s_pa;
        case 42: return p.pump_station.outlet_volume_m3;
        case 43: return p.pump_station.pressure_controller_per_pa;
        case 44: return p.valve_actuator.detailed_dynamics_enabled ? 1.0 : 0.0;
        case 45: return p.valve_actuator.coil_resistance_ref_ohm;
        case 46: return p.valve_actuator.coil_inductance_h;
        case 47: return p.valve_actuator.force_constant_n_a;
        case 48: return p.valve_actuator.spool_mass_kg;
        case 49: return p.valve_actuator.centering_spring_n_m;
        case 50: return p.valve_actuator.coulomb_force_n;
        case 51: return p.valve.overlap_pa_m;
        case 52: return p.valve.overlap_pb_m;
        case 53: return p.valve.overlap_at_m;
        case 54: return p.valve.overlap_bt_m;
        case 55: return static_cast<double>(p.command_profile);
        case 56: return p.command_step_time_s;
        case 57: return p.command_before_m;
        case 58: return p.command_after_m;
        case 59: return p.command_amplitude_m;
        case 60: return p.command_frequency_hz;
        case 61: return p.command_rate_m_s;
        case 62: return p.command_phase_rad;
        case 63: return static_cast<double>(p.command_seed);
        default: throw std::invalid_argument("invalid TL parameter id");
    }
}

void tl_set_parameter_value(NetworkParameters& p, int id, double value) {
    switch (id) {
        case 0: p.valve.leakage_area_m2=value; break;
        case 1: p.valve_deadzone_current_a=value; break;
        case 2: p.valve_wn_rad_s=value; break;
        case 3: p.valve_dc_gain_m_a=value; break;
        case 4: p.valve.max_spool_m=value; break;
        case 5: p.supply_pipe.diameter_m=value; break;
        case 6: p.return_pipe.diameter_m=value; break;
        case 7: p.a_pipe.diameter_m=value; break;
        case 8: p.b_pipe.diameter_m=value; break;
        case 9: p.actuator.leakage_m3_per_s_pa=value; break;
        case 10: p.actuator.coulomb_force_n=value; break;
        case 11: p.actuator.breakaway_force_n=value; break;
        case 12: p.actuator.viscous_n_s_m=value; break;
        case 13: p.relief.cracking_pressure_pa=value; break;
        case 14: p.relief.maximum_area_m2=value; break;
        case 15: p.makeup.maximum_area_m2=value; break;
        case 16: p.supply_before_absolute_pa=value; break;
        case 17: p.supply_after_absolute_pa=value; break;
        case 18: p.position_controller_a_per_m=value; break;
        case 19: p.valve_node_volume_m3=value; break;
        case 20: p.valve.area_gradient_m=value; break;
        case 21: p.actuator.area_a_m2=value; break;
        case 22: p.actuator.area_b_m2=value; break;
        case 23: p.actuator.mass_kg=value; break;
        case 24: p.actuator.external_leakage_a_m3_per_s_pa=value; break;
        case 25: p.actuator.external_leakage_b_m3_per_s_pa=value; break;
        case 26: p.entrained_air_fraction_ref=std::clamp(value,0.0,0.20); break;
        case 27: p.supply_filter.enabled=value!=0.0; break;
        case 28: p.supply_filter.clean_pressure_drop_pa=value; break;
        case 29: p.supply_filter.nominal_flow_m3_s=value; break;
        case 30: p.supply_accumulator.enabled=value!=0.0; break;
        case 31: p.supply_accumulator.precharge_pressure_pa=value; break;
        case 32: p.supply_accumulator.gas_volume_m3=value; break;
        case 33: p.supply_accumulator.maximum_fluid_volume_m3=value; break;
        case 34: p.supply_accumulator.port_resistance_pa_s_m3=value; break;
        case 35: p.supply_accumulator.maximum_flow_m3_s=value; break;
        case 36: p.pump_station.enabled=value!=0.0; break;
        case 37: p.pump_station.displacement_m3_per_rev=value; break;
        case 38: p.pump_station.nominal_speed_rad_s=value; break;
        case 39: p.pump_station.volumetric_efficiency=std::clamp(value,0.01,1.0); break;
        case 40: p.pump_station.mechanical_efficiency=std::clamp(value,0.01,1.0); break;
        case 41: p.pump_station.internal_leakage_m3_s_pa=value; break;
        case 42: p.pump_station.outlet_volume_m3=value; break;
        case 43: p.pump_station.pressure_controller_per_pa=value; break;
        case 44: p.valve_actuator.detailed_dynamics_enabled=value!=0.0; break;
        case 45: p.valve_actuator.coil_resistance_ref_ohm=value; break;
        case 46: p.valve_actuator.coil_inductance_h=value; break;
        case 47: p.valve_actuator.force_constant_n_a=value; break;
        case 48: p.valve_actuator.spool_mass_kg=value; break;
        case 49: p.valve_actuator.centering_spring_n_m=value; break;
        case 50: p.valve_actuator.coulomb_force_n=value; break;
        case 51: p.valve.overlap_pa_m=value; break;
        case 52: p.valve.overlap_pb_m=value; break;
        case 53: p.valve.overlap_at_m=value; break;
        case 54: p.valve.overlap_bt_m=value; break;
        case 55: if (value < 0.0 || value > 5.0 || std::floor(value) != value) throw std::invalid_argument("invalid command profile"); p.command_profile=static_cast<int>(value); break;
        case 56: p.command_step_time_s=std::max(0.0,value); break;
        case 57: p.command_before_m=value; break;
        case 58: p.command_after_m=value; break;
        case 59: p.command_amplitude_m=std::clamp(value,0.0,0.04); break;
        case 60: p.command_frequency_hz=std::clamp(value,0.01,20.0); break;
        case 61: p.command_rate_m_s=std::clamp(value,0.0001,1.0); break;
        case 62: p.command_phase_rad=value; break;
        case 63: if (value < 0.0 || value > 4294967295.0 || std::floor(value) != value) throw std::invalid_argument("invalid command seed"); p.command_seed=static_cast<std::uint64_t>(value); break;
        default: throw std::invalid_argument("invalid TL parameter id");
    }
}

namespace {

// ---- EHSS 任务剖面：位置指令 command_m 的轨迹生成（充分发掘作动器运行任务）----
inline double gate(bool b) noexcept { return b ? 1.0 : 0.0; }
inline double ramp_value(double t, double tt, double before, double after, double rate) noexcept {
    if (t <= tt) return before;
    const double dx = after - before;
    const double dur = std::abs(dx) / std::max(rate, 1e-9);
    const double p = (t - tt) / dur;
    return p >= 1.0 ? after : before + dx * p;
}
inline double doublet_value(double t, double tt, double width) noexcept {
    if (t < tt) return 0.0;
    const double d = t - tt;
    if (d < width) return 1.0;
    if (d < 2.0 * width) return -1.0;
    return 0.0;
}
inline double multistep_value(double t, double tt, const double* ts, const double* vs, std::size_t n) noexcept {
    double v = 0.0;
    for (std::size_t i = 0; i < n; ++i) if (t >= tt + ts[i]) v = vs[i];
    return v;
}
inline double hash_phase(std::uint64_t seed, int i) noexcept {
    std::uint64_t x = seed ^ (static_cast<std::uint64_t>(i) * 0x9E3779B97F4A7C15ull);
    x ^= x >> 30; x *= 0xBF58476D1CE4E5B9ull; x ^= x >> 27;
    x *= 0x94D049BB133111EBull; x ^= x >> 31;
    return static_cast<double>(x >> 33) / static_cast<double>(1ull << 31) * 2.0 * ehss::kPi;
}
inline double bandlimited_value(double t, std::uint64_t seed, double norm) noexcept {
    // 确定性、带限(~0.5-3.7Hz)、平滑的湍流/随机阵风激励（无需状态）
    constexpr double f[4] = {0.5, 1.3, 2.1, 3.7};
    constexpr double a[4] = {1.0, 0.7, 0.5, 0.3};
    double s = 0.0;
    for (int i = 0; i < 4; ++i) s += a[i] * std::sin(2.0 * ehss::kPi * f[i] * t + hash_phase(seed, i));
    return norm * (s / 2.5);
}
double step_value(double t, double event_time, double before, double after) noexcept;

double command_profile_value(const NetworkParameters& p, double t) noexcept {
    const double bias = p.command_before_m;
    const double t0 = p.command_step_time_s;
    switch (static_cast<CommandProfile>(p.command_profile)) {
        case CommandProfile::Ramp:
            return ramp_value(t, t0, bias, p.command_after_m, p.command_rate_m_s);
        case CommandProfile::Sine:
            return bias + p.command_amplitude_m *
                   std::sin(2.0 * ehss::kPi * p.command_frequency_hz * (t - t0) + p.command_phase_rad) * gate(t >= t0);
        case CommandProfile::Doublet:
            return bias + p.command_amplitude_m * doublet_value(t, t0, 0.15) * gate(t >= t0);
        case CommandProfile::MultiStep: {
            constexpr double ts[5] = {0.3, 0.7, 1.2, 1.7, 2.2};
            constexpr double vs[5] = {1.0, -1.0, 0.5, -0.5, 0.0};
            return bias + p.command_amplitude_m * multistep_value(t, t0, ts, vs, 5);
        }
        case CommandProfile::Random:
            return bias + bandlimited_value(t, p.command_seed, p.command_amplitude_m) * gate(t >= t0);
        case CommandProfile::Step:
        default:
            return step_value(t, t0, bias, p.command_after_m);
    }
}
constexpr double kFlowScale = 1.0e-4;
constexpr double kMinPressure = 1.0e4;
constexpr double kPressureCoordinateScale = 1.0e6;
constexpr double kMinTemperature = 250.0;
constexpr double kMaxTemperature = 450.0;

bool all_finite(const dae::Vector& values) noexcept {
    for (double value : values) if (!std::isfinite(value)) return false;
    return true;
}

double step_value(double t, double event_time, double before, double after) noexcept {
    return t < event_time ? before : after;
}

double softplus(double value) noexcept {
    if (value > 40.0) return value;
    if (value < -40.0) return std::exp(value);
    return std::log1p(std::exp(value));
}

double sigmoid(double value) noexcept {
    if (value >= 0.0) { const double e = std::exp(-value); return 1.0 / (1.0 + e); }
    const double e = std::exp(value); return e / (1.0 + e);
}

double decode_pressure_coordinate(double coordinate) noexcept {
    return kMinPressure + kPressureCoordinateScale * softplus(coordinate);
}

double pressure_coordinate_derivative(double coordinate) noexcept {
    return std::max(kPressureCoordinateScale * sigmoid(coordinate), 1.0);
}

double encode_pressure_coordinate(double pressure_pa) noexcept {
    const double scaled = std::max((pressure_pa - kMinPressure) / kPressureCoordinateScale, 1e-12);
    if (scaled > 40.0) return scaled;
    return std::log(std::expm1(scaled));
}

double viscosity_ratio(const FluidSample& fluid) noexcept {
    constexpr double reference_dynamic = 850.0 * 46e-6;
    return std::clamp(fluid.dynamic_viscosity / reference_dynamic, 0.12, 4.0);
}

double weighted_return_temperature(const ValveFlows& vf, double ta, double tb, double fallback) noexcept {
    const double wa = std::max(vf.a_to_t, 0.0);
    const double wb = std::max(vf.b_to_t, 0.0);
    const double total = wa + wb;
    return total > 1e-12 ? (wa * ta + wb * tb) / total : fallback;
}

template<std::size_t N>
std::array<double, N> to_array(const dae::Vector& v) {
    if (v.size() != N) throw std::invalid_argument("vector size mismatch");
    std::array<double, N> out{};
    std::copy(v.begin(), v.end(), out.begin());
    return out;
}

ValveFlows flows_from_algebraic(const dae::Vector& z) {
    ValveFlows vf{};
    vf.p_to_a = z[ValveFlowPA];
    vf.p_to_b = z[ValveFlowPB];
    vf.a_to_t = z[ValveFlowAT];
    vf.b_to_t = z[ValveFlowBT];
    vf.p_total = vf.p_to_a + vf.p_to_b;
    vf.a_line = vf.p_to_a - vf.a_to_t;
    vf.b_line = vf.p_to_b - vf.b_to_t;
    vf.t_total = vf.a_to_t + vf.b_to_t;
    return vf;
}

PipeParameters faulted_pipe(PipeParameters value, double diameter_multiplier) {
    value.diameter_m *= std::max(diameter_multiplier, 0.05);
    return value;
}

DirectionalValveParameters faulted_valve(DirectionalValveParameters value, const FaultModifiers& modifiers) {
    value.leakage_area_m2 *= modifiers.valve_leakage_multiplier;
    value.max_spool_m *= modifiers.valve_spool_limit_multiplier;
    return value;
}

CheckValveParameters faulted_check(CheckValveParameters value, double capacity_multiplier) {
    value.maximum_area_m2 *= capacity_multiplier;
    return value;
}

ReliefValveParameters faulted_relief(ReliefValveParameters value, const FaultModifiers& modifiers) {
    value.cracking_pressure_pa *= modifiers.relief_setpoint_multiplier;
    value.maximum_area_m2 *= modifiers.relief_capacity_multiplier;
    return value;
}

ActuatorParameters faulted_actuator(ActuatorParameters value, const FaultModifiers& modifiers) {
    value.leakage_m3_per_s_pa *= modifiers.actuator_leakage_multiplier;
    value.external_leakage_a_m3_per_s_pa *= modifiers.actuator_external_leakage_multiplier;
    value.external_leakage_b_m3_per_s_pa *= modifiers.actuator_external_leakage_multiplier;
    value.coulomb_force_n *= modifiers.actuator_friction_multiplier;
    value.breakaway_force_n *= modifiers.actuator_friction_multiplier;
    value.viscous_n_s_m *= modifiers.actuator_friction_multiplier;
    return value;
}

FluidSample sample_fluid(const NetworkParameters& p, const FaultModifiers& modifiers,
                         double temperature_k, double pressure_pa) {
    const double air = std::clamp(p.entrained_air_fraction_ref + modifiers.entrained_air_fraction_addition, 0.0, 0.20);
    return p.fluid.sample(temperature_k, pressure_pa, air, p.air_reference_pressure_pa);
}
} // namespace

NetworkParameters simscape_compatible_parameters() {
    NetworkParameters p{};
    p.pump_station.enabled = false;
    p.valve_actuator.detailed_dynamics_enabled = false;
    return p;
}
NetworkParameters diagnosis_extended_parameters() {
    NetworkParameters p{};
    p.actuator.external_leakage_a_m3_per_s_pa = 2.0e-13;
    p.actuator.external_leakage_b_m3_per_s_pa = 2.0e-13;
    p.supply_filter.enabled = true;
    p.supply_accumulator.enabled = true;
    p.entrained_air_fraction_ref = 5.0e-4;
    p.pump_station.enabled = true;
    p.valve_actuator.detailed_dynamics_enabled = true;
    p.valve.overlap_pa_m = 2.0e-6;
    p.valve.overlap_pb_m = 3.0e-6;
    p.valve.overlap_at_m = 2.5e-6;
    p.valve.overlap_bt_m = 1.5e-6;
    p.valve.area_gradient_pb_m = 0.019;
    p.valve.area_gradient_bt_m = 0.021;
    return p;
}

ThermalLiquidNetwork::ThermalLiquidNetwork(NetworkParameters parameters, std::vector<FaultEvent> faults)
    : p_(std::move(parameters)), supply_pipe_(p_.supply_pipe), return_pipe_(p_.return_pipe),
      a_pipe_(p_.a_pipe), b_pipe_(p_.b_pipe), supply_filter_(p_.supply_filter),
      supply_accumulator_(p_.supply_accumulator), pump_station_(p_.pump_station), valve_(p_.valve),
      valve_actuator_(p_.valve_actuator), makeup_a_(p_.makeup), makeup_b_(p_.makeup),
      return_makeup_(p_.return_makeup), relief_(p_.relief), actuator_(p_.actuator) {
    for (auto& fault : faults) faults_.add(std::move(fault));
}

NetworkInput ThermalLiquidNetwork::scenario(double time) const noexcept {
    const FaultModifiers modifiers = faults_.modifiers(time);
    const double base_supply = step_value(time, p_.supply_step_time_s,
                                          p_.supply_before_absolute_pa, p_.supply_after_absolute_pa);
    const double supply = p_.reservoir.pressure_pa +
        (base_supply - p_.reservoir.pressure_pa) * modifiers.supply_pressure_multiplier;
    return NetworkInput{
        command_profile_value(p_, time),
        supply,
        step_value(time, p_.temperature_step_time_s, p_.temperature_before_k, p_.temperature_after_k),
        step_value(time, p_.load_step_time_s, p_.load_before_n, p_.load_after_n)};
}

dae::Vector ThermalLiquidNetwork::initial_differential() const {
    dae::Vector x(kDifferentialCount, 0.0);
    x[SupplyTemperature] = p_.temperature_before_k;
    x[ReturnTemperature] = p_.temperature_before_k;
    x[ALineTemperature] = p_.temperature_before_k;
    x[BLineTemperature] = p_.temperature_before_k;
    x[ChamberPressureA] = 6.1e6;
    x[ChamberPressureB] = 6.1e6;
    x[ChamberTemperatureA] = p_.temperature_before_k;
    x[ChamberTemperatureB] = p_.temperature_before_k;
    x[ValvePressureCoordP] = encode_pressure_coordinate(p_.supply_before_absolute_pa);
    x[ValvePressureCoordT] = encode_pressure_coordinate(p_.reservoir.pressure_pa);
    x[ValvePressureCoordA] = encode_pressure_coordinate(6.1e6);
    x[ValvePressureCoordB] = encode_pressure_coordinate(6.1e6);
    x[PumpPressureCoord] = encode_pressure_coordinate(p_.supply_before_absolute_pa);
    x[PumpShaftSpeed] = p_.pump_station.nominal_speed_rad_s;
    if (p_.pump_station.enabled) {
        const double displacement_per_rad = p_.pump_station.displacement_m3_per_rev / (2.0 * ehss::kPi);
        const double leak = p_.pump_station.internal_leakage_m3_s_pa *
            std::max(p_.supply_before_absolute_pa - p_.reservoir.pressure_pa, 0.0);
        x[PumpSwashplate] = std::clamp(leak / std::max(displacement_per_rad *
            p_.pump_station.nominal_speed_rad_s * p_.pump_station.volumetric_efficiency, 1e-12),
            p_.pump_station.swashplate_min, p_.pump_station.swashplate_max);
    } else {
        x[PumpSwashplate] = 0.0;
    }
    x[ValveCoilCurrent] = 0.0;
    x[ValveCoilTemperature] = p_.valve_actuator.coil_ambient_temperature_k;
    if (p_.supply_accumulator.enabled) {
        const double ratio = std::clamp(p_.supply_accumulator.precharge_pressure_pa /
            std::max(p_.supply_before_absolute_pa, 1.0), 0.0, 1.0);
        x[AccumulatorFluidVolume] = std::clamp(p_.supply_accumulator.gas_volume_m3 *
            (1.0 - std::pow(ratio, 1.0 / std::max(p_.supply_accumulator.polytropic_exponent, 1.0))),
            0.0, p_.supply_accumulator.maximum_fluid_volume_m3);
    }
    return x;
}

dae::Vector ThermalLiquidNetwork::initial_algebraic() const {
    const auto x = initial_differential();
    const auto pn = valve_node_pressures(x);
    const FaultModifiers modifiers = faults_.modifiers(0.0);
    const auto fluid = sample_fluid(p_, modifiers, p_.temperature_before_k,
        0.25 * (pn[0] + pn[1] + pn[2] + pn[3]));
    const DirectionalValve valve(faulted_valve(p_.valve, modifiers));
    const auto vf = valve.flows(0.0, pn[0], pn[1], pn[2], pn[3], fluid.density);
    return dae::Vector{vf.p_to_a, vf.p_to_b, vf.a_to_t, vf.b_to_t};
}

std::array<double, 4> ThermalLiquidNetwork::valve_node_pressures(const dae::Vector& x) const {
    if (x.size() != kDifferentialCount) throw std::invalid_argument("TL differential vector size mismatch");
    return {
        decode_pressure_coordinate(x[ValvePressureCoordP]),
        decode_pressure_coordinate(x[ValvePressureCoordT]),
        decode_pressure_coordinate(x[ValvePressureCoordA]),
        decode_pressure_coordinate(x[ValvePressureCoordB])};
}


void ThermalLiquidNetwork::differential_rhs(double time, const dae::Vector& x, const dae::Vector& z,
                                            dae::Vector& dx) const {
    if (x.size() != kDifferentialCount || z.size() != kAlgebraicCount) throw std::invalid_argument("TL network vector size mismatch");
    dx.assign(kDifferentialCount, 0.0);
    const NetworkInput in = scenario(time);
    const FaultModifiers modifiers = faults_.modifiers(time);
    const Pipe supply_pipe(faulted_pipe(p_.supply_pipe, modifiers.pipe_diameter_multiplier[0]));
    const Pipe return_pipe(faulted_pipe(p_.return_pipe, modifiers.pipe_diameter_multiplier[1]));
    const Pipe a_pipe(faulted_pipe(p_.a_pipe, modifiers.pipe_diameter_multiplier[2]));
    const Pipe b_pipe(faulted_pipe(p_.b_pipe, modifiers.pipe_diameter_multiplier[3]));
    const HydraulicFilter filter(p_.supply_filter);
    const GasAccumulator accumulator(p_.supply_accumulator);
    const PumpStation pump(p_.pump_station);
    const DirectionalValve valve(faulted_valve(p_.valve, modifiers));
    const ServoValveActuator valve_actuator(p_.valve_actuator);
    const CheckValve makeup_a_valve(faulted_check(p_.makeup, modifiers.makeup_capacity_multiplier[0]));
    const CheckValve makeup_b_valve(faulted_check(p_.makeup, modifiers.makeup_capacity_multiplier[1]));
    const CheckValve return_makeup_valve(p_.return_makeup);
    const ReliefValve relief_valve(faulted_relief(p_.relief, modifiers));
    const ActuatorParameters actuator_parameters = faulted_actuator(p_.actuator, modifiers);
    const DoubleActingActuator actuator_model(actuator_parameters);
    const auto pn = valve_node_pressures(x);
    const double pp = pn[0], pt = pn[1], pva = pn[2], pvb = pn[3];
    const double q_s = x[SupplyFlow], q_t = x[ReturnFlow], q_a = x[AFlow], q_b = x[BFlow];
    const double ts = std::clamp(x[SupplyTemperature], kMinTemperature, kMaxTemperature);
    const double tt = std::clamp(x[ReturnTemperature], kMinTemperature, kMaxTemperature);
    const double tla = std::clamp(x[ALineTemperature], kMinTemperature, kMaxTemperature);
    const double tlb = std::clamp(x[BLineTemperature], kMinTemperature, kMaxTemperature);
    const double pa = std::max(x[ChamberPressureA], kMinPressure);
    const double pb = std::max(x[ChamberPressureB], kMinPressure);
    const double ta = std::clamp(x[ChamberTemperatureA], kMinTemperature, kMaxTemperature);
    const double tb = std::clamp(x[ChamberTemperatureB], kMinTemperature, kMaxTemperature);
    const double position = x[Position], velocity = x[Velocity];
    const double pump_pressure = decode_pressure_coordinate(x[PumpPressureCoord]);

    const FluidSample fs = sample_fluid(p_, modifiers, ts, 0.5 * (pump_pressure + pp));
    const FluidSample ft = sample_fluid(p_, modifiers, tt, 0.5 * (pt + p_.reservoir.pressure_pa));
    const FluidSample fa = sample_fluid(p_, modifiers, tla, 0.5 * (pva + pa));
    const FluidSample fb = sample_fluid(p_, modifiers, tlb, 0.5 * (pvb + pb));
    const FluidSample fch_a = sample_fluid(p_, modifiers, ta, pa);
    const FluidSample fch_b = sample_fluid(p_, modifiers, tb, pb);
    const double valve_temperature = 0.25 * (ts + tt + tla + tlb);
    const double valve_pressure = 0.25 * (pp + pt + pva + pvb);
    const FluidSample fv = sample_fluid(p_, modifiers, valve_temperature, valve_pressure);
    const double spool_limit = p_.valve.max_spool_m * modifiers.valve_spool_limit_multiplier;
    const double raw_spool = modifiers.valve_stuck_active ? modifiers.valve_stuck_position_m : x[ValveSpool];
    const double effective_spool = std::clamp(raw_spool, -spool_limit, spool_limit);
    // Static condensation of the explicit valve constitutive relation.
    // The algebraic variables remain in the DAE and are checked by g(x,z)=0,
    // while f uses the unique constitutive solution to improve Jacobian conditioning.
    const ValveFlows vf = valve.flows(effective_spool, pp, pt, pva, pvb, fv.density,
                                      modifiers.valve_asymmetry_multiplier);

    const double filter_drop = filter.pressure_loss(q_s, modifiers.filter_clogging_multiplier);
    const double supply_boundary_pressure = p_.pump_station.enabled ? pump_pressure : in.supply_absolute_pa;
    dx[SupplyFlow] = (supply_boundary_pressure - pp - filter_drop - supply_pipe.pressure_loss(q_s, fs)) /
                     std::max(supply_pipe.inertance(fs), 1e-12);
    dx[ReturnFlow] = (pt - p_.reservoir.pressure_pa - return_pipe.pressure_loss(q_t, ft)) /
                     std::max(return_pipe.inertance(ft), 1e-12);
    dx[AFlow] = (pva - pa - a_pipe.pressure_loss(q_a, fa)) /
                std::max(a_pipe.inertance(fa), 1e-12);
    dx[BFlow] = (pvb - pb - b_pipe.pressure_loss(q_b, fb)) /
                std::max(b_pipe.inertance(fb), 1e-12);

    const double return_upstream = weighted_return_temperature(vf, ta, tb, in.reservoir_temperature_k);
    dx[SupplyTemperature] = supply_pipe.temperature_derivative(q_s, ts,
        q_s >= 0.0 ? in.reservoir_temperature_k : return_upstream, fs);
    dx[ReturnTemperature] = return_pipe.temperature_derivative(q_t, tt,
        q_t >= 0.0 ? return_upstream : in.reservoir_temperature_k, ft);
    dx[ALineTemperature] = a_pipe.temperature_derivative(q_a, tla, q_a >= 0.0 ? ts : ta, fa);
    dx[BLineTemperature] = b_pipe.temperature_derivative(q_b, tlb, q_b >= 0.0 ? ts : tb, fb);

    const double makeup_flow_a = makeup_a_valve.flow(p_.reservoir.pressure_pa, pa, fch_a.density);
    const double makeup_flow_b = makeup_b_valve.flow(p_.reservoir.pressure_pa, pb, fch_b.density);
    const double leak = actuator_parameters.leakage_m3_per_s_pa * (pa - pb) /
                        std::max(0.5 * (viscosity_ratio(fch_a) + viscosity_ratio(fch_b)), 0.12);
    const double external_leak_a = actuator_parameters.external_leakage_a_m3_per_s_pa *
        std::max(pa - p_.reservoir.pressure_pa, 0.0);
    const double external_leak_b = actuator_parameters.external_leakage_b_m3_per_s_pa *
        std::max(pb - p_.reservoir.pressure_pa, 0.0);
    const double va = actuator_model.volume_a(position);
    const double vb = actuator_model.volume_b(position);
    dx[ChamberPressureA] = fch_a.bulk_modulus / va *
        (q_a + makeup_flow_a - actuator_parameters.area_a_m2 * velocity - leak - external_leak_a);
    dx[ChamberPressureB] = fch_b.bulk_modulus / vb *
        (q_b + makeup_flow_b + actuator_parameters.area_b_m2 * velocity + leak - external_leak_b);
    if (x[ChamberPressureA] < kMinPressure && dx[ChamberPressureA] < 0.0) dx[ChamberPressureA] = 0.0;
    if (x[ChamberPressureB] < kMinPressure && dx[ChamberPressureB] < 0.0) dx[ChamberPressureB] = 0.0;

    const double mass_a = std::max(fch_a.density * va, 1e-6);
    const double mass_b = std::max(fch_b.density * vb, 1e-6);
    const double heat_a = actuator_parameters.heat_transfer_w_per_k * (p_.a_pipe.wall_temperature_k - ta);
    const double heat_b = actuator_parameters.heat_transfer_w_per_k * (p_.b_pipe.wall_temperature_k - tb);
    const double inflow_a = std::max(q_a, 0.0) * fch_a.density * fch_a.specific_heat * (tla - ta) +
                            std::max(makeup_flow_a, 0.0) * fch_a.density * fch_a.specific_heat * (in.reservoir_temperature_k - ta);
    const double inflow_b = std::max(q_b, 0.0) * fch_b.density * fch_b.specific_heat * (tlb - tb) +
                            std::max(makeup_flow_b, 0.0) * fch_b.density * fch_b.specific_heat * (in.reservoir_temperature_k - tb);
    dx[ChamberTemperatureA] = (inflow_a + heat_a) / (mass_a * fch_a.specific_heat);
    dx[ChamberTemperatureB] = (inflow_b + heat_b) / (mass_b * fch_b.specific_heat);

    const double hydraulic_force = actuator_parameters.area_a_m2 * pa - actuator_parameters.area_b_m2 * pb;
    const double mean_mu_ratio = 0.5 * (viscosity_ratio(fch_a) + viscosity_ratio(fch_b));
    const double friction = actuator_model.friction_force(velocity, mean_mu_ratio);
    const double hard_stop = actuator_model.hard_stop_force(position, velocity);
    dx[Position] = velocity;
    dx[Velocity] = (hydraulic_force - friction - hard_stop - in.external_load_n) / actuator_parameters.mass_kg;

    const double current_command = p_.position_controller_a_per_m * (in.command_m - position);
    const double threshold = p_.valve_deadzone_current_a * modifiers.valve_deadzone_multiplier;
    const double effective_current_command = current_command > threshold ? current_command - threshold :
        (current_command < -threshold ? current_command + threshold : 0.0);
    dx[ValveSpool] = x[ValveSpoolRate];
    const double valve_flow_force = valve.flow_force(effective_spool, pp, pt, pva, pvb,
        modifiers.valve_asymmetry_multiplier);
    if (p_.valve_actuator.detailed_dynamics_enabled) {
        const auto va_sample = valve_actuator.sample(
            effective_current_command, x[ValveCoilCurrent], x[ValveCoilTemperature],
            x[ValveSpool], x[ValveSpoolRate], valve_flow_force, spool_limit,
            modifiers.valve_coil_resistance_multiplier, modifiers.valve_hysteresis_multiplier,
            modifiers.valve_spring_multiplier, modifiers.valve_spool_friction_multiplier);
        dx[ValveCoilCurrent] = va_sample.current_derivative_a_s;
        dx[ValveCoilTemperature] = va_sample.temperature_derivative_k_s;
        dx[ValveSpoolRate] = va_sample.spool_acceleration_m_s2;
    } else {
        const double wn = p_.valve_wn_rad_s * modifiers.valve_bandwidth_multiplier;
        const double gain = p_.valve_dc_gain_m_a * modifiers.valve_gain_multiplier;
        dx[ValveSpoolRate] = gain * wn * wn * effective_current_command -
            2.0 * p_.valve_zeta * wn * x[ValveSpoolRate] - wn * wn * x[ValveSpool];
        dx[ValveCoilCurrent] = (effective_current_command - x[ValveCoilCurrent]) / 1.0e-3;
        dx[ValveCoilTemperature] = (p_.valve_actuator.coil_ambient_temperature_k -
            x[ValveCoilTemperature]) / 1.0;
    }

    if (p_.pump_station.enabled) {
        const auto pump_sample = pump.sample(
            in.supply_absolute_pa, pump_pressure, p_.reservoir.pressure_pa,
            x[PumpShaftSpeed], x[PumpSwashplate],
            modifiers.pump_volumetric_efficiency_multiplier,
            modifiers.pump_mechanical_efficiency_multiplier,
            modifiers.pump_leakage_multiplier, modifiers.pump_speed_reference_multiplier,
            modifiers.pump_regulator_gain_multiplier, modifiers.pump_regulator_bias);
        const FluidSample fpump = sample_fluid(p_, modifiers, in.reservoir_temperature_k, pump_pressure);
        const double pump_compliance = p_.pump_station.outlet_volume_m3 /
            std::max(fpump.bulk_modulus, 1.0e6);
        const double dpump = (pump_sample.delivered_flow_m3_s - q_s) /
            std::max(pump_compliance, 1.0e-18);
        dx[PumpPressureCoord] = dpump / pressure_coordinate_derivative(x[PumpPressureCoord]);
        dx[PumpShaftSpeed] = pump.shaft_acceleration(x[PumpShaftSpeed], pump_sample);
        dx[PumpSwashplate] = pump.swashplate_derivative(x[PumpSwashplate], pump_sample.swashplate_command);
    } else {
        const double dpump = (in.supply_absolute_pa - pump_pressure) / 0.01;
        dx[PumpPressureCoord] = dpump / pressure_coordinate_derivative(x[PumpPressureCoord]);
        dx[PumpShaftSpeed] = (p_.pump_station.nominal_speed_rad_s - x[PumpShaftSpeed]) / 0.05;
        dx[PumpSwashplate] = -x[PumpSwashplate] / 0.05;
    }

    const double relief_flow = relief_valve.flow(pp, p_.reservoir.pressure_pa, fv.density);
    const double accumulator_flow = accumulator.flow(pp, x[AccumulatorFluidVolume],
        modifiers.accumulator_precharge_multiplier, modifiers.accumulator_capacity_multiplier);
    dx[AccumulatorFluidVolume] = accumulator_flow;
    const double return_makeup_flow = return_makeup_valve.flow(p_.reservoir.pressure_pa, pt, fv.density);
    const double compliance = p_.valve_node_volume_m3 / std::max(fv.bulk_modulus, 1e6);
    const double dp_p = (q_s - vf.p_total - relief_flow - accumulator_flow) / compliance;
    const double dp_t = (vf.t_total + return_makeup_flow - q_t) / compliance;
    const double dp_a = (vf.a_line - q_a) / compliance;
    const double dp_b = (vf.b_line - q_b) / compliance;
    dx[ValvePressureCoordP] = dp_p / pressure_coordinate_derivative(x[ValvePressureCoordP]);
    dx[ValvePressureCoordT] = dp_t / pressure_coordinate_derivative(x[ValvePressureCoordT]);
    dx[ValvePressureCoordA] = dp_a / pressure_coordinate_derivative(x[ValvePressureCoordA]);
    dx[ValvePressureCoordB] = dp_b / pressure_coordinate_derivative(x[ValvePressureCoordB]);
}

void ThermalLiquidNetwork::algebraic_residual(double time, const dae::Vector& x, const dae::Vector& z,
                                              dae::Vector& residual) const {
    if (x.size() != kDifferentialCount || z.size() != kAlgebraicCount) throw std::invalid_argument("TL network vector size mismatch");
    const FaultModifiers modifiers = faults_.modifiers(time);
    const DirectionalValve valve(faulted_valve(p_.valve, modifiers));
    const auto pn = valve_node_pressures(x);
    const double mean_t = 0.25 * (x[SupplyTemperature] + x[ReturnTemperature] + x[ALineTemperature] + x[BLineTemperature]);
    const double mean_p = 0.25 * (pn[0] + pn[1] + pn[2] + pn[3]);
    const FluidSample fluid = sample_fluid(p_, modifiers, mean_t, mean_p);
    const double spool_limit = p_.valve.max_spool_m * modifiers.valve_spool_limit_multiplier;
    const double raw_spool = modifiers.valve_stuck_active ? modifiers.valve_stuck_position_m : x[ValveSpool];
    const double spool = std::clamp(raw_spool, -spool_limit, spool_limit);
    const ValveFlows target = valve.flows(spool, pn[0], pn[1], pn[2], pn[3], fluid.density,
                                         modifiers.valve_asymmetry_multiplier);
    residual.resize(kAlgebraicCount);
    residual[ValveFlowPA] = (z[ValveFlowPA] - target.p_to_a) / kFlowScale;
    residual[ValveFlowPB] = (z[ValveFlowPB] - target.p_to_b) / kFlowScale;
    residual[ValveFlowAT] = (z[ValveFlowAT] - target.a_to_t) / kFlowScale;
    residual[ValveFlowBT] = (z[ValveFlowBT] - target.b_to_t) / kFlowScale;
}

NetworkDiagnostics ThermalLiquidNetwork::diagnostics(double time, const dae::Vector& x, const dae::Vector& z) const {
    const FaultModifiers modifiers = faults_.modifiers(time);
    const Pipe supply_pipe(faulted_pipe(p_.supply_pipe, modifiers.pipe_diameter_multiplier[0]));
    const HydraulicFilter filter(p_.supply_filter);
    const GasAccumulator accumulator(p_.supply_accumulator);
    const PumpStation pump(p_.pump_station);
    const DirectionalValve valve(faulted_valve(p_.valve, modifiers));
    const ServoValveActuator valve_actuator(p_.valve_actuator);
    const CheckValve makeup_a_valve(faulted_check(p_.makeup, modifiers.makeup_capacity_multiplier[0]));
    const CheckValve makeup_b_valve(faulted_check(p_.makeup, modifiers.makeup_capacity_multiplier[1]));
    const CheckValve return_makeup_valve(p_.return_makeup);
    const ReliefValve relief_valve(faulted_relief(p_.relief, modifiers));
    const ActuatorParameters actuator_parameters = faulted_actuator(p_.actuator, modifiers);
    const DoubleActingActuator actuator_model(actuator_parameters);
    NetworkDiagnostics d{};
    d.valve_flows = flows_from_algebraic(z);
    d.valve_node_pressure_pa = valve_node_pressures(x);
    const double mean_t = 0.25 * (x[SupplyTemperature] + x[ReturnTemperature] + x[ALineTemperature] + x[BLineTemperature]);
    const double mean_p = 0.25 * (d.valve_node_pressure_pa[0] + d.valve_node_pressure_pa[1] +
                                  d.valve_node_pressure_pa[2] + d.valve_node_pressure_pa[3]);
    const FluidSample fluid = sample_fluid(p_, modifiers, mean_t, mean_p);
    d.relief_flow_m3_s = relief_valve.flow(d.valve_node_pressure_pa[0], p_.reservoir.pressure_pa, fluid.density);
    const FluidSample fa = sample_fluid(p_, modifiers, x[ChamberTemperatureA], x[ChamberPressureA]);
    const FluidSample fb = sample_fluid(p_, modifiers, x[ChamberTemperatureB], x[ChamberPressureB]);
    d.makeup_flow_a_m3_s = makeup_a_valve.flow(p_.reservoir.pressure_pa, x[ChamberPressureA], fa.density);
    d.makeup_flow_b_m3_s = makeup_b_valve.flow(p_.reservoir.pressure_pa, x[ChamberPressureB], fb.density);
    d.return_makeup_flow_m3_s = return_makeup_valve.flow(p_.reservoir.pressure_pa, d.valve_node_pressure_pa[1], fluid.density);
    const double mean_mu = std::max(0.5 * (viscosity_ratio(fa) + viscosity_ratio(fb)), 0.12);
    d.external_leakage_a_m3_s = actuator_parameters.external_leakage_a_m3_per_s_pa *
        std::max(x[ChamberPressureA] - p_.reservoir.pressure_pa, 0.0);
    d.external_leakage_b_m3_s = actuator_parameters.external_leakage_b_m3_per_s_pa *
        std::max(x[ChamberPressureB] - p_.reservoir.pressure_pa, 0.0);
    d.filter_pressure_drop_pa = filter.pressure_loss(x[SupplyFlow], modifiers.filter_clogging_multiplier);
    d.filter_bypass_flow_m3_s = filter.bypass_flow(d.filter_pressure_drop_pa);
    d.accumulator_flow_m3_s = accumulator.flow(d.valve_node_pressure_pa[0], x[AccumulatorFluidVolume],
        modifiers.accumulator_precharge_multiplier, modifiers.accumulator_capacity_multiplier);
    d.accumulator_gas_pressure_pa = accumulator.gas_pressure(x[AccumulatorFluidVolume], modifiers.accumulator_precharge_multiplier);
    d.accumulator_fluid_volume_m3 = x[AccumulatorFluidVolume];
    d.effective_air_fraction = 0.5 * (fa.entrained_air_fraction + fb.entrained_air_fraction);
    d.effective_bulk_modulus_a_pa = fa.bulk_modulus;
    d.effective_bulk_modulus_b_pa = fb.bulk_modulus;
    d.pump_outlet_pressure_pa = decode_pressure_coordinate(x[PumpPressureCoord]);
    d.pump_speed_rad_s = x[PumpShaftSpeed];
    d.pump_swashplate = x[PumpSwashplate];
    const NetworkInput current_input = scenario(time);
    const auto pump_sample = pump.sample(
        current_input.supply_absolute_pa, d.pump_outlet_pressure_pa, p_.reservoir.pressure_pa,
        x[PumpShaftSpeed], x[PumpSwashplate],
        modifiers.pump_volumetric_efficiency_multiplier,
        modifiers.pump_mechanical_efficiency_multiplier, modifiers.pump_leakage_multiplier,
        modifiers.pump_speed_reference_multiplier, modifiers.pump_regulator_gain_multiplier,
        modifiers.pump_regulator_bias);
    d.pump_delivered_flow_m3_s = pump_sample.delivered_flow_m3_s;
    d.pump_geometric_flow_m3_s = pump_sample.geometric_flow_m3_s;
    d.pump_leakage_flow_m3_s = pump_sample.leakage_flow_m3_s;
    d.pump_hydraulic_torque_n_m = pump_sample.hydraulic_torque_n_m;
    d.pump_motor_torque_n_m = pump_sample.motor_torque_n_m;
    d.pump_efficiency = pump_sample.overall_efficiency;
    d.hydraulic_force_n = actuator_parameters.area_a_m2 * x[ChamberPressureA] - actuator_parameters.area_b_m2 * x[ChamberPressureB];
    d.friction_force_n = actuator_model.friction_force(x[Velocity], mean_mu);
    d.hard_stop_force_n = actuator_model.hard_stop_force(x[Position], x[Velocity]);
    const double spool_limit = p_.valve.max_spool_m * modifiers.valve_spool_limit_multiplier;
    const double raw_spool = modifiers.valve_stuck_active ? modifiers.valve_stuck_position_m : x[ValveSpool];
    const double spool = std::clamp(raw_spool, -spool_limit, spool_limit);
    const double current_command = p_.position_controller_a_per_m * (current_input.command_m - x[Position]);
    const double threshold = p_.valve_deadzone_current_a * modifiers.valve_deadzone_multiplier;
    const double effective_current_command = current_command > threshold ? current_command - threshold :
        (current_command < -threshold ? current_command + threshold : 0.0);
    d.valve_flow_force_n = valve.flow_force(spool, d.valve_node_pressure_pa[0],
        d.valve_node_pressure_pa[1], d.valve_node_pressure_pa[2], d.valve_node_pressure_pa[3],
        modifiers.valve_asymmetry_multiplier);
    const auto valve_sample = valve_actuator.sample(
        effective_current_command, x[ValveCoilCurrent], x[ValveCoilTemperature], x[ValveSpool],
        x[ValveSpoolRate], d.valve_flow_force_n, spool_limit, modifiers.valve_coil_resistance_multiplier,
        modifiers.valve_hysteresis_multiplier, modifiers.valve_spring_multiplier,
        modifiers.valve_spool_friction_multiplier);
    d.valve_coil_current_a = x[ValveCoilCurrent];
    d.valve_coil_temperature_k = x[ValveCoilTemperature];
    d.valve_drive_voltage_v = valve_sample.drive_voltage_v;
    d.valve_spool_friction_force_n = valve_sample.friction_force_n;
    d.valve_spool_stop_force_n = valve_sample.hard_stop_force_n;
    const ValveFlows target = valve.flows(spool, d.valve_node_pressure_pa[0], d.valve_node_pressure_pa[1],
                                           d.valve_node_pressure_pa[2], d.valve_node_pressure_pa[3], fluid.density,
                                           modifiers.valve_asymmetry_multiplier);
    d.valve_edge_areas = valve.edge_areas(spool, modifiers.valve_asymmetry_multiplier);
    d.valve_constitutive_residual_m3_s = std::max({
        std::abs(z[ValveFlowPA] - target.p_to_a), std::abs(z[ValveFlowPB] - target.p_to_b),
        std::abs(z[ValveFlowAT] - target.a_to_t), std::abs(z[ValveFlowBT] - target.b_to_t)});
    d.manifold_storage_flow_m3_s = x[SupplyFlow] + d.return_makeup_flow_m3_s - x[ReturnFlow] -
                                   x[AFlow] - x[BFlow] - d.relief_flow_m3_s - d.accumulator_flow_m3_s;
    const double va = actuator_model.volume_a(x[Position]);
    const double vb = actuator_model.volume_b(x[Position]);
    d.thermal_energy_j = fa.density * va * fa.specific_internal_energy + fb.density * vb * fb.specific_internal_energy;
    d.compressive_energy_j = 0.5 * (va * std::pow(x[ChamberPressureA] - p_.reservoir.pressure_pa, 2.0) / std::max(fa.bulk_modulus, 1.0) +
                                         vb * std::pow(x[ChamberPressureB] - p_.reservoir.pressure_pa, 2.0) / std::max(fb.bulk_modulus, 1.0));
    d.accumulator_energy_j = accumulator.gas_energy(x[AccumulatorFluidVolume], modifiers.accumulator_precharge_multiplier);
    d.mechanical_energy_j = 0.5 * actuator_parameters.mass_kg * x[Velocity] * x[Velocity];
    d.pump_rotational_energy_j = 0.5 * p_.pump_station.shaft_inertia_kg_m2 *
        x[PumpShaftSpeed] * x[PumpShaftSpeed];
    d.total_stored_energy_j = d.thermal_energy_j + d.compressive_energy_j +
        d.accumulator_energy_j + d.mechanical_energy_j + d.pump_rotational_energy_j;
    d.hydraulic_input_power_w = p_.pump_station.enabled ? pump_sample.hydraulic_power_w :
        (current_input.supply_absolute_pa - p_.reservoir.pressure_pa) * x[SupplyFlow];
    d.pump_shaft_power_w = pump_sample.shaft_power_w;
    d.valve_electrical_power_w = d.valve_drive_voltage_v * d.valve_coil_current_a;
    d.load_power_w = current_input.external_load_n * x[Velocity];
    d.friction_power_w = d.friction_force_n * x[Velocity];
    const double internal_leak = actuator_parameters.leakage_m3_per_s_pa *
        (x[ChamberPressureA] - x[ChamberPressureB]) / mean_mu;
    d.leakage_power_w = std::abs(internal_leak * (x[ChamberPressureA] - x[ChamberPressureB])) +
        d.external_leakage_a_m3_s * std::max(x[ChamberPressureA] - p_.reservoir.pressure_pa, 0.0) +
        d.external_leakage_b_m3_s * std::max(x[ChamberPressureB] - p_.reservoir.pressure_pa, 0.0);
    d.wall_heat_flow_w = actuator_parameters.heat_transfer_w_per_k *
        ((p_.a_pipe.wall_temperature_k - x[ChamberTemperatureA]) +
         (p_.b_pipe.wall_temperature_k - x[ChamberTemperatureB]));
    return d;
}

double ThermalLiquidNetwork::conservation_residual(double time, const dae::Vector& x, const dae::Vector& z) const {
    dae::Vector g;
    algebraic_residual(time, x, z, g);
    double norm = 0.0;
    for (double value : g) norm = std::max(norm, std::abs(value));
    return norm;
}

namespace {
dae::Vector network_state_scales() {
    return dae::Vector{
        1e-4, 1e-4, 1e-4, 1e-4,
        10.0, 10.0, 10.0, 10.0,
        1e6, 1e6, 10.0, 10.0,
        0.01, 0.5, 4e-4, 0.1,
        1.0, 1.0, 1.0, 1.0, 1e-4,
        1.0, 200.0, 0.5, 0.2, 20.0};
}
}

ThermalLiquidSession::ThermalLiquidSession(NetworkParameters parameters,
                                           dae::StepOptions options,
                                           double initial_step,
                                           std::vector<FaultEvent> faults)
    : network_(std::move(parameters), std::move(faults)), options_(options), initial_step_(initial_step) {
    options_.newton.relative_tolerance = 0.0;
    options_.newton.absolute_tolerance = std::min(options_.newton.absolute_tolerance, 1e-7);
    solver_ = std::make_unique<dae::BackwardEulerSolver>(
        kDifferentialCount, kAlgebraicCount,
        [this](double t, const dae::Vector& x, const dae::Vector& z, dae::Vector& f) {
            network_.differential_rhs(t, x, z, f);
        },
        [this](double t, const dae::Vector& x, const dae::Vector& z, dae::Vector& g) {
            network_.algebraic_residual(t, x, z, g);
        },
        options_, network_state_scales());
    reset();
}

ThermalLiquidSession::~ThermalLiquidSession() = default;

void ThermalLiquidSession::reset() {
    time_ = 0.0;
    suggested_step_ = std::clamp(initial_step_, options_.minimum_step, options_.maximum_step);
    differential_ = network_.initial_differential();
    algebraic_ = network_.initial_algebraic();
}

dae::StepReport ThermalLiquidSession::step_adaptive(double maximum_advance) {
    if (!(maximum_advance > 0.0)) throw std::invalid_argument("maximum_advance must be positive");
    double h = std::min(suggested_step_, maximum_advance);
    dae::StepReport report = solver_->step(time_, differential_, algebraic_, h);
    if (report.accepted) suggested_step_ = report.suggested_step;
    return report;
}

dae::StepReport ThermalLiquidSession::step_fixed(double step_size) {
    if (!(step_size > 0.0)) throw std::invalid_argument("step_size must be positive");
    return solver_->fixed_step(time_, differential_, algebraic_, step_size);
}

NetworkInput ThermalLiquidSession::input() const noexcept { return network_.scenario(time_); }
NetworkDiagnostics ThermalLiquidSession::diagnostics() const {
    return network_.diagnostics(time_, differential_, algebraic_);
}

NetworkSimulationResult simulate_thermal_liquid(double stop_time, double output_dt, double initial_step,
                                                const dae::StepOptions& requested_options,
                                                const NetworkParameters& parameters,
                                                const std::vector<FaultEvent>& faults) {
    if (!(stop_time > 0.0 && output_dt > 0.0 && initial_step > 0.0)) throw std::invalid_argument("TL simulation times must be positive");
    dae::StepOptions options = requested_options;
    options.maximum_step = std::min(options.maximum_step, output_dt);
    ThermalLiquidSession session(parameters, options, initial_step, faults);
    const ThermalLiquidNetwork& network = session.network();
    NetworkSimulationResult result{};
    result.minimum_step = std::numeric_limits<double>::infinity();
    const std::size_t sample_count = static_cast<std::size_t>(std::llround(stop_time / output_dt)) + 1;
    result.samples.reserve(sample_count);
    result.samples.push_back(NetworkSample{session.time(), to_array<kDifferentialCount>(session.differential_state()),
                                           to_array<kAlgebraicCount>(session.algebraic_state()),
                                           session.input(), session.diagnostics()});

    for (std::size_t sample_index = 1; sample_index < sample_count; ++sample_index) {
        const double target = std::min(stop_time, static_cast<double>(sample_index) * output_dt);
        while (session.time() < target - 1e-14) {
            const double old_time = session.time();
            dae::StepReport sr = session.step_adaptive(target - session.time());
            if (!sr.accepted) {
                ++result.rejected_steps;
                const auto& x = session.differential_state();
                const auto pn = network.valve_node_pressures(x);
                throw std::runtime_error("TL DAE step failed at t=" + std::to_string(old_time) +
                    ", h=" + std::to_string(sr.attempted_step) + ": " + sr.message +
                    "; Newton: " + sr.newton.message +
                    ", residual=" + std::to_string(sr.newton.residual_norm) +
                    ", x=" + std::to_string(x[Position]) +
                    ", v=" + std::to_string(x[Velocity]) +
                    ", pA=" + std::to_string(x[ChamberPressureA]) +
                    ", pB=" + std::to_string(x[ChamberPressureB]) +
                    ", pP=" + std::to_string(pn[0]) +
                    ", pT=" + std::to_string(pn[1]) +
                    ", pVA=" + std::to_string(pn[2]) +
                    ", pVB=" + std::to_string(pn[3]));
            }
            ++result.accepted_steps;
            result.newton_iterations += sr.newton.iterations;
            const double accepted_h = session.time() - old_time;
            result.minimum_step = std::min(result.minimum_step, accepted_h);
            result.maximum_step = std::max(result.maximum_step, accepted_h);
            if (!all_finite(session.differential_state()) || !all_finite(session.algebraic_state())) {
                result.finite = false;
                throw std::runtime_error("TL DAE simulation produced NaN or Inf at t=" + std::to_string(session.time()));
            }
        }
        result.samples.push_back(NetworkSample{session.time(), to_array<kDifferentialCount>(session.differential_state()),
                                               to_array<kAlgebraicCount>(session.algebraic_state()),
                                               session.input(), session.diagnostics()});
    }
    if (!std::isfinite(result.minimum_step)) result.minimum_step = 0.0;
    return result;
}

void write_network_csv(const NetworkSimulationResult& result, const std::filesystem::path& path) {
    if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path());
    std::ofstream file(path); if (!file) throw std::runtime_error("cannot open TL CSV: " + path.string());
    file << "time,q_supply,q_return,q_a,q_b,T_supply,T_return,T_line_a,T_line_b,p_a,p_b,T_a,T_b,position,velocity,spool,spool_rate,coord_p,coord_t,coord_a,coord_b,accumulator_fluid_volume,pump_pressure_coord,pump_speed,pump_swashplate,valve_coil_current,valve_coil_temperature,q_pa,q_pb,q_at,q_bt,p_valve_p,p_valve_t,p_valve_a,p_valve_b,command,supply_pressure_target,reservoir_temperature,load,relief_flow,makeup_a,makeup_b,return_makeup,external_leak_a,external_leak_b,filter_dp,filter_bypass,accumulator_flow,accumulator_gas_pressure,effective_air_fraction,effective_bulk_a,effective_bulk_b,valve_constitutive_residual,manifold_storage_flow,thermal_energy,compressive_energy,accumulator_energy,mechanical_energy,pump_rotational_energy,total_stored_energy,hydraulic_input_power,pump_shaft_power,valve_electrical_power,load_power,friction_power,leakage_power,wall_heat_flow,area_pa,area_pb,area_at,area_bt,pump_outlet_pressure,pump_delivered_flow,pump_geometric_flow,pump_leakage_flow,pump_hydraulic_torque,pump_motor_torque,pump_efficiency,valve_drive_voltage,valve_flow_force,valve_spool_friction,valve_spool_stop\n";
    file << std::setprecision(17);
    for (const auto& q : result.samples) {
        file << q.time; for(double v:q.differential)file<<','<<v; for(double v:q.algebraic)file<<','<<v; for(double v:q.diagnostics.valve_node_pressure_pa)file<<','<<v;
        file<<','<<q.input.command_m<<','<<q.input.supply_absolute_pa<<','<<q.input.reservoir_temperature_k<<','<<q.input.external_load_n
            <<','<<q.diagnostics.relief_flow_m3_s<<','<<q.diagnostics.makeup_flow_a_m3_s<<','<<q.diagnostics.makeup_flow_b_m3_s<<','<<q.diagnostics.return_makeup_flow_m3_s
            <<','<<q.diagnostics.external_leakage_a_m3_s<<','<<q.diagnostics.external_leakage_b_m3_s<<','<<q.diagnostics.filter_pressure_drop_pa<<','<<q.diagnostics.filter_bypass_flow_m3_s
            <<','<<q.diagnostics.accumulator_flow_m3_s<<','<<q.diagnostics.accumulator_gas_pressure_pa<<','<<q.diagnostics.effective_air_fraction<<','<<q.diagnostics.effective_bulk_modulus_a_pa<<','<<q.diagnostics.effective_bulk_modulus_b_pa
            <<','<<q.diagnostics.valve_constitutive_residual_m3_s<<','<<q.diagnostics.manifold_storage_flow_m3_s<<','<<q.diagnostics.thermal_energy_j<<','<<q.diagnostics.compressive_energy_j
            <<','<<q.diagnostics.accumulator_energy_j<<','<<q.diagnostics.mechanical_energy_j<<','<<q.diagnostics.pump_rotational_energy_j<<','<<q.diagnostics.total_stored_energy_j<<','<<q.diagnostics.hydraulic_input_power_w
            <<','<<q.diagnostics.pump_shaft_power_w<<','<<q.diagnostics.valve_electrical_power_w<<','<<q.diagnostics.load_power_w<<','<<q.diagnostics.friction_power_w<<','<<q.diagnostics.leakage_power_w<<','<<q.diagnostics.wall_heat_flow_w
            <<','<<q.diagnostics.valve_edge_areas.pa<<','<<q.diagnostics.valve_edge_areas.pb<<','<<q.diagnostics.valve_edge_areas.at<<','<<q.diagnostics.valve_edge_areas.bt
            <<','<<q.diagnostics.pump_outlet_pressure_pa<<','<<q.diagnostics.pump_delivered_flow_m3_s<<','<<q.diagnostics.pump_geometric_flow_m3_s<<','<<q.diagnostics.pump_leakage_flow_m3_s
            <<','<<q.diagnostics.pump_hydraulic_torque_n_m<<','<<q.diagnostics.pump_motor_torque_n_m<<','<<q.diagnostics.pump_efficiency<<','<<q.diagnostics.valve_drive_voltage_v
            <<','<<q.diagnostics.valve_flow_force_n<<','<<q.diagnostics.valve_spool_friction_force_n<<','<<q.diagnostics.valve_spool_stop_force_n<<'\n';
    }
}

void write_network_summary_json(const NetworkSimulationResult& result, const std::filesystem::path& path) {
    if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path());
    std::ofstream file(path);
    if (!file) throw std::runtime_error("cannot open TL JSON: " + path.string());
    const auto& last = result.samples.back();
    file << std::setprecision(17)
         << "{\n  \"model\": \"thermal_liquid_component_network_index1_dae\",\n"
         << "  \"finite\": " << (result.finite ? "true" : "false") << ",\n"
         << "  \"sample_count\": " << result.samples.size() << ",\n"
         << "  \"accepted_steps\": " << result.accepted_steps << ",\n"
         << "  \"rejected_steps\": " << result.rejected_steps << ",\n"
         << "  \"newton_iterations\": " << result.newton_iterations << ",\n"
         << "  \"minimum_step\": " << result.minimum_step << ",\n"
         << "  \"maximum_step\": " << result.maximum_step << ",\n"
         << "  \"final_position\": " << last.differential[Position] << ",\n"
         << "  \"final_velocity\": " << last.differential[Velocity] << ",\n"
         << "  \"final_pressure_a\": " << last.differential[ChamberPressureA] << ",\n"
         << "  \"final_pressure_b\": " << last.differential[ChamberPressureB] << ",\n"
         << "  \"final_temperature_a\": " << last.differential[ChamberTemperatureA] << ",\n"
         << "  \"final_temperature_b\": " << last.differential[ChamberTemperatureB] << ",\n"
         << "  \"final_accumulator_fluid_volume\": " << last.differential[AccumulatorFluidVolume] << ",\n"
         << "  \"final_pump_outlet_pressure\": " << last.diagnostics.pump_outlet_pressure_pa << ",\n"
         << "  \"final_pump_speed\": " << last.differential[PumpShaftSpeed] << ",\n"
         << "  \"final_valve_coil_current\": " << last.differential[ValveCoilCurrent] << ",\n"
         << "  \"final_total_stored_energy\": " << last.diagnostics.total_stored_energy_j << "\n}\n";
}

} // namespace ehss::tl
