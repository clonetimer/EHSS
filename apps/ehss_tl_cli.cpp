#include "ehss/tl_network.hpp"

#include <chrono>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
ehss::tl::FaultEvent make_fault(const std::string& name) {
    using ehss::tl::FaultMode;
    using ehss::tl::FaultTarget;
    ehss::tl::FaultEvent fault{};
    fault.id = name;
    if (name == "valve_internal_leakage") { fault.target=FaultTarget::DirectionalValve; fault.mode=FaultMode::InternalLeakage; }
    else if (name == "valve_coil_resistance") { fault.target=FaultTarget::DirectionalValve; fault.mode=FaultMode::CoilResistanceIncrease; }
    else if (name == "valve_spool_friction") { fault.target=FaultTarget::DirectionalValve; fault.mode=FaultMode::SpoolFrictionIncrease; }
    else if (name == "valve_asymmetry") { fault.target=FaultTarget::DirectionalValve; fault.mode=FaultMode::AsymmetryIncrease; }
    else if (name == "cylinder_internal_leakage") { fault.target=FaultTarget::Actuator; fault.mode=FaultMode::InternalLeakage; }
    else if (name == "cylinder_external_leakage") { fault.target=FaultTarget::Actuator; fault.mode=FaultMode::ExternalLeakage; }
    else if (name == "cylinder_friction") { fault.target=FaultTarget::Actuator; fault.mode=FaultMode::FrictionIncrease; }
    else if (name == "supply_pipe_blockage") { fault.target=FaultTarget::SupplyPipe; fault.mode=FaultMode::Blockage; }
    else if (name == "filter_blockage") { fault.target=FaultTarget::SupplyFilter; fault.mode=FaultMode::Blockage; }
    else if (name == "pump_vol_efficiency") { fault.target=FaultTarget::SupplyPump; fault.mode=FaultMode::VolumetricEfficiencyLoss; }
    else if (name == "pump_leakage") { fault.target=FaultTarget::SupplyPump; fault.mode=FaultMode::LeakageIncrease; }
    else if (name == "pump_speed_loss") { fault.target=FaultTarget::PumpMotor; fault.mode=FaultMode::SpeedLoss; }
    else if (name == "pump_regulator_drift") { fault.target=FaultTarget::PumpRegulator; fault.mode=FaultMode::RegulatorDrift; fault.value=-0.2; }
    else if (name == "position_sensor_bias") { fault.target=FaultTarget::PositionSensor; fault.mode=FaultMode::Bias; fault.value=5e-4; fault.severity=1.0; }
    else if (name == "position_sensor_delay") { fault.target=FaultTarget::PositionSensor; fault.mode=FaultMode::Delay; fault.value=0.03; fault.severity=1.0; }
    else if (name == "position_sensor_dropout") { fault.target=FaultTarget::PositionSensor; fault.mode=FaultMode::Dropout; fault.value=0.25; fault.severity=1.0; }
    else if (name == "position_sensor_stuck") { fault.target=FaultTarget::PositionSensor; fault.mode=FaultMode::Stuck; fault.severity=1.0; }
    else if (name == "pressure_a_sensor_quantization") { fault.target=FaultTarget::PressureASensor; fault.mode=FaultMode::Quantization; fault.value=2e4; fault.severity=1.0; }
    else if (name == "temperature_a_sensor_drift") { fault.target=FaultTarget::TemperatureASensor; fault.mode=FaultMode::Drift; fault.value=0.2; fault.severity=1.0; }
    else throw std::invalid_argument("unknown fault type: " + name);
    return fault;
}
}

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
        std::string fault_type = "none", fault_profile = "step";
        double fault_start = 0.40, fault_end = -1.0, fault_severity = 0.5;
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
            else if (arg == "--fault-type" && i + 1 < argc) fault_type = argv[++i];
            else if (arg == "--fault-profile" && i + 1 < argc) fault_profile = argv[++i];
            else if (arg == "--fault-start" && i + 1 < argc) fault_start = std::stod(argv[++i]);
            else if (arg == "--fault-end" && i + 1 < argc) fault_end = std::stod(argv[++i]);
            else if (arg == "--fault-severity" && i + 1 < argc) fault_severity = std::stod(argv[++i]);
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

        std::vector<ehss::tl::FaultEvent> faults;
        if (fault_type != "none") {
            auto fault = make_fault(fault_type);
            if (!std::isfinite(fault_start) || fault_start < 0.0 || fault_start > stop_time ||
                !std::isfinite(fault_end) || (fault_end >= 0.0 && (fault_end <= fault_start || fault_end > stop_time)) ||
                !std::isfinite(fault_severity) || fault_severity < 0.0 || fault_severity > 1.0)
                throw std::invalid_argument("invalid fault timing or severity");
            fault.start_time_s = fault_start;
            fault.end_time_s = fault_end;
            fault.severity = fault_severity;
            if (fault_profile == "step") fault.profile = ehss::tl::FaultProfile::Step;
            else if (fault_profile == "ramp") fault.profile = ehss::tl::FaultProfile::Ramp;
            else if (fault_profile == "exponential") fault.profile = ehss::tl::FaultProfile::Exponential;
            else if (fault_profile == "pulse") fault.profile = ehss::tl::FaultProfile::Pulse;
            else if (fault_profile == "intermittent") fault.profile = ehss::tl::FaultProfile::Intermittent;
            else throw std::invalid_argument("unknown fault profile: " + fault_profile);
            if ((fault_type == "pump_vol_efficiency" || fault_type == "pump_leakage" ||
                 fault_type == "pump_speed_loss" || fault_type == "pump_regulator_drift") && !parameters.pump_station.enabled)
                throw std::invalid_argument("pump faults require --profile diagnosis");
            ehss::tl::FaultScheduler validator;
            validator.add(fault);
            faults.push_back(std::move(fault));
        }

        ehss::dae::StepOptions options{};
        options.maximum_step = 2e-4;
        options.minimum_step = 1e-8;
        options.absolute_tolerance = 1e-5;
        options.relative_tolerance = 2e-4;
        options.newton.max_iterations = 18;
        options.newton.absolute_tolerance = 1e-7;
        options.newton.relative_tolerance = 0.0;
        const auto start = std::chrono::steady_clock::now();
        const auto result = ehss::tl::simulate_thermal_liquid(stop_time, output_dt, initial_step, options, parameters, faults);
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
