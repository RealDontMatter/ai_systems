#include <gtest/gtest.h>
#include <stdexcept>
#include "temperature.h"

using namespace physics;

// Test suite for temperature conversion functions
TEST(TemperatureConversion, CelsiusToKelvin_NormalInput) {
    EXPECT_DOUBLE_EQ(celsius_to_kelvin(0.0), 273.15);
    EXPECT_DOUBLE_EQ(celsius_to_kelvin(100.0), 373.15);
}

TEST(TemperatureConversion, CelsiusToKelvin_AbsoluteZero) {
    EXPECT_NO_THROW({
        double result = celsius_to_kelvin(ABSOLUTE_ZERO_C);
        EXPECT_DOUBLE_EQ(result, 0.0);
    });
}

TEST(TemperatureConversion, CelsiusToKelvin_BelowAbsoluteZero_Throws) {
    EXPECT_THROW(celsius_to_kelvin(-274.15), std::domain_error);
}

TEST(TemperatureConversion, CelsiusToFahrenheit_NormalInput) {
    EXPECT_DOUBLE_EQ(celsius_to_fahrenheit(0.0), 32.0);
    EXPECT_DOUBLE_EQ(celsius_to_fahrenheit(100.0), 212.0);
}

TEST(TemperatureConversion, CelsiusToFahrenheit_AbsoluteZero) {
    EXPECT_NO_THROW({
        double result = celsius_to_fahrenheit(ABSOLUTE_ZERO_C);
        EXPECT_DOUBLE_EQ(result, 32.); // -273.15 * 9/5 + 32 = -459.67
    });
}

TEST(TemperatureConversion, CelsiusToFahrenheit_BelowAbsoluteZero_Throws) {
    EXPECT_THROW(celsius_to_fahrenheit(-274.15), std::domain_error);
}

TEST(TemperatureConversion, FahrenheitToCelsius_NormalInput) {
    EXPECT_DOUBLE_EQ(fahrenheit_to_celsius(32.0), 0.0);
    EXPECT_DOUBLE_EQ(fahrenheit_to_celsius(212.0), 100.0);
}

TEST(TemperatureConversion, FahrenheitToCelsius_AbsoluteZero) {
    EXPECT_NO_THROW({
        double result = fahrenheit_to_celsius(-459.67);
        EXPECT_DOUBLE_EQ(result, ABSOLUTE_ZERO_C);
    });
}

TEST(TemperatureConversion, FahrenheitToCelsius_BelowAbsoluteZero_Throws) {
    EXPECT_THROW(fahrenheit_to_celsius(-460.0), std::domain_error);
}
