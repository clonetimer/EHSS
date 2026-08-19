#pragma once

#include "ehss/parameters.hpp"
#include "ehss/types.hpp"

#include <array>

namespace ehss {

LinearStateSpace linear_state_space(LinearModel model, const LinearParameters& p = default_linear_parameters());
std::array<double, kMaxLinearStates> linear_rhs(
    const LinearStateSpace& model,
    const std::array<double, kMaxLinearStates>& state,
    const std::array<double, kMaxLinearInputs>& input) noexcept;
std::array<double, kMaxLinearInputs> linear_default_input(
    double t,
    LinearModel model,
    const LinearParameters& p) noexcept;

}  // namespace ehss
