#include "math_utils.h"
#include <gtest/gtest.h>
#include <vector>
#include <stdexcept>

using namespace math_utils;

// Test for gcd function
TEST(GCDTest, PositiveNumbers) {
    EXPECT_EQ(gcd(48, 18), 6);
    EXPECT_EQ(gcd(17, 13), 1);
    EXPECT_EQ(gcd(100, 25), 25);
}

TEST(GCDTest, ZeroAndPositive) {
    EXPECT_EQ(gcd(0, 5), 5);
    EXPECT_EQ(gcd(0, 0), 0);
}

TEST(GCDTest, NegativeNumbers) {
    EXPECT_EQ(gcd(-48, 18), 6);
    EXPECT_EQ(gcd(-17, -13), 1);
}

TEST(GCDTest, EdgeCases) {
    EXPECT_EQ(gcd(1, 1), 1);
    EXPECT_EQ(gcd(2, 1), 1);
}

// Test for clamp function
TEST(ClampTest, NormalRange) {
    EXPECT_DOUBLE_EQ(clamp(5.0, 1.0, 10.0), 5.0);
    EXPECT_DOUBLE_EQ(clamp(0.0, -5.0, 5.0), 0.0);
}

TEST(ClampTest, BelowMin) {
    EXPECT_DOUBLE_EQ(clamp(-10.0, 0.0, 10.0), 0.0);
}

TEST(ClampTest, AboveMax) {
    EXPECT_DOUBLE_EQ(clamp(20.0, 0.0, 10.0), 10.0);
}

TEST(ClampTest, MinGreaterThanMax) {
    EXPECT_THROW(clamp(5.0, 10.0, 0.0), std::invalid_argument);
}

// Test for average function
TEST(AverageTest, NormalCase) {
    std::vector<double> values = {1.0, 2.0, 3.0, 4.0};
    EXPECT_DOUBLE_EQ(average(values), 2.5);
}

TEST(AverageTest, SingleElement) {
    std::vector<double> values = {7.0};
    EXPECT_DOUBLE_EQ(average(values), 7.0);
}

TEST(AverageTest, AllSameValues) {
    std::vector<double> values = {3.0, 3.0, 3.0};
    EXPECT_DOUBLE_EQ(average(values), 3.0);
}

TEST(AverageTest, MixedPositiveAndNegative) {
    std::vector<double> values = {-1.0, 0.0, 1.0};
    EXPECT_DOUBLE_EQ(average(values), 0.0);
}

TEST(AverageTest, EmptyVectorThrowsException) {
    std::vector<double> empty;
    EXPECT_THROW(average(empty), std::invalid_argument);
}
