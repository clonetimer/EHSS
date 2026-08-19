#include "ehss/tl_network.hpp"

#include <algorithm>
#include <iostream>
#include <stdexcept>

int main() {
    try {
        ehss::dae::StepOptions options{};
        options.maximum_step = 2e-4;
        options.minimum_step = 1e-8;
        options.absolute_tolerance = 1e-5;
        options.relative_tolerance = 2e-4;
        options.newton.max_iterations = 18;
        options.newton.absolute_tolerance = 1e-7;

        ehss::tl::ThermalLiquidSession session({}, options, 2e-5);
        constexpr double stop_time = 0.25;
        while (session.time() < stop_time - 1e-14) {
            const auto report = session.step_adaptive(stop_time - session.time());
            if (!report.accepted) {
                throw std::runtime_error("DAE step failed: " + report.message);
            }
        }

        const auto& x = session.differential_state();
        const auto d = session.diagnostics();
        std::cout << "t=" << session.time()
                  << " position=" << x[ehss::tl::Position]
                  << " pA=" << x[ehss::tl::ChamberPressureA]
                  << " pB=" << x[ehss::tl::ChamberPressureB]
                  << " valve_residual=" << d.valve_constitutive_residual_m3_s
                  << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "tl_session_example error: " << e.what() << '\n';
        return 1;
    }
}
