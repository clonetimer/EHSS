#pragma once

#include <array>
#include <cstddef>
#include <string>
#include <vector>

namespace ehss {

using CylinderState = std::array<double, 4>;   // position, velocity, p1, p2
using MotorState = std::array<double, 4>;      // angle, angular speed, pA, pB
using PlantInput = std::array<double, 4>;       // spool, supply pressure, temperature C, load
using CombinedState = std::array<double, 6>;   // internal spool, spool rate, plant state[4]
using CombinedDerivative = std::array<double, 6>;
using ExternalInput = std::array<double, 4>;    // command, supply pressure, temperature C, load
using CylinderDiagnostic = std::array<double, 8>;
using MotorDiagnostic = std::array<double, 7>;

struct FluidProperties {
    double bulk_modulus{};
    double viscosity_ratio{};
};

struct ControlSignals {
    double command{};
    double supply_pressure{};
    double temperature_c{};
    double external_load{};
    double control_current{};
    double deadzone_output_current{};
    double valve_spool{};
};

struct CylinderCoreResult {
    CylinderState derivative{};
    CylinderDiagnostic diagnostic{};
};

struct MotorCoreResult {
    MotorState derivative{};
    MotorDiagnostic diagnostic{};
};

struct NonlinearSample {
    double time{};
    CombinedState state{};
    ControlSignals control{};
    std::array<double, 8> diagnostic{};
    std::size_t diagnostic_count{};
};

struct NonlinearSimulationResult {
    std::string configuration;
    double internal_dt{};
    double output_dt{};
    std::vector<NonlinearSample> samples;
    bool finite{true};
};

inline constexpr std::size_t kMaxLinearStates = 6;
inline constexpr std::size_t kMaxLinearInputs = 3;

struct LinearStateSpace {
    std::string name;
    std::size_t state_count{};
    std::size_t input_count{};
    std::array<double, kMaxLinearStates * kMaxLinearStates> A{};
    std::array<double, kMaxLinearStates * kMaxLinearInputs> B{};
    double stop_time{};
    bool output_is_angle{};

    double& a(std::size_t row, std::size_t col) {
        return A[row * kMaxLinearStates + col];
    }
    double a(std::size_t row, std::size_t col) const {
        return A[row * kMaxLinearStates + col];
    }
    double& b(std::size_t row, std::size_t col) {
        return B[row * kMaxLinearInputs + col];
    }
    double b(std::size_t row, std::size_t col) const {
        return B[row * kMaxLinearInputs + col];
    }
};

struct LinearSample {
    double time{};
    std::array<double, kMaxLinearStates> state{};
    double command{};
    double feedback_voltage{};
};

struct LinearSimulationResult {
    std::string model;
    std::size_t state_count{};
    double internal_dt{};
    double output_dt{};
    std::vector<LinearSample> samples;
    bool finite{true};
};

}  // namespace ehss
