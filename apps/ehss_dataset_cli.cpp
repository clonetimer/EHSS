#include "ehss/dataset.hpp"

#include <algorithm>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>

int main(int argc, char** argv) {
    try {
        std::filesystem::path output = "results/diagnosis_dataset";
        double stop = 3.0;
        double output_dt = 1e-3;
        std::string scenario_filter;
        bool identifiability = false;
        bool designed_identifiability = false;
        bool classification = false;
        bool list_only = false;
        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];
            if (arg == "--output" && i + 1 < argc) output = argv[++i];
            else if (arg == "--stop" && i + 1 < argc) stop = std::stod(argv[++i]);
            else if (arg == "--output-dt" && i + 1 < argc) output_dt = std::stod(argv[++i]);
            else if (arg == "--scenario" && i + 1 < argc) scenario_filter = argv[++i];
            else if (arg == "--identifiability") identifiability = true;
            else if (arg == "--identifiability-designed") designed_identifiability = true;
            else if (arg == "--classification") classification = true;
            else if (arg == "--list") list_only = true;
            else if (arg == "--help") {
                std::cout << "ehss_dataset_cli [--output directory] [--stop seconds] [--output-dt seconds] "
                             "[--scenario id] [--list] "
                             "[--identifiability|--identifiability-designed|--classification]\n";
                return 0;
            } else throw std::invalid_argument("unknown argument: " + arg);
        }
        if (static_cast<int>(identifiability) + static_cast<int>(designed_identifiability) +
            static_cast<int>(classification) > 1) {
            throw std::invalid_argument("choose only one dataset mode");
        }
        auto scenarios = classification
            ? ehss::dataset::classification_scenarios(stop, output_dt)
            : (designed_identifiability
                ? ehss::dataset::designed_identifiability_scenarios(stop, output_dt)
                : (identifiability
                    ? ehss::dataset::identifiability_scenarios(stop, output_dt)
                    : ehss::dataset::default_diagnosis_scenarios(stop, output_dt)));
        if (!scenario_filter.empty()) {
            scenarios.erase(std::remove_if(scenarios.begin(), scenarios.end(), [&](const auto& s) {
                return s.scenario_id != scenario_filter;
            }), scenarios.end());
            if (scenarios.empty()) throw std::invalid_argument("unknown scenario id: " + scenario_filter);
        }
        auto scenarios = classification
            ? ehss::dataset::classification_scenarios(stop, output_dt)
            : (designed_identifiability
                ? ehss::dataset::designed_identifiability_scenarios(stop, output_dt)
                : (identifiability
                    ? ehss::dataset::identifiability_scenarios(stop, output_dt)
                    : ehss::dataset::default_diagnosis_scenarios(stop, output_dt)));
        scenarios = ehss::dataset::expand_tasks(scenarios);  // 注入 EHSS 任务剖面维度
        if (list_only) {
            for (const auto& s : scenarios) std::cout << s.scenario_id << '\n';
            return 0;
        }
        if (!scenario_filter.empty()) {
            scenarios.erase(std::remove_if(scenarios.begin(), scenarios.end(), [&](const auto& s) {
                return s.scenario_id != scenario_filter;
            }), scenarios.end());
            if (scenarios.empty()) throw std::invalid_argument("unknown scenario id: " + scenario_filter);
        }
        const auto result = ehss::dataset::generate(scenarios, output);
        std::cout << "EHSS diagnosis dataset generated\n"
                  << "  scenarios: " << result.scenario_count << "\n"
                  << "  samples: " << result.sample_count << "\n"
                  << "  finite: " << result.finite << "\n"
                  << "  root: " << result.root << "\n";
        return result.finite ? 0 : 2;
    } catch (const std::exception& error) {
        std::cerr << "ehss_dataset_cli error: " << error.what() << '\n';
        return 1;
    }
}
