#include "ehss/thermal_liquid.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace ehss::tl {
namespace {
constexpr double kReferencePressure = 1.0e5;
constexpr double kSpecificHeat = 1900.0;
constexpr double kConductivity = 0.13;
constexpr double kReferenceDensity = 850.0;
constexpr double kVolumetricExpansion = 7.0e-4;
constexpr double kReferenceTemperatureC = 40.0;
constexpr double kReferenceNu = 46e-6;
constexpr double kAlphaViscosity = 0.025;
constexpr double kBetaRef = 7.0e8;
constexpr double kAlphaBulk = 0.0040;
constexpr double kBetaMin = 2.5e8;
constexpr double kBetaMax = 1.2e9;

double clamp01(double x) noexcept { return std::clamp(x, 0.0, 1.0); }

std::size_t lower_index(const std::vector<double>& grid, double value) noexcept {
    if (grid.size() < 2 || value <= grid.front()) return 0;
    if (value >= grid.back()) return grid.size() - 2;
    const auto it = std::upper_bound(grid.begin(), grid.end(), value);
    return static_cast<std::size_t>(std::distance(grid.begin(), it) - 1);
}

double smooth_sign(double x, double scale) noexcept {
    if (!(scale > 0.0)) return x >= 0.0 ? 1.0 : -1.0;
    return std::tanh(x / scale);
}
} // namespace

FluidTable::FluidTable() {
    for (int c = 20; c <= 90; c += 10) temperatures_.push_back(static_cast<double>(c) + 273.15);
    pressures_ = {0.01e6, 0.05e6, 0.10e6, 5.0e6, 10.0e6, 15.0e6, 20.0e6};
    const std::size_t n = temperatures_.size() * pressures_.size();
    density_.resize(n);
    viscosity_.resize(n);
    internal_energy_.resize(n);
    conductivity_.assign(n, kConductivity);
    for (std::size_t i = 0; i < temperatures_.size(); ++i) {
        const double tc = temperatures_[i] - 273.15;
        const double rho_t = kReferenceDensity * (1.0 - kVolumetricExpansion * (tc - kReferenceTemperatureC));
        const double beta_t = std::clamp(kBetaRef * (1.0 - kAlphaBulk * (tc - kReferenceTemperatureC)), kBetaMin, kBetaMax);
        const double nu_t = kReferenceNu * std::exp(-kAlphaViscosity * (tc - kReferenceTemperatureC));
        for (std::size_t j = 0; j < pressures_.size(); ++j) {
            const double dp = pressures_[j] - kReferencePressure;
            const std::size_t k = i * pressures_.size() + j;
            density_[k] = rho_t * (1.0 + dp / beta_t);
            viscosity_[k] = nu_t * (1.0 + 0.015 * std::max(dp, 0.0) / 1.0e7);
            internal_energy_[k] = kSpecificHeat * (temperatures_[i] - 273.15) + dp / density_[k];
        }
    }
}

double FluidTable::interpolate(const std::vector<double>& table, double temperature_k, double pressure_pa) const noexcept {
    const std::size_t i = lower_index(temperatures_, temperature_k);
    const std::size_t j = lower_index(pressures_, pressure_pa);
    const double t0 = temperatures_[i];
    const double t1 = temperatures_[i + 1];
    const double p0 = pressures_[j];
    const double p1 = pressures_[j + 1];
    const double a = clamp01((temperature_k - t0) / (t1 - t0));
    const double b = clamp01((pressure_pa - p0) / (p1 - p0));
    const std::size_t n_p = pressures_.size();
    const double f00 = table[i * n_p + j];
    const double f10 = table[(i + 1) * n_p + j];
    const double f01 = table[i * n_p + (j + 1)];
    const double f11 = table[(i + 1) * n_p + (j + 1)];
    return (1.0 - a) * ((1.0 - b) * f00 + b * f01) + a * ((1.0 - b) * f10 + b * f11);
}

