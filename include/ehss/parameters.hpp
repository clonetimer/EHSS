#pragma once

#include <array>
#include <cmath>
#include <stdexcept>
#include <string_view>

namespace ehss {

inline constexpr double kPi = 3.141592653589793238462643383279502884;

enum class NonlinearConfiguration {
    CylinderAll = 0,
    CylinderHydraulic = 1,
    CylinderFriction = 2,
    CylinderStroke = 3,
    CylinderTemperature = 4,
    MotorAll = 5,
};

enum class LinearModel {
    ValveCylinderAsymmetric = 0,
    ValveCylinderSymmetric = 1,
    ValveHydraulicMotor = 2,
    PumpCylinder = 3,
    PumpHydraulicMotor = 4,
    ValveCylinderReduced = 5,
};

const char* to_string(NonlinearConfiguration configuration) noexcept;
const char* to_string(LinearModel model) noexcept;
NonlinearConfiguration nonlinear_configuration_from_string(std::string_view name);
LinearModel linear_model_from_string(std::string_view name);

struct LinearTestParameters {
    double step_time{0.05};
    double ui_position{0.50};
    double ui_angle{0.50};
    double load_force{0.0};
    double load_torque{0.0};
};

struct LinearControlParameters {
    double kA{0.10};
    double kpA{1.00};
    double kd_x{100.0};
    double kd_theta{5.0};
};

struct SecondOrderServoParameters {
    double dc_gain{};
    double wn{};
    double zeta{};

    double numerator() const noexcept { return dc_gain * wn * wn; }
};

struct LinearValveParameters : SecondOrderServoParameters {
    double Kqx{0.80};
    double Kc{1.5e-11};
};

struct SymmetricCylinderParameters {
    double A{3.0e-3};
    double Vt{3.0e-3};
    double Cp{1.0e-12};
    double mass{500.0};
    double B{4.0e3};
    double beta_e{7.0e8};
    double valve_Kc{1.5e-11};

    double Kce() const noexcept { return valve_Kc + Cp; }
    double Ch() const noexcept { return Vt / (4.0 * beta_e); }
};

struct AsymmetricCylinderParameters {
    double A1{3.0e-3};
    double A2{2.2e-3};
    double V1{1.5e-3};
    double V2{1.2e-3};
    double Kqx1{0.80};
    double Kqx2{0.65};
    double Kqp1{1.5e-11};
    double Kqp2{1.5e-11};
    double mass{500.0};
    double B{4.0e3};
};

struct LinearMotorParameters {
    double Dm{1.6e-5};
    double Vt{1.0e-3};
    double Cm{1.0e-12};
    double J{0.60};
    double B{3.0};
    double beta_e{7.0e8};
    double valve_Kc{1.5e-11};

    double Kce() const noexcept { return valve_Kc + Cm; }
    double Ch() const noexcept { return Vt / (4.0 * beta_e); }
};

struct LinearPumpParameters : SecondOrderServoParameters {
    double kdp{1.0};
    double omega{2.0 * kPi * 1500.0 / 60.0};
    double Dp{40e-6};
    double Cpp{5.0e-12};

    double Kflow() const noexcept { return kdp * omega * Dp / (2.0 * kPi); }
};

struct LinearParameters {
    LinearTestParameters test{};
    LinearControlParameters control{};
    double beta_e{7.0e8};
    LinearValveParameters valve{{5.0e-4, 2.0 * kPi * 80.0, 0.75}, 0.80, 1.5e-11};
    SymmetricCylinderParameters cylinder{};
    AsymmetricCylinderParameters asymmetric{};
    LinearMotorParameters motor{};
    LinearPumpParameters pump{{0.05, 2.0 * kPi * 20.0, 0.80}, 1.0, 2.0 * kPi * 1500.0 / 60.0, 40e-6, 5.0e-12};
    double pump_motor_leakage{1.0e-12};

