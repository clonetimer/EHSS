#pragma once
#include <array>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>
#include "ehss/tl_network.hpp"
namespace ehss::dataset {
inline constexpr const char* kSchemaVersion="ehss-diagnosis-dataset/1.3";
struct SensorConfig {double bias{},scale{1.0},noise_std{},sample_period_s{},delay_s{},quantization_step{},dropout_probability{};bool dropout_hold_last{false};};
using SensorConfigArray=std::array<SensorConfig,static_cast<std::size_t>(tl::SensorChannel::Count)>;
struct Scenario {std::string scenario_id,split{"train"},parameter_profile{"custom"},experiment_id{"default"},task_id{"step"};std::uint64_t seed{};double stop_time_s{3.0},output_dt_s{1e-3},initial_step_s{2e-5};tl::NetworkParameters parameters{};SensorConfigArray sensors{};std::vector<tl::FaultEvent> faults{};};
struct GenerationResult {std::filesystem::path root;std::size_t scenario_count{},sample_count{};bool finite{true};};
SensorConfigArray realistic_sensor_profile();
std::vector<Scenario> default_diagnosis_scenarios(double stop_time_s=3.0,double output_dt_s=1e-3);
std::vector<Scenario> identifiability_scenarios(double stop_time_s=0.8,double output_dt_s=1e-2);
std::vector<Scenario> designed_identifiability_scenarios(double stop_time_s=0.8,double output_dt_s=1e-2);
std::vector<Scenario> classification_scenarios(double stop_time_s=1.2,double output_dt_s=1e-2);
std::vector<Scenario> expand_tasks(const std::vector<Scenario>&);  // 注入 EHSS 任务剖面维度
GenerationResult generate(const std::vector<Scenario>&,const std::filesystem::path&);
} // namespace ehss::dataset
