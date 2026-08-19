#include "ehss/fault.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace ehss::tl {
namespace {

double clamp01(double value) noexcept {
    return std::clamp(value, 0.0, 1.0);
}

double mode_value(const FaultEvent& event, double fallback) noexcept {
    return std::abs(event.value) > 0.0 ? event.value : fallback;
}

bool is_sensor(FaultTarget target) noexcept {
    switch (target) {
    case FaultTarget::PositionSensor:
    case FaultTarget::VelocitySensor:
    case FaultTarget::PressureASensor:
    case FaultTarget::PressureBSensor:
    case FaultTarget::TemperatureASensor:
    case FaultTarget::TemperatureBSensor:
    case FaultTarget::SupplyPressureSensor:
    case FaultTarget::SupplyFlowSensor:
    case FaultTarget::ValveSpoolSensor:
    case FaultTarget::ValveCurrentSensor:
    case FaultTarget::PumpSpeedSensor:
        return true;
    default:
        return false;
    }
}

std::size_t sensor_index(FaultTarget target) {
    switch (target) {
    case FaultTarget::PositionSensor: return 0;
    case FaultTarget::VelocitySensor: return 1;
    case FaultTarget::PressureASensor: return 2;
    case FaultTarget::PressureBSensor: return 3;
    case FaultTarget::TemperatureASensor: return 4;
    case FaultTarget::TemperatureBSensor: return 5;
    case FaultTarget::SupplyPressureSensor: return 6;
    case FaultTarget::SupplyFlowSensor: return 7;
    case FaultTarget::ValveSpoolSensor: return 8;
    case FaultTarget::ValveCurrentSensor: return 9;
    case FaultTarget::PumpSpeedSensor: return 10;
    default:
        throw std::invalid_argument("fault target is not a sensor");
    }
}

bool compatible(FaultTarget target, FaultMode mode) noexcept {
    if (is_sensor(target)) {
        return mode == FaultMode::Bias || mode == FaultMode::Scale ||
               mode == FaultMode::Noise || mode == FaultMode::Dropout ||
               mode == FaultMode::Stuck || mode == FaultMode::Delay ||
               mode == FaultMode::Quantization || mode == FaultMode::Drift;
    }

    switch (target) {
    case FaultTarget::DirectionalValve:
        return mode == FaultMode::InternalLeakage ||
               mode == FaultMode::DeadzoneIncrease ||
               mode == FaultMode::BandwidthLoss ||
               mode == FaultMode::GainLoss ||
               mode == FaultMode::Stuck ||
               mode == FaultMode::Blockage ||
               mode == FaultMode::CapacityLoss ||
               mode == FaultMode::CoilResistanceIncrease ||
               mode == FaultMode::HysteresisIncrease ||
               mode == FaultMode::SpringDrift ||
               mode == FaultMode::AsymmetryIncrease ||
               mode == FaultMode::SpoolFrictionIncrease;
    case FaultTarget::SupplyPipe:
    case FaultTarget::ReturnPipe:
    case FaultTarget::APipe:
    case FaultTarget::BPipe:
        return mode == FaultMode::Blockage || mode == FaultMode::CapacityLoss;
    case FaultTarget::Actuator:
        return mode == FaultMode::InternalLeakage ||
               mode == FaultMode::ExternalLeakage ||
               mode == FaultMode::FrictionIncrease ||
               mode == FaultMode::Stuck;
    case FaultTarget::ReliefValve:
        return mode == FaultMode::SetpointDrift ||
               mode == FaultMode::CapacityLoss ||
               mode == FaultMode::Stuck ||
               mode == FaultMode::InternalLeakage;
    case FaultTarget::MakeupA:
    case FaultTarget::MakeupB:
        return mode == FaultMode::CapacityLoss ||
               mode == FaultMode::Stuck ||
               mode == FaultMode::Blockage;
    case FaultTarget::PressureSource:
        return mode == FaultMode::SupplyPressureLoss || mode == FaultMode::GainLoss;
    case FaultTarget::SupplyFilter:
        return mode == FaultMode::Blockage || mode == FaultMode::CapacityLoss;
    case FaultTarget::SupplyAccumulator:
        return mode == FaultMode::PrechargeLoss ||
               mode == FaultMode::CapacityLoss ||
               mode == FaultMode::Stuck;
    case FaultTarget::Fluid:
        return mode == FaultMode::AirIngress;
    case FaultTarget::SupplyPump:
        return mode == FaultMode::VolumetricEfficiencyLoss ||
               mode == FaultMode::MechanicalEfficiencyLoss ||
               mode == FaultMode::LeakageIncrease ||
               mode == FaultMode::CapacityLoss;
    case FaultTarget::PumpMotor:
        return mode == FaultMode::SpeedLoss ||
               mode == FaultMode::MechanicalEfficiencyLoss ||
               mode == FaultMode::Stuck;
    case FaultTarget::PumpRegulator:
        return mode == FaultMode::GainLoss ||
               mode == FaultMode::RegulatorDrift ||
               mode == FaultMode::Stuck;
    default:
        return false;
    }
}

void apply_sensor(SensorModifier& modifier, const FaultEvent& event,
                  double time, double intensity) {
    switch (event.mode) {
    case FaultMode::Bias:
        modifier.bias += mode_value(event, 1.0) * intensity;
        break;
    case FaultMode::Scale:
        modifier.scale *= std::max(0.0, 1.0 + mode_value(event, -0.25) * intensity);
        break;
    case FaultMode::Noise:
        modifier.noise_std += std::abs(mode_value(event, 1.0)) * intensity;
        break;
    case FaultMode::Dropout:
        modifier.dropout_probability = std::clamp(
            modifier.dropout_probability + std::abs(mode_value(event, 1.0)) * intensity,
            0.0, 1.0);
        break;
    case FaultMode::Delay:
        modifier.delay_s = std::max(
            modifier.delay_s, std::abs(mode_value(event, 0.02)) * intensity);
        break;
    case FaultMode::Quantization:
        modifier.quantization_step = std::max(
            modifier.quantization_step, std::abs(mode_value(event, 1.0)) * intensity);
        break;
    case FaultMode::Drift:
        modifier.drift_rate_per_s += mode_value(event, 1.0) * intensity;
        modifier.bias += modifier.drift_rate_per_s * std::max(time - event.start_time_s, 0.0);
        break;
    case FaultMode::Stuck:
        modifier.stuck_active = true;
        modifier.stuck_value = event.value;
        modifier.stuck_value_explicit = std::abs(event.value) > 0.0;
        break;
    default:
        throw std::invalid_argument("unsupported sensor fault");
    }
}

} // namespace