    double pump_cylinder_Kce() const noexcept { return pump.Cpp + cylinder.Cp; }
    double pump_motor_Kce() const noexcept { return pump.Cpp + pump_motor_leakage; }
    double reduced_wn() const noexcept { return cylinder.A / std::sqrt(cylinder.mass * cylinder.Ch()); }
    double reduced_zeta() const noexcept {
        return (cylinder.mass * cylinder.Kce() + cylinder.B * cylinder.Ch()) /
               (2.0 * cylinder.A * std::sqrt(cylinder.mass * cylinder.Ch()));
    }
};

struct NonlinearSimulationParameters {
    double stop_time{3.0};
    double max_step{2.0e-4};
    double rel_tol{1.0e-5};
};

struct NonlinearTestParameters {
    double command_time{0.10};
    double command_before{0.0};
    double command_after{0.015};
    double supply_time{1.10};
    double temperature_time{1.60};
    double load_time{2.10};
};

struct NonlinearControlParameters {
    double Kp_position{22.0};
    double Kp_angle{0.90};
};

struct NonlinearValveParameters {
    double deadzone_current{0.012};
    double max_spool{4.0e-4};
    double Ksv{2.5e-3};
    double wn{2.0 * kPi * 70.0};
    double zeta{0.80};
    double Cd{0.67};
    double gradient{0.020};
    double Kqx_linear{0.75};
    double Kc_linear{1.5e-11};

    double numerator() const noexcept { return Ksv * wn * wn; }
};

struct FluidParameters {
    double rho{850.0};
    double beta_ref{7.0e8};
    double beta_min{2.5e8};
    double beta_max{1.2e9};
    double temperature_ref{40.0};
    double alpha_viscosity{0.025};
    double alpha_bulk{0.0040};
    double viscosity_ratio_min{0.12};
    double viscosity_ratio_max{4.0};
    double vapor_pressure{3.0e3};
    double cavitation_recharge{1.0e-7};
};

struct SupplyParameters {
    double tank_pressure{1.0e5};
    double pressure_before{12.1e6};
    double pressure_after{9.1e6};
};

struct TemperatureProfileParameters {
    double before{40.0};
    double after{70.0};
};

struct NonlinearCylinderParameters {
    double A{3.0e-3};
    double V1{1.2e-3};
    double V2{1.2e-3};
    double mass{500.0};
    double leak_internal_ref{1.0e-12};
    double leak_external_ref{2.0e-13};
    double B_ref{2.5e3};
    double F_coulomb{2.2e3};
    double F_static{3.5e3};
    double v_stribeck{0.020};
    double v_smooth{2.0e-4};
    double x_min{-0.040};
    double x_max{0.040};
    double stop_stiffness{2.0e8};
    double stop_damping{2.0e5};
    std::array<double, 4> initial{0.0, 0.0, 6.1e6, 6.1e6};
};

struct NonlinearMotorParameters {
    double Dm{1.6e-5};
    double VA{5.0e-4};
    double VB{5.0e-4};
    double J{0.60};
    double leak_internal_ref{1.0e-12};
    double leak_external_ref{2.0e-13};
    double B_ref{0.80};
    double T_coulomb{4.0};
    double T_static{6.5};
    double w_stribeck{0.50};
    double w_smooth{0.01};
    std::array<double, 4> initial{0.0, 0.0, 6.1e6, 6.1e6};
};

struct LoadProfileParameters {
    double force_before{0.0};
    double force_after{4.0e3};
    double torque_before{0.0};
    double torque_after{12.0};
};

struct FeatureFlags {
    bool square_root_flow{true};
    bool supply_variation{true};
    bool cavitation{true};
    bool friction{true};
    bool deadzone{true};
    bool saturation{true};
    bool stroke_limit{true};
    bool temperature{true};
};

struct NonlinearParameters {
    NonlinearConfiguration configuration{NonlinearConfiguration::CylinderAll};
    NonlinearSimulationParameters sim{};
    NonlinearTestParameters test{};
    NonlinearControlParameters control{};
    NonlinearValveParameters valve{};
    FluidParameters fluid{};
    SupplyParameters supply{};
    TemperatureProfileParameters temperature{};
    NonlinearCylinderParameters cylinder{};
    NonlinearMotorParameters motor{};
    LoadProfileParameters load{};
    FeatureFlags enable{};

    bool is_motor() const noexcept { return configuration == NonlinearConfiguration::MotorAll; }
};

LinearParameters default_linear_parameters();
NonlinearParameters nonlinear_parameters(NonlinearConfiguration configuration);

}  // namespace ehss
