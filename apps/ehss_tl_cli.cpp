#include "ehss/tl_network.hpp"

#include <chrono>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>

int main(int argc, char** argv) {
    try {
        double stop_time = 3.0;
        double output_dt = 1e-3;
        double initial_step = 2e-5;
        std::filesystem::path output = "results/thermal_liquid";
        std::string profile = "simscape";
        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];
            if (arg == "--stop" && i + 1 < argc) stop_time = std::stod(argv[++i]);
            else if (arg == "--output-dt" && i + 1 < argc) output_dt = std::stod(argv[++i]);
            else if (arg == "--step" && i + 1 < argc) initial_step = std::stod(argv[++i]);
            else if (arg == "--output" && i + 1 < argc) output = argv[++i];
            else if (arg == "--profile" && i + 1 < argc) profile = argv[++i];
            else if (arg == "--help") {
                std::cout << "ehss_tl_cli [--stop seconds] [--output-dt seconds] [--step seconds] [--output directory] [--profile simscape|diagnosis]\n";
                return 0;
            } else throw std::invalid_argument("unknown argument: " + arg);
        }
        ehss::tl::NetworkParameters parameters{};
        if (profile == "simscape") parameters = ehss::tl::simscape_compatible_parameters();
        else if (profile == "diagnosis") parameters = ehss::tl::diagnosis_extended_parameters();
        else throw std::invalid_argument("unknown profile: " + profile);

        ehss::dae::StepOptions options{};
        options.maximum_step = 2e-4;
        options.minimum_step = 1e-8;
        options.absolute_tolerance = 1e-5;
        options.relative_tolerance = 2e-4;
        options.newton.max_iterations = 18;
        options.newton.absolute_tolerance = 1e-7;
        options.newton.relative_tolerance = 0.0;
        const auto start = std::chrono::steady_clock::now();
        const auto result = ehss::tl::simulate_thermal_liquid(stop_time, output_dt, initial_step, options, parameters);
        const auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        ehss::tl::write_network_csv(result, output / "thermal_liquid_network.csv");
        ehss::tl::write_network_summary_json(result, output / "thermal_liquid_network_summary.json");
        const auto& last = result.samples.back();
        std::cout << "EHSS Thermal Liquid C++ DAE simulation completed\n"
                  << "  profile: " << profile << "\n"
                  << "  samples: " << result.samples.size() << "\n"
                  << "  accepted steps: " << result.accepted_steps << "\n"
                  << "  rejected steps: " << result.rejected_steps << "\n"
                  << "  Newton iterations: " << result.newton_iterations << "\n"
                  << "  final position: " << last.differential[ehss::tl::Position] << " m\n"
                  << "  final pA/pB: " << last.differential[ehss::tl::ChamberPressureA] << " / "
                  << last.differential[ehss::tl::ChamberPressureB] << " Pa\n"
                  << "  elapsed: " << elapsed << " s\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "ehss_tl_cli error: " << e.what() << '\n';
        return 1;
    }
}