double FaultEvent::intensity(double time) const noexcept {
    const double bounded_severity = clamp01(severity);
    if (!(bounded_severity > 0.0) || time < start_time_s ||
        (end_time_s >= start_time_s && time > end_time_s)) {
        return 0.0;
    }

    const double elapsed = std::max(time - start_time_s, 0.0);
    switch (profile) {
    case FaultProfile::Step:
    case FaultProfile::Pulse:
        return bounded_severity;
    case FaultProfile::Ramp: {
        const double duration = end_time_s > start_time_s
            ? end_time_s - start_time_s
            : std::max(time_constant_s, 1e-9);
        return bounded_severity * clamp01(elapsed / duration);
    }
    case FaultProfile::Exponential:
        return bounded_severity *
               (1.0 - std::exp(-elapsed / std::max(time_constant_s, 1e-9)));
    case FaultProfile::Intermittent: {
        const double period = std::max(period_s, 1e-9);
        const double phase = std::fmod(elapsed, period) / period;
        return phase < std::clamp(duty_cycle, 0.0, 1.0)
            ? bounded_severity
            : 0.0;
    }
    }
    return 0.0;
}

void FaultScheduler::add(FaultEvent event) {
    if (event.id.empty()) {
        throw std::invalid_argument("fault id empty");
    }
    if (!compatible(event.target, event.mode)) {
        throw std::invalid_argument("incompatible fault target/mode");
    }
    if (!(event.severity >= 0.0 && event.severity <= 1.0)) {
        throw std::invalid_argument("fault severity out of range");
    }
    events_.push_back(std::move(event));
}

