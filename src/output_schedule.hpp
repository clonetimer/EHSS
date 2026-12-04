#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <limits>
#include <stdexcept>

namespace ehss::detail {

class OutputSchedule {
public:
    OutputSchedule(double stop_time, double period) : stop_time_(stop_time), period_(period) {
        if (!(std::isfinite(stop_time) && stop_time > 0.0 && std::isfinite(period) && period > 0.0)) {
            throw std::invalid_argument("stop time and output interval must be finite and positive");
        }
        double intervals = stop_time / period;
        const auto max_count = static_cast<double>(std::numeric_limits<std::size_t>::max());
        if (!(intervals < max_count)) throw std::length_error("too many output samples");
        const double nearest = std::round(intervals);
        const double ulp = std::nextafter(intervals, std::numeric_limits<double>::infinity()) - intervals;
        // An endpoint on the output grid must appear only once.
        if (nearest > 0.0 && std::abs(intervals - nearest) <= ulp) intervals = nearest;
        const double last = std::max(1.0, std::ceil(intervals));
        if (!(last < max_count)) throw std::length_error("too many output samples");
        last_index_ = static_cast<std::size_t>(last);
    }

    std::size_t size() const noexcept { return last_index_ + 1; }

    double time(std::size_t index) const noexcept {
        return index == last_index_ ? stop_time_ : static_cast<double>(index) * period_;
    }

private:
    double stop_time_;
    double period_;
    std::size_t last_index_{};
};

} // namespace ehss::detail
