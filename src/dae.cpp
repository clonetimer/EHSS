#include "ehss/dae.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace ehss::dae {
namespace {

double infinity_norm(const Vector& values) noexcept {
    double result = 0.0;
    for (double value : values) result = std::max(result, std::abs(value));
    return result;
}

bool finite(const Vector& values) noexcept {
    for (double value : values) if (!std::isfinite(value)) return false;
    return true;
}

bool solve_dense(std::vector<double> matrix, Vector rhs, Vector& solution, std::size_t n) {
    solution.assign(n, 0.0);
    for (std::size_t k = 0; k < n; ++k) {
        std::size_t pivot = k;
        double pivot_abs = std::abs(matrix[k * n + k]);
        for (std::size_t i = k + 1; i < n; ++i) {
            const double candidate = std::abs(matrix[i * n + k]);
            if (candidate > pivot_abs) { pivot_abs = candidate; pivot = i; }
        }
        if (pivot_abs < 1e-18 || !std::isfinite(pivot_abs)) return false;
        if (pivot != k) {
            for (std::size_t j = k; j < n; ++j) std::swap(matrix[k * n + j], matrix[pivot * n + j]);
            std::swap(rhs[k], rhs[pivot]);
        }
        const double diagonal = matrix[k * n + k];
        for (std::size_t i = k + 1; i < n; ++i) {
            const double factor = matrix[i * n + k] / diagonal;
            matrix[i * n + k] = 0.0;
            for (std::size_t j = k + 1; j < n; ++j) matrix[i * n + j] -= factor * matrix[k * n + j];
            rhs[i] -= factor * rhs[k];
        }
    }
    for (std::size_t ii = n; ii-- > 0;) {
        double sum = rhs[ii];
        for (std::size_t j = ii + 1; j < n; ++j) sum -= matrix[ii * n + j] * solution[j];
        solution[ii] = sum / matrix[ii * n + ii];
    }
    return finite(solution);
}

Vector pack(const Vector& differential, const Vector& algebraic) {
    Vector result = differential;
    result.insert(result.end(), algebraic.begin(), algebraic.end());
    return result;
}

void unpack(const Vector& packed, std::size_t nd, Vector& differential, Vector& algebraic) {
    differential.assign(packed.begin(), packed.begin() + static_cast<std::ptrdiff_t>(nd));
    algebraic.assign(packed.begin() + static_cast<std::ptrdiff_t>(nd), packed.end());
}

double weighted_error(const Vector& high, const Vector& low, const Vector& reference,
                      double atol, double rtol) noexcept {
    double sum = 0.0;
    for (std::size_t i = 0; i < high.size(); ++i) {
        const double scale = atol + rtol * std::max({std::abs(high[i]), std::abs(low[i]), std::abs(reference[i])});
        const double e = (high[i] - low[i]) / std::max(scale, 1e-30);
        sum += e * e;
    }
    return std::sqrt(sum / static_cast<double>(std::max<std::size_t>(high.size(), 1)));
}
} // namespace

