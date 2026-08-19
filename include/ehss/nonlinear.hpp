#pragma once

#include "ehss/parameters.hpp"
#include "ehss/types.hpp"

namespace ehss {

FluidProperties fluid_properties(double temperature_c, const NonlinearParameters& p) noexcept;
CylinderCoreResult cylinder_core(const CylinderState& state, const PlantInput& inputs, const NonlinearParameters& p) noexcept;
MotorCoreResult motor_core(const MotorState& state, const PlantInput& inputs, const NonlinearParameters& p) noexcept;
ExternalInput scenario_inputs(double t, const NonlinearParameters& p) noexcept;
ControlSignals control_signals(const CombinedState& state, const ExternalInput& input, const NonlinearParameters& p) noexcept;
CombinedDerivative nonlinear_rhs(const CombinedState& state, const ExternalInput& input, const NonlinearParameters& p) noexcept;
CombinedDerivative nonlinear_scenario_rhs(double t, const CombinedState& state, const NonlinearParameters& p) noexcept;
CombinedState nonlinear_initial_state(const NonlinearParameters& p) noexcept;

}  // namespace ehss