FaultModifiers FaultScheduler::modifiers(double time) const {
    FaultModifiers modifiers{};
    for (const auto& event : events_) {
        const double intensity = event.intensity(time);
        if (!(intensity > 0.0)) {
            continue;
        }

        modifiers.active_fault_ids.push_back(event.id);
        modifiers.maximum_severity = std::max(modifiers.maximum_severity, intensity);

        if (is_sensor(event.target)) {
            apply_sensor(modifiers.sensors[sensor_index(event.target)],
                         event, time, intensity);
            continue;
        }

        switch (event.target) {
        case FaultTarget::DirectionalValve:
            if (event.mode == FaultMode::InternalLeakage) {
                modifiers.valve_leakage_multiplier *= 1.0 + 20.0 * intensity;
            } else if (event.mode == FaultMode::DeadzoneIncrease) {
                modifiers.valve_deadzone_multiplier *= 1.0 + 3.0 * intensity;
            } else if (event.mode == FaultMode::BandwidthLoss) {
                modifiers.valve_bandwidth_multiplier *= std::max(0.1, 1.0 - intensity);
            } else if (event.mode == FaultMode::GainLoss) {
                modifiers.valve_gain_multiplier *= std::max(0.0, 1.0 - intensity);
            } else if (event.mode == FaultMode::Stuck) {
                modifiers.valve_stuck_active = true;
                modifiers.valve_stuck_position_m = event.value;
            } else if (event.mode == FaultMode::CoilResistanceIncrease) {
                modifiers.valve_coil_resistance_multiplier *= 1.0 + 3.0 * intensity;
            } else if (event.mode == FaultMode::HysteresisIncrease) {
                modifiers.valve_hysteresis_multiplier *= 1.0 + 5.0 * intensity;
            } else if (event.mode == FaultMode::SpringDrift) {
                modifiers.valve_spring_multiplier *=
                    std::max(0.25, 1.0 + mode_value(event, 0.5) * intensity);
            } else if (event.mode == FaultMode::AsymmetryIncrease) {
                modifiers.valve_asymmetry_multiplier *= 1.0 + 2.0 * intensity;
            } else if (event.mode == FaultMode::SpoolFrictionIncrease) {
                modifiers.valve_spool_friction_multiplier *= 1.0 + 6.0 * intensity;
            } else {
                modifiers.valve_spool_limit_multiplier *= std::max(0.05, 1.0 - intensity);
            }
            break;

        case FaultTarget::SupplyPipe:
        case FaultTarget::ReturnPipe:
        case FaultTarget::APipe:
        case FaultTarget::BPipe: {
            const std::size_t index = static_cast<std::size_t>(event.target) -
                                      static_cast<std::size_t>(FaultTarget::SupplyPipe);
            modifiers.pipe_diameter_multiplier[index] *=
                std::sqrt(std::max(0.05, 1.0 - intensity));
            break;
        }

        case FaultTarget::Actuator:
            if (event.mode == FaultMode::InternalLeakage) {
                modifiers.actuator_leakage_multiplier *= 1.0 + 20.0 * intensity;
            } else if (event.mode == FaultMode::ExternalLeakage) {
                modifiers.actuator_external_leakage_multiplier *= 1.0 + 20.0 * intensity;
            } else {
                modifiers.actuator_friction_multiplier *= 1.0 + 5.0 * intensity;
            }
            break;

        case FaultTarget::ReliefValve:
            if (event.mode == FaultMode::SetpointDrift) {
                modifiers.relief_setpoint_multiplier *=
                    std::max(0.1, 1.0 + mode_value(event, -0.5) * intensity);
            } else {
                modifiers.relief_capacity_multiplier *= std::max(0.0, 1.0 - intensity);
            }
            break;

        case FaultTarget::MakeupA:
        case FaultTarget::MakeupB: {
            const std::size_t index = static_cast<std::size_t>(event.target) -
                                      static_cast<std::size_t>(FaultTarget::MakeupA);
            modifiers.makeup_capacity_multiplier[index] *= std::max(0.0, 1.0 - intensity);
            break;
        }

        case FaultTarget::PressureSource:
            modifiers.supply_pressure_multiplier *= std::max(0.0, 1.0 - intensity);
            break;

        case FaultTarget::SupplyFilter:
            modifiers.filter_clogging_multiplier *= 1.0 + 20.0 * intensity;
            break;

        case FaultTarget::SupplyAccumulator:
            if (event.mode == FaultMode::PrechargeLoss) {
                modifiers.accumulator_precharge_multiplier *= std::max(0.05, 1.0 - intensity);
            } else {
                modifiers.accumulator_capacity_multiplier *= std::max(0.0, 1.0 - intensity);
            }
            break;

        case FaultTarget::Fluid:
            modifiers.entrained_air_fraction_addition +=
                std::abs(mode_value(event, 0.01)) * intensity;
            break;

        case FaultTarget::SupplyPump:
            if (event.mode == FaultMode::VolumetricEfficiencyLoss) {
                modifiers.pump_volumetric_efficiency_multiplier *=
                    std::max(0.05, 1.0 - intensity);
            } else if (event.mode == FaultMode::MechanicalEfficiencyLoss) {
                modifiers.pump_mechanical_efficiency_multiplier *=
                    std::max(0.05, 1.0 - intensity);
            } else if (event.mode == FaultMode::LeakageIncrease) {
                modifiers.pump_leakage_multiplier *= 1.0 + 20.0 * intensity;
            } else {
                modifiers.pump_volumetric_efficiency_multiplier *=
                    std::max(0.05, 1.0 - intensity);
            }
            break;

        case FaultTarget::PumpMotor:
            if (event.mode == FaultMode::SpeedLoss) {
                modifiers.pump_speed_reference_multiplier *=
                    std::max(0.05, 1.0 - intensity);
            } else if (event.mode == FaultMode::MechanicalEfficiencyLoss) {
                modifiers.pump_mechanical_efficiency_multiplier *=
                    std::max(0.05, 1.0 - intensity);
            } else if (event.mode == FaultMode::Stuck) {
                modifiers.pump_speed_reference_multiplier = 0.0;
            }
            break;

        case FaultTarget::PumpRegulator:
            if (event.mode == FaultMode::GainLoss) {
                modifiers.pump_regulator_gain_multiplier *=
                    std::max(0.05, 1.0 - intensity);
            } else if (event.mode == FaultMode::RegulatorDrift) {
                modifiers.pump_regulator_bias += mode_value(event, -0.25) * intensity;
            } else if (event.mode == FaultMode::Stuck) {
                modifiers.pump_regulator_gain_multiplier = 0.0;
            }
            break;

        default:
            break;
        }
    }
    return modifiers;
}

