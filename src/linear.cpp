#include "ehss/linear.hpp"

#include "ehss/signals.hpp"

#include <array>

namespace ehss {
namespace {
void set_servo_rows(LinearStateSpace& model, double wn, double zeta) {
    model.a(1, 0) = -(wn * wn);
    model.a(1, 1) = -2.0 * zeta * wn;
}
}  // namespace

LinearStateSpace linear_state_space(LinearModel requested, const LinearParameters& p) {
    LinearStateSpace model{};
    model.name = to_string(requested);

    switch (requested) {
        case LinearModel::ValveCylinderAsymmetric: {
            model.state_count = 6;
            model.input_count = 2;
            model.stop_time = 1.5;
            model.output_is_angle = false;
            model.a(0, 1) = 1.0;
            set_servo_rows(model, p.valve.wn, p.valve.zeta);
            model.a(1, 5) = -p.valve.numerator() * p.control.kA * p.control.kd_x;
            model.b(1, 0) = p.valve.numerator() * p.control.kA;
            const auto& a = p.asymmetric;
            model.a(2, 0) = p.beta_e / a.V1 * a.Kqx1;
            model.a(2, 2) = -p.beta_e / a.V1 * a.Kqp1;
            model.a(2, 4) = -p.beta_e / a.V1 * a.A1;
            model.a(3, 0) = -p.beta_e / a.V2 * a.Kqx2;
            model.a(3, 3) = -p.beta_e / a.V2 * a.Kqp2;
            model.a(3, 4) = p.beta_e / a.V2 * a.A2;
            model.a(4, 2) = a.A1 / a.mass;
            model.a(4, 3) = -a.A2 / a.mass;
            model.a(4, 4) = -a.B / a.mass;
            model.b(4, 1) = -1.0 / a.mass;
            model.a(5, 4) = 1.0;
            break;
        }
        case LinearModel::ValveCylinderSymmetric:
        case LinearModel::PumpCylinder: {
            const bool valve_controlled = requested == LinearModel::ValveCylinderSymmetric;
            const auto& servo = valve_controlled
                ? static_cast<const SecondOrderServoParameters&>(p.valve)
                : static_cast<const SecondOrderServoParameters&>(p.pump);
            const double amp = valve_controlled ? p.control.kA : p.control.kpA;
            const double flow_gain = valve_controlled ? p.valve.Kqx : p.pump.Kflow();
            const double leakage = valve_controlled ? p.cylinder.Kce() : p.pump_cylinder_Kce();
            model.state_count = 5;
            model.input_count = 2;
            model.stop_time = valve_controlled ? 1.5 : 2.0;
            model.output_is_angle = false;
            model.a(0, 1) = 1.0;
            set_servo_rows(model, servo.wn, servo.zeta);
            model.a(1, 4) = -servo.numerator() * amp * p.control.kd_x;
            model.b(1, 0) = servo.numerator() * amp;
            const auto& c = p.cylinder;
            model.a(2, 0) = flow_gain / c.Ch();
            model.a(2, 2) = -leakage / c.Ch();
            model.a(2, 3) = -c.A / c.Ch();
            model.a(3, 2) = c.A / c.mass;
            model.a(3, 3) = -c.B / c.mass;
            model.b(3, 1) = -1.0 / c.mass;
            model.a(4, 3) = 1.0;
            break;
        }
        case LinearModel::ValveHydraulicMotor:
        case LinearModel::PumpHydraulicMotor: {
            const bool valve_controlled = requested == LinearModel::ValveHydraulicMotor;
            const auto& servo = valve_controlled
                ? static_cast<const SecondOrderServoParameters&>(p.valve)
                : static_cast<const SecondOrderServoParameters&>(p.pump);
            const double amp = valve_controlled ? p.control.kA : p.control.kpA;
            const double flow_gain = valve_controlled ? p.valve.Kqx : p.pump.Kflow();
            const double leakage = valve_controlled ? p.motor.Kce() : p.pump_motor_Kce();
            model.state_count = 5;
            model.input_count = 2;
            model.stop_time = valve_controlled ? 2.0 : 2.5;
            model.output_is_angle = true;
            model.a(0, 1) = 1.0;
            set_servo_rows(model, servo.wn, servo.zeta);
            model.a(1, 4) = -servo.numerator() * amp * p.control.kd_theta;
            model.b(1, 0) = servo.numerator() * amp;
            const auto& m = p.motor;
            model.a(2, 0) = flow_gain / m.Ch();
            model.a(2, 2) = -leakage / m.Ch();
            model.a(2, 3) = -m.Dm / m.Ch();
            model.a(3, 2) = m.Dm / m.J;
            model.a(3, 3) = -m.B / m.J;
            model.b(3, 1) = -1.0 / m.J;
            model.a(4, 3) = 1.0;
            break;
        }
        case LinearModel::ValveCylinderReduced: {
            model.state_count = 5;
            model.input_count = 3;
            model.stop_time = 1.5;
            model.output_is_angle = false;
            model.a(0, 1) = 1.0;
            set_servo_rows(model, p.valve.wn, p.valve.zeta);
            model.a(1, 4) = -p.valve.numerator() * p.control.kA * p.control.kd_x;
            model.b(1, 0) = p.valve.numerator() * p.control.kA;
            const double wn = p.reduced_wn();
            const double zeta = p.reduced_zeta();
            model.a(2, 3) = 1.0;
            model.a(3, 0) = wn * wn * p.valve.Kqx / p.cylinder.A;
            model.a(3, 2) = -(wn * wn);
            model.a(3, 3) = -2.0 * zeta * wn;
            model.b(3, 1) = -(wn * wn) * p.cylinder.Kce() / (p.cylinder.A * p.cylinder.A);
            model.b(3, 2) = -(wn * wn) * p.cylinder.Ch() / (p.cylinder.A * p.cylinder.A);
            model.a(4, 2) = 1.0;
            break;
        }
    }
    return model;
}

std::array<double, kMaxLinearStates> linear_rhs(
    const LinearStateSpace& model,
    const std::array<double, kMaxLinearStates>& state,
    const std::array<double, kMaxLinearInputs>& input) noexcept {
    std::array<double, kMaxLinearStates> derivative{};
    for (std::size_t row = 0; row < model.state_count; ++row) {
        double value = 0.0;
        for (std::size_t col = 0; col < model.state_count; ++col) {
            value += model.a(row, col) * state[col];
        }
        for (std::size_t col = 0; col < model.input_count; ++col) {
            value += model.b(row, col) * input[col];
        }
        derivative[row] = value;
    }
    return derivative;
}

std::array<double, kMaxLinearInputs> linear_default_input(
    double t, LinearModel model, const LinearParameters& p) noexcept {
    std::array<double, kMaxLinearInputs> input{};
    const bool motor = model == LinearModel::ValveHydraulicMotor || model == LinearModel::PumpHydraulicMotor;
    input[0] = step_signal(t, p.test.step_time, 0.0, motor ? p.test.ui_angle : p.test.ui_position);
    input[1] = motor ? p.test.load_torque : p.test.load_force;
    input[2] = 0.0;
    return input;
}

}  // namespace ehss
