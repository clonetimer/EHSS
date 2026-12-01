#include "ehss/c_api.h"

#include "ehss/nonlinear.hpp"
#include "ehss/simulator.hpp"
#include "ehss/tl_network.hpp"
#include "ehss/version.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

struct ehss_model_handle {
    ehss::NonlinearParameters parameters;
};

struct ehss_tl_session_handle {
    ehss::tl::NetworkParameters parameters{};
    std::vector<ehss::tl::FaultEvent> faults{};
    ehss::dae::StepOptions options{};
    double initial_step{2e-5};
    std::unique_ptr<ehss::tl::ThermalLiquidSession> session;

    ehss_tl_session_handle() {
        options.maximum_step = 2e-4;
        options.minimum_step = 1e-8;
        options.absolute_tolerance = 1e-5;
        options.relative_tolerance = 2e-4;
        options.newton.max_iterations = 18;
        options.newton.absolute_tolerance = 1e-7;
        options.newton.relative_tolerance = 0.0;
        rebuild();
    }

    void rebuild() {
        session = std::make_unique<ehss::tl::ThermalLiquidSession>(parameters, options, initial_step, faults);
    }
};

namespace {
thread_local std::string g_last_error;

ehss::NonlinearConfiguration as_configuration(int value) {
    if (value < 0 || value > 5) throw std::invalid_argument("invalid nonlinear configuration");
    return static_cast<ehss::NonlinearConfiguration>(value);
}

ehss::LinearModel as_linear_model(int value) {
    if (value < 0 || value > 5) throw std::invalid_argument("invalid linear model");
    return static_cast<ehss::LinearModel>(value);
}



ehss::tl::FaultTarget as_fault_target(int value) {
    if (value < 0 || value > 26) throw std::invalid_argument("invalid fault target");
    return static_cast<ehss::tl::FaultTarget>(value);
}

ehss::tl::FaultMode as_fault_mode(int value) {
    if (value < 0 || value > 29) throw std::invalid_argument("invalid fault mode");
    return static_cast<ehss::tl::FaultMode>(value);
}

ehss::tl::FaultProfile as_fault_profile(int value) {
    if (value < 0 || value > 4) throw std::invalid_argument("invalid fault profile");
    return static_cast<ehss::tl::FaultProfile>(value);
}

ehss::tl::FaultEvent as_fault_event(const ehss_fault_event& source) {
    ehss::tl::FaultEvent event{};
    event.id = source.id[0] ? source.id : "fault";
    event.target = as_fault_target(source.target);
    event.mode = as_fault_mode(source.mode);
    event.profile = as_fault_profile(source.profile);
    event.start_time_s = source.start_time_s;
    event.end_time_s = source.end_time_s;
    event.severity = source.severity;
    event.value = source.value;
    event.time_constant_s = source.time_constant_s;
    event.period_s = source.period_s;
    event.duty_cycle = source.duty_cycle;
    event.seed = static_cast<std::uint64_t>(source.seed);
    return event;
}

double parameter_value(const ehss::tl::NetworkParameters& p, int id) {
    switch (id) {
        case EHSS_TL_PARAM_VALVE_LEAKAGE_AREA: return p.valve.leakage_area_m2;
        case EHSS_TL_PARAM_VALVE_DEADZONE_CURRENT: return p.valve_deadzone_current_a;
        case EHSS_TL_PARAM_VALVE_NATURAL_FREQUENCY: return p.valve_wn_rad_s;
        case EHSS_TL_PARAM_VALVE_DC_GAIN: return p.valve_dc_gain_m_a;
        case EHSS_TL_PARAM_VALVE_MAX_SPOOL: return p.valve.max_spool_m;
        case EHSS_TL_PARAM_SUPPLY_PIPE_DIAMETER: return p.supply_pipe.diameter_m;
        case EHSS_TL_PARAM_RETURN_PIPE_DIAMETER: return p.return_pipe.diameter_m;
        case EHSS_TL_PARAM_A_PIPE_DIAMETER: return p.a_pipe.diameter_m;
        case EHSS_TL_PARAM_B_PIPE_DIAMETER: return p.b_pipe.diameter_m;
        case EHSS_TL_PARAM_ACTUATOR_INTERNAL_LEAKAGE: return p.actuator.leakage_m3_per_s_pa;
        case EHSS_TL_PARAM_ACTUATOR_COULOMB_FRICTION: return p.actuator.coulomb_force_n;
        case EHSS_TL_PARAM_ACTUATOR_BREAKAWAY_FRICTION: return p.actuator.breakaway_force_n;
        case EHSS_TL_PARAM_ACTUATOR_VISCOUS_FRICTION: return p.actuator.viscous_n_s_m;
        case EHSS_TL_PARAM_RELIEF_CRACKING_PRESSURE: return p.relief.cracking_pressure_pa;
        case EHSS_TL_PARAM_RELIEF_MAXIMUM_AREA: return p.relief.maximum_area_m2;
        case EHSS_TL_PARAM_MAKEUP_MAXIMUM_AREA: return p.makeup.maximum_area_m2;
        case EHSS_TL_PARAM_SUPPLY_PRESSURE_BEFORE: return p.supply_before_absolute_pa;
        case EHSS_TL_PARAM_SUPPLY_PRESSURE_AFTER: return p.supply_after_absolute_pa;
        case EHSS_TL_PARAM_POSITION_CONTROLLER_GAIN: return p.position_controller_a_per_m;
        case EHSS_TL_PARAM_VALVE_NODE_VOLUME: return p.valve_node_volume_m3;
        case EHSS_TL_PARAM_VALVE_AREA_GRADIENT: return p.valve.area_gradient_m;
        case EHSS_TL_PARAM_ACTUATOR_AREA_A: return p.actuator.area_a_m2;
        case EHSS_TL_PARAM_ACTUATOR_AREA_B: return p.actuator.area_b_m2;
        case EHSS_TL_PARAM_ACTUATOR_MASS: return p.actuator.mass_kg;
        case EHSS_TL_PARAM_ACTUATOR_EXTERNAL_LEAKAGE_A: return p.actuator.external_leakage_a_m3_per_s_pa;
        case EHSS_TL_PARAM_ACTUATOR_EXTERNAL_LEAKAGE_B: return p.actuator.external_leakage_b_m3_per_s_pa;
        case EHSS_TL_PARAM_ENTRAINED_AIR_FRACTION: return p.entrained_air_fraction_ref;
        case EHSS_TL_PARAM_FILTER_ENABLED: return p.supply_filter.enabled ? 1.0 : 0.0;
        case EHSS_TL_PARAM_FILTER_CLEAN_PRESSURE_DROP: return p.supply_filter.clean_pressure_drop_pa;
        case EHSS_TL_PARAM_FILTER_NOMINAL_FLOW: return p.supply_filter.nominal_flow_m3_s;
        case EHSS_TL_PARAM_ACCUMULATOR_ENABLED: return p.supply_accumulator.enabled ? 1.0 : 0.0;
        case EHSS_TL_PARAM_ACCUMULATOR_PRECHARGE_PRESSURE: return p.supply_accumulator.precharge_pressure_pa;
        case EHSS_TL_PARAM_ACCUMULATOR_GAS_VOLUME: return p.supply_accumulator.gas_volume_m3;
        case EHSS_TL_PARAM_ACCUMULATOR_MAX_FLUID_VOLUME: return p.supply_accumulator.maximum_fluid_volume_m3;
        case EHSS_TL_PARAM_ACCUMULATOR_PORT_RESISTANCE: return p.supply_accumulator.port_resistance_pa_s_m3;
        case EHSS_TL_PARAM_ACCUMULATOR_MAXIMUM_FLOW: return p.supply_accumulator.maximum_flow_m3_s;
        case EHSS_TL_PARAM_PUMP_ENABLED: return p.pump_station.enabled ? 1.0 : 0.0;
        case EHSS_TL_PARAM_PUMP_DISPLACEMENT: return p.pump_station.displacement_m3_per_rev;
        case EHSS_TL_PARAM_PUMP_NOMINAL_SPEED: return p.pump_station.nominal_speed_rad_s;
        case EHSS_TL_PARAM_PUMP_VOLUMETRIC_EFFICIENCY: return p.pump_station.volumetric_efficiency;
        case EHSS_TL_PARAM_PUMP_MECHANICAL_EFFICIENCY: return p.pump_station.mechanical_efficiency;
        case EHSS_TL_PARAM_PUMP_INTERNAL_LEAKAGE: return p.pump_station.internal_leakage_m3_s_pa;
        case EHSS_TL_PARAM_PUMP_OUTLET_VOLUME: return p.pump_station.outlet_volume_m3;
        case EHSS_TL_PARAM_PUMP_REGULATOR_GAIN: return p.pump_station.pressure_controller_per_pa;
        case EHSS_TL_PARAM_VALVE_DETAILED_DYNAMICS_ENABLED: return p.valve_actuator.detailed_dynamics_enabled ? 1.0 : 0.0;
        case EHSS_TL_PARAM_VALVE_COIL_RESISTANCE: return p.valve_actuator.coil_resistance_ref_ohm;
        case EHSS_TL_PARAM_VALVE_COIL_INDUCTANCE: return p.valve_actuator.coil_inductance_h;
        case EHSS_TL_PARAM_VALVE_FORCE_CONSTANT: return p.valve_actuator.force_constant_n_a;
        case EHSS_TL_PARAM_VALVE_SPOOL_MASS: return p.valve_actuator.spool_mass_kg;
        case EHSS_TL_PARAM_VALVE_CENTERING_SPRING: return p.valve_actuator.centering_spring_n_m;
        case EHSS_TL_PARAM_VALVE_SPOOL_FRICTION: return p.valve_actuator.coulomb_force_n;
        case EHSS_TL_PARAM_VALVE_OVERLAP_PA: return p.valve.overlap_pa_m;
        case EHSS_TL_PARAM_VALVE_OVERLAP_PB: return p.valve.overlap_pb_m;
        case EHSS_TL_PARAM_VALVE_OVERLAP_AT: return p.valve.overlap_at_m;
        case EHSS_TL_PARAM_VALVE_OVERLAP_BT: return p.valve.overlap_bt_m;
        case EHSS_TL_PARAM_COMMAND_PROFILE: return static_cast<double>(p.command_profile);
        case EHSS_TL_PARAM_COMMAND_START_TIME: return p.command_step_time_s;
        case EHSS_TL_PARAM_COMMAND_BEFORE: return p.command_before_m;
        case EHSS_TL_PARAM_COMMAND_AFTER: return p.command_after_m;
        case EHSS_TL_PARAM_COMMAND_AMPLITUDE: return p.command_amplitude_m;
        case EHSS_TL_PARAM_COMMAND_FREQUENCY: return p.command_frequency_hz;
        case EHSS_TL_PARAM_COMMAND_RATE: return p.command_rate_m_s;
        case EHSS_TL_PARAM_COMMAND_PHASE: return p.command_phase_rad;
        case EHSS_TL_PARAM_COMMAND_SEED: return static_cast<double>(p.command_seed);
        default: throw std::invalid_argument("invalid TL parameter id");
    }
}

void set_parameter_value(ehss::tl::NetworkParameters& p, int id, double value) {
    switch (id) {
        case EHSS_TL_PARAM_VALVE_LEAKAGE_AREA: p.valve.leakage_area_m2=value; break;
        case EHSS_TL_PARAM_VALVE_DEADZONE_CURRENT: p.valve_deadzone_current_a=value; break;
        case EHSS_TL_PARAM_VALVE_NATURAL_FREQUENCY: p.valve_wn_rad_s=value; break;
        case EHSS_TL_PARAM_VALVE_DC_GAIN: p.valve_dc_gain_m_a=value; break;
        case EHSS_TL_PARAM_VALVE_MAX_SPOOL: p.valve.max_spool_m=value; break;
        case EHSS_TL_PARAM_SUPPLY_PIPE_DIAMETER: p.supply_pipe.diameter_m=value; break;
        case EHSS_TL_PARAM_RETURN_PIPE_DIAMETER: p.return_pipe.diameter_m=value; break;
        case EHSS_TL_PARAM_A_PIPE_DIAMETER: p.a_pipe.diameter_m=value; break;
        case EHSS_TL_PARAM_B_PIPE_DIAMETER: p.b_pipe.diameter_m=value; break;
        case EHSS_TL_PARAM_ACTUATOR_INTERNAL_LEAKAGE: p.actuator.leakage_m3_per_s_pa=value; break;
        case EHSS_TL_PARAM_ACTUATOR_COULOMB_FRICTION: p.actuator.coulomb_force_n=value; break;
        case EHSS_TL_PARAM_ACTUATOR_BREAKAWAY_FRICTION: p.actuator.breakaway_force_n=value; break;
        case EHSS_TL_PARAM_ACTUATOR_VISCOUS_FRICTION: p.actuator.viscous_n_s_m=value; break;
        case EHSS_TL_PARAM_RELIEF_CRACKING_PRESSURE: p.relief.cracking_pressure_pa=value; break;
        case EHSS_TL_PARAM_RELIEF_MAXIMUM_AREA: p.relief.maximum_area_m2=value; break;
        case EHSS_TL_PARAM_MAKEUP_MAXIMUM_AREA: p.makeup.maximum_area_m2=value; break;
        case EHSS_TL_PARAM_SUPPLY_PRESSURE_BEFORE: p.supply_before_absolute_pa=value; break;
        case EHSS_TL_PARAM_SUPPLY_PRESSURE_AFTER: p.supply_after_absolute_pa=value; break;
        case EHSS_TL_PARAM_POSITION_CONTROLLER_GAIN: p.position_controller_a_per_m=value; break;
        case EHSS_TL_PARAM_VALVE_NODE_VOLUME: p.valve_node_volume_m3=value; break;
        case EHSS_TL_PARAM_VALVE_AREA_GRADIENT: p.valve.area_gradient_m=value; break;
        case EHSS_TL_PARAM_ACTUATOR_AREA_A: p.actuator.area_a_m2=value; break;
        case EHSS_TL_PARAM_ACTUATOR_AREA_B: p.actuator.area_b_m2=value; break;
        case EHSS_TL_PARAM_ACTUATOR_MASS: p.actuator.mass_kg=value; break;
        case EHSS_TL_PARAM_ACTUATOR_EXTERNAL_LEAKAGE_A: p.actuator.external_leakage_a_m3_per_s_pa=value; break;
        case EHSS_TL_PARAM_ACTUATOR_EXTERNAL_LEAKAGE_B: p.actuator.external_leakage_b_m3_per_s_pa=value; break;
        case EHSS_TL_PARAM_ENTRAINED_AIR_FRACTION: p.entrained_air_fraction_ref=std::clamp(value,0.0,0.20); break;
        case EHSS_TL_PARAM_FILTER_ENABLED: p.supply_filter.enabled=value!=0.0; break;
        case EHSS_TL_PARAM_FILTER_CLEAN_PRESSURE_DROP: p.supply_filter.clean_pressure_drop_pa=value; break;
        case EHSS_TL_PARAM_FILTER_NOMINAL_FLOW: p.supply_filter.nominal_flow_m3_s=value; break;
        case EHSS_TL_PARAM_ACCUMULATOR_ENABLED: p.supply_accumulator.enabled=value!=0.0; break;
        case EHSS_TL_PARAM_ACCUMULATOR_PRECHARGE_PRESSURE: p.supply_accumulator.precharge_pressure_pa=value; break;
        case EHSS_TL_PARAM_ACCUMULATOR_GAS_VOLUME: p.supply_accumulator.gas_volume_m3=value; break;
        case EHSS_TL_PARAM_ACCUMULATOR_MAX_FLUID_VOLUME: p.supply_accumulator.maximum_fluid_volume_m3=value; break;
        case EHSS_TL_PARAM_ACCUMULATOR_PORT_RESISTANCE: p.supply_accumulator.port_resistance_pa_s_m3=value; break;
        case EHSS_TL_PARAM_ACCUMULATOR_MAXIMUM_FLOW: p.supply_accumulator.maximum_flow_m3_s=value; break;
        case EHSS_TL_PARAM_PUMP_ENABLED: p.pump_station.enabled=value!=0.0; break;
        case EHSS_TL_PARAM_PUMP_DISPLACEMENT: p.pump_station.displacement_m3_per_rev=value; break;
        case EHSS_TL_PARAM_PUMP_NOMINAL_SPEED: p.pump_station.nominal_speed_rad_s=value; break;
        case EHSS_TL_PARAM_PUMP_VOLUMETRIC_EFFICIENCY: p.pump_station.volumetric_efficiency=std::clamp(value,0.01,1.0); break;
        case EHSS_TL_PARAM_PUMP_MECHANICAL_EFFICIENCY: p.pump_station.mechanical_efficiency=std::clamp(value,0.01,1.0); break;
        case EHSS_TL_PARAM_PUMP_INTERNAL_LEAKAGE: p.pump_station.internal_leakage_m3_s_pa=value; break;
        case EHSS_TL_PARAM_PUMP_OUTLET_VOLUME: p.pump_station.outlet_volume_m3=value; break;
        case EHSS_TL_PARAM_PUMP_REGULATOR_GAIN: p.pump_station.pressure_controller_per_pa=value; break;
        case EHSS_TL_PARAM_VALVE_DETAILED_DYNAMICS_ENABLED: p.valve_actuator.detailed_dynamics_enabled=value!=0.0; break;
        case EHSS_TL_PARAM_VALVE_COIL_RESISTANCE: p.valve_actuator.coil_resistance_ref_ohm=value; break;
        case EHSS_TL_PARAM_VALVE_COIL_INDUCTANCE: p.valve_actuator.coil_inductance_h=value; break;
        case EHSS_TL_PARAM_VALVE_FORCE_CONSTANT: p.valve_actuator.force_constant_n_a=value; break;
        case EHSS_TL_PARAM_VALVE_SPOOL_MASS: p.valve_actuator.spool_mass_kg=value; break;
        case EHSS_TL_PARAM_VALVE_CENTERING_SPRING: p.valve_actuator.centering_spring_n_m=value; break;
        case EHSS_TL_PARAM_VALVE_SPOOL_FRICTION: p.valve_actuator.coulomb_force_n=value; break;
        case EHSS_TL_PARAM_VALVE_OVERLAP_PA: p.valve.overlap_pa_m=value; break;
        case EHSS_TL_PARAM_VALVE_OVERLAP_PB: p.valve.overlap_pb_m=value; break;
        case EHSS_TL_PARAM_VALVE_OVERLAP_AT: p.valve.overlap_at_m=value; break;
        case EHSS_TL_PARAM_VALVE_OVERLAP_BT: p.valve.overlap_bt_m=value; break;
        case EHSS_TL_PARAM_COMMAND_PROFILE: if (value < 0.0 || value > 5.0 || std::floor(value) != value) throw std::invalid_argument("invalid command profile"); p.command_profile=static_cast<int>(value); break;
        case EHSS_TL_PARAM_COMMAND_START_TIME: p.command_step_time_s=std::max(0.0,value); break;
        case EHSS_TL_PARAM_COMMAND_BEFORE: p.command_before_m=value; break;
        case EHSS_TL_PARAM_COMMAND_AFTER: p.command_after_m=value; break;
        case EHSS_TL_PARAM_COMMAND_AMPLITUDE: p.command_amplitude_m=std::clamp(value,0.0,0.04); break;
        case EHSS_TL_PARAM_COMMAND_FREQUENCY: p.command_frequency_hz=std::clamp(value,0.01,20.0); break;
        case EHSS_TL_PARAM_COMMAND_RATE: p.command_rate_m_s=std::clamp(value,0.0001,1.0); break;
        case EHSS_TL_PARAM_COMMAND_PHASE: p.command_phase_rad=value; break;
        case EHSS_TL_PARAM_COMMAND_SEED: if (value < 0.0 || value > 4294967295.0 || std::floor(value) != value) throw std::invalid_argument("invalid command seed"); p.command_seed=static_cast<std::uint64_t>(value); break;
        default: throw std::invalid_argument("invalid TL parameter id");
    }
}

void copy_tl_report(const ehss::dae::StepReport& source, ehss_tl_step_report* destination) {
    if (!destination) return;
    destination->accepted = source.accepted ? 1 : 0;
    destination->attempted_step = source.attempted_step;
    destination->suggested_step = source.suggested_step;
    destination->error_norm = source.error_norm;
    destination->newton_converged = source.newton.converged ? 1 : 0;
    destination->newton_iterations = source.newton.iterations;
    destination->newton_residual_norm = source.newton.residual_norm;
}

void copy_tl_diagnostics(const ehss::tl::NetworkDiagnostics& d, double output[EHSS_TL_DIAGNOSTIC_COUNT]) {
    output[0]=d.valve_flows.p_to_a; output[1]=d.valve_flows.p_to_b; output[2]=d.valve_flows.a_to_t; output[3]=d.valve_flows.b_to_t;
    output[4]=d.valve_flows.p_total; output[5]=d.valve_flows.a_line; output[6]=d.valve_flows.b_line; output[7]=d.valve_flows.t_total;
    std::copy(d.valve_node_pressure_pa.begin(),d.valve_node_pressure_pa.end(),output+8);
    output[12]=d.relief_flow_m3_s; output[13]=d.makeup_flow_a_m3_s; output[14]=d.makeup_flow_b_m3_s; output[15]=d.return_makeup_flow_m3_s;
    output[16]=d.external_leakage_a_m3_s; output[17]=d.external_leakage_b_m3_s; output[18]=d.filter_pressure_drop_pa; output[19]=d.filter_bypass_flow_m3_s;
    output[20]=d.accumulator_flow_m3_s; output[21]=d.accumulator_gas_pressure_pa; output[22]=d.accumulator_fluid_volume_m3; output[23]=d.effective_air_fraction;
    output[24]=d.effective_bulk_modulus_a_pa; output[25]=d.effective_bulk_modulus_b_pa; output[26]=d.hydraulic_force_n; output[27]=d.friction_force_n;
    output[28]=d.hard_stop_force_n; output[29]=d.valve_constitutive_residual_m3_s; output[30]=d.manifold_storage_flow_m3_s; output[31]=d.thermal_energy_j;
    output[32]=d.compressive_energy_j; output[33]=d.accumulator_energy_j; output[34]=d.mechanical_energy_j; output[35]=d.total_stored_energy_j;
    output[36]=d.hydraulic_input_power_w; output[37]=d.load_power_w; output[38]=d.friction_power_w; output[39]=d.leakage_power_w; output[40]=d.wall_heat_flow_w;
    output[41]=d.valve_edge_areas.pa; output[42]=d.valve_edge_areas.pb; output[43]=d.valve_edge_areas.at; output[44]=d.valve_edge_areas.bt;
    output[45]=d.pump_outlet_pressure_pa; output[46]=d.pump_delivered_flow_m3_s; output[47]=d.pump_geometric_flow_m3_s; output[48]=d.pump_leakage_flow_m3_s;
    output[49]=d.pump_hydraulic_torque_n_m; output[50]=d.pump_motor_torque_n_m; output[51]=d.pump_swashplate; output[52]=d.pump_speed_rad_s; output[53]=d.pump_efficiency;
    output[54]=d.valve_coil_current_a; output[55]=d.valve_coil_temperature_k; output[56]=d.valve_drive_voltage_v; output[57]=d.valve_flow_force_n;
    output[58]=d.valve_spool_friction_force_n; output[59]=d.valve_spool_stop_force_n; output[60]=d.pump_rotational_energy_j; output[61]=d.pump_shaft_power_w; output[62]=d.valve_electrical_power_w;
}

template <typename Function>
int guarded(Function&& function) noexcept {
    try {
        g_last_error.clear();
        function();
        return 0;
    } catch (const std::exception& error) {
        g_last_error = error.what();
        return -1;
    } catch (...) {
        g_last_error = "unknown C++ exception";
        return -2;
    }
}
}

