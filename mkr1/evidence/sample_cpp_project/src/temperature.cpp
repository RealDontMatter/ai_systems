#include "temperature.h"

#include <stdexcept>

namespace physics {

double celsius_to_kelvin(double celsius) {
    if (celsius < ABSOLUTE_ZERO_C) {
        throw std::domain_error("temperature below absolute zero");
    }
    return celsius - ABSOLUTE_ZERO_C;
}

double celsius_to_fahrenheit(double celsius) {
    if (celsius < ABSOLUTE_ZERO_C) {
        throw std::domain_error("temperature below absolute zero");
    }
    return celsius * 9.0 / 5.0 + 32.0;
}

double fahrenheit_to_celsius(double fahrenheit) {
    double celsius = (fahrenheit - 32.0) * 5.0 / 9.0;
    if (celsius < ABSOLUTE_ZERO_C) {
        throw std::domain_error("temperature below absolute zero");
    }
    return celsius;
}

}  // namespace physics
