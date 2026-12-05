#include "math_utils.h"

#include <cstdlib>
#include <numeric>
#include <stdexcept>

namespace math_utils {

int gcd(int a, int b) {
    a = std::abs(a);
    b = std::abs(b);
    while (b != 0) {
        int temp = b;
        b = a % b;
        a = temp;
    }
    return a;
}

double clamp(double value, double min_val, double max_val) {
    if (min_val > max_val) {
        throw std::invalid_argument("min_val must not be greater than max_val");
    }
    if (value < min_val) {
        return min_val;
    }
    if (value > max_val) {
        return max_val;
    }
    return value;
}

double average(const std::vector<double>& values) {
    if (values.empty()) {
        throw std::invalid_argument("values must not be empty");
    }
    double sum = std::accumulate(values.begin(), values.end(), 0.0);
    return sum / static_cast<double>(values.size());
}

}  // namespace math_utils
