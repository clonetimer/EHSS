#include "ehss/tl_network.hpp"

#include <chrono>
#include <cmath>
#include <cstdint>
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
        std::string command_profile = "step";
        double command_start = 0.10, command_before = 0.0, command_after = 0.015;
        double command_amplitude = 0.005, command_frequency = 1.5, command_rate = 0.04, command_phase = 0.0;
        unsigned long long command_seed = 12345ull;
        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];
            if (arg == "--stop" && i + 1 < argc) stop_time = std::stod(argv[++i]);
            else if (arg == "--output-dt" && i + 1 < argc) output_dt = std::stod(argv[++i]);
            else if (arg == "--step" && i + 1 < argc) initial_step = std::stod(argv[++i]);
            else if (arg == "--output" && i + 1 < argc) output = argv[++i];
            else if (arg == "--profile" && i + 1 < argc) profile = argv[++i];
            else if (arg == "--command-profile" && i + 1 < argc) command_profile = argv[++i];
            else if (arg == "--command-start" && i + 1 < argc) command_start = std::stod(argv[++i]);
            else if (arg == "--command-before" && i + 1 < argc) command_before = std::stod(argv[++i]);
            else if (arg == "--command-after" && i + 1 < argc) command_after = std::stod(argv[++i]);
            else if (arg == "--command-amplitude" && i + 1 < argc) command_amplitude = std::stod(argv[++i]);
            else if (arg == "--command-frequency" && i + 1 < argc) command_frequency = std::stod(argv[++i]);
            else if (arg == "--command-rate" && i + 1 < argc) command_rate = std::stod(argv[++i]);
            else if (arg == "--command-phase" && i + 1 < argc) command_phase = std::stod(argv[++i]);
            else if (arg == "--command-seed" && i + 1 < argc) command_seed = std::stoull(argv[++i]);
            else if (arg == "--help") {
                std::cout << "ehss_tl_cli [--stop seconds] [--output-dt seconds] [--step seconds] [--output directory] [--profile simscape|diagnosis]\n";
                return 0;
            } else throw std::invalid_argument("unknown argument: " + arg);
        }
        ehss::tl::NetworkParameters parameters{};
        if (profile == "simscape") parameters = ehss::tl::simscape_compatible_parameters();
        else if (profile == "diagnosis") parameters = ehss::tl::diagnosis_extended_parameters();
        else throw std::invalid_argument("unknown profile: " + profile);

        if (command_profile == "step") parameters.command_profile = static_cast<int>(ehss::tl::CommandProfile::Step);
        else if (command_profile == "ramp") parameters.command_profile = static_cast<int>(ehss::tl::CommandProfile::Ramp);
        else if (command_profile == "sine") parameters.command_profile = static_cast<int>(ehss::tl::CommandProfile::Sine);
        else if (command_profile == "doublet") parameters.command_profile = static_cast<int>(ehss::tl::CommandProfile::Doublet);
        else if (command_profile == "multistep") parameters.command_profile = static_cast<int>(ehss::tl::CommandProfile::MultiStep);
        else if (command_profile == "random") parameters.command_profile = static_cast<int>(ehss::tl::CommandProfile::Random);
        else throw std::invalid_argument("unknown command profile: " + command_profile);
        if (!std::isfinite(command_start) || command_start < 0.0 || command_start > stop_time ||
            !std::isfinite(command_before) || command_before < -0.04 || command_before > 0.04 ||
            !std::isfinite(command_after) || command_after < -0.04 || command_after > 0.04 ||
            !std::isfinite(command_amplitude) || command_amplitude < 0.0 || command_amplitude > 0.04 ||
            !std::isfinite(command_frequency) || command_frequency <= 0.0 || command_frequency > 20.0 ||
            !std::isfinite(command_rate) || command_rate <= 0.0 || command_rate > 1.0 ||
            !std::isfinite(command_phase)) throw std::invalid_argument("invalid command profile parameters");
        parameters.command_step_time_s = command_start;
        parameters.command_before_m = command_before;
        parameters.command_after_m = command_after;
        parameters.command_amplitude_m = command_amplitude;
        parameters.command_frequency_hz = command_frequency;
        parameters.command_rate_m_s = command_rate;
        parameters.command_phase_rad = command_phase;
        parameters.command_seed = static_cast<std::uint64_t>(command_seed);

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