FluidSample FluidTable::sample(double temperature_k, double pressure_pa,
                               double entrained_air_fraction_ref,
                               double air_reference_pressure_pa) const noexcept {
    const double t = std::clamp(temperature_k, temperatures_.front(), temperatures_.back());
    const double p = std::clamp(pressure_pa, pressures_.front(), pressures_.back());
    FluidSample out{};
    const double liquid_density = interpolate(density_, t, p);
    const double reference_air = std::clamp(entrained_air_fraction_ref, 0.0, 0.20);
    const double local_air = std::clamp(reference_air *
        std::max(air_reference_pressure_pa, 1.0) / std::max(p, 1.0), 0.0, 0.50);
    out.entrained_air_fraction = local_air;
    out.density = liquid_density * (1.0 - local_air);
    out.kinematic_viscosity = interpolate(viscosity_, t, p);
    out.dynamic_viscosity = out.density * out.kinematic_viscosity;
    out.specific_internal_energy = interpolate(internal_energy_, t, p);
    out.thermal_conductivity = interpolate(conductivity_, t, p);
    out.specific_heat = kSpecificHeat;
    const double tc = t - 273.15;
    out.liquid_bulk_modulus = std::clamp(kBetaRef * (1.0 - kAlphaBulk * (tc - kReferenceTemperatureC)), kBetaMin, kBetaMax);
    if (local_air > 0.0) {
        const double gas_bulk = std::max(p, 1.0e4);
        out.bulk_modulus = 1.0 / ((1.0 - local_air) / out.liquid_bulk_modulus + local_air / gas_bulk);
    } else {
        out.bulk_modulus = out.liquid_bulk_modulus;
    }
    return out;
}


PumpStationSample PumpStation::sample(double target_pressure_pa, double outlet_pressure_pa,
                                      double tank_pressure_pa, double shaft_speed_rad_s,
                                      double swashplate, double volumetric_efficiency_multiplier,
                                      double mechanical_efficiency_multiplier,
                                      double leakage_multiplier, double speed_reference_multiplier,
                                      double regulator_gain_multiplier, double regulator_bias) const noexcept {
    PumpStationSample out{};
    if (!p_.enabled) return out;
    const double speed_reference = std::max(p_.nominal_speed_rad_s * speed_reference_multiplier, 0.0);
    const double displacement_per_rad = p_.displacement_m3_per_rev / (2.0 * ehss::kPi);
    const double eta_v = std::clamp(p_.volumetric_efficiency * volumetric_efficiency_multiplier, 0.05, 1.0);
    const double eta_m = std::clamp(p_.mechanical_efficiency * mechanical_efficiency_multiplier, 0.05, 1.0);
    const double alpha = std::clamp(swashplate, p_.swashplate_min, p_.swashplate_max);
    const double pressure_error = target_pressure_pa - outlet_pressure_pa;
    out.swashplate_command = std::clamp(
        p_.pressure_feedforward + p_.pressure_regulator_bias + regulator_bias +
        p_.pressure_controller_per_pa * regulator_gain_multiplier * pressure_error,
        p_.swashplate_min, p_.swashplate_max);
    out.geometric_flow_m3_s = displacement_per_rad * std::max(shaft_speed_rad_s, 0.0) * alpha;
    out.leakage_flow_m3_s = p_.internal_leakage_m3_s_pa * std::max(leakage_multiplier, 0.0) *
        std::max(outlet_pressure_pa - tank_pressure_pa, 0.0);
    out.delivered_flow_m3_s = eta_v * out.geometric_flow_m3_s - out.leakage_flow_m3_s;
    const double dp = std::max(outlet_pressure_pa - tank_pressure_pa, 0.0);
    out.hydraulic_torque_n_m = displacement_per_rad * alpha * dp / eta_m;
    out.motor_torque_n_m = std::clamp(
        p_.speed_controller_n_m_per_rad_s * (speed_reference - shaft_speed_rad_s),
        -p_.motor_torque_limit_n_m, p_.motor_torque_limit_n_m);
    out.hydraulic_power_w = dp * out.delivered_flow_m3_s;
    out.shaft_power_w = out.hydraulic_torque_n_m * shaft_speed_rad_s;
    out.overall_efficiency = std::abs(out.shaft_power_w) > 1e-9 ?
        std::clamp(out.hydraulic_power_w / out.shaft_power_w, -1.0, 1.0) : 0.0;
    return out;
}

