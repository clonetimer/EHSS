#pragma once

#include <array>
#include <cstddef>
#include <type_traits>
#include <utility>

namespace ehss {

template <typename State, typename Rhs>
State rk4_step(const State& state, double t, double dt, Rhs&& rhs) {
    const State k1 = rhs(t, state);
    State temp{};
    for (std::size_t i = 0; i < state.size(); ++i) {
        temp[i] = state[i] + 0.5 * dt * k1[i];
    }
    const State k2 = rhs(t + 0.5 * dt, temp);
    for (std::size_t i = 0; i < state.size(); ++i) {
        temp[i] = state[i] + 0.5 * dt * k2[i];
    }
    const State k3 = rhs(t + 0.5 * dt, temp);
    for (std::size_t i = 0; i < state.size(); ++i) {
        temp[i] = state[i] + dt * k3[i];
    }
    const State k4 = rhs(t + dt, temp);

    State next{};
    for (std::size_t i = 0; i < state.size(); ++i) {
        next[i] = state[i] + dt * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]) / 6.0;
    }
    return next;
}

template <std::size_t N, typename Rhs>
std::array<double, N> rk4_step_fixed(const std::array<double, N>& state, double t, double dt, Rhs&& rhs) {
    return rk4_step(state, t, dt, std::forward<Rhs>(rhs));
}

}  // namespace ehss
