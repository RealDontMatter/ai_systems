#pragma once
#include <cstddef>
#include <string>

namespace text {

std::string trim(const std::string& input);
std::size_t count_words(const std::string& input);
bool is_palindrome_alnum(const std::string& input);

}  // namespace text
