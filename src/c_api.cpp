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
    return ehss::tl::tl_parameter_value(p, id);
}

void set_parameter_value(ehss::tl::NetworkParameters& p, int id, double value) {
    ehss::tl::tl_set_parameter_value(p, id, value);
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
