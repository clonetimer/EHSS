#include "ehss/dataset.hpp"
#include "ehss/version.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <deque>
#include <fstream>
#include <iomanip>
#include <limits>
#include <random>
#include <sstream>
#include <stdexcept>
#include <utility>
namespace ehss::dataset { namespace {
constexpr std::size_t NS=static_cast<std::size_t>(tl::SensorChannel::Count);
std::string esc(const std::string&v){std::ostringstream o;for(unsigned char c:v){if(c=='"')o<<"\\\"";else if(c=='\\')o<<"\\\\";else if(c=='\n')o<<"\\n";else o<<static_cast<char>(c);}return o.str();}
std::string join(const std::vector<std::string>&v){std::ostringstream o;for(std::size_t i=0;i<v.size();++i){if(i)o<<';';o<<v[i];}return o.str();}
const char* sname(std::size_t i){static const char*n[]={"position","velocity","pressure_a","pressure_b","temperature_a","temperature_b","supply_pressure","supply_flow","valve_spool","valve_current","pump_speed"};return i<NS?n[i]:"unknown";}
const char* mcol(std::size_t i){static const char*n[]={"position_m","velocity_m_s","pressure_a_pa","pressure_b_pa","temperature_a_k","temperature_b_k","supply_pressure_pa","supply_flow_m3_s","valve_spool_m","valve_current_a","pump_speed_rad_s"};return i<NS?n[i]:"unknown";}
struct Runtime{std::mt19937_64 rng;std::normal_distribution<double>normal{0,1};std::uniform_real_distribution<double>uniform{0,1};std::deque<std::pair<double,double>>hist;double next{},held{std::numeric_limits<double>::quiet_NaN()},stuck{};bool has{},valid{},latched{};};
struct Measurement{double value;bool valid,updated;};
double delayed(const std::deque<std::pair<double,double>>&h,double t){if(h.empty())return NAN;if(t<=h.front().first)return h.front().second;if(t>=h.back().first)return h.back().second;auto u=std::lower_bound(h.begin(),h.end(),t,[](const auto&a,double b){return a.first<b;});auto l=std::prev(u);double a=(t-l->first)/(u->first-l->first);return l->second+a*(u->second-l->second);}
double quant(double v,double q){return q>0&&std::isfinite(v)?std::round(v/q)*q:v;}
Measurement measure(double t,double truth,const SensorConfig&c,const tl::SensorModifier&m,Runtime&r){r.hist.emplace_back(t,truth);double period=std::max(c.sample_period_s,0.0);bool due=!r.has||period<=0||t+1e-12>=r.next;if(!due)return{r.held,r.valid,false};if(period>0){if(!r.has)r.next=t;do r.next+=period;while(r.next<=t+1e-12);}double v=c.scale*m.scale*delayed(r.hist,t-std::max(0.0,c.delay_s+m.delay_s))+c.bias+m.bias+(c.noise_std+m.noise_std)*r.normal(r.rng);v=quant(v,std::max(c.quantization_step,m.quantization_step));if(m.stuck_active){if(!r.latched){r.stuck=m.stuck_value_explicit?m.stuck_value:v;r.latched=true;}v=r.stuck;}else r.latched=false;bool drop=r.uniform(r.rng)<std::clamp(c.dropout_probability+m.dropout_probability,0.0,1.0);if(drop){r.valid=false;if(!c.dropout_hold_last||!r.has){r.held=NAN;r.has=true;}return{r.held,false,true};}r.held=v;r.has=true;r.valid=std::isfinite(v);return{v,r.valid,true};}
void fault_json(std::ostream&o,const tl::FaultEvent&f){o<<"{\"id\":\""<<esc(f.id)<<"\",\"target\":\""<<tl::to_string(f.target)<<"\",\"mode\":\""<<tl::to_string(f.mode)<<"\",\"profile\":\""<<tl::to_string(f.profile)<<"\",\"start_time_s\":"<<f.start_time_s<<",\"end_time_s\":"<<f.end_time_s<<",\"severity\":"<<f.severity<<",\"value\":"<<f.value<<'}';}
void sensor_json(std::ostream&o,const SensorConfig&s,std::size_t i){o<<"{\"channel\":\""<<sname(i)<<"\",\"bias\":"<<s.bias<<",\"scale\":"<<s.scale<<",\"noise_std\":"<<s.noise_std<<",\"sample_period_s\":"<<s.sample_period_s<<",\"delay_s\":"<<s.delay_s<<",\"quantization_step\":"<<s.quantization_step<<",\"dropout_probability\":"<<s.dropout_probability<<",\"dropout_hold_last\":"<<(s.dropout_hold_last?"true":"false")<<'}';}
tl::FaultEvent mk(std::string id,tl::FaultTarget target,tl::FaultMode mode,double severity,double start=1.0,double value=0.0,tl::FaultProfile profile=tl::FaultProfile::Step,double end=-1.0){tl::FaultEvent f{};f.id=std::move(id);f.target=target;f.mode=mode;f.severity=severity;f.start_time_s=start;f.value=value;f.profile=profile;f.end_time_s=end;return f;}
// ---- EHSS 任务剖面：把"作动器运行任务场景"作为独立维度注入每个场景 ----
struct TaskSpec { const char* id; int profile; double amp; double freq; double rate; std::uint64_t seed; };
constexpr TaskSpec kTasks[] = {
  {"step", 0, 0.0, 0.0, 0.0, 0},
  {"ramp", 1, 0.0, 0.0, 0.04, 0},
  {"sine", 2, 0.005, 1.5, 0.0, 0},
  {"doublet", 3, 0.006, 0.0, 0.0, 0},
  {"multistep", 4, 0.005, 0.0, 0.0, 0},
  {"random", 5, 0.004, 0.0, 0.0, 12345},
};
void apply_task(Scenario& s, const TaskSpec& tk) {
  s.task_id = tk.id;
  s.parameters.command_profile = tk.profile;
  s.parameters.command_amplitude_m = tk.amp;
  s.parameters.command_frequency_hz = tk.freq;
  s.parameters.command_rate_m_s = tk.rate;
  s.parameters.command_seed = tk.seed;
}
}
std::vector<Scenario> expand_tasks(const std::vector<Scenario>& base) {
  std::vector<Scenario> out;
  out.reserve(base.size() * (sizeof(kTasks) / sizeof(kTasks[0])));
  for (const auto& b : base) {
    for (const auto& tk : kTasks) {
      Scenario s = b;
      apply_task(s, tk);
      s.scenario_id = b.scenario_id + "_task_" + tk.id;
      out.push_back(std::move(s));
    }
  }
  return out;
}
SensorConfigArray realistic_sensor_profile(){SensorConfigArray s{};s[0]={0,1,2e-6,1e-3,5e-4,1e-6,0,true};s[1]={0,1,1e-4,1e-3,1e-3,5e-5,0,true};s[2]={0,1,2e3,1e-3,1e-3,1e3,0,true};s[3]=s[2];s[4]={0,1,5e-2,1e-2,2e-2,1e-2,0,true};s[5]=s[4];s[6]={0,1,3e3,1e-3,1e-3,1e3,0,true};s[7]={0,1,2e-7,1e-3,1e-3,1e-8,0,true};s[8]={0,1,2e-6,1e-3,5e-4,1e-6,0,true};s[9]={0,1,2e-4,1e-3,5e-4,1e-4,0,true};s[10]={0,1,0.2,2e-3,1e-3,0.05,0,true};return s;}
std::vector<Scenario> default_diagnosis_scenarios(double stop,double dt){std::vector<Scenario>v;auto add=[&](std::string id,std::vector<tl::FaultEvent>f){Scenario s{};s.scenario_id=std::move(id);s.split=v.size()<14?"train":"test";s.seed=20260804u+v.size();s.stop_time_s=stop;s.output_dt_s=dt;s.parameters=tl::diagnosis_extended_parameters();s.parameter_profile="diagnosis_extended";s.sensors=realistic_sensor_profile();s.faults=std::move(f);v.push_back(std::move(s));};
add("normal_000",{});add("valve_leakage_050",{mk("f_valve_leak",tl::FaultTarget::DirectionalValve,tl::FaultMode::InternalLeakage,.5)});add("valve_deadzone_050",{mk("f_valve_deadzone",tl::FaultTarget::DirectionalValve,tl::FaultMode::DeadzoneIncrease,.5)});add("valve_bandwidth_050",{mk("f_valve_bandwidth",tl::FaultTarget::DirectionalValve,tl::FaultMode::BandwidthLoss,.5)});add("supply_pipe_blockage_050",{mk("f_supply_blockage",tl::FaultTarget::SupplyPipe,tl::FaultMode::Blockage,.5)});add("filter_blockage_060",{mk("f_filter_blockage",tl::FaultTarget::SupplyFilter,tl::FaultMode::Blockage,.6)});add("cylinder_internal_leakage_050",{mk("f_cyl_int_leak",tl::FaultTarget::Actuator,tl::FaultMode::InternalLeakage,.5)});add("cylinder_external_leakage_050",{mk("f_cyl_ext_leak",tl::FaultTarget::Actuator,tl::FaultMode::ExternalLeakage,.5)});add("friction_increase_050",{mk("f_friction",tl::FaultTarget::Actuator,tl::FaultMode::FrictionIncrease,.5)});add("relief_drift_050",{mk("f_relief",tl::FaultTarget::ReliefValve,tl::FaultMode::SetpointDrift,.5,1,-.5)});add("supply_pressure_loss_050",{mk("f_supply",tl::FaultTarget::PressureSource,tl::FaultMode::SupplyPressureLoss,.5)});add("fluid_air_ingress_ramp_050",{mk("f_air",tl::FaultTarget::Fluid,tl::FaultMode::AirIngress,.5,1,.01,tl::FaultProfile::Ramp,1.8)});add("accumulator_precharge_loss_050",{mk("f_acc",tl::FaultTarget::SupplyAccumulator,tl::FaultMode::PrechargeLoss,.5)});add("position_sensor_bias",{mk("f_pos_bias",tl::FaultTarget::PositionSensor,tl::FaultMode::Bias,1,1,5e-4)});add("position_sensor_delay",{mk("f_pos_delay",tl::FaultTarget::PositionSensor,tl::FaultMode::Delay,1,1,.03)});add("pressure_a_sensor_quantization",{mk("f_pa_quant",tl::FaultTarget::PressureASensor,tl::FaultMode::Quantization,1,1,2e4)});add("position_sensor_stuck",{mk("f_pos_stuck",tl::FaultTarget::PositionSensor,tl::FaultMode::Stuck,1)});add("position_sensor_dropout",{mk("f_pos_dropout",tl::FaultTarget::PositionSensor,tl::FaultMode::Dropout,1,1,.25)});add("temperature_a_sensor_drift",{mk("f_ta_drift",tl::FaultTarget::TemperatureASensor,tl::FaultMode::Drift,1,1,.2)});add("pump_volumetric_efficiency_loss_050",{mk("f_pump_eta_v",tl::FaultTarget::SupplyPump,tl::FaultMode::VolumetricEfficiencyLoss,.5)});add("pump_internal_leakage_050",{mk("f_pump_leak",tl::FaultTarget::SupplyPump,tl::FaultMode::LeakageIncrease,.5)});add("pump_speed_loss_050",{mk("f_pump_speed",tl::FaultTarget::PumpMotor,tl::FaultMode::SpeedLoss,.5)});add("pump_regulator_drift_050",{mk("f_pump_reg",tl::FaultTarget::PumpRegulator,tl::FaultMode::RegulatorDrift,.5,1,-.2)});add("valve_coil_resistance_050",{mk("f_valve_r",tl::FaultTarget::DirectionalValve,tl::FaultMode::CoilResistanceIncrease,.5)});add("valve_hysteresis_050",{mk("f_valve_hyst",tl::FaultTarget::DirectionalValve,tl::FaultMode::HysteresisIncrease,.5)});add("valve_spool_friction_050",{mk("f_valve_fric",tl::FaultTarget::DirectionalValve,tl::FaultMode::SpoolFrictionIncrease,.5)});add("valve_asymmetry_050",{mk("f_valve_asym",tl::FaultTarget::DirectionalValve,tl::FaultMode::AsymmetryIncrease,.5)});return v;}

namespace {
struct IdentifiabilitySpec {
    const char* name;
    tl::FaultTarget target;
    tl::FaultMode mode;
    double value;
};

constexpr IdentifiabilitySpec kIdentifiabilitySpecs[] = {
    {"valve_internal_leakage", tl::FaultTarget::DirectionalValve, tl::FaultMode::InternalLeakage, 0.0},
    {"valve_coil_resistance", tl::FaultTarget::DirectionalValve, tl::FaultMode::CoilResistanceIncrease, 0.0},
    {"valve_spool_friction", tl::FaultTarget::DirectionalValve, tl::FaultMode::SpoolFrictionIncrease, 0.0},
    {"valve_asymmetry", tl::FaultTarget::DirectionalValve, tl::FaultMode::AsymmetryIncrease, 0.0},
    {"cylinder_internal_leakage", tl::FaultTarget::Actuator, tl::FaultMode::InternalLeakage, 0.0},
    {"cylinder_external_leakage", tl::FaultTarget::Actuator, tl::FaultMode::ExternalLeakage, 0.0},
    {"cylinder_friction", tl::FaultTarget::Actuator, tl::FaultMode::FrictionIncrease, 0.0},
    {"supply_pipe_blockage", tl::FaultTarget::SupplyPipe, tl::FaultMode::Blockage, 0.0},
    {"filter_blockage", tl::FaultTarget::SupplyFilter, tl::FaultMode::Blockage, 0.0},
    {"pump_vol_efficiency", tl::FaultTarget::SupplyPump, tl::FaultMode::VolumetricEfficiencyLoss, 0.0},
    {"pump_leakage", tl::FaultTarget::SupplyPump, tl::FaultMode::LeakageIncrease, 0.0},
    {"pump_speed_loss", tl::FaultTarget::PumpMotor, tl::FaultMode::SpeedLoss, 0.0},
    {"pump_regulator_drift", tl::FaultTarget::PumpRegulator, tl::FaultMode::RegulatorDrift, -0.2},
};

Scenario identifiability_base(double stop, double dt, const char* experiment) {
    Scenario scenario{};
    scenario.scenario_id = std::string("normal_e_") + experiment;
    scenario.split = "identifiability";
    scenario.seed = 20260840;
    scenario.stop_time_s = stop;
    scenario.output_dt_s = dt;
    scenario.parameters = tl::diagnosis_extended_parameters();
    scenario.parameter_profile = "diagnosis_extended";
    scenario.experiment_id = experiment;
    scenario.sensors = realistic_sensor_profile();

    const std::string name(experiment);
    if (name == "load_probe") {
        scenario.parameters.command_after_m = 0.010;
        scenario.parameters.load_step_time_s = 0.55;
        scenario.parameters.load_after_n = 3.0e3;
        scenario.parameters.supply_step_time_s = stop + 1.0;
        scenario.parameters.temperature_step_time_s = stop + 1.0;
    } else if (name == "supply_probe") {
        scenario.parameters.command_after_m = 0.015;
        scenario.parameters.supply_step_time_s = 0.55;
        scenario.parameters.supply_after_absolute_pa = 10.0e6;
        scenario.parameters.load_step_time_s = stop + 1.0;
        scenario.parameters.temperature_step_time_s = stop + 1.0;
    } else {
        scenario.parameters.supply_step_time_s = stop + 1.0;
        scenario.parameters.load_step_time_s = stop + 1.0;
        scenario.parameters.temperature_step_time_s = stop + 1.0;
    }
    return scenario;
}
} // namespace

std::vector<Scenario> identifiability_scenarios(double stop, double dt) {
    std::vector<Scenario> output;
    Scenario normal = identifiability_base(stop, dt, "motion");
    output.push_back(normal);
    constexpr double severities[] = {0.2, 0.5, 0.8};
    for (const auto& spec : kIdentifiabilitySpecs) {
        for (double severity : severities) {
            Scenario scenario = normal;
            std::ostringstream id;
            id << spec.name << "_s" << static_cast<int>(std::lround(severity * 100.0));
            scenario.scenario_id = id.str();
            scenario.seed += output.size();
            scenario.faults = {mk("fault", spec.target, spec.mode, severity, 0.40, spec.value)};
            output.push_back(std::move(scenario));
        }
    }
    return output;
}

std::vector<Scenario> designed_identifiability_scenarios(double stop, double dt) {
    constexpr const char* experiments[] = {"motion", "load_probe", "supply_probe"};
    constexpr double severities[] = {0.2, 0.5, 0.8};
    std::vector<Scenario> output;

    for (const char* experiment : experiments) {
        Scenario normal = identifiability_base(stop, dt, experiment);
        normal.seed += output.size();
        output.push_back(normal);
        for (const auto& spec : kIdentifiabilitySpecs) {
            for (double severity : severities) {
                Scenario scenario = normal;
                std::ostringstream id;
                id << spec.name << "_s" << static_cast<int>(std::lround(severity * 100.0))
                   << "_e_" << experiment;
                scenario.scenario_id = id.str();
                scenario.seed += output.size();
                scenario.faults = {mk("fault", spec.target, spec.mode, severity, 0.40, spec.value)};
                output.push_back(std::move(scenario));
            }
        }
    }
    return output;
}

std::vector<Scenario> classification_scenarios(double stop, double dt) {
    constexpr const char* experiments[] = {"motion", "load_probe", "supply_probe"};
    constexpr double seen_severities[] = {0.2, 0.5, 0.8};
    constexpr double unseen_severities[] = {0.35, 0.65};
    constexpr int train_seeds[] = {0, 1};
    constexpr int val_seed = 2;
    constexpr int test_seed = 3;
    constexpr int unseen_seeds[] = {0, 1};
    constexpr double fault_start = 0.40;
    std::vector<Scenario> output;
    std::uint64_t salt = 0;

    auto add_fault = [&](const IdentifiabilitySpec& spec, const char* experiment, double severity,
                         const char* split, int seed) {
        Scenario scenario = identifiability_base(stop, dt, experiment);
        std::ostringstream id;
        id << spec.name << "_s" << static_cast<int>(std::lround(severity * 100.0))
           << "_e_" << experiment << "_" << split << "_r" << seed;
        scenario.scenario_id = id.str();
        scenario.split = split;
        scenario.seed = 3000000ull + static_cast<std::uint64_t>(seed) * 97ull + (salt++);
        scenario.faults = {mk("fault", spec.target, spec.mode, severity, fault_start, spec.value)};
        output.push_back(std::move(scenario));
    };
    auto add_normal = [&](const char* experiment, const char* split, int seed) {
        Scenario scenario = identifiability_base(stop, dt, experiment);
        std::ostringstream id;
        id << "normal_e_" << experiment << "_" << split << "_r" << seed;
        scenario.scenario_id = id.str();
        scenario.split = split;
        scenario.seed = 4000000ull + static_cast<std::uint64_t>(seed) * 97ull + (salt++);
        output.push_back(std::move(scenario));
    };

    for (const char* experiment : experiments) {
        for (const auto& spec : kIdentifiabilitySpecs) {
            for (double severity : seen_severities) {
                for (int seed : train_seeds) add_fault(spec, experiment, severity, "train", seed);
                add_fault(spec, experiment, severity, "val", val_seed);
                add_fault(spec, experiment, severity, "test", test_seed);
            }
            for (double severity : unseen_severities)
                for (int seed : unseen_seeds) add_fault(spec, experiment, severity, "test_unseen", seed);
        }
        for (int seed : train_seeds) add_normal(experiment, "train", seed);
        add_normal(experiment, "val", val_seed);
        add_normal(experiment, "test", test_seed);
        for (int seed : unseen_seeds) add_normal(experiment, "test_unseen", seed);
    }
    return output;
}

GenerationResult generate(const std::vector<Scenario>&scenarios,const std::filesystem::path&root){if(scenarios.empty())throw std::invalid_argument("empty scenarios");std::filesystem::create_directories(root/"scenarios");std::ofstream index(root/"scenario_index.csv");index<<"schema_version,scenario_id,split,experiment_id,task_id,seed,fault_count,sample_count,finite,path\n";GenerationResult out{root,0,0,true};
for(const auto&s:scenarios){auto dir=root/"scenarios"/s.scenario_id;std::filesystem::create_directories(dir);tl::FaultScheduler sched;for(auto f:s.faults)sched.add(std::move(f));dae::StepOptions opt{};opt.maximum_step=std::min(2e-4,s.output_dt_s);opt.minimum_step=1e-8;opt.absolute_tolerance=1e-5;opt.relative_tolerance=2e-4;opt.newton.max_iterations=18;opt.newton.absolute_tolerance=1e-7;opt.newton.relative_tolerance=0;auto sim=tl::simulate_thermal_liquid(s.stop_time_s,s.output_dt_s,s.initial_step_s,opt,s.parameters,s.faults);std::array<Runtime,NS> rt{};for(std::size_t i=0;i<NS;++i)rt[i].rng.seed(s.seed+1009u*i);std::ofstream csv(dir/"timeseries.csv");csv<<"schema_version,scenario_id,split,experiment_id,task_id,seed,time_s,active_fault_count,active_fault_ids,primary_fault_id,primary_fault_target,primary_fault_mode,max_fault_severity,command_m,supply_pressure_pa,reservoir_temperature_k,external_load_n";for(std::size_t i=0;i<NS;++i)csv<<",measurement_"<<mcol(i)<<",measurement_"<<mcol(i)<<"_valid,measurement_"<<mcol(i)<<"_updated";csv<<",truth_position_m,truth_velocity_m_s,truth_pressure_a_pa,truth_pressure_b_pa,truth_temperature_a_k,truth_temperature_b_k,truth_supply_pressure_pa,truth_supply_flow_m3_s,truth_valve_spool_m,truth_valve_current_a,truth_pump_speed_rad_s,truth_return_flow_m3_s,truth_a_flow_m3_s,truth_b_flow_m3_s,truth_relief_flow_m3_s,truth_makeup_a_m3_s,truth_makeup_b_m3_s,truth_external_leak_a_m3_s,truth_external_leak_b_m3_s,truth_filter_pressure_drop_pa,truth_filter_bypass_flow_m3_s,truth_accumulator_flow_m3_s,truth_accumulator_gas_pressure_pa,truth_accumulator_fluid_volume_m3,truth_entrained_air_fraction,truth_effective_bulk_a_pa,truth_effective_bulk_b_pa,truth_hydraulic_force_n,truth_friction_force_n,truth_hard_stop_force_n,truth_total_stored_energy_j,truth_hydraulic_input_power_w,truth_load_power_w,truth_friction_power_w,truth_leakage_power_w,truth_wall_heat_flow_w,valve_constitutive_residual_m3_s,manifold_storage_flow_m3_s\n";csv<<std::setprecision(17);
for(const auto&q:sim.samples){auto mod=sched.modifiers(q.time);const auto&x=q.differential;std::array<double,NS>truth{{x[tl::Position],x[tl::Velocity],x[tl::ChamberPressureA],x[tl::ChamberPressureB],x[tl::ChamberTemperatureA],x[tl::ChamberTemperatureB],q.diagnostics.pump_outlet_pressure_pa,x[tl::SupplyFlow],x[tl::ValveSpool],x[tl::ValveCoilCurrent],x[tl::PumpShaftSpeed]}};std::array<Measurement,NS>meas{};for(std::size_t i=0;i<NS;++i)meas[i]=measure(q.time,truth[i],s.sensors[i],mod.sensors[i],rt[i]);const tl::FaultEvent*primary=nullptr;for(const auto&f:s.faults)if(f.active(q.time)){primary=&f;break;}csv<<kSchemaVersion<<','<<s.scenario_id<<','<<s.split<<','<<s.experiment_id<<','<<s.task_id<<','<<s.seed<<','<<q.time<<','<<mod.active_fault_ids.size()<<",\""<<join(mod.active_fault_ids)<<"\",";if(primary)csv<<primary->id<<','<<tl::to_string(primary->target)<<','<<tl::to_string(primary->mode);else csv<<"normal,none,none";csv<<','<<mod.maximum_severity<<','<<q.input.command_m<<','<<q.input.supply_absolute_pa<<','<<q.input.reservoir_temperature_k<<','<<q.input.external_load_n;for(auto m:meas)csv<<','<<m.value<<','<<(m.valid?1:0)<<','<<(m.updated?1:0);csv<<','<<truth[0]<<','<<truth[1]<<','<<truth[2]<<','<<truth[3]<<','<<truth[4]<<','<<truth[5]<<','<<truth[6]<<','<<truth[7]<<','<<truth[8]<<','<<truth[9]<<','<<truth[10]<<','<<x[tl::ReturnFlow]<<','<<x[tl::AFlow]<<','<<x[tl::BFlow]<<','<<q.diagnostics.relief_flow_m3_s<<','<<q.diagnostics.makeup_flow_a_m3_s<<','<<q.diagnostics.makeup_flow_b_m3_s<<','<<q.diagnostics.external_leakage_a_m3_s<<','<<q.diagnostics.external_leakage_b_m3_s<<','<<q.diagnostics.filter_pressure_drop_pa<<','<<q.diagnostics.filter_bypass_flow_m3_s<<','<<q.diagnostics.accumulator_flow_m3_s<<','<<q.diagnostics.accumulator_gas_pressure_pa<<','<<q.diagnostics.accumulator_fluid_volume_m3<<','<<q.diagnostics.effective_air_fraction<<','<<q.diagnostics.effective_bulk_modulus_a_pa<<','<<q.diagnostics.effective_bulk_modulus_b_pa<<','<<q.diagnostics.hydraulic_force_n<<','<<q.diagnostics.friction_force_n<<','<<q.diagnostics.hard_stop_force_n<<','<<q.diagnostics.total_stored_energy_j<<','<<q.diagnostics.hydraulic_input_power_w<<','<<q.diagnostics.load_power_w<<','<<q.diagnostics.friction_power_w<<','<<q.diagnostics.leakage_power_w<<','<<q.diagnostics.wall_heat_flow_w<<','<<q.diagnostics.valve_constitutive_residual_m3_s<<','<<q.diagnostics.manifold_storage_flow_m3_s<<'\n';}
std::ofstream meta(dir/"metadata.json");meta<<std::setprecision(17)<<"{\n  \"schema_version\": \""<<kSchemaVersion<<"\",\n  \"model_version\": \""<<ehss::kVersion<<"\",\n  \"parameter_profile\": \""<<esc(s.parameter_profile)<<"\",\n  \"experiment_id\": \""<<esc(s.experiment_id)<<"\",\n  \"task_id\": \""<<esc(s.task_id)<<"\",\n  \"scenario_id\": \""<<esc(s.scenario_id)<<"\",\n  \"split\": \""<<s.split<<"\",\n  \"seed\": "<<s.seed<<",\n  \"faults\": [";for(std::size_t i=0;i<s.faults.size();++i){if(i)meta<<',';fault_json(meta,s.faults[i]);}meta<<"],\n  \"sensors\": [";for(std::size_t i=0;i<NS;++i){if(i)meta<<',';sensor_json(meta,s.sensors[i],i);}meta<<"],\n  \"sample_count\": "<<sim.samples.size()<<",\n  \"finite\": "<<(sim.finite?"true":"false")<<"\n}\n";index<<kSchemaVersion<<','<<s.scenario_id<<','<<s.split<<','<<s.experiment_id<<','<<s.task_id<<','<<s.seed<<','<<s.faults.size()<<','<<sim.samples.size()<<','<<(sim.finite?1:0)<<",scenarios/"<<s.scenario_id<<"/timeseries.csv\n";++out.scenario_count;out.sample_count+=sim.samples.size();out.finite=out.finite&&sim.finite;}
std::ofstream man(root/"dataset_manifest.json");man<<"{\n  \"schema_version\": \""<<kSchemaVersion<<"\",\n  \"model_version\": \""<<ehss::kVersion<<"\",\n  \"scenario_count\": "<<out.scenario_count<<",\n  \"sample_count\": "<<out.sample_count<<",\n  \"finite\": "<<(out.finite?"true":"false")<<",\n  \"measurement_policy\": \"measurement columns plus valid/updated flags are algorithm inputs; truth columns are labels only\",\n  \"sensor_policy\": \"sample-hold, delay, quantization, noise, drift, dropout and true stuck\"\n}\n";return out;}
} // namespace ehss::dataset
