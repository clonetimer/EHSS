#include "ehss/nonlinear.hpp"

#include "ehss/signals.hpp"

#include <algorithm>
#include <cmath>

namespace ehss {

FluidProperties fluid_properties(double temperature_c, const NonlinearParameters& p) noexcept {
    if (!p.enable.temperature) {
        return FluidProperties{p.fluid.beta_ref, 1.0};
    }
    const double dT = temperature_c - p.fluid.temperature_ref;
    double mu_ratio = std::exp(-p.fluid.alpha_viscosity * dT);
    mu_ratio = std::min(std::max(mu_ratio, p.fluid.viscosity_ratio_min), p.fluid.viscosity_ratio_max);
    double beta = p.fluid.beta_ref * (1.0 - p.fluid.alpha_bulk * dT);
    beta = std::min(std::max(beta, p.fluid.beta_min), p.fluid.beta_max);
    return FluidProperties{beta, mu_ratio};
}

CylinderCoreResult cylinder_core(const CylinderState& state, const PlantInput& inputs, const NonlinearParameters& p) noexcept {
    const double position = state[0];
    const double velocity = state[1];
    const double p1 = state[2];
    const double p2 = state[3];
    const double spool = inputs[0];
    const double supply_input = inputs[1];
    const double temperature = inputs[2];
    const double load_force = inputs[3];

    const double Pt = p.supply.tank_pressure;
    const double Ps = std::max(supply_input, Pt + 1.0e4);
    const double pv = p.fluid.vapor_pressure;
    const FluidProperties props = fluid_properties(temperature, p);
    const double Cint = p.cylinder.leak_internal_ref / props.viscosity_ratio;
    const double Cext = p.cylinder.leak_external_ref / props.viscosity_ratio;
    const double Bvis = p.cylinder.B_ref * props.viscosity_ratio;

    double q1 = 0.0;
    double q2 = 0.0;
    if (p.enable.square_root_flow) {
        const double Kor = p.valve.Cd * p.valve.gradient * std::sqrt(2.0 / p.fluid.rho);
        if (spool >= 0.0) {
            q1 = Kor * spool * signed_sqrt(Ps - p1);
            q2 = -Kor * spool * signed_sqrt(p2 - Pt);
        } else {
            q1 = Kor * spool * signed_sqrt(p1 - Pt);
            q2 = -Kor * spool * signed_sqrt(Ps - p2);
        }
    } else {
        const double qL = p.valve.Kqx_linear * spool - p.valve.Kc_linear * (p1 - p2);
        q1 = qL;
        q2 = -qL;
    }

    const double cav1 = p.enable.cavitation ? p.fluid.cavitation_recharge * std::sqrt(std::max(pv - p1, 0.0)) : 0.0;
    const double cav2 = p.enable.cavitation ? p.fluid.cavitation_recharge * std::sqrt(std::max(pv - p2, 0.0)) : 0.0;
    const double leak12 = Cint * (p1 - p2);
    double dp1 = props.bulk_modulus / p.cylinder.V1 *
                 (q1 + cav1 - p.cylinder.A * velocity - leak12 - Cext * (p1 - Pt));
    double dp2 = props.bulk_modulus / p.cylinder.V2 *
                 (q2 + cav2 + p.cylinder.A * velocity + leak12 - Cext * (p2 - Pt));
    if (p.enable.cavitation) {
        if (p1 <= pv && dp1 < 0.0) dp1 = 0.0;
        if (p2 <= pv && dp2 < 0.0) dp2 = 0.0;
    }

    double friction = Bvis * velocity;
    if (p.enable.friction) {
        const double ratio = std::abs(velocity) / p.cylinder.v_stribeck;
        const double stribeck = p.cylinder.F_coulomb +
            (p.cylinder.F_static - p.cylinder.F_coulomb) * std::exp(-(ratio * ratio));
        friction += stribeck * std::tanh(velocity / p.cylinder.v_smooth);
    }

    double stop_force = 0.0;
    if (p.enable.stroke_limit) {
        if (position > p.cylinder.x_max) {
            stop_force = p.cylinder.stop_stiffness * (position - p.cylinder.x_max) +
                         p.cylinder.stop_damping * std::max(velocity, 0.0);
        } else if (position < p.cylinder.x_min) {
            stop_force = p.cylinder.stop_stiffness * (position - p.cylinder.x_min) +
                         p.cylinder.stop_damping * std::min(velocity, 0.0);
        }
    }

    const double hydraulic_force = p.cylinder.A * (p1 - p2);
    const double acceleration = (hydraulic_force - friction - stop_force - load_force) / p.cylinder.mass;
    const double cavitation = (p1 <= pv || p2 <= pv || cav1 > 0.0 || cav2 > 0.0) ? 1.0 : 0.0;

    CylinderCoreResult result{};
    result.derivative = CylinderState{velocity, acceleration, dp1, dp2};
    result.diagnostic = CylinderDiagnostic{q1, q2, friction, stop_force, hydraulic_force,
                                           props.bulk_modulus, props.viscosity_ratio, cavitation};
    return result;
}

MotorCoreResult motor_core(const MotorState& state, const PlantInput& inputs, const NonlinearParameters& p) noexcept {
    const double omega = state[1];
    const double pA = state[2];
    const double pB = state[3];
    const double spool = inputs[0];
    const double supply_input = inputs[1];
    const double temperature = inputs[2];
    const double load_torque = inputs[3];

    const double Pt = p.supply.tank_pressure;
    const double Ps = std::max(supply_input, Pt + 1.0e4);
    const double pv = p.fluid.vapor_pressure;
    const FluidProperties props = fluid_properties(temperature, p);
    const double Cint = p.motor.leak_internal_ref / props.viscosity_ratio;
    const double Cext = p.motor.leak_external_ref / props.viscosity_ratio;
    const double Bvis = p.motor.B_ref * props.viscosity_ratio;

    double qA = 0.0;
    double qB = 0.0;
    if (p.enable.square_root_flow) {
        const double Kor = p.valve.Cd * p.valve.gradient * std::sqrt(2.0 / p.fluid.rho);
        if (spool >= 0.0) {
            qA = Kor * spool * signed_sqrt(Ps - pA);
            qB = -Kor * spool * signed_sqrt(pB - Pt);
        } else {
            qA = Kor * spool * signed_sqrt(pA - Pt);
            qB = -Kor * spool * signed_sqrt(Ps - pB);
        }
    } else {
        const double qL = p.valve.Kqx_linear * spool - p.valve.Kc_linear * (pA - pB);
        qA = qL;
        qB = -qL;
    }

    const double cavA = p.enable.cavitation ? p.fluid.cavitation_recharge * std::sqrt(std::max(pv - pA, 0.0)) : 0.0;
    const double cavB = p.enable.cavitation ? p.fluid.cavitation_recharge * std::sqrt(std::max(pv - pB, 0.0)) : 0.0;
    const double leakAB = Cint * (pA - pB);
    double dpA = props.bulk_modulus / p.motor.VA *
                 (qA + cavA - p.motor.Dm * omega - leakAB - Cext * (pA - Pt));
    double dpB = props.bulk_modulus / p.motor.VB *
                 (qB + cavB + p.motor.Dm * omega + leakAB - Cext * (pB - Pt));
    if (p.enable.cavitation) {
        if (pA <= pv && dpA < 0.0) dpA = 0.0;
        if (pB <= pv && dpB < 0.0) dpB = 0.0;
    }

    double friction = Bvis * omega;
    if (p.enable.friction) {
        const double ratio = std::abs(omega) / p.motor.w_stribeck;
        const double stribeck = p.motor.T_coulomb +
            (p.motor.T_static - p.motor.T_coulomb) * std::exp(-(ratio * ratio));
        friction += stribeck * std::tanh(omega / p.motor.w_smooth);
    }

    const double hydraulic_torque = p.motor.Dm * (pA - pB);
    const double angular_acceleration = (hydraulic_torque - friction - load_torque) / p.motor.J;
    const double cavitation = (pA <= pv || pB <= pv || cavA > 0.0 || cavB > 0.0) ? 1.0 : 0.0;

    MotorCoreResult result{};
    result.derivative = MotorState{omega, angular_acceleration, dpA, dpB};
    result.diagnostic = MotorDiagnostic{qA, qB, friction, hydraulic_torque,
                                        props.bulk_modulus, props.viscosity_ratio, cavitation};
    return result;
}

ExternalInput scenario_inputs(double t, const NonlinearParameters& p) noexcept {
    ExternalInput input{};
    input[0] = step_signal(t, p.test.command_time, p.test.command_before, p.test.command_after);
    input[1] = p.enable.supply_variation
        ? step_signal(t, p.test.supply_time, p.supply.pressure_before, p.supply.pressure_after)
        : p.supply.pressure_before;
    input[2] = step_signal(t, p.test.temperature_time, p.temperature.before, p.temperature.after);
    input[3] = p.is_motor()
        ? step_signal(t, p.test.load_time, p.load.torque_before, p.load.torque_after)
        : step_signal(t, p.test.load_time, p.load.force_before, p.load.force_after);
    return input;
}

ControlSignals control_signals(const CombinedState& state, const ExternalInput& input, const NonlinearParameters& p) noexcept {
    ControlSignals signals{};
    signals.command = input[0];
    signals.supply_pressure = input[1];
    signals.temperature_c = input[2];
    signals.external_load = input[3];
    const double gain = p.is_motor() ? p.control.Kp_angle : p.control.Kp_position;
    signals.control_current = gain * (signals.command - state[2]);
    const double dz = p.enable.deadzone ? p.valve.deadzone_current : 0.0;
    if (signals.control_current > dz) {
        signals.deadzone_output_current = signals.control_current - dz;
    } else if (signals.control_current < -dz) {
        signals.deadzone_output_current = signals.control_current + dz;
    } else {
        signals.deadzone_output_current = 0.0;
    }
    const double limit = p.enable.saturation ? p.valve.max_spool : 1.0e6;
    signals.valve_spool = std::min(std::max(state[0], -limit), limit);
    return signals;
}

CombinedDerivative nonlinear_rhs(const CombinedState& state, const ExternalInput& input, const NonlinearParameters& p) noexcept {
    const ControlSignals signals = control_signals(state, input, p);
    CombinedDerivative derivative{};
    derivative[0] = state[1];
    derivative[1] = p.valve.numerator() * signals.deadzone_output_current -
                    2.0 * p.valve.zeta * p.valve.wn * state[1] -
                    p.valve.wn * p.valve.wn * state[0];
    const PlantInput plant_input{signals.valve_spool, signals.supply_pressure,
                                 signals.temperature_c, signals.external_load};
    if (p.is_motor()) {
        const MotorState plant_state{state[2], state[3], state[4], state[5]};
        const MotorCoreResult core = motor_core(plant_state, plant_input, p);
        for (std::size_t i = 0; i < 4; ++i) derivative[i + 2] = core.derivative[i];
    } else {
        const CylinderState plant_state{state[2], state[3], state[4], state[5]};
        const CylinderCoreResult core = cylinder_core(plant_state, plant_input, p);
        for (std::size_t i = 0; i < 4; ++i) derivative[i + 2] = core.derivative[i];
    }
    return derivative;
}

CombinedDerivative nonlinear_scenario_rhs(double t, const CombinedState& state, const NonlinearParameters& p) noexcept {
    return nonlinear_rhs(state, scenario_inputs(t, p), p);
}

CombinedState nonlinear_initial_state(const NonlinearParameters& p) noexcept {
    CombinedState state{};
    state[0] = 0.0;
    state[1] = 0.0;
    const auto& initial = p.is_motor() ? p.motor.initial : p.cylinder.initial;
    for (std::size_t i = 0; i < 4; ++i) state[i + 2] = initial[i];
    return state;
}

}  // namespace ehss
