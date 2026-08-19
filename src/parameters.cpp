#include "ehss/parameters.hpp"

#include <algorithm>
#include <cctype>
#include <string>

namespace ehss {
namespace {
std::string normalize(std::string_view value) {
    std::string out;
    out.reserve(value.size());
    for (char c : value) {
        if (c == '-' || c == ' ' || c == '/') {
            out.push_back('_');
        } else {
            out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(c))));
        }
    }
    return out;
}
}  // namespace

const char* to_string(NonlinearConfiguration configuration) noexcept {
    switch (configuration) {
        case NonlinearConfiguration::CylinderAll: return "cylinder_all";
        case NonlinearConfiguration::CylinderHydraulic: return "cylinder_hydraulic";
        case NonlinearConfiguration::CylinderFriction: return "cylinder_friction";
        case NonlinearConfiguration::CylinderStroke: return "cylinder_stroke";
        case NonlinearConfiguration::CylinderTemperature: return "cylinder_temperature";
        case NonlinearConfiguration::MotorAll: return "motor_all";
    }
    return "unknown";
}

const char* to_string(LinearModel model) noexcept {
    switch (model) {
        case LinearModel::ValveCylinderAsymmetric: return "valve_cylinder_asymmetric";
        case LinearModel::ValveCylinderSymmetric: return "valve_cylinder_symmetric";
        case LinearModel::ValveHydraulicMotor: return "valve_hydraulic_motor";
        case LinearModel::PumpCylinder: return "pump_cylinder";
        case LinearModel::PumpHydraulicMotor: return "pump_hydraulic_motor";
        case LinearModel::ValveCylinderReduced: return "valve_cylinder_reduced";
    }
    return "unknown";
}

NonlinearConfiguration nonlinear_configuration_from_string(std::string_view name) {
    const std::string n = normalize(name);
    if (n == "cylinder_all") return NonlinearConfiguration::CylinderAll;
    if (n == "cylinder_hydraulic") return NonlinearConfiguration::CylinderHydraulic;
    if (n == "cylinder_friction") return NonlinearConfiguration::CylinderFriction;
    if (n == "cylinder_stroke") return NonlinearConfiguration::CylinderStroke;
    if (n == "cylinder_temperature") return NonlinearConfiguration::CylinderTemperature;
    if (n == "motor_all") return NonlinearConfiguration::MotorAll;
    throw std::invalid_argument("unknown nonlinear configuration: " + std::string(name));
}

LinearModel linear_model_from_string(std::string_view name) {
    const std::string n = normalize(name);
    if (n == "valve_cylinder_asymmetric") return LinearModel::ValveCylinderAsymmetric;
    if (n == "valve_cylinder_symmetric") return LinearModel::ValveCylinderSymmetric;
    if (n == "valve_hydraulic_motor") return LinearModel::ValveHydraulicMotor;
    if (n == "pump_cylinder") return LinearModel::PumpCylinder;
    if (n == "pump_hydraulic_motor") return LinearModel::PumpHydraulicMotor;
    if (n == "valve_cylinder_reduced") return LinearModel::ValveCylinderReduced;
    throw std::invalid_argument("unknown linear model: " + std::string(name));
}

LinearParameters default_linear_parameters() {
    return LinearParameters{};
}

NonlinearParameters nonlinear_parameters(NonlinearConfiguration configuration) {
    NonlinearParameters p{};
    p.configuration = configuration;
    switch (configuration) {
        case NonlinearConfiguration::CylinderAll:
            break;
        case NonlinearConfiguration::CylinderHydraulic:
            p.test.command_after = 0.018;
            p.supply.pressure_after = 5.0e6;
            p.load.force_after = 8.0e3;
            p.enable.friction = false;
            p.enable.deadzone = false;
            p.enable.stroke_limit = false;
            p.enable.temperature = false;
            p.temperature.after = p.temperature.before;
            break;
        case NonlinearConfiguration::CylinderFriction:
            p.test.command_after = 0.004;
            p.supply.pressure_after = p.supply.pressure_before;
            p.temperature.after = p.temperature.before;
            p.load.force_after = 0.0;
            p.enable.supply_variation = false;
            p.enable.stroke_limit = false;
            p.enable.temperature = false;
            break;
        case NonlinearConfiguration::CylinderStroke:
            p.test.command_after = 0.060;
            p.supply.pressure_after = p.supply.pressure_before;
            p.temperature.after = p.temperature.before;
            p.load.force_after = 0.0;
            p.cylinder.x_min = -0.035;
            p.cylinder.x_max = 0.035;
            p.enable.supply_variation = false;
            p.enable.temperature = false;
            break;
        case NonlinearConfiguration::CylinderTemperature:
            p.test.command_after = 0.015;
            p.supply.pressure_after = p.supply.pressure_before;
            p.temperature.before = 30.0;
            p.temperature.after = 80.0;
            p.load.force_after = 2.0e3;
            p.enable.supply_variation = false;
            p.enable.stroke_limit = false;
            break;
        case NonlinearConfiguration::MotorAll:
            p.test.command_after = 0.80;
            p.supply.pressure_after = 8.0e6;
            p.temperature.after = 75.0;
            p.enable.stroke_limit = false;
            break;
    }
    return p;
}

}  // namespace ehss
