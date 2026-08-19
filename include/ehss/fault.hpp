#pragma once
#include <array>
#include <cstdint>
#include <string>
#include <vector>
namespace ehss::tl {
enum class FaultTarget : int {
    DirectionalValve=0, SupplyPipe, ReturnPipe, APipe, BPipe, Actuator, ReliefValve, MakeupA, MakeupB,
    PressureSource, SupplyFilter, SupplyAccumulator, Fluid, PositionSensor, VelocitySensor,
    PressureASensor, PressureBSensor, TemperatureASensor, TemperatureBSensor,
    SupplyPump, PumpMotor, PumpRegulator, SupplyPressureSensor, SupplyFlowSensor,
    ValveSpoolSensor, ValveCurrentSensor, PumpSpeedSensor
};
enum class FaultMode : int {
    InternalLeakage=0, ExternalLeakage, DeadzoneIncrease, BandwidthLoss, GainLoss, Stuck, Blockage,
    FrictionIncrease, SetpointDrift, CapacityLoss, SupplyPressureLoss, AirIngress, PrechargeLoss,
    Bias, Scale, Noise, Dropout, Delay, Quantization, Drift,
    VolumetricEfficiencyLoss, MechanicalEfficiencyLoss, SpeedLoss, LeakageIncrease,
    CoilResistanceIncrease, HysteresisIncrease, SpringDrift, AsymmetryIncrease, SpoolFrictionIncrease,
    RegulatorDrift
};
enum class FaultProfile : int { Step=0, Ramp, Exponential, Pulse, Intermittent };
struct FaultEvent {
    std::string id{"fault"}; FaultTarget target{FaultTarget::DirectionalValve};
    FaultMode mode{FaultMode::InternalLeakage}; FaultProfile profile{FaultProfile::Step};
    double start_time_s{0.0}, end_time_s{-1.0}, severity{0.0}, value{0.0}, time_constant_s{0.25}, period_s{0.25}, duty_cycle{0.5};
    std::uint64_t seed{0};
    double intensity(double time_s) const noexcept;
    bool active(double time_s) const noexcept { return intensity(time_s)>0.0; }
};
struct SensorModifier {
    double bias{}, scale{1.0}, noise_std{}, dropout_probability{}, delay_s{}, quantization_step{}, drift_rate_per_s{};
    bool stuck_active{false}; double stuck_value{}; bool stuck_value_explicit{false};
};
enum class SensorChannel : std::size_t {
    Position=0, Velocity, PressureA, PressureB, TemperatureA, TemperatureB,
    SupplyPressure, SupplyFlow, ValveSpool, ValveCurrent, PumpSpeed, Count
};
struct FaultModifiers {
    double valve_leakage_multiplier{1.0}, valve_deadzone_multiplier{1.0}, valve_bandwidth_multiplier{1.0},
           valve_gain_multiplier{1.0}, valve_spool_limit_multiplier{1.0};
    double valve_coil_resistance_multiplier{1.0}, valve_hysteresis_multiplier{1.0},
           valve_spring_multiplier{1.0}, valve_spool_friction_multiplier{1.0}, valve_asymmetry_multiplier{1.0};
    bool valve_stuck_active{false}; double valve_stuck_position_m{};
    std::array<double,4> pipe_diameter_multiplier{{1.0,1.0,1.0,1.0}};
    double actuator_leakage_multiplier{1.0}, actuator_external_leakage_multiplier{1.0}, actuator_friction_multiplier{1.0};
    double relief_setpoint_multiplier{1.0}, relief_capacity_multiplier{1.0};
    std::array<double,2> makeup_capacity_multiplier{{1.0,1.0}};
    double supply_pressure_multiplier{1.0}, filter_clogging_multiplier{1.0}, accumulator_precharge_multiplier{1.0},
           accumulator_capacity_multiplier{1.0}, entrained_air_fraction_addition{};
    double pump_volumetric_efficiency_multiplier{1.0}, pump_mechanical_efficiency_multiplier{1.0},
           pump_speed_reference_multiplier{1.0}, pump_leakage_multiplier{1.0},
           pump_regulator_gain_multiplier{1.0}, pump_regulator_bias{};
    std::array<SensorModifier,static_cast<std::size_t>(SensorChannel::Count)> sensors{};
    std::vector<std::string> active_fault_ids; double maximum_severity{};
};
class FaultScheduler {
public:
    void add(FaultEvent event); void clear() noexcept { events_.clear(); }
    const std::vector<FaultEvent>& events() const noexcept { return events_; }
    FaultModifiers modifiers(double time_s) const; std::vector<std::string> active_fault_ids(double time_s) const;
private: std::vector<FaultEvent> events_;
};
const char* to_string(FaultTarget value) noexcept; const char* to_string(FaultMode value) noexcept; const char* to_string(FaultProfile value) noexcept;
} // namespace ehss::tl
