#pragma once

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace ehss {

inline double step_signal(double t, double transition, double before, double after) noexcept {
    return t < transition ? before : after;
}

inline double dead_zone(double value, double lower, double upper) {
    if (lower > upper) {
        throw std::invalid_argument("lower dead-zone boundary exceeds upper boundary");
    }
    if (value > upper) {
        return value - upper;
    }
    if (value < lower) {
        return value - lower;
    }
    return 0.0;
}

inline double saturate(double value, double lower, double upper) {
    if (lower > upper) {
        throw std::invalid_argument("lower saturation boundary exceeds upper boundary");
    }
    return std::min(std::max(value, lower), upper);
}

inline double signed_sqrt(double value) noexcept {
    if (value > 0.0) {
        return std::sqrt(value);
    }
    if (value < 0.0) {
        return -std::sqrt(-value);
    }
    return 0.0;
}

inline bool finite(double value) noexcept {
    return std::isfinite(value);
}

}  // namespace ehss
