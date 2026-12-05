#include <iostream>

#include "bounded_queue.hpp"
#include "math_utils.h"
#include "temperature.h"
#include "text/string_tools.hpp"

// Типова ручна перевірка «до AI»: кілька викликів через std::cout без модульних тестів.
int main() {
    std::cout << "gcd(12, 18) = " << math_utils::gcd(12, 18) << "\n";
    std::cout << "trim('  hello  ') = '" << text::trim("  hello  ") << "'\n";
    std::cout << "0 C in F = " << physics::celsius_to_fahrenheit(0.0) << "\n";

    BoundedQueue<int> q(2);
    q.push(42);
    std::cout << "queue front = " << q.front() << "\n";
    return 0;
}
