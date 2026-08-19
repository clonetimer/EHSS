#pragma once

#include <array>
#include <cstddef>
#include <vector>

#include "ehss/parameters.hpp"

namespace ehss::tl {

struct FluidSample {
    double density{};
    double kinematic_viscosity{};
    double dynamic_viscosity{};
    double specific_internal_energy{};
    double thermal_conductivity{};
    double specific_heat{};
    double bulk_modulus{};
    double liquid_bulk_modulus{};
    double entrained_air_fraction{};
};

class FluidTable {
public:
    FluidTable();
    FluidSample sample(double temperature_k, double pressure_pa,
                       double entrained_air_fraction_ref = 0.0,
                       double air_reference_pressure_pa = 1.0e5) const noexcept;
    std::size_t temperature_count() const noexcept { return temperatures_.size(); }
    std::size_t pressure_count() const noexcept { return pressures_.size(); }
    const std::vector<double>& temperatures() const noexcept { return temperatures_; }
    const std::vector<double>& pressures() const noexcept { return pressures_; }
private:
    std::vector<double> temperatures_, pressures_, density_, viscosity_, internal_energy_, conductivity_;
    double interpolate(const std::vector<double>& table, double temperature_k, double pressure_pa) const noexcept;
};

struct Reservoir { double pressure_pa{1.0e5}; double temperature_k{313.15}; };
struct PressureSource {
    double differential_pressure_pa{12.0e6};
    double outlet_pressure(const Reservoir& reservoir) const noexcept { return reservoir.pressure_pa + differential_pressure_pa; }
};

struct PumpStationParameters {
    bool enabled{false};
    double displacement_m3_per_rev{18.0e-6};
    double nominal_speed_rad_s{2.0 * ehss::kPi * 25.0};
    double shaft_inertia_kg_m2{0.035};
    double shaft_viscous_n_m_s{0.018};
    double motor_torque_limit_n_m{120.0};
    double speed_controller_n_m_per_rad_s{0.80};
    double volumetric_efficiency{0.93};
    double mechanical_efficiency{0.90};
    double internal_leakage_m3_s_pa{2.5e-12};
    double outlet_volume_m3{1.5e-4};
    double swashplate_time_constant_s{0.035};
    double swashplate_min{0.0};
    double swashplate_max{1.0};
    double pressure_controller_per_pa{1.2e-7};
    double pressure_feedforward{0.20};
    double pressure_regulator_bias{0.0};
};

struct PumpStationSample {
    double delivered_flow_m3_s{};
    double geometric_flow_m3_s{};
    double leakage_flow_m3_s{};
    double hydraulic_torque_n_m{};
    double motor_torque_n_m{};
    double swashplate_command{};
    double hydraulic_power_w{};
    double shaft_power_w{};
    double overall_efficiency{};
};

class PumpStation {
public:
    explicit PumpStation(PumpStationParameters parameters = {}): p_(parameters) {}
    PumpStationSample sample(double target_pressure_pa, double outlet_pressure_pa,
                             double tank_pressure_pa, double shaft_speed_rad_s,
                             double swashplate, double volumetric_efficiency_multiplier = 1.0,
                             double mechanical_efficiency_multiplier = 1.0,
                             double leakage_multiplier = 1.0,
                             double speed_reference_multiplier = 1.0,
                             double regulator_gain_multiplier = 1.0,
                             double regulator_bias = 0.0) const noexcept;
    double shaft_acceleration(double shaft_speed_rad_s, const PumpStationSample& sample) const noexcept;
    double swashplate_derivative(double swashplate, double command) const noexcept;
    const PumpStationParameters& parameters() const noexcept { return p_; }
private:
    PumpStationParameters p_;
};

struct PipeParameters {
    double length_m{1.0}; double diameter_m{12e-3}; double roughness_m{15e-6};
    double wall_temperature_k{313.15}; double wall_heat_transfer_w_per_k{8.0}; double minor_loss_coefficient{0.5};
    double area() const noexcept; double volume() const noexcept;
};
class Pipe {
public:
    explicit Pipe(PipeParameters parameters = {}): p_(parameters) {}
    const PipeParameters& parameters() const noexcept { return p_; }
    double pressure_loss(double flow_m3_s, const FluidSample& fluid) const noexcept;
    double inertance(const FluidSample& fluid) const noexcept;
    double temperature_derivative(double flow_m3_s, double fluid_temperature_k,
                                  double upstream_temperature_k, const FluidSample& fluid) const noexcept;
private: PipeParameters p_;
};

struct FilterParameters {
    bool enabled{false};
    double nominal_flow_m3_s{1.0e-4};
    double clean_pressure_drop_pa{2.0e4};
    double quadratic_fraction{0.70};
    double bypass_cracking_pressure_pa{2.0e6};
    double bypass_conductance_m3_s_pa{0.0};
};
class HydraulicFilter {
public:
    explicit HydraulicFilter(FilterParameters parameters = {}): p_(parameters) {}
    double pressure_loss(double flow_m3_s, double clogging_multiplier = 1.0) const noexcept;
    double bypass_flow(double pressure_drop_pa) const noexcept;
private: FilterParameters p_;
};

struct AccumulatorParameters {
    bool enabled{false};
    double gas_volume_m3{2.5e-4};
    double maximum_fluid_volume_m3{2.0e-4};
    double precharge_pressure_pa{6.0e6};
    double polytropic_exponent{1.4};
    double port_resistance_pa_s_m3{2.0e9};
    double maximum_flow_m3_s{2.5e-4};
};
class GasAccumulator {
public:
    explicit GasAccumulator(AccumulatorParameters parameters = {}): p_(parameters) {}
    double gas_pressure(double fluid_volume_m3, double precharge_multiplier = 1.0) const noexcept;
    double flow(double node_pressure_pa, double fluid_volume_m3,
                double precharge_multiplier = 1.0, double capacity_multiplier = 1.0) const noexcept;
    double gas_energy(double fluid_volume_m3, double precharge_multiplier = 1.0) const noexcept;
private: AccumulatorParameters p_;
};

struct DirectionalValveParameters {
    double discharge_coefficient{0.67};
    double discharge_coefficient_pa{0.67};
    double discharge_coefficient_pb{0.67};
    double discharge_coefficient_at{0.67};
    double discharge_coefficient_bt{0.67};
    double area_gradient_m{0.020};
    double area_gradient_pa_m{0.020};
    double area_gradient_pb_m{0.020};
    double area_gradient_at_m{0.020};
    double area_gradient_bt_m{0.020};
    double overlap_pa_m{0.0};
    double overlap_pb_m{0.0};
    double overlap_at_m{0.0};
    double overlap_bt_m{0.0};
    double max_spool_m{4.0e-4};
    double leakage_area_m2{1.0e-10};
    double smoothing_pressure_pa{2.0e3};
    double flow_force_coefficient{0.34};
    double jet_angle_rad{1.0471975511965976};
};

struct ValveEdgeAreas {
    double pa{}, pb{}, at{}, bt{};
};
struct ValveFlows {
    double p_to_a{}, p_to_b{}, a_to_t{}, b_to_t{}, p_total{}, a_line{}, b_line{}, t_total{};
};
class DirectionalValve {
public:
    explicit DirectionalValve(DirectionalValveParameters parameters = {}): p_(parameters) {}
    ValveEdgeAreas edge_areas(double spool_m, double asymmetry_multiplier = 1.0) const noexcept;
    ValveFlows flows(double spool_m, double p_port, double t_port, double a_port, double b_port,
                     double density_kg_m3, double asymmetry_multiplier = 1.0) const noexcept;
    double flow_force(double spool_m, double p_port, double t_port, double a_port, double b_port,
                      double asymmetry_multiplier = 1.0) const noexcept;
private: DirectionalValveParameters p_;
};

struct ServoValveActuatorParameters {
    bool detailed_dynamics_enabled{false};
    double coil_resistance_ref_ohm{18.0};
    double coil_inductance_h{0.045};
    double coil_temperature_coefficient_per_k{0.00393};
    double coil_ambient_temperature_k{313.15};
    double coil_thermal_capacity_j_k{35.0};
    double coil_heat_transfer_w_k{1.8};
    double current_controller_v_per_a{120.0};
    double drive_voltage_limit_v{48.0};
    double force_constant_n_a{42.0};
    double back_emf_v_s_m{18.0};
    double spool_mass_kg{0.018};
    double centering_spring_n_m{2.5e4};
    double viscous_n_s_m{45.0};
    double coulomb_force_n{1.2};
    double breakaway_force_n{2.0};
    double stribeck_velocity_m_s{0.010};
    double friction_smoothing_velocity_m_s{2.0e-4};
    double magnetic_hysteresis_current_a{0.006};
    double hard_stop_stiffness_n_m{3.0e6};
    double hard_stop_damping_n_s_m{900.0};
};

struct ServoValveActuatorSample {
    double drive_voltage_v{};
    double coil_resistance_ohm{};
    double magnetic_force_n{};
    double friction_force_n{};
    double hard_stop_force_n{};
    double current_derivative_a_s{};
    double temperature_derivative_k_s{};
    double spool_acceleration_m_s2{};
};

class ServoValveActuator {
public:
    explicit ServoValveActuator(ServoValveActuatorParameters parameters = {}): p_(parameters) {}
    ServoValveActuatorSample sample(double current_command_a, double coil_current_a,
                                    double coil_temperature_k, double spool_m,
                                    double spool_rate_m_s, double flow_force_n,
                                    double max_spool_m, double resistance_multiplier = 1.0,
                                    double hysteresis_multiplier = 1.0,
                                    double spring_multiplier = 1.0,
                                    double friction_multiplier = 1.0) const noexcept;
    const ServoValveActuatorParameters& parameters() const noexcept { return p_; }
private:
    ServoValveActuatorParameters p_;
};

struct CheckValveParameters {
    double cracking_pressure_pa{2.0e4}; double full_open_pressure_pa{1.0e5};
    double maximum_area_m2{1.0e-5}; double leakage_area_m2{1.0e-10}; double discharge_coefficient{0.67};
};
class CheckValve {
public:
    explicit CheckValve(CheckValveParameters parameters = {}): p_(parameters) {}
    double flow(double upstream_pressure_pa, double downstream_pressure_pa, double density_kg_m3) const noexcept;
private: CheckValveParameters p_;
};

struct ReliefValveParameters {
    double cracking_pressure_pa{13.0e6}; double regulation_range_pa{5.0e5};
    double maximum_area_m2{2.5e-5}; double leakage_area_m2{1.0e-10}; double discharge_coefficient{0.67};
};
class ReliefValve {
public:
    explicit ReliefValve(ReliefValveParameters parameters = {}): p_(parameters) {}
    double flow(double upstream_pressure_pa, double tank_pressure_pa, double density_kg_m3) const noexcept;
private: ReliefValveParameters p_;
};

struct ActuatorParameters {
    double area_a_m2{3.0e-3}; double area_b_m2{3.0e-3}; double stroke_m{0.08};
    double position_offset_from_a_m{0.04}; double dead_volume_a_m3{1.08e-3}; double dead_volume_b_m3{1.08e-3};
    double mass_kg{500.0}; double leakage_m3_per_s_pa{1.0e-12};
    double external_leakage_a_m3_per_s_pa{0.0}; double external_leakage_b_m3_per_s_pa{0.0};
    double coulomb_force_n{2.2e3}; double breakaway_force_n{3.5e3}; double breakaway_velocity_m_s{0.020};
    double viscous_n_s_m{2.5e3}; double smoothing_velocity_m_s{2.0e-4};
    double hard_stop_stiffness_n_m{2.0e8}; double hard_stop_damping_n_s_m{2.0e5};
    double heat_transfer_w_per_k{2.0};
};
class DoubleActingActuator {
public:
    explicit DoubleActingActuator(ActuatorParameters parameters = {}): p_(parameters) {}
    double volume_a(double centered_position_m) const noexcept;
    double volume_b(double centered_position_m) const noexcept;
    double friction_force(double velocity_m_s, double viscosity_ratio) const noexcept;
    double hard_stop_force(double centered_position_m, double velocity_m_s) const noexcept;
    const ActuatorParameters& parameters() const noexcept { return p_; }
private: ActuatorParameters p_;
};

double signed_sqrt_pressure(double pressure_difference_pa, double smoothing_pressure_pa = 0.0) noexcept;
double orifice_flow(double area_m2, double pressure_difference_pa, double density_kg_m3,
                    double discharge_coefficient, double smoothing_pressure_pa = 0.0) noexcept;

} // namespace ehss::tl
