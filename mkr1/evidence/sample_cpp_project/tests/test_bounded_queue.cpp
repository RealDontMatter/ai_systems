#include "bounded_queue.hpp"
#include <gtest/gtest.h>
#include <stdexcept>
#include <string>
#include <vector>

using namespace std;

TEST(BoundedQueueTest, Constructor_With_Positive_Capacity_Success) {
    BoundedQueue<int> queue(5);
    EXPECT_EQ(queue.capacity(), 5);
}

TEST(BoundedQueueTest, Constructor_With_Zero_Capacity_Throws_Exception) {
    EXPECT_THROW({
        BoundedQueue<int> queue(0);
    }, std::invalid_argument);
}

TEST(BoundedQueueTest, Push_When_Not_Full_Success) {
    BoundedQueue<int> queue(3);
    queue.push(1);
    queue.push(2);
    EXPECT_EQ(queue.size(), 2);
}

TEST(BoundedQueueTest, Push_When_Full_Throws_Exception) {
    BoundedQueue<int> queue(1);
    queue.push(1);
    EXPECT_THROW({
        queue.push(2);
    }, std::overflow_error);
}

TEST(Bounded_Queue_Test, Pop_When_Not_Empty_Success) {
    BoundedQueue<int> queue(2);
    queue.push(10);
    int result = queue.pop();
    EXPECT_EQ(result, 10);
}

TEST(BoundedQueueTest, Pop_When_Empty_Throws_Exception) {
    BoundedQueue<int> queue(2);
    EXPECT_THROW({
        queue.pop();
    }, std::underflow_error);
}

TEST(BoundedQueueTest, Front_When_Not_Empty_Success) {
    BoundedQueue<int> queue(2);
    queue.push(42);
    const int& front_val = queue.front();
    EXPECT_EQ(front_val, 42);
}

TEST(BoundedQueueTest, Front_When_Empty_Throws_Exception) {
    BoundedQueue<int> queue(2);
    EXPECT_THROW({
        queue.front();
    }, std::underflow_error);
}

TEST(BoundedQueueTest, Size_Capacity_Returns_Correct_Values) {
    BoundedQueue<string> queue(10);
    EXPECT_EQ(queue.capacity(), 10);
    EXPECT_EQ(queue.size(), 0);
}

TEST(BoundedQueueTest, Empty_When_No_Items_Returns_True) {
    BoundedQueue<int> queue(5);
    EXPECT_TRUE(queue.empty());
}

TEST(BoundedQueueTest, Full_When_Size_Equals_Capacity_Returns_True) {
    BoundedQueue<int> queue(3);
    queue.push(1);
    queue.push(2);
    queue.push(3);
    EXPECT_TRUE(queue.full());
}

TEST(BoundedQueueTest, Full_When_Size_Less_Than_Capacity_Returns_False) {
    BoundedQueue<int> queue(5);
    queue.push(1);
    queue.push(2);
    EXPECT_FALSE(queue.full());
}

TEST(BoundedQueueTest, Empty_When_No_Items_Returns_True) {
    BoundedQueue<double> queue(3);
    EXPECT_TRUE(queue.empty());
}

TEST(BoundedQueueTest, Push_Pop_Cycle_With_Multiple_Items) {
    BoundedQueue<int> queue(4);
    queue.push(100);
    queue.push(200);
    queue.push(300);
    
    int a = queue.pop();
    int b = queue.pop();
    int c = queue.pop();
    
    EXPECT_EQ(a, 100);
    EXPECT_EQ(b, 200);
    EXPECT_EQ(c, 300);
}

TEST(BoundedQueueTest, Capacity_Is_Not_Mutable) {
    BoundedQueue<int> queue(5);
    EXPECT_EQ(queue.capacity(), 5);
    queue.push(1);
    EXPECT_EQ(queue.capacity(), 5);
}
