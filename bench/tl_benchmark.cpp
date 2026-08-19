#include "ehss/tl_network.hpp"

#include <algorithm>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <vector>

int main() {
    ehss::dae::StepOptions options{};
    options.maximum_step = 2e-4;
    options.minimum_step = 1e-8;
    options.absolute_tolerance = 1e-5;
    options.relative_tolerance = 2e-4;
    options.newton.max_iterations = 18;
    options.newton.absolute_tolerance = 1e-7;

    std::vector<double> elapsed;
    for (int i = 0; i < 5; ++i) {
        const auto start = std::chrono::steady_clock::now();
        const auto result = ehss::tl::simulate_thermal_liquid(0.5, 1e-3, 2e-5, options);
        const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        if (!result.finite) return 2;
        elapsed.push_back(seconds);
    }
    std::sort(elapsed.begin(), elapsed.end());
    const double median = elapsed[elapsed.size() / 2];
    std::cout << std::setprecision(9)
              << "thermal_liquid_0p5s_median_seconds=" << median << '\n'
              << "realtime_factor=" << (0.5 / median) << '\n';
    return 0;
}