double PumpStation::shaft_acceleration(double shaft_speed_rad_s, const PumpStationSample& sample) const noexcept {
    if (!p_.enabled) return 0.0;
    return (sample.motor_torque_n_m - sample.hydraulic_torque_n_m -
            p_.shaft_viscous_n_m_s * shaft_speed_rad_s) /
        std::max(p_.shaft_inertia_kg_m2, 1e-9);
}

double PumpStation::swashplate_derivative(double swashplate, double command) const noexcept {
    if (!p_.enabled) return 0.0;
    return (std::clamp(command, p_.swashplate_min, p_.swashplate_max) - swashplate) /
        std::max(p_.swashplate_time_constant_s, 1e-6);
}

double PipeParameters::area() const noexcept { return ehss::kPi * diameter_m * diameter_m / 4.0; }
double PipeParameters::volume() const noexcept { return area() * length_m; }

double Pipe::pressure_loss(double flow_m3_s, const FluidSample& fluid) const noexcept {
    const double area = p_.area();
    const double speed = flow_m3_s / area;
    const double reynolds = fluid.density * std::abs(speed) * p_.diameter_m / std::max(fluid.dynamic_viscosity, 1e-12);
    double friction = 0.0;
    if (reynolds > 1e-12) {
        if (reynolds < 2300.0) {
            friction = 64.0 / reynolds;
        } else {
            const double term = std::pow(p_.roughness_m / (3.7 * p_.diameter_m), 1.11) + 6.9 / reynolds;
            friction = 1.0 / std::pow(-1.8 * std::log10(term), 2.0);
        }
    }
    const double coefficient = friction * p_.length_m / p_.diameter_m + p_.minor_loss_coefficient;
    return coefficient * 0.5 * fluid.density * speed * std::abs(speed);
}

double Pipe::inertance(const FluidSample& fluid) const noexcept {
    return fluid.density * p_.length_m / p_.area();
}

double Pipe::temperature_derivative(double flow_m3_s, double fluid_temperature_k,
                                    double upstream_temperature_k, const FluidSample& fluid) const noexcept {
    const double residence = std::abs(flow_m3_s) / std::max(p_.volume(), 1e-12);
    const double wall = p_.wall_heat_transfer_w_per_k /
        std::max(fluid.density * p_.volume() * fluid.specific_heat, 1e-12);
    return residence * (upstream_temperature_k - fluid_temperature_k) +
           wall * (p_.wall_temperature_k - fluid_temperature_k);
}



double HydraulicFilter::pressure_loss(double flow_m3_s, double clogging_multiplier) const noexcept {
    if (!p_.enabled || !(p_.nominal_flow_m3_s > 0.0)) return 0.0;
    const double ratio = std::abs(flow_m3_s) / p_.nominal_flow_m3_s;
    const double qfrac = std::clamp(p_.quadratic_fraction, 0.0, 1.0);
    double drop = p_.clean_pressure_drop_pa * std::max(clogging_multiplier, 0.05) *
                  ((1.0 - qfrac) * ratio + qfrac * ratio * ratio);
    if (p_.bypass_conductance_m3_s_pa > 0.0 && drop > p_.bypass_cracking_pressure_pa) {
        drop = p_.bypass_cracking_pressure_pa +
            (drop - p_.bypass_cracking_pressure_pa) /
            (1.0 + p_.bypass_conductance_m3_s_pa * 1.0e8);
    }
    return std::copysign(drop, flow_m3_s);
}

double HydraulicFilter::bypass_flow(double pressure_drop_pa) const noexcept {
    if (!p_.enabled || !(p_.bypass_conductance_m3_s_pa > 0.0)) return 0.0;
    const double excess = std::max(std::abs(pressure_drop_pa) - p_.bypass_cracking_pressure_pa, 0.0);
    return std::copysign(p_.bypass_conductance_m3_s_pa * excess, pressure_drop_pa);
}