extern "C" {

const char* ehss_version(void) {
    return ehss::kVersion;
}

const char* ehss_baseline(void) {
    return ehss::kBaseline;
}

const char* ehss_last_error(void) {
    return g_last_error.c_str();
}

ehss_model_handle* ehss_model_create(int configuration) {
    try {
        g_last_error.clear();
        auto* model = new ehss_model_handle;
        model->parameters = ehss::nonlinear_parameters(as_configuration(configuration));
        return model;
    } catch (const std::exception& error) {
        g_last_error = error.what();
        return nullptr;
    } catch (...) {
        g_last_error = "unknown C++ exception";
        return nullptr;
    }
}

void ehss_model_destroy(ehss_model_handle* model) {
    delete model;
}

int ehss_model_initial_state(const ehss_model_handle* model, double state[6]) {
    return guarded([&] {
        if (!model || !state) throw std::invalid_argument("null pointer");
        const auto initial = ehss::nonlinear_initial_state(model->parameters);
        std::copy(initial.begin(), initial.end(), state);
    });
}

int ehss_model_rhs(
    const ehss_model_handle* model,
    const double state[6],
    const double external_input[4],
    double derivative[6]) {
    return guarded([&] {
        if (!model || !state || !external_input || !derivative) throw std::invalid_argument("null pointer");
        ehss::CombinedState s{};
        ehss::ExternalInput u{};
        std::copy_n(state, 6, s.begin());
        std::copy_n(external_input, 4, u.begin());
        const auto result = ehss::nonlinear_rhs(s, u, model->parameters);
        std::copy(result.begin(), result.end(), derivative);
    });
}

int ehss_model_rk4_step(
    const ehss_model_handle* model,
    double time,
    double dt,
    const double state[6],
    const double external_input[4],
    double next_state[6]) {
    return guarded([&] {
        if (!model || !state || !external_input || !next_state) throw std::invalid_argument("null pointer");
        if (!(dt > 0.0)) throw std::invalid_argument("dt must be positive");
        ehss::CombinedState s{};
        ehss::ExternalInput u{};
        std::copy_n(state, 6, s.begin());
        std::copy_n(external_input, 4, u.begin());
        const auto result = ehss::nonlinear_rk4_step_hold(s, time, dt, u, model->parameters);
        std::copy(result.begin(), result.end(), next_state);
    });
}

int ehss_cylinder_derivative(
    int configuration,
    const double state[4],
    const double input[4],
    double derivative[4],
    double diagnostic[8]) {
    return guarded([&] {
        if (!state || !input || !derivative || !diagnostic) throw std::invalid_argument("null pointer");
        const auto cfg = as_configuration(configuration);
        if (cfg == ehss::NonlinearConfiguration::MotorAll) throw std::invalid_argument("motor configuration is invalid for cylinder derivative");
        const auto p = ehss::nonlinear_parameters(cfg);
        ehss::CylinderState s{};
        ehss::PlantInput u{};
        std::copy_n(state, 4, s.begin());
        std::copy_n(input, 4, u.begin());
        const auto result = ehss::cylinder_core(s, u, p);
        std::copy(result.derivative.begin(), result.derivative.end(), derivative);
        std::copy(result.diagnostic.begin(), result.diagnostic.end(), diagnostic);
    });
}

int ehss_motor_derivative(
    const double state[4],
    const double input[4],
    double derivative[4],
    double diagnostic[7]) {
    return guarded([&] {
        if (!state || !input || !derivative || !diagnostic) throw std::invalid_argument("null pointer");
        const auto p = ehss::nonlinear_parameters(ehss::NonlinearConfiguration::MotorAll);
        ehss::MotorState s{};
        ehss::PlantInput u{};
        std::copy_n(state, 4, s.begin());
        std::copy_n(input, 4, u.begin());
        const auto result = ehss::motor_core(s, u, p);
        std::copy(result.derivative.begin(), result.derivative.end(), derivative);
        std::copy(result.diagnostic.begin(), result.diagnostic.end(), diagnostic);
    });
}

int ehss_nonlinear_rhs(
    int configuration,
    const double state[6],
    const double external_input[4],
    double derivative[6]) {
    return guarded([&] {
        if (!state || !external_input || !derivative) throw std::invalid_argument("null pointer");
        const auto p = ehss::nonlinear_parameters(as_configuration(configuration));
        ehss::CombinedState s{};
        ehss::ExternalInput u{};
        std::copy_n(state, 6, s.begin());
        std::copy_n(external_input, 4, u.begin());
        const auto result = ehss::nonlinear_rhs(s, u, p);
        std::copy(result.begin(), result.end(), derivative);
    });
}

int ehss_nonlinear_rk4_step(
    int configuration,
    double time,
    double dt,
    const double state[6],
    const double external_input[4],
    double next_state[6]) {
    return guarded([&] {
        if (!state || !external_input || !next_state) throw std::invalid_argument("null pointer");
        if (!(dt > 0.0)) throw std::invalid_argument("dt must be positive");
        const auto p = ehss::nonlinear_parameters(as_configuration(configuration));
        ehss::CombinedState s{};
        ehss::ExternalInput u{};
        std::copy_n(state, 6, s.begin());
        std::copy_n(external_input, 4, u.begin());
        const auto result = ehss::nonlinear_rk4_step_hold(s, time, dt, u, p);
        std::copy(result.begin(), result.end(), next_state);
    });
}

int ehss_simulate_nonlinear_csv(
    int configuration,
    double stop_time,
    double internal_dt,
    double output_dt,
    const char* csv_path) {
    return guarded([&] {
        if (!csv_path) throw std::invalid_argument("csv_path is null");
        const auto result = ehss::simulate_nonlinear(as_configuration(configuration), stop_time, internal_dt, output_dt);
        ehss::write_nonlinear_csv(result, std::filesystem::path(csv_path));
    });
}

int ehss_simulate_linear_csv(
    int model,
    double stop_time,
    double internal_dt,
    double output_dt,
    const char* csv_path) {
    return guarded([&] {
        if (!csv_path) throw std::invalid_argument("csv_path is null");
        const auto result = ehss::simulate_linear(as_linear_model(model), stop_time, internal_dt, output_dt);
        ehss::write_linear_csv(result, std::filesystem::path(csv_path));
    });
}


ehss_tl_session_handle* ehss_tl_session_create(void) {
    try {
        g_last_error.clear();
        return new ehss_tl_session_handle;
    } catch (const std::exception& error) {
        g_last_error = error.what();
        return nullptr;
    } catch (...) {
        g_last_error = "unknown C++ exception";
        return nullptr;
    }
}

void ehss_tl_session_destroy(ehss_tl_session_handle* session) {
    delete session;
}

int ehss_tl_session_set_model_profile(ehss_tl_session_handle* session, int profile) {
    return guarded([&] {
        if (!session) throw std::invalid_argument("null TL session");
        if (profile == 0) session->parameters = ehss::tl::simscape_compatible_parameters();
        else if (profile == 1) session->parameters = ehss::tl::diagnosis_extended_parameters();
        else throw std::invalid_argument("invalid TL model profile");
        session->faults.clear();
        session->rebuild();
    });
}

int ehss_tl_session_reset(ehss_tl_session_handle* session) {
    return guarded([&] {
        if (!session) throw std::invalid_argument("null TL session");
        session->session->reset();
    });
}

double ehss_tl_session_time(const ehss_tl_session_handle* session) {
    if (!session) {
        g_last_error = "null TL session";
        return -1.0;
    }
    g_last_error.clear();
    return session->session->time();
}

double ehss_tl_session_suggested_step(const ehss_tl_session_handle* session) {
    if (!session) {
        g_last_error = "null TL session";
        return -1.0;
    }
    g_last_error.clear();
    return session->session->suggested_step();
}

int ehss_tl_session_get_state(const ehss_tl_session_handle* session, double differential[EHSS_TL_DIFFERENTIAL_COUNT],
                              double algebraic[EHSS_TL_ALGEBRAIC_COUNT]) {
    return guarded([&] {
        if (!session || !differential || !algebraic) throw std::invalid_argument("null pointer");
        const auto& x = session->session->differential_state();
        const auto& z = session->session->algebraic_state();
        std::copy(x.begin(), x.end(), differential);
        std::copy(z.begin(), z.end(), algebraic);
    });
}

int ehss_tl_session_get_input(const ehss_tl_session_handle* session, double input[EHSS_TL_INPUT_COUNT]) {
    return guarded([&] {
        if (!session || !input) throw std::invalid_argument("null pointer");
        const auto value = session->session->input();
        input[0] = value.command_m;
        input[1] = value.supply_absolute_pa;
        input[2] = value.reservoir_temperature_k;
        input[3] = value.external_load_n;
    });
}

int ehss_tl_session_get_diagnostics(const ehss_tl_session_handle* session,
                                    double diagnostic[EHSS_TL_DIAGNOSTIC_COUNT]) {
    return guarded([&] {
        if (!session || !diagnostic) throw std::invalid_argument("null pointer");
        copy_tl_diagnostics(session->session->diagnostics(), diagnostic);
    });
}

int ehss_tl_session_step_adaptive(ehss_tl_session_handle* session, double maximum_advance,
                                  ehss_tl_step_report* report) {
    return guarded([&] {
        if (!session || !report) throw std::invalid_argument("null pointer");
        const auto result = session->session->step_adaptive(maximum_advance);
        copy_tl_report(result, report);
        if (!result.accepted) throw std::runtime_error("TL adaptive step rejected: " + result.message + "; Newton: " + result.newton.message);
    });
}

int ehss_tl_session_step_fixed(ehss_tl_session_handle* session, double step_size,
                               ehss_tl_step_report* report) {
    return guarded([&] {
        if (!session || !report) throw std::invalid_argument("null pointer");
        const auto result = session->session->step_fixed(step_size);
        copy_tl_report(result, report);
        if (!result.accepted) throw std::runtime_error("TL fixed step rejected: " + result.message + "; Newton: " + result.newton.message);
    });
}


int ehss_tl_session_set_parameter(ehss_tl_session_handle* session, int parameter_id, double value) {
    return guarded([&] {
        if (!session || !std::isfinite(value)) throw std::invalid_argument("invalid TL parameter setter argument");
        set_parameter_value(session->parameters, parameter_id, value);
        session->rebuild();
    });
}

int ehss_tl_session_get_parameter(const ehss_tl_session_handle* session, int parameter_id, double* value) {
    return guarded([&] {
        if (!session || !value) throw std::invalid_argument("null pointer");
        *value = parameter_value(session->parameters, parameter_id);
    });
}

int ehss_tl_session_add_fault(ehss_tl_session_handle* session, const ehss_fault_event* fault) {
    return guarded([&] {
        if (!session || !fault) throw std::invalid_argument("null pointer");
        ehss::tl::FaultScheduler validator;
        auto event = as_fault_event(*fault);
        validator.add(event);
        session->faults.push_back(std::move(event));
        session->rebuild();
    });
}

int ehss_tl_session_clear_faults(ehss_tl_session_handle* session) {
    return guarded([&] {
        if (!session) throw std::invalid_argument("null TL session");
        session->faults.clear();
        session->rebuild();
    });
}

size_t ehss_tl_session_fault_count(const ehss_tl_session_handle* session) {
    if (!session) { g_last_error = "null TL session"; return 0; }
    g_last_error.clear();
    return session->faults.size();
}

size_t ehss_tl_session_active_fault_count(const ehss_tl_session_handle* session) {
    if (!session) { g_last_error = "null TL session"; return 0; }
    g_last_error.clear();
    return session->session->network().fault_scheduler().active_fault_ids(session->session->time()).size();
}

int ehss_tl_session_get_active_fault_ids(const ehss_tl_session_handle* session, char* buffer, size_t buffer_size) {
    return guarded([&] {
        if (!session || !buffer || buffer_size == 0) throw std::invalid_argument("invalid active-fault buffer");
        const auto ids = session->session->network().fault_scheduler().active_fault_ids(session->session->time());
        std::ostringstream stream;
        for (std::size_t i = 0; i < ids.size(); ++i) {
            if (i) stream << ';';
            stream << ids[i];
        }
        const std::string text = stream.str();
        if (text.size() + 1 > buffer_size) throw std::length_error("active-fault buffer is too small");
        std::copy(text.begin(), text.end(), buffer);
        buffer[text.size()] = '\0';
    });
}

int ehss_simulate_thermal_liquid_csv(double stop_time, double output_dt, double initial_step,
                                     const char* csv_path) {
    return guarded([&] {
        if (!csv_path) throw std::invalid_argument("csv_path is null");
        ehss::dae::StepOptions options{};
        options.maximum_step = 2e-4;
        options.minimum_step = 1e-8;
        options.absolute_tolerance = 1e-5;
        options.relative_tolerance = 2e-4;
        options.newton.max_iterations = 18;
        options.newton.absolute_tolerance = 1e-7;
        options.newton.relative_tolerance = 0.0;
        const auto result = ehss::tl::simulate_thermal_liquid(stop_time, output_dt, initial_step, options);
        ehss::tl::write_network_csv(result, std::filesystem::path(csv_path));
    });
}

}  // extern "C"
