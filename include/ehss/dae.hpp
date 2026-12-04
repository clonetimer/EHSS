#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace ehss::dae {

using Vector = std::vector<double>;
using ResidualFunction = std::function<void(double, const Vector&, const Vector&, Vector&)>;

struct NewtonOptions {
    std::size_t max_iterations{20};
    double absolute_tolerance{1e-8};
    double relative_tolerance{0.0};
    double finite_difference_step{1e-7};
    double minimum_damping{1.0 / 128.0};
};

struct NewtonReport {
    bool converged{false};
    std::size_t iterations{};
    double residual_norm{};
    std::string message;
};

NewtonReport solve_newton(const ResidualFunction& residual, double time,
                          Vector& differential, Vector& algebraic,
                          const NewtonOptions& options = {});

struct StepOptions {
    NewtonOptions newton{};
    double absolute_tolerance{1e-6};
    double relative_tolerance{1e-5};
    double minimum_step{1e-8};
    double maximum_step{2e-4};
    double safety{0.85};
    std::size_t maximum_rejections{12};
};

struct StepReport {
    bool accepted{false};
    double attempted_step{};
    double suggested_step{};
    double error_norm{};
    NewtonReport newton{};
    std::string message;
};

using SemiExplicitRhs = std::function<void(double, const Vector&, const Vector&, Vector&)>;
using AlgebraicResidual = std::function<void(double, const Vector&, const Vector&, Vector&)>;

class BackwardEulerSolver {
public:
    BackwardEulerSolver(std::size_t differential_count, std::size_t algebraic_count,
                        SemiExplicitRhs rhs, AlgebraicResidual algebraic,
                        StepOptions options = {}, Vector differential_scales = {});

    NewtonReport initialize(double time, const Vector& differential, Vector& algebraic) const;
    StepReport step(double& time, Vector& differential, Vector& algebraic, double& step_size) const;
    StepReport step(double& time, Vector& differential, Vector& algebraic, double& step_size,
                    double maximum_advance) const;
    StepReport fixed_step(double& time, Vector& differential, Vector& algebraic, double step_size) const;

private:
    std::size_t nd_{};
    std::size_t na_{};
    SemiExplicitRhs rhs_;
    AlgebraicResidual algebraic_;
    StepOptions options_;
    Vector differential_scales_;

    NewtonReport implicit_euler(double old_time, const Vector& old_differential,
                                double new_time, Vector& new_differential,
                                Vector& new_algebraic) const;
};

} // namespace ehss::dae