double GasAccumulator::gas_pressure(double fluid_volume_m3, double precharge_multiplier) const noexcept {
    if (!p_.enabled) return 0.0;
    const double fluid = std::clamp(fluid_volume_m3, 0.0, p_.maximum_fluid_volume_m3);
    const double gas_volume = std::max(p_.gas_volume_m3 - fluid, p_.gas_volume_m3 * 1.0e-3);
    const double precharge = std::max(p_.precharge_pressure_pa * precharge_multiplier, 1.0e4);
    return precharge * std::pow(p_.gas_volume_m3 / gas_volume, p_.polytropic_exponent);
}

double GasAccumulator::flow(double node_pressure_pa, double fluid_volume_m3,
                            double precharge_multiplier, double capacity_multiplier) const noexcept {
    if (!p_.enabled) return 0.0;
    const double capacity = std::clamp(capacity_multiplier, 0.0, 1.0);
    const double pressure_error = node_pressure_pa - gas_pressure(fluid_volume_m3, precharge_multiplier);
    double q = pressure_error / std::max(p_.port_resistance_pa_s_m3, 1.0);
    q = std::clamp(q, -p_.maximum_flow_m3_s * capacity, p_.maximum_flow_m3_s * capacity);
    // Smoothly approach the empty/full unilateral constraints.  The hard clamp used in
    // V0.3 can force an implicit solver to take microscopic steps when the accumulator
    // empties during a supply-pressure fault.  This boundary layer is an explicit
    // lumped compliance/port regularisation, not a silent state clamp.
    const double effective_max = p_.maximum_fluid_volume_m3 * capacity;
    const double boundary = std::max(0.01 * p_.maximum_fluid_volume_m3, 1.0e-8);
    const double discharge_availability = std::clamp(fluid_volume_m3 / boundary, 0.0, 1.0);
    const double charge_availability = std::clamp((effective_max - fluid_volume_m3) / boundary, 0.0, 1.0);
    if (q < 0.0) q *= discharge_availability;
    else q *= charge_availability;
    return q;
}

double GasAccumulator::gas_energy(double fluid_volume_m3, double precharge_multiplier) const noexcept {
    if (!p_.enabled) return 0.0;
    const double fluid = std::clamp(fluid_volume_m3, 0.0, p_.maximum_fluid_volume_m3);
    const double gas_volume = std::max(p_.gas_volume_m3 - fluid, p_.gas_volume_m3 * 1.0e-3);
    const double pressure = gas_pressure(fluid, precharge_multiplier);
    const double gamma_minus_one = std::max(p_.polytropic_exponent - 1.0, 1.0e-6);
    return pressure * gas_volume / gamma_minus_one;
}

double signed_sqrt_pressure(double pressure_difference_pa, double smoothing_pressure_pa) noexcept {
    const double magnitude = std::sqrt(std::abs(pressure_difference_pa));
    return smooth_sign(pressure_difference_pa, smoothing_pressure_pa) * magnitude;
}

double orifice_flow(double area_m2, double pressure_difference_pa, double density_kg_m3,
                    double discharge_coefficient, double smoothing_pressure_pa) noexcept {
    if (!(area_m2 > 0.0) || !(density_kg_m3 > 0.0)) return 0.0;
    return discharge_coefficient * area_m2 * std::sqrt(2.0 / density_kg_m3) *
           signed_sqrt_pressure(pressure_difference_pa, smoothing_pressure_pa);
}

ValveEdgeAreas DirectionalValve::edge_areas(double spool_m, double asymmetry_multiplier) const noexcept {
    const double positive = std::clamp(spool_m, 0.0, p_.max_spool_m);
    const double negative = std::clamp(-spool_m, 0.0, p_.max_spool_m);
    const double asym = std::clamp(asymmetry_multiplier, 0.25, 4.0);
    auto area = [this](double opening, double overlap, double gradient) {
        return p_.leakage_area_m2 + gradient * std::max(opening - overlap, 0.0);
    };
    ValveEdgeAreas a{};
    a.pa = area(positive, p_.overlap_pa_m, p_.area_gradient_pa_m * asym);
    a.bt = area(positive, p_.overlap_bt_m, p_.area_gradient_bt_m / asym);
    a.pb = area(negative, p_.overlap_pb_m, p_.area_gradient_pb_m / asym);
    a.at = area(negative, p_.overlap_at_m, p_.area_gradient_at_m * asym);
    return a;
}