NewtonReport solve_newton(const ResidualFunction& residual, double time,
                          Vector& differential, Vector& algebraic,
                          const NewtonOptions& options) {
    const std::size_t nd = differential.size();
    Vector y = pack(differential, algebraic);
    const std::size_t n = y.size();
    Vector r(n), trial_r(n), column_diff, column_alg;
    auto evaluate = [&](const Vector& value, Vector& out) {
        unpack(value, nd, column_diff, column_alg);
        residual(time, column_diff, column_alg, out);
    };
    evaluate(y, r);
    NewtonReport report{};
    if (!finite(r)) { report.message = "initial residual contains NaN or Inf"; return report; }
    for (std::size_t iteration = 0; iteration < options.max_iterations; ++iteration) {
        const double norm = infinity_norm(r);
        const double y_norm = infinity_norm(y);
        report.iterations = iteration;
        report.residual_norm = norm;
        if (norm <= options.absolute_tolerance + options.relative_tolerance * std::max(1.0, y_norm)) {
            unpack(y, nd, differential, algebraic);
            report.converged = true;
            report.message = "converged";
            return report;
        }
        std::vector<double> jacobian(n * n, 0.0);
        for (std::size_t j = 0; j < n; ++j) {
            Vector perturbed = y;
            const double h = options.finite_difference_step * std::max(1.0, std::abs(y[j]));
            perturbed[j] += h;
            evaluate(perturbed, trial_r);
            if (!finite(trial_r)) { report.message = "finite-difference residual contains NaN or Inf"; return report; }
            for (std::size_t i = 0; i < n; ++i) jacobian[i * n + j] = (trial_r[i] - r[i]) / h;
        }
        Vector rhs(n);
        for (std::size_t i = 0; i < n; ++i) rhs[i] = -r[i];
        Vector delta;
        if (!solve_dense(std::move(jacobian), std::move(rhs), delta, n)) {
            report.message = "singular or non-finite Newton Jacobian";
            return report;
        }
        double damping = 1.0;
        bool improved = false;
        const double old_norm = norm;
        double best_norm = std::numeric_limits<double>::infinity();
        Vector best_trial, best_residual;
        while (damping >= options.minimum_damping) {
            Vector trial = y;
            for (std::size_t i = 0; i < n; ++i) trial[i] += damping * delta[i];
            evaluate(trial, trial_r);
            const double trial_norm = finite(trial_r) ? infinity_norm(trial_r) : std::numeric_limits<double>::infinity();
            if (trial_norm < best_norm) {
                best_norm = trial_norm;
                best_trial = trial;
                best_residual = trial_r;
            }
            if (trial_norm < old_norm * (1.0 - 1e-4 * damping)) {
                y = std::move(trial);
                r = trial_r;
                improved = true;
                break;
            }
            damping *= 0.5;
        }
        if (!improved && std::isfinite(best_norm) && best_norm < old_norm * 1.02) {
            y = std::move(best_trial);
            r = std::move(best_residual);
            improved = true;
        }
        if (!improved) {
            report.message = "Newton line search failed";
            return report;
        }
    }
    report.iterations = options.max_iterations;
    report.residual_norm = infinity_norm(r);
    report.message = "maximum Newton iterations exceeded";
    return report;
}

BackwardEulerSolver::BackwardEulerSolver(std::size_t differential_count, std::size_t algebraic_count,
                                         SemiExplicitRhs rhs, AlgebraicResidual algebraic,
                                         StepOptions options, Vector differential_scales)
    : nd_(differential_count), na_(algebraic_count), rhs_(std::move(rhs)),
      algebraic_(std::move(algebraic)), options_(options), differential_scales_(std::move(differential_scales)) {
    if (!rhs_ || !algebraic_ || nd_ == 0) throw std::invalid_argument("invalid DAE solver definition");
    if (!(options_.minimum_step > 0.0 && options_.maximum_step >= options_.minimum_step &&
          std::isfinite(options_.maximum_step))) {
        throw std::invalid_argument("DAE step bounds must be finite, positive and ordered");
    }
    if (differential_scales_.empty()) differential_scales_.assign(nd_, 1.0);
    if (differential_scales_.size() != nd_) throw std::invalid_argument("DAE differential scale size mismatch");
    for (double& scale : differential_scales_) scale = std::max(std::abs(scale), 1e-30);
}

NewtonReport BackwardEulerSolver::initialize(double time, const Vector& differential, Vector& algebraic) const {
    if (differential.size() != nd_ || algebraic.size() != na_) throw std::invalid_argument("DAE initial vector size mismatch");
    Vector variable = differential;
    const Vector fixed = differential;
    ResidualFunction residual = [&](double t, const Vector& x, const Vector& z, Vector& out) {
        out.assign(nd_ + na_, 0.0);
        for (std::size_t i = 0; i < nd_; ++i) out[i] = (x[i] - fixed[i]) / differential_scales_[i];
        Vector g;
        algebraic_(t, x, z, g);
        for (std::size_t i = 0; i < na_; ++i) out[nd_ + i] = g[i];
    };
    return solve_newton(residual, time, variable, algebraic, options_.newton);
}

