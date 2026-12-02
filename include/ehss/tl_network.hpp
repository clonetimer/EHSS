#pragma once
#include <array>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>
#include "ehss/dae.hpp"
#include "ehss/fault.hpp"
#include "ehss/thermal_liquid.hpp"
namespace ehss::tl {
inline constexpr std::size_t kDifferentialCount=26;
inline constexpr std::size_t kAlgebraicCount=4;
enum DifferentialIndex:std::size_t {
 SupplyFlow=0,ReturnFlow,AFlow,BFlow,
 SupplyTemperature,ReturnTemperature,ALineTemperature,BLineTemperature,
 ChamberPressureA,ChamberPressureB,ChamberTemperatureA,ChamberTemperatureB,
 Position,Velocity,ValveSpool,ValveSpoolRate,
 ValvePressureCoordP,ValvePressureCoordT,ValvePressureCoordA,ValvePressureCoordB,
 AccumulatorFluidVolume,PumpPressureCoord,PumpShaftSpeed,PumpSwashplate,
 ValveCoilCurrent,ValveCoilTemperature
};
enum AlgebraicIndex:std::size_t {ValveFlowPA=0,ValveFlowPB,ValveFlowAT,ValveFlowBT};
// EHSS 作动器自身任务剖面（位置指令 command_m 的轨迹形状）。
// 与故障演化 FaultProfile 无关；这是"作动器被指令执行什么工作"的维度。
enum class CommandProfile : int { Step=0, Ramp, Sine, Doublet, MultiStep, Random };
struct NetworkParameters {
 FluidTable fluid{}; Reservoir reservoir{}; PressureSource source{}; PumpStationParameters pump_station{};
 PipeParameters supply_pipe{1.5,12e-3,15e-6,313.15,12.0,0.5}, return_pipe{1.5,12e-3,15e-6,313.15,12.0,0.5}, a_pipe{1.0,12e-3,15e-6,313.15,8.0,0.5}, b_pipe{1.0,12e-3,15e-6,313.15,8.0,0.5};
 FilterParameters supply_filter{}; AccumulatorParameters supply_accumulator{}; DirectionalValveParameters valve{}; ServoValveActuatorParameters valve_actuator{};
 CheckValveParameters makeup{}, return_makeup{0.0,5.0e4,2.0e-5,1.0e-10,0.67}; ReliefValveParameters relief{}; ActuatorParameters actuator{};
 double entrained_air_fraction_ref{0.0}, air_reference_pressure_pa{1.0e5};
 double valve_node_volume_m3{2.0e-5}, valve_wn_rad_s{2.0*ehss::kPi*70.0}, valve_zeta{0.80}, valve_dc_gain_m_a{2.5e-3}, valve_deadzone_current_a{0.012}, position_controller_a_per_m{22.0};
 double command_step_time_s{0.10}, command_before_m{0.0}, command_after_m{0.015};
 double supply_step_time_s{1.10}, supply_before_absolute_pa{12.1e6}, supply_after_absolute_pa{9.1e6};
 double temperature_step_time_s{1.60}, temperature_before_k{313.15}, temperature_after_k{343.15};
 double load_step_time_s{2.10}, load_before_n{0.0}, load_after_n{4.0e3};
 int command_profile{0};                              // CommandProfile 枚举值
 double command_amplitude_m{0.005}, command_frequency_hz{1.5}, command_rate_m_s{0.04}, command_phase_rad{0.0};
 std::uint64_t command_seed{12345u};                 // 带宽随机任务剖面随机种子
};
NetworkParameters simscape_compatible_parameters(); NetworkParameters diagnosis_extended_parameters();
// C ABI 参数 ID（0..54 部件物理参数，55..63 命令参数）的统一读写入口，供 CLI 与 c_api 共用
double tl_parameter_value(const NetworkParameters& p, int id);
void tl_set_parameter_value(NetworkParameters& p, int id, double value);
struct NetworkInput {double command_m{},supply_absolute_pa{},reservoir_temperature_k{},external_load_n{};};
struct NetworkDiagnostics {
 ValveFlows valve_flows{}; ValveEdgeAreas valve_edge_areas{}; std::array<double,4> valve_node_pressure_pa{};
 double relief_flow_m3_s{},makeup_flow_a_m3_s{},makeup_flow_b_m3_s{},return_makeup_flow_m3_s{};
 double external_leakage_a_m3_s{},external_leakage_b_m3_s{},filter_pressure_drop_pa{},filter_bypass_flow_m3_s{};
 double accumulator_flow_m3_s{},accumulator_gas_pressure_pa{},accumulator_fluid_volume_m3{},effective_air_fraction{},effective_bulk_modulus_a_pa{},effective_bulk_modulus_b_pa{};
 double pump_outlet_pressure_pa{},pump_delivered_flow_m3_s{},pump_geometric_flow_m3_s{},pump_leakage_flow_m3_s{},pump_hydraulic_torque_n_m{},pump_motor_torque_n_m{},pump_swashplate{},pump_speed_rad_s{},pump_efficiency{};
 double valve_coil_current_a{},valve_coil_temperature_k{},valve_drive_voltage_v{},valve_flow_force_n{},valve_spool_friction_force_n{},valve_spool_stop_force_n{};
 double hydraulic_force_n{},friction_force_n{},hard_stop_force_n{},valve_constitutive_residual_m3_s{},manifold_storage_flow_m3_s{};
 double thermal_energy_j{},compressive_energy_j{},accumulator_energy_j{},mechanical_energy_j{},pump_rotational_energy_j{},total_stored_energy_j{};
 double hydraulic_input_power_w{},pump_shaft_power_w{},valve_electrical_power_w{},load_power_w{},friction_power_w{},leakage_power_w{},wall_heat_flow_w{};
};
struct NetworkSample {double time{};std::array<double,kDifferentialCount>differential{};std::array<double,kAlgebraicCount>algebraic{};NetworkInput input{};NetworkDiagnostics diagnostics{};};
struct NetworkSimulationResult {std::vector<NetworkSample>samples;bool finite{true};std::size_t accepted_steps{},rejected_steps{},newton_iterations{};double minimum_step{},maximum_step{};};
class ThermalLiquidNetwork {
public:
 explicit ThermalLiquidNetwork(NetworkParameters parameters={},std::vector<FaultEvent> faults={});
 const NetworkParameters& parameters()const noexcept{return p_;} const FaultScheduler& fault_scheduler()const noexcept{return faults_;}
 FaultModifiers fault_modifiers(double t)const{return faults_.modifiers(t);} NetworkInput scenario(double t)const noexcept;
 dae::Vector initial_differential()const; dae::Vector initial_algebraic()const; std::array<double,4> valve_node_pressures(const dae::Vector&x)const;
 void differential_rhs(double,const dae::Vector&,const dae::Vector&,dae::Vector&)const; void algebraic_residual(double,const dae::Vector&,const dae::Vector&,dae::Vector&)const;
 NetworkDiagnostics diagnostics(double,const dae::Vector&,const dae::Vector&)const; double conservation_residual(double,const dae::Vector&,const dae::Vector&)const;
private:
 NetworkParameters p_; FaultScheduler faults_; Pipe supply_pipe_,return_pipe_,a_pipe_,b_pipe_; HydraulicFilter supply_filter_; GasAccumulator supply_accumulator_; PumpStation pump_station_;
 DirectionalValve valve_; ServoValveActuator valve_actuator_; CheckValve makeup_a_,makeup_b_,return_makeup_; ReliefValve relief_; DoubleActingActuator actuator_;
};
class ThermalLiquidSession {
public:
 explicit ThermalLiquidSession(NetworkParameters parameters={},dae::StepOptions options={},double initial_step=2e-5,std::vector<FaultEvent> faults={});~ThermalLiquidSession();
 ThermalLiquidSession(const ThermalLiquidSession&)=delete;ThermalLiquidSession&operator=(const ThermalLiquidSession&)=delete;
 void reset();dae::StepReport step_adaptive(double);dae::StepReport step_fixed(double);double time()const noexcept{return time_;}double suggested_step()const noexcept{return suggested_step_;}
 const dae::Vector& differential_state()const noexcept{return differential_;}const dae::Vector& algebraic_state()const noexcept{return algebraic_;}
 NetworkInput input()const noexcept;NetworkDiagnostics diagnostics()const;const ThermalLiquidNetwork&network()const noexcept{return network_;}
private:ThermalLiquidNetwork network_;dae::StepOptions options_;double initial_step_{},time_{},suggested_step_{};dae::Vector differential_,algebraic_;std::unique_ptr<dae::BackwardEulerSolver>solver_;
};
NetworkSimulationResult simulate_thermal_liquid(double stop_time=3.0,double output_dt=1e-3,double initial_step=2e-5,const dae::StepOptions&options={},const NetworkParameters&parameters={},const std::vector<FaultEvent>&faults={});
void write_network_csv(const NetworkSimulationResult&,const std::filesystem::path&);void write_network_summary_json(const NetworkSimulationResult&,const std::filesystem::path&);
} // namespace ehss::tl
