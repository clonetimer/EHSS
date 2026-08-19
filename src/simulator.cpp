#include "ehss/simulator.hpp"

#include "ehss/integrator.hpp"
#include "ehss/signals.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <limits>
#include <stdexcept>

namespace ehss {
namespace {

template <typename State>
bool all_finite(const State& state, std::size_t count) noexcept {
    for (std::size_t i = 0; i < count; ++i) {
        if (!std::isfinite(state[i])) return false;
    }
    return true;
}

double next_breakpoint(double t, const NonlinearParameters& p, double target) noexcept {
    double next = target;
    const double points[] = {p.test.command_time, p.test.supply_time, p.test.temperature_time, p.test.load_time};
    for (double point : points) {
        if (point > t + 1e-14 && point < next) next = point;
    }
    return next;
}

NonlinearSample make_nonlinear_sample(double t, const CombinedState& state, const NonlinearParameters& p) noexcept {
    NonlinearSample sample{};
    sample.time = t;
    sample.state = state;
    const ExternalInput external = scenario_inputs(t, p);
    sample.control = control_signals(state, external, p);
    const PlantInput plant_input{sample.control.valve_spool, sample.control.supply_pressure,
                                 sample.control.temperature_c, sample.control.external_load};
    if (p.is_motor()) {
        const MotorState plant_state{state[2], state[3], state[4], state[5]};
        const MotorCoreResult core = motor_core(plant_state, plant_input, p);
        sample.diagnostic_count = 7;
        for (std::size_t i = 0; i < 7; ++i) sample.diagnostic[i] = core.diagnostic[i];
    } else {
        const CylinderState plant_state{state[2], state[3], state[4], state[5]};
        const CylinderCoreResult core = cylinder_core(plant_state, plant_input, p);
        sample.diagnostic_count = 8;
        sample.diagnostic = core.diagnostic;
    }
    return sample;
}

std::array<double, kMaxLinearStates> linear_rk4_step(
    const std::array<double, kMaxLinearStates>& state,
    double t,
    double dt,
    LinearModel requested,
    const LinearStateSpace& model,
    const LinearParameters& p) noexcept {
    auto rhs = [&](double stage_t, const std::array<double, kMaxLinearStates>& stage_state) {
        return linear_rhs(model, stage_state, linear_default_input(stage_t, requested, p));
    };
    return rk4_step_fixed<kMaxLinearStates>(state, t, dt, rhs);
}

void ensure_parent(const std::filesystem::path& path) {
    if (path.has_parent_path()) {
        std::filesystem::create_directories(path.parent_path());
    }
}

}  // namespace

CombinedState nonlinear_rk4_step_hold(
    const CombinedState& state,
    double t,
    double dt,
    const ExternalInput& input,
    const NonlinearParameters& p) noexcept {
    auto rhs = [&](double, const CombinedState& stage_state) {
        return nonlinear_rhs(stage_state, input, p);
    };
    return rk4_step_fixed<6>(state, t, dt, rhs);
}

CombinedState nonlinear_rk4_step_scenario(
    const CombinedState& state,
    double t,
    double dt,
    const NonlinearParameters& p) noexcept {
    auto rhs = [&](double stage_t, const CombinedState& stage_state) {
        return nonlinear_scenario_rhs(stage_t, stage_state, p);
    };
    return rk4_step_fixed<6>(state, t, dt, rhs);
}

NonlinearSimulationResult simulate_nonlinear(
    NonlinearConfiguration configuration,
    double stop_time,
    double internal_dt,
    double output_dt) {
    if (!(stop_time > 0.0 && internal_dt > 0.0 && output_dt > 0.0)) {
        throw std::invalid_argument("stop_time, internal_dt, and output_dt must be positive");
    }
    const NonlinearParameters p = nonlinear_parameters(configuration);
    NonlinearSimulationResult result{};
    result.configuration = to_string(configuration);
    result.internal_dt = internal_dt;
    result.output_dt = output_dt;
    const std::size_t sample_count = static_cast<std::size_t>(std::llround(stop_time / output_dt)) + 1;
    result.samples.reserve(sample_count);

    CombinedState state = nonlinear_initial_state(p);
    double t = 0.0;
    result.samples.push_back(make_nonlinear_sample(t, state, p));

    for (std::size_t sample_index = 1; sample_index < sample_count; ++sample_index) {
        const double target = std::min(stop_time, static_cast<double>(sample_index) * output_dt);
        while (t < target - 1e-14) {
            const double boundary = next_breakpoint(t, p, target);
            const double h = std::min(internal_dt, boundary - t);
            if (h <= 1e-15) {
                t = boundary;
                continue;
            }
            state = nonlinear_rk4_step_scenario(state, t, h, p);
            t += h;
            if (!all_finite(state, state.size())) {
                result.finite = false;
                throw std::runtime_error("nonlinear simulation produced NaN or Inf at t=" + std::to_string(t));
            }
        }
        t = target;
        result.samples.push_back(make_nonlinear_sample(t, state, p));
    }
    return result;
}

LinearSimulationResult simulate_linear(
    LinearModel requested,
    double stop_time,
    double internal_dt,
    double output_dt) {
    if (!(internal_dt > 0.0 && output_dt > 0.0)) {
        throw std::invalid_argument("internal_dt and output_dt must be positive");
    }
    const LinearParameters p = default_linear_parameters();
    const LinearStateSpace model = linear_state_space(requested, p);
    const double final_time = stop_time > 0.0 ? stop_time : model.stop_time;
    const std::size_t sample_count = static_cast<std::size_t>(std::llround(final_time / output_dt)) + 1;

    LinearSimulationResult result{};
    result.model = model.name;
    result.state_count = model.state_count;
    result.internal_dt = internal_dt;
    result.output_dt = output_dt;
    result.samples.reserve(sample_count);

    std::array<double, kMaxLinearStates> state{};
    double t = 0.0;
    for (std::size_t sample_index = 0; sample_index < sample_count; ++sample_index) {
        const double target = std::min(final_time, static_cast<double>(sample_index) * output_dt);
        while (t < target - 1e-14) {
            double boundary = target;
            if (p.test.step_time > t + 1e-14 && p.test.step_time < boundary) boundary = p.test.step_time;
            const double h = std::min(internal_dt, boundary - t);
            if (h <= 1e-15) {
                t = boundary;
                continue;
            }
            state = linear_rk4_step(state, t, h, requested, model, p);
            t += h;
            if (!all_finite(state, model.state_count)) {
                result.finite = false;
                throw std::runtime_error("linear simulation produced NaN or Inf at t=" + std::to_string(t));
            }
        }
        t = target;
        const auto input = linear_default_input(t, requested, p);
        const double output = state[model.state_count - 1];
        const double feedback_gain = model.output_is_angle ? p.control.kd_theta : p.control.kd_x;
        result.samples.push_back(LinearSample{t, state, input[0], output * feedback_gain});
    }
    return result;
}

void write_nonlinear_csv(const NonlinearSimulationResult& result, const std::filesystem::path& path) {
    ensure_parent(path);
    std::ofstream file(path);
    if (!file) throw std::runtime_error("cannot open CSV: " + path.string());
    file << "time,internal_spool,spool_rate,plant_position,plant_velocity,pressure_1,pressure_2,"
            "command,supply_pressure,temperature_C,external_load,control_current,deadzone_output_current,valve_spool,"
            "diag_0,diag_1,diag_2,diag_3,diag_4,diag_5,diag_6,diag_7\n";
    file << std::setprecision(17);
    for (const auto& sample : result.samples) {
        file << sample.time;
        for (double value : sample.state) file << ',' << value;
        file << ',' << sample.control.command
             << ',' << sample.control.supply_pressure
             << ',' << sample.control.temperature_c
             << ',' << sample.control.external_load
             << ',' << sample.control.control_current
             << ',' << sample.control.deadzone_output_current
             << ',' << sample.control.valve_spool;
        for (std::size_t i = 0; i < 8; ++i) {
            file << ',';
            if (i < sample.diagnostic_count) file << sample.diagnostic[i];
        }
        file << '\n';
    }
}

void write_linear_csv(const LinearSimulationResult& result, const std::filesystem::path& path) {
    ensure_parent(path);
    std::ofstream file(path);
    if (!file) throw std::runtime_error("cannot open CSV: " + path.string());
    file << "time,state_0,state_1,state_2,state_3,state_4,state_5,command,feedback_voltage\n";
    file << std::setprecision(17);
    for (const auto& sample : result.samples) {
        file << sample.time;
        for (std::size_t i = 0; i < kMaxLinearStates; ++i) {
            file << ',';
            if (i < result.state_count) file << sample.state[i];
        }
        file << ',' << sample.command << ',' << sample.feedback_voltage << '\n';
    }
}

void write_nonlinear_summary_json(const NonlinearSimulationResult& result, const std::filesystem::path& path) {
    ensure_parent(path);
    std::ofstream file(path);
    if (!file) throw std::runtime_error("cannot open JSON: " + path.string());
    const auto& last = result.samples.back();
    file << std::setprecision(17)
         << "{\n"
         << "  \"configuration\": \"" << result.configuration << "\",\n"
         << "  \"sample_count\": " << result.samples.size() << ",\n"
         << "  \"internal_dt\": " << result.internal_dt << ",\n"
         << "  \"output_dt\": " << result.output_dt << ",\n"
         << "  \"finite\": " << (result.finite ? "true" : "false") << ",\n"
         << "  \"final_state\": [";
    for (std::size_t i = 0; i < last.state.size(); ++i) {
        if (i) file << ", ";
        file << last.state[i];
    }
    file << "]\n}\n";
}

void write_linear_summary_json(const LinearSimulationResult& result, const std::filesystem::path& path) {
    ensure_parent(path);
    std::ofstream file(path);
    if (!file) throw std::runtime_error("cannot open JSON: " + path.string());
    const auto& last = result.samples.back();
    file << std::setprecision(17)
         << "{\n"
         << "  \"model\": \"" << result.model << "\",\n"
         << "  \"state_count\": " << result.state_count << ",\n"
         << "  \"sample_count\": " << result.samples.size() << ",\n"
         << "  \"internal_dt\": " << result.internal_dt << ",\n"
         << "  \"output_dt\": " << result.output_dt << ",\n"
         << "  \"finite\": " << (result.finite ? "true" : "false") << ",\n"
         << "  \"final_state\": [";
    for (std::size_t i = 0; i < result.state_count; ++i) {
        if (i) file << ", ";
        file << last.state[i];
    }
    file << "]\n}\n";
}

}  // namespace ehss