NewtonReport BackwardEulerSolver::implicit_euler(double old_time, const Vector& old_differential,
                                                 double new_time, Vector& new_differential,
                                                 Vector& new_algebraic) const {
    const double h = new_time - old_time;
    ResidualFunction residual = [&](double t, const Vector& x, const Vector& z, Vector& out) {
        Vector f, g;
        rhs_(t, x, z, f);
        algebraic_(t, x, z, g);
        out.assign(nd_ + na_, 0.0);
        for (std::size_t i = 0; i < nd_; ++i) out[i] = (x[i] - old_differential[i] - h * f[i]) / differential_scales_[i];
        for (std::size_t i = 0; i < na_; ++i) out[nd_ + i] = g[i];
    };
    return solve_newton(residual, new_time, new_differential, new_algebraic, options_.newton);
}

StepReport BackwardEulerSolver::fixed_step(double& time, Vector& differential, Vector& algebraic, double step_size) const {
    StepReport report{};
    report.attempted_step = step_size;
    Vector next = differential;
    Vector next_z = algebraic;
    report.newton = implicit_euler(time, differential, time + step_size, next, next_z);
    if (!report.newton.converged) {
        report.message = report.newton.message;
        report.suggested_step = std::max(step_size * 0.5, options_.minimum_step);
        return report;
    }
    differential = std::move(next);
    algebraic = std::move(next_z);
    time += step_size;
    report.accepted = true;
    report.suggested_step = step_size;
    report.message = "accepted";
    return report;
}

StepReport BackwardEulerSolver::step(double& time, Vector& differential, Vector& algebraic, double& step_size) const {
    return step(time, differential, algebraic, step_size, options_.maximum_step);
}

StepReport BackwardEulerSolver::step(double& time, Vector& differential, Vector& algebraic,
                                     double& step_size, double maximum_advance) const {
    if (!(maximum_advance > 0.0)) throw std::invalid_argument("maximum_advance must be positive");
    const double maximum = std::min(maximum_advance, options_.maximum_step);
    const double minimum = std::min(options_.minimum_step, maximum);
    StepReport report{};
    double h = std::clamp(step_size, minimum, maximum);
    for (std::size_t rejection = 0; rejection <= options_.maximum_rejections; ++rejection) {
        double end = time + h;
        if (end - time > maximum) end = std::nextafter(end, time);
        report.attempted_step = end - time;
        if (!(end > time) || !std::isfinite(end)) {
            report.message = "adaptive step cannot advance simulation time";
            return report;
        }
        Vector full = differential, full_z = algebraic;
        NewtonReport full_nr = implicit_euler(time, differential, end, full, full_z);
        Vector half = differential, half_z = algebraic;
        const double midpoint = time + 0.5 * report.attempted_step;
        report.newton = full_nr;
        if (full_nr.converged && midpoint > time && midpoint < end) {
            const NewtonReport first_half = implicit_euler(time, differential, midpoint, half, half_z);
            report.newton = first_half;
            if (first_half.converged) {
                const Vector midpoint_state = half;
                report.newton = implicit_euler(midpoint, midpoint_state, end, half, half_z);
                report.newton.iterations += first_half.iterations;
            }
            report.newton.iterations += full_nr.iterations;
        } else if (full_nr.converged) {
            // Adjacent floating-point times have no interior subdivision.
            half = full;
            half_z = full_z;
        }
        if (!report.newton.converged) {
            if (h <= minimum) {
                report.message = "Newton failed at minimum step";
                return report;
            }
            h = std::max(minimum, h * 0.5);
            continue;
        }
        const double error = weighted_error(half, full, differential, options_.absolute_tolerance,
                                            options_.relative_tolerance);
        report.error_norm = error;
        if (error <= 1.0 || h <= minimum * 1.0001) {
            differential = std::move(half);
            algebraic = std::move(half_z);
            time = end;
            const double factor = error > 1e-12 ? options_.safety * std::pow(1.0 / error, 0.5) : 2.0;
            step_size = std::clamp(h * std::clamp(factor, 0.5, 2.0), options_.minimum_step, options_.maximum_step);
            report.suggested_step = step_size;
            report.accepted = true;
            report.message = "accepted";
            return report;
        }
        const double factor = options_.safety * std::pow(1.0 / error, 0.5);
        h = std::max(minimum, h * std::clamp(factor, 0.2, 0.8));
    }
    report.message = "maximum adaptive-step rejections exceeded";
    report.suggested_step = std::max(h * 0.5, options_.minimum_step);
    return report;
}

} // namespace ehss::dae