std::vector<std::string> FaultScheduler::active_fault_ids(double time) const {
    return modifiers(time).active_fault_ids;
}

const char* to_string(FaultTarget value) noexcept {
    static constexpr const char* names[] = {
        "directional_valve", "supply_pipe", "return_pipe", "a_pipe", "b_pipe",
        "actuator", "relief_valve", "makeup_a", "makeup_b", "pressure_source",
        "supply_filter", "supply_accumulator", "fluid", "position_sensor",
        "velocity_sensor", "pressure_a_sensor", "pressure_b_sensor",
        "temperature_a_sensor", "temperature_b_sensor", "supply_pump", "pump_motor",
        "pump_regulator", "supply_pressure_sensor", "supply_flow_sensor",
        "valve_spool_sensor", "valve_current_sensor", "pump_speed_sensor"
    };
    const int index = static_cast<int>(value);
    return index >= 0 && index < 27 ? names[index] : "unknown";
}

const char* to_string(FaultMode value) noexcept {
    static constexpr const char* names[] = {
        "internal_leakage", "external_leakage", "deadzone_increase", "bandwidth_loss",
        "gain_loss", "stuck", "blockage", "friction_increase", "setpoint_drift",
        "capacity_loss", "supply_pressure_loss", "air_ingress", "precharge_loss",
        "bias", "scale", "noise", "dropout", "delay", "quantization", "drift",
        "volumetric_efficiency_loss", "mechanical_efficiency_loss", "speed_loss",
        "leakage_increase", "coil_resistance_increase", "hysteresis_increase",
        "spring_drift", "asymmetry_increase", "spool_friction_increase", "regulator_drift"
    };
    const int index = static_cast<int>(value);
    return index >= 0 && index < 30 ? names[index] : "unknown";
}

const char* to_string(FaultProfile value) noexcept {
    static constexpr const char* names[] = {
        "step", "ramp", "exponential", "pulse", "intermittent"
    };
    const int index = static_cast<int>(value);
    return index >= 0 && index < 5 ? names[index] : "unknown";
}

} // namespace ehss::tl
