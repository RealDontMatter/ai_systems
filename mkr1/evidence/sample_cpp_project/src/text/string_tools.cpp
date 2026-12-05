#include "text/string_tools.hpp"

#include <cctype>

namespace text {

std::string trim(const std::string& input) {
    std::size_t first = 0;
    while (first < input.size() && std::isspace(static_cast<unsigned char>(input[first]))) {
        ++first;
    }
    if (first == input.size()) {
        return "";
    }
    std::size_t last = input.size() - 1;
    while (last > first && std::isspace(static_cast<unsigned char>(input[last]))) {
        --last;
    }
    return input.substr(first, last - first + 1);
}

std::size_t count_words(const std::string& input) {
    std::size_t count = 0;
    bool in_word = false;
    for (unsigned char ch : input) {
        if (std::isspace(ch)) {
            in_word = false;
        } else if (!in_word) {
            in_word = true;
            ++count;
        }
    }
    return count;
}

bool is_palindrome_alnum(const std::string& input) {
    std::string cleaned;
    for (unsigned char ch : input) {
        if (std::isalnum(ch)) {
            cleaned.push_back(static_cast<char>(std::tolower(ch)));
        }
    }
    std::size_t left = 0;
    std::size_t right = cleaned.size();
    while (left < right) {
        if (cleaned[left] != cleaned[right - 1]) {
            return false;
        }
        ++left;
        --right;
    }
    return true;
}

}  // namespace text
