#pragma once

#include "ehss/linear.hpp"
#include "ehss/nonlinear.hpp"
#include "ehss/types.hpp"

#include <filesystem>

namespace ehss {

CombinedState nonlinear_rk4_step_hold(
    const CombinedState& state,
    double t,
    double dt,
    const ExternalInput& input,
    const NonlinearParameters& p) noexcept;

CombinedState nonlinear_rk4_step_scenario(
    const CombinedState& state,
    double t,
    double dt,
    const NonlinearParameters& p) noexcept;

NonlinearSimulationResult simulate_nonlinear(
    NonlinearConfiguration configuration,
    double stop_time = 3.0,
    double internal_dt = 2.0e-5,
    double output_dt = 1.0e-3);

LinearSimulationResult simulate_linear(
    LinearModel model,
    double stop_time = -1.0,
    double internal_dt = 1.0e-4,
    double output_dt = 1.0e-3);

void write_nonlinear_csv(const NonlinearSimulationResult& result, const std::filesystem::path& path);
void write_linear_csv(const LinearSimulationResult& result, const std::filesystem::path& path);
void write_nonlinear_summary_json(const NonlinearSimulationResult& result, const std::filesystem::path& path);
void write_linear_summary_json(const LinearSimulationResult& result, const std::filesystem::path& path);

}  // namespace ehss
