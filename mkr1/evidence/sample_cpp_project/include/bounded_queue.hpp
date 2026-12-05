#pragma once
#include <cstddef>
#include <deque>
#include <stdexcept>

template <typename T>
class BoundedQueue {
public:
    explicit BoundedQueue(std::size_t capacity) : capacity_(capacity) {
        if (capacity == 0) {
            throw std::invalid_argument("capacity must be positive");
        }
    }

    void push(const T& value) {
        if (full()) {
            throw std::overflow_error("queue is full");
        }
        items_.push_back(value);
    }

    T pop() {
        if (empty()) {
            throw std::underflow_error("queue is empty");
        }
        T front_val = items_.front();
        items_.pop_front();
        return front_val;
    }

    const T& front() const {
        if (empty()) {
            throw std::underflow_error("queue is empty");
        }
        return items_.front();
    }

    bool empty() const { return items_.empty(); }
    bool full() const { return items_.size() >= capacity_; }
    std::size_t size() const { return items_.size(); }
    std::size_t capacity() const { return capacity_; }

private:
    std::size_t capacity_;
    std::deque<T> items_;
};
