#include "ehss/parameters.hpp"
#include "ehss/simulator.hpp"
#include "ehss/version.hpp"

#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {

struct Options {
    double stop_time{-1.0};
    double internal_dt{-1.0};
    double output_dt{1.0e-3};
    std::filesystem::path output{"results"};
};

void usage() {
    std::cout
        << "EHSS C++ dynamics kernel " << ehss::kVersion << "\n\n"
        << "Usage:\n"
        << "  ehss_cli list\n"
        << "  ehss_cli simulate-linear <model> [--stop S] [--dt S] [--output-dt S] [--output DIR]\n"
        << "  ehss_cli simulate-nonlinear <configuration> [--stop S] [--dt S] [--output-dt S] [--output DIR]\n"
        << "  ehss_cli run-all [--output DIR]\n\n"
        << "Linear models:\n"
        << "  valve_cylinder_asymmetric\n"
        << "  valve_cylinder_symmetric\n"
        << "  valve_hydraulic_motor\n"
        << "  pump_cylinder\n"
        << "  pump_hydraulic_motor\n"
        << "  valve_cylinder_reduced\n\n"
        << "Nonlinear configurations:\n"
        << "  cylinder_all\n"
        << "  cylinder_hydraulic\n"
        << "  cylinder_friction\n"
        << "  cylinder_stroke\n"
        << "  cylinder_temperature\n"
        << "  motor_all\n";
}

Options parse_options(const std::vector<std::string>& args, std::size_t start) {
    Options options{};
    for (std::size_t i = start; i < args.size(); ++i) {
        const std::string& arg = args[i];
        auto value = [&]() -> const std::string& {
            if (i + 1 >= args.size()) throw std::invalid_argument("missing value for " + arg);
            return args[++i];
        };
        if (arg == "--stop") {
            options.stop_time = std::stod(value());
        } else if (arg == "--dt") {
            options.internal_dt = std::stod(value());
        } else if (arg == "--output-dt") {
            options.output_dt = std::stod(value());
        } else if (arg == "--output") {
            options.output = value();
        } else {
            throw std::invalid_argument("unknown option: " + arg);
        }
    }
    return options;
}

void write_linear(const ehss::LinearSimulationResult& result, const std::filesystem::path& output) {
    const auto csv = output / (result.model + ".csv");
    const auto json = output / (result.model + ".json");
    ehss::write_linear_csv(result, csv);
    ehss::write_linear_summary_json(result, json);
    const auto& last = result.samples.back();
    std::cout << "PASS linear " << result.model
              << " samples=" << result.samples.size()
              << " final_output=" << last.state[result.state_count - 1]
              << " csv=" << csv.string() << '\n';
}

void write_nonlinear(const ehss::NonlinearSimulationResult& result, const std::filesystem::path& output) {
    const auto csv = output / (result.configuration + ".csv");
    const auto json = output / (result.configuration + ".json");
    ehss::write_nonlinear_csv(result, csv);
    ehss::write_nonlinear_summary_json(result, json);
    const auto& last = result.samples.back();
    std::cout << "PASS nonlinear " << result.configuration
              << " samples=" << result.samples.size()
              << " final_position=" << last.state[2]
              << " pA=" << last.state[4]
              << " pB=" << last.state[5]
              << " csv=" << csv.string() << '\n';
}

}  // namespace

int main(int argc, char** argv) {
    try {
        std::vector<std::string> args;
        args.reserve(static_cast<std::size_t>(argc));
        for (int i = 0; i < argc; ++i) args.emplace_back(argv[i]);
        if (args.size() < 2 || args[1] == "--help" || args[1] == "-h") {
            usage();
            return args.size() < 2 ? 1 : 0;
        }
        if (args[1] == "--version") {
            std::cout << ehss::kVersion << '\n';
            return 0;
        }
        if (args[1] == "list") {
            usage();
            return 0;
        }
        if (args[1] == "simulate-linear") {
            if (args.size() < 3) throw std::invalid_argument("missing linear model");
            const auto model = ehss::linear_model_from_string(args[2]);
            const Options options = parse_options(args, 3);
            const double dt = options.internal_dt > 0.0 ? options.internal_dt : 1.0e-4;
            const auto result = ehss::simulate_linear(model, options.stop_time, dt, options.output_dt);
            write_linear(result, options.output);
            return 0;
        }
        if (args[1] == "simulate-nonlinear") {
            if (args.size() < 3) throw std::invalid_argument("missing nonlinear configuration");
            const auto configuration = ehss::nonlinear_configuration_from_string(args[2]);
            const Options options = parse_options(args, 3);
            const double stop = options.stop_time > 0.0 ? options.stop_time : 3.0;
            const double dt = options.internal_dt > 0.0 ? options.internal_dt : 2.0e-5;
            const auto result = ehss::simulate_nonlinear(configuration, stop, dt, options.output_dt);
            write_nonlinear(result, options.output);
            return 0;
        }
        if (args[1] == "run-all") {
            const Options options = parse_options(args, 2);
            std::filesystem::create_directories(options.output);
            for (int i = 0; i < 6; ++i) {
                const auto model = static_cast<ehss::LinearModel>(i);
                write_linear(ehss::simulate_linear(model, -1.0, 1.0e-4, options.output_dt), options.output / "linear");
            }
            for (int i = 0; i < 6; ++i) {
                const auto configuration = static_cast<ehss::NonlinearConfiguration>(i);
                write_nonlinear(ehss::simulate_nonlinear(configuration, 3.0, 2.0e-5, options.output_dt), options.output / "nonlinear");
            }
            return 0;
        }
        throw std::invalid_argument("unknown command: " + args[1]);
    } catch (const std::exception& error) {
        std::cerr << "ERROR: " << error.what() << '\n';
        return 2;
    }
}
