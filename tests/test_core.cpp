#include "ehss/c_api.h"
#include "ehss/linear.hpp"
#include "ehss/nonlinear.hpp"
#include "ehss/parameters.hpp"
#include "ehss/signals.hpp"
#include "ehss/simulator.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace {
int tests_run = 0;
int tests_failed = 0;

void check(bool condition, const std::string& name) {
    ++tests_run;
    if (!condition) {
        ++tests_failed;
        std::cerr << "FAIL: " << name << '\n';
    } else {
        std::cout << "PASS: " << name << '\n';
    }
}

bool close(double a, double b, double rel = 1e-12, double abs = 1e-12) {
    return std::abs(a - b) <= std::max(abs, rel * std::max(std::abs(a), std::abs(b)));
}

template <typename Container>
bool finite_container(const Container& values, std::size_t count) {
    for (std::size_t i = 0; i < count; ++i) {
        if (!std::isfinite(values[i])) return false;
    }
    return true;
}
}

int main() {
    try {
        const auto lp = ehss::default_linear_parameters();
        check(close(lp.valve.wn, 2.0 * ehss::kPi * 80.0), "linear valve natural frequency parity");
        check(close(lp.pump.Kflow(), 1.0e-3), "linear pump flow gain parity");
        check(close(lp.cylinder.Kce(), 1.6e-11), "linear cylinder leakage parity");
        check(close(lp.reduced_wn(), 129.6148139681572, 1e-12), "reduced natural frequency parity");

        check(ehss::dead_zone(0.005, -0.01, 0.01) == 0.0, "dead zone inside");
        check(close(ehss::dead_zone(0.02, -0.01, 0.01), 0.01), "dead zone positive");
        check(close(ehss::dead_zone(-0.02, -0.01, 0.01), -0.01), "dead zone negative");
        check(close(ehss::signed_sqrt(-4.0), -2.0), "signed square root");

        const auto pc = ehss::nonlinear_parameters(ehss::NonlinearConfiguration::CylinderAll);
        const ehss::CylinderState cs = pc.cylinder.initial;
        const ehss::PlantInput ci{0.0, pc.supply.pressure_before, pc.temperature.before, 0.0};
        const auto cr = ehss::cylinder_core(cs, ci, pc);
        check(finite_container(cr.derivative, 4) && finite_container(cr.diagnostic, 8), "cylinder core finite");
        check(std::abs(cr.derivative[1]) < 1e-12, "cylinder initial acceleration balanced");
        check(close(cr.derivative[2], -7.0e5, 1e-12), "cylinder initial dp1 parity");
        check(close(cr.derivative[3], -7.0e5, 1e-12), "cylinder initial dp2 parity");

        const auto pm = ehss::nonlinear_parameters(ehss::NonlinearConfiguration::MotorAll);
        const ehss::MotorState ms = pm.motor.initial;
        const ehss::PlantInput mi{0.0, pm.supply.pressure_before, pm.temperature.before, 0.0};
        const auto mr = ehss::motor_core(ms, mi, pm);
        check(finite_container(mr.derivative, 4) && finite_container(mr.diagnostic, 7), "motor core finite");
        check(std::abs(mr.derivative[1]) < 1e-12, "motor initial acceleration balanced");
        check(close(mr.derivative[2], -1.68e6, 1e-12), "motor initial dpA parity");
        check(close(mr.derivative[3], -1.68e6, 1e-12), "motor initial dpB parity");

        const auto cold = ehss::fluid_properties(20.0, pc);
        const auto hot = ehss::fluid_properties(80.0, pc);
        check(cold.bulk_modulus > hot.bulk_modulus, "bulk modulus temperature law");
        check(cold.viscosity_ratio > hot.viscosity_ratio, "viscosity temperature law");

        for (int i = 0; i < 6; ++i) {
            const auto model_id = static_cast<ehss::LinearModel>(i);
            const auto ss = ehss::linear_state_space(model_id, lp);
            check(ss.state_count >= 5 && ss.state_count <= 6 && ss.input_count >= 2 && ss.input_count <= 3,
                  std::string("linear dimensions ") + ehss::to_string(model_id));
            const auto result = ehss::simulate_linear(model_id, 0.12, 1e-4, 1e-3);
            check(result.finite && result.samples.size() == 121,
                  std::string("linear short finite ") + ehss::to_string(model_id));
        }

        for (int i = 0; i < 6; ++i) {
            const auto config = static_cast<ehss::NonlinearConfiguration>(i);
            const auto result = ehss::simulate_nonlinear(config, 0.15, 2e-5, 1e-3);
            check(result.finite && result.samples.size() == 151,
                  std::string("nonlinear short finite ") + ehss::to_string(config));
            double min_pressure = std::numeric_limits<double>::infinity();
            for (const auto& sample : result.samples) {
                min_pressure = std::min(min_pressure, std::min(sample.state[4], sample.state[5]));
            }
            check(min_pressure > -1.0e6,
                  std::string("nonlinear pressure bound ") + ehss::to_string(config));
        }

        for (int i = 0; i < 6; ++i) {
            const auto config = static_cast<ehss::NonlinearConfiguration>(i);
            const auto result = ehss::simulate_nonlinear(config, 3.0, 2e-5, 2e-3);
            check(result.finite && result.samples.size() == 1501,
                  std::string("nonlinear full finite ") + ehss::to_string(config));
        }

        const auto check_output_schedule = [](const auto& result, double stop, const std::string& model) {
            const auto& samples = result.samples;
            const std::size_t full_intervals = static_cast<std::size_t>(stop / 0.01);
            check(result.finite && samples.size() == full_intervals + 2,
                  model + " records all intervals and the terminal sample");
            for (std::size_t i = 0; i <= full_intervals && i < samples.size(); ++i) {
                check(samples[i].time == static_cast<double>(i) * 0.01,
                      model + " keeps the regular output grid");
            }
            check(!samples.empty() && samples.back().time == stop,
                  model + " reaches the requested endpoint");
        };
        for (const double stop : {0.103, 0.003}) {
            check_output_schedule(ehss::simulate_linear(ehss::LinearModel::ValveCylinderAsymmetric,
                                                         stop, 1e-4, 0.01),
                                  stop, "linear RK4");
            check_output_schedule(ehss::simulate_nonlinear(ehss::NonlinearConfiguration::CylinderAll,
                                                            stop, 2e-5, 0.01), stop, "nonlinear RK4");
        }

        double c_state[4] = {0.0, 0.0, 6.1e6, 6.1e6};
        double c_input[4] = {0.0, 12.1e6, 40.0, 0.0};
        double c_derivative[4]{};
        double c_diagnostic[8]{};
        check(ehss_cylinder_derivative(EHSS_CYLINDER_ALL, c_state, c_input, c_derivative, c_diagnostic) == 0,
              "C API cylinder derivative return code");
        check(close(c_derivative[2], cr.derivative[2]) && close(c_derivative[3], cr.derivative[3]),
              "C API cylinder derivative parity");

        double combined[6] = {0.0, 0.0, 0.0, 0.0, 6.1e6, 6.1e6};
        double external[4] = {0.01, 12.1e6, 40.0, 0.0};
        double next[6]{};
        check(ehss_nonlinear_rk4_step(EHSS_CYLINDER_ALL, 0.0, 2e-5, combined, external, next) == 0,
              "C API RK4 step return code");
        check(finite_container(next, 6), "C API RK4 step finite");

        ehss_model_handle* handle = ehss_model_create(EHSS_CYLINDER_ALL);
        check(handle != nullptr, "C API reusable model create");
        double handle_state[6]{};
        check(ehss_model_initial_state(handle, handle_state) == 0, "C API reusable model initial state");
        double handle_next[6]{};
        check(ehss_model_rk4_step(handle, 0.0, 2e-5, handle_state, external, handle_next) == 0,
              "C API reusable model step");
        check(finite_container(handle_next, 6), "C API reusable model step finite");
        ehss_model_destroy(handle);


        ehss_tl_session_handle* tl_handle = ehss_tl_session_create();
        check(tl_handle != nullptr, "C API TL session create");
        double tl_x[EHSS_TL_DIFFERENTIAL_COUNT]{};
        double tl_z[EHSS_TL_ALGEBRAIC_COUNT]{};
        check(ehss_tl_session_get_state(tl_handle, tl_x, tl_z) == 0,
              "C API TL initial state");
        check(finite_container(tl_x, EHSS_TL_DIFFERENTIAL_COUNT) &&
              finite_container(tl_z, EHSS_TL_ALGEBRAIC_COUNT),
              "C API TL initial state finite");
        double tl_input[EHSS_TL_INPUT_COUNT]{};
        double tl_diag[EHSS_TL_DIAGNOSTIC_COUNT]{};
        check(ehss_tl_session_get_input(tl_handle, tl_input) == 0,
              "C API TL input");
        check(ehss_tl_session_get_diagnostics(tl_handle, tl_diag) == 0,
              "C API TL diagnostics");
        ehss_tl_step_report tl_report{};
        check(ehss_tl_session_step_fixed(tl_handle, 1e-5, &tl_report) == 0 && tl_report.accepted == 1,
              "C API TL fixed step");
        check(ehss_tl_session_time(tl_handle) > 0.0,
              "C API TL time advances");
        check(ehss_tl_session_get_state(tl_handle, tl_x, tl_z) == 0 &&
              finite_container(tl_x, EHSS_TL_DIFFERENTIAL_COUNT),
              "C API TL stepped state finite");
        check(ehss_tl_session_reset(tl_handle) == 0 && close(ehss_tl_session_time(tl_handle), 0.0),
              "C API TL reset");
        double original_leakage = 0.0;
        check(ehss_tl_session_get_parameter(tl_handle, EHSS_TL_PARAM_VALVE_LEAKAGE_AREA, &original_leakage) == 0,
              "C API TL get parameter");
        check(ehss_tl_session_set_parameter(tl_handle, EHSS_TL_PARAM_VALVE_LEAKAGE_AREA, original_leakage * 2.0) == 0,
              "C API TL set parameter");
        const std::array<std::pair<int,double>,12> extension_parameters{{
            {EHSS_TL_PARAM_ACTUATOR_EXTERNAL_LEAKAGE_A, 2.0e-13},
            {EHSS_TL_PARAM_ENTRAINED_AIR_FRACTION, 5.0e-4},
            {EHSS_TL_PARAM_FILTER_ENABLED, 1.0},
            {EHSS_TL_PARAM_ACCUMULATOR_ENABLED, 1.0},
            {EHSS_TL_PARAM_PUMP_ENABLED, 1.0},
            {EHSS_TL_PARAM_PUMP_VOLUMETRIC_EFFICIENCY, 0.91},
            {EHSS_TL_PARAM_PUMP_INTERNAL_LEAKAGE, 3.0e-12},
            {EHSS_TL_PARAM_PUMP_REGULATOR_GAIN, 1.0e-7},
            {EHSS_TL_PARAM_VALVE_DETAILED_DYNAMICS_ENABLED, 1.0},
            {EHSS_TL_PARAM_VALVE_COIL_RESISTANCE, 19.0},
            {EHSS_TL_PARAM_VALVE_SPOOL_MASS, 0.020},
            {EHSS_TL_PARAM_VALVE_OVERLAP_PA, 2.0e-5}
        }};
        for (const auto& [id, value] : extension_parameters) {
            check(ehss_tl_session_set_parameter(tl_handle, id, value) == 0,
                  "C API TL set extension parameter " + std::to_string(id));
            double observed = 0.0;
            check(ehss_tl_session_get_parameter(tl_handle, id, &observed) == 0 && close(observed, value, 1e-12, 1e-15),
                  "C API TL get extension parameter " + std::to_string(id));
        }
        check(ehss_tl_session_get_diagnostics(tl_handle, tl_diag) == 0 &&
              finite_container(tl_diag, EHSS_TL_DIAGNOSTIC_COUNT),
              "C API TL extension diagnostics finite");
        ehss_fault_event event{};
        std::snprintf(event.id, sizeof(event.id), "%s", "valve_leak_01");
        event.target = EHSS_FAULT_DIRECTIONAL_VALVE;
        event.mode = EHSS_FAULT_INTERNAL_LEAKAGE;
        event.profile = EHSS_FAULT_PROFILE_STEP;
        event.start_time_s = 0.0;
        event.end_time_s = -1.0;
        event.severity = 0.5;
        event.time_constant_s = 0.25;
        event.period_s = 0.25;
        event.duty_cycle = 0.5;
        check(ehss_tl_session_add_fault(tl_handle, &event) == 0 && ehss_tl_session_fault_count(tl_handle) == 1,
              "C API TL add fault");
        check(ehss_tl_session_active_fault_count(tl_handle) == 1,
              "C API TL active fault count");
        char fault_ids[128]{};
        check(ehss_tl_session_get_active_fault_ids(tl_handle, fault_ids, sizeof(fault_ids)) == 0 &&
              std::string(fault_ids) == "valve_leak_01", "C API TL active fault ids");
        check(ehss_tl_session_clear_faults(tl_handle) == 0 && ehss_tl_session_fault_count(tl_handle) == 0,
              "C API TL clear faults");
        ehss_fault_event air_event{};
        std::snprintf(air_event.id, sizeof(air_event.id), "%s", "air_ingress_01");
        air_event.target = EHSS_FAULT_FLUID;
        air_event.mode = EHSS_FAULT_AIR_INGRESS;
        air_event.profile = EHSS_FAULT_PROFILE_STEP;
        air_event.start_time_s = 0.0;
        air_event.end_time_s = -1.0;
        air_event.severity = 0.5;
        air_event.value = 0.01;
        air_event.time_constant_s = 0.25;
        air_event.period_s = 0.25;
        air_event.duty_cycle = 0.5;
        check(ehss_tl_session_add_fault(tl_handle, &air_event) == 0 &&
              ehss_tl_session_active_fault_count(tl_handle) == 1,
              "C API TL add air-ingress fault");
        check(ehss_tl_session_clear_faults(tl_handle) == 0,
              "C API TL clear extension fault");
        ehss_tl_session_destroy(tl_handle);

        check(std::string(ehss_version()) == "0.5.0", "C API version");
    } catch (const std::exception& error) {
        std::cerr << "UNCAUGHT EXCEPTION: " << error.what() << '\n';
        return 2;
    }

    std::cout << "\nTests: " << tests_run << ", failures: " << tests_failed << '\n';
    return tests_failed == 0 ? 0 : 1;
}