ValveFlows DirectionalValve::flows(double spool_m, double p_port, double t_port, double a_port, double b_port,
                                    double density_kg_m3, double asymmetry_multiplier) const noexcept {
    const ValveEdgeAreas a = edge_areas(spool_m, asymmetry_multiplier);
    ValveFlows f{};
    f.p_to_a = orifice_flow(a.pa, p_port - a_port, density_kg_m3,
                            p_.discharge_coefficient_pa, p_.smoothing_pressure_pa);
    f.b_to_t = orifice_flow(a.bt, b_port - t_port, density_kg_m3,
                            p_.discharge_coefficient_bt, p_.smoothing_pressure_pa);
    f.p_to_b = orifice_flow(a.pb, p_port - b_port, density_kg_m3,
                            p_.discharge_coefficient_pb, p_.smoothing_pressure_pa);
    f.a_to_t = orifice_flow(a.at, a_port - t_port, density_kg_m3,
                            p_.discharge_coefficient_at, p_.smoothing_pressure_pa);
    f.p_total = f.p_to_a + f.p_to_b;
    f.a_line = f.p_to_a - f.a_to_t;
    f.b_line = f.p_to_b - f.b_to_t;
    f.t_total = f.a_to_t + f.b_to_t;
    return f;
}

double DirectionalValve::flow_force(double spool_m, double p_port, double t_port,
                                    double a_port, double b_port,
                                    double asymmetry_multiplier) const noexcept {
    const ValveEdgeAreas a = edge_areas(spool_m, asymmetry_multiplier);
    const double load = a.pa * std::abs(p_port - a_port) + a.bt * std::abs(b_port - t_port) +
                        a.pb * std::abs(p_port - b_port) + a.at * std::abs(a_port - t_port);
    const double direction = std::tanh(spool_m / 1.0e-6);
    return p_.flow_force_coefficient * std::cos(p_.jet_angle_rad) * load * direction;
}

ServoValveActuatorSample ServoValveActuator::sample(
    double current_command_a, double coil_current_a, double coil_temperature_k,
    double spool_m, double spool_rate_m_s, double flow_force_n, double max_spool_m,
    double resistance_multiplier, double hysteresis_multiplier, double spring_multiplier,
    double friction_multiplier) const noexcept {
    ServoValveActuatorSample out{};
    const double temperature_delta = coil_temperature_k - p_.coil_ambient_temperature_k;
    out.coil_resistance_ohm = std::max(0.1, p_.coil_resistance_ref_ohm *
        std::max(resistance_multiplier, 0.1) *
        (1.0 + p_.coil_temperature_coefficient_per_k * temperature_delta));
    out.drive_voltage_v = std::clamp(
        p_.current_controller_v_per_a * (current_command_a - coil_current_a),
        -p_.drive_voltage_limit_v, p_.drive_voltage_limit_v);
    out.current_derivative_a_s = (out.drive_voltage_v - out.coil_resistance_ohm * coil_current_a -
        p_.back_emf_v_s_m * spool_rate_m_s) / std::max(p_.coil_inductance_h, 1e-9);
    out.temperature_derivative_k_s = (coil_current_a * coil_current_a * out.coil_resistance_ohm -
        p_.coil_heat_transfer_w_k * temperature_delta) /
        std::max(p_.coil_thermal_capacity_j_k, 1e-9);
    const double hysteresis = p_.magnetic_hysteresis_current_a * std::max(hysteresis_multiplier, 0.0) *
        std::tanh(spool_rate_m_s / std::max(p_.friction_smoothing_velocity_m_s, 1e-9));
    out.magnetic_force_n = p_.force_constant_n_a * (coil_current_a - hysteresis);
    const double stribeck = p_.coulomb_force_n +
        (p_.breakaway_force_n - p_.coulomb_force_n) *
        std::exp(-std::pow(std::abs(spool_rate_m_s) / std::max(p_.stribeck_velocity_m_s, 1e-9), 2.0));
    out.friction_force_n = std::max(friction_multiplier, 0.0) *
        (p_.viscous_n_s_m * spool_rate_m_s +
         stribeck * std::tanh(spool_rate_m_s / std::max(p_.friction_smoothing_velocity_m_s, 1e-9)));
    if (spool_m > max_spool_m) {
        out.hard_stop_force_n = p_.hard_stop_stiffness_n_m * (spool_m - max_spool_m) +
            p_.hard_stop_damping_n_s_m * std::max(spool_rate_m_s, 0.0);
    } else if (spool_m < -max_spool_m) {
        out.hard_stop_force_n = p_.hard_stop_stiffness_n_m * (spool_m + max_spool_m) +
            p_.hard_stop_damping_n_s_m * std::min(spool_rate_m_s, 0.0);
    }
    out.spool_acceleration_m_s2 = (out.magnetic_force_n -
        p_.centering_spring_n_m * std::max(spring_multiplier, 0.0) * spool_m -
        out.friction_force_n - flow_force_n - out.hard_stop_force_n) /
        std::max(p_.spool_mass_kg, 1e-9);
    return out;
}

