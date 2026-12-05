#pragma once
#include <vector>

namespace math_utils {

int gcd(int a, int b);
double clamp(double value, double min_val, double max_val);
double average(const std::vector<double>& values);

}  // namespace math_utils
