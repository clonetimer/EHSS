#include "ehss/nonlinear.hpp"
#include "ehss/simulator.hpp"

#include <chrono>
#include <iomanip>
#include <iostream>

int main() {
    using clock = std::chrono::steady_clock;
    const auto p = ehss::nonlinear_parameters(ehss::NonlinearConfiguration::CylinderAll);
    auto state = ehss::nonlinear_initial_state(p);
    const ehss::ExternalInput input{0.015, 12.1e6, 40.0, 4000.0};

    constexpr std::size_t evaluations = 2'000'000;
    volatile double sink = 0.0;
    const auto start_rhs = clock::now();
    for (std::size_t i = 0; i < evaluations; ++i) {
        const auto derivative = ehss::nonlinear_rhs(state, input, p);
        sink += derivative[i % derivative.size()] * 1e-300;
    }
    const auto end_rhs = clock::now();
    const double rhs_seconds = std::chrono::duration<double>(end_rhs - start_rhs).count();

    const auto start_sim = clock::now();
    const auto result = ehss::simulate_nonlinear(
        ehss::NonlinearConfiguration::CylinderAll, 3.0, 2e-5, 1e-3);
    const auto end_sim = clock::now();
    const double sim_seconds = std::chrono::duration<double>(end_sim - start_sim).count();

    std::cout << std::setprecision(6) << std::fixed;
    std::cout << "EHSS C++ benchmark\n";
    std::cout << "rhs_evaluations=" << evaluations << '\n';
    std::cout << "rhs_seconds=" << rhs_seconds << '\n';
    std::cout << "rhs_ns_per_eval=" << rhs_seconds * 1e9 / static_cast<double>(evaluations) << '\n';
    std::cout << "scenario_simulated_seconds=3.0\n";
    std::cout << "scenario_wall_seconds=" << sim_seconds << '\n';
    std::cout << "scenario_realtime_factor=" << 3.0 / sim_seconds << '\n';
    std::cout << "scenario_samples=" << result.samples.size() << '\n';
    std::cout << "sink=" << sink << '\n';
    return 0;
}