double CheckValve::flow(double upstream_pressure_pa, double downstream_pressure_pa, double density_kg_m3) const noexcept {
    const double dp = upstream_pressure_pa - downstream_pressure_pa;
    double area = p_.leakage_area_m2;
    if (dp > p_.cracking_pressure_pa) {
        const double fraction = clamp01((dp - p_.cracking_pressure_pa) /
                                        std::max(p_.full_open_pressure_pa - p_.cracking_pressure_pa, 1.0));
        area += fraction * p_.maximum_area_m2;
    }
    return orifice_flow(area, dp, density_kg_m3, p_.discharge_coefficient, 1.0e3);
}

double ReliefValve::flow(double upstream_pressure_pa, double tank_pressure_pa, double density_kg_m3) const noexcept {
    const double gauge = upstream_pressure_pa - tank_pressure_pa;
    double area = p_.leakage_area_m2;
    if (gauge > p_.cracking_pressure_pa) {
        const double fraction = clamp01((gauge - p_.cracking_pressure_pa) /
                                        std::max(p_.regulation_range_pa, 1.0));
        area += fraction * p_.maximum_area_m2;
    }
    return orifice_flow(area, upstream_pressure_pa - tank_pressure_pa, density_kg_m3,
                        p_.discharge_coefficient, 2.0e3);
}

double DoubleActingActuator::volume_a(double centered_position_m) const noexcept {
    const double from_a = std::clamp(centered_position_m + p_.position_offset_from_a_m, 0.0, p_.stroke_m);
    return std::max(p_.dead_volume_a_m3 + p_.area_a_m2 * from_a, 1e-8);
}

double DoubleActingActuator::volume_b(double centered_position_m) const noexcept {
    const double from_a = std::clamp(centered_position_m + p_.position_offset_from_a_m, 0.0, p_.stroke_m);
    return std::max(p_.dead_volume_b_m3 + p_.area_b_m2 * (p_.stroke_m - from_a), 1e-8);
}

double DoubleActingActuator::friction_force(double velocity_m_s, double viscosity_ratio) const noexcept {
    const double stribeck = p_.coulomb_force_n +
        (p_.breakaway_force_n - p_.coulomb_force_n) *
        std::exp(-std::pow(std::abs(velocity_m_s) / std::max(p_.breakaway_velocity_m_s, 1e-9), 2.0));
    return p_.viscous_n_s_m * viscosity_ratio * velocity_m_s +
           stribeck * std::tanh(velocity_m_s / std::max(p_.smoothing_velocity_m_s, 1e-9));
}

double DoubleActingActuator::hard_stop_force(double centered_position_m, double velocity_m_s) const noexcept {
    const double x_min = -p_.position_offset_from_a_m;
    const double x_max = p_.stroke_m - p_.position_offset_from_a_m;
    if (centered_position_m > x_max) {
        return p_.hard_stop_stiffness_n_m * (centered_position_m - x_max) +
               p_.hard_stop_damping_n_s_m * std::max(velocity_m_s, 0.0);
    }
    if (centered_position_m < x_min) {
        return p_.hard_stop_stiffness_n_m * (centered_position_m - x_min) +
               p_.hard_stop_damping_n_s_m * std::min(velocity_m_s, 0.0);
    }
    return 0.0;
}

} // namespace ehss::tl
