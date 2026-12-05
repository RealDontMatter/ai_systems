#include <gtest/gtest.h>
#include "text/string_tools.hpp"

using namespace text;

// Test for trim function
TEST(StringToolsTest, TrimEmptyString) {
    EXPECT_EQ(trim(""), "");
}

TEST(StringToolsTest, TrimLeadingSpaces) {
    EXPECT_EQ(trim("  hello"), "hello");
}

TEST(StringToolsTest, TrimTrailingSpaces) {
    EXPECT_EQ(trim("world  "), "world");
}

TEST(StringToolsTest, TrimBothSides) {
    EXPECT_EQ(trim("  hello world  "), "hello world");
}

TEST(StringToolsTest, TrimAllSpaces) {
    EXPECT_EQ(trim("   "), "");
}

TEST(StringToolsTest, TrimSingleCharacter) {
    EXPECT_EQ(trim("a"), "a");
    EXPECT_EQ(trim(" a"), "a");
    EXPECT_EQ(trim("a "), "a");
}

// Test for count_words function
TEST(StringToolsTest, CountWordsEmptyString) {
    EXPECT_EQ(count_words(""), 0);
}

TEST(StringToolsTest, CountWordsSingleWord) {
    EXPECT_EQ(count_words("hello"), 1);
    EXPECT_EQ(count_words("a"), 1);
}

TEST(StringToolsTest, CountWordsMultipleWords) {
    EXPECT_EQ(count_words("hello world"), 2);
    EXPECT_EQ(count_words("  hello   world  "), 2);
    EXPECT_EQ(count_words("one two three"), 3);
}

TEST(String_ToolsTest, CountWordsWithMultipleSpaces) {
    EXPECT_EQ(count_words("a   b   c"), 3);
}

TEST(StringToolsTest, CountWordsWithNoSpaces) {
    EXPECT_EQ(count_words("hello"), 1);
}

// Test for is_palindrome_alnum function
TEST(StringToolsTest, IsPalindromeAlnumEmptyString) {
    EXPECT_TRUE(is_palindrome_alnum(""));
}

TEST(StringToolsTest, IsPalindromeAlnumSingleChar) {
    EXPECT_TRUE(is_palindrome_alnum("a"));
    EXPECT_TRUE(is_palindrome_alnum("A"));
    EXPECT_TRUE(is_palindrome_alnum("0"));
}

TEST(StringToolsTest, IsPalindromeAlnumSimplePalindrome) {
    EXPECT_TRUE(is_palindrome_alnum("madam"));
    EXPECT_TRUE(is_palindrome_alnum("A man a plan a canal Panama"));
    EXPECT_TRUE(is_palindrome_alnum("racecar"));
}

TEST(StringToolsTest, IsPalindromeAlnumNonPalindrome) {
    EXPECT_FALSE(is_palindrome_alnum("hello"));
    EXPECT_FALSE(is_palindrome_alnum("abc"));
    EXPECT_FALSE(is_palindrome_alnum("abccba"));
}

TEST(StringToolsTest, IsPalindromeAlnumWithSpacesAndPunctuation) {
    EXPECT_TRUE(is_palindrome_alnum("A man, a plan, a canal: Panama"));
    EXPECT_TRUE(is_palindrome_alnum("Was it a car or a cat I saw?"));
}

TEST(StringToolsTest, IsPalindromeAlnumMixedCase) {
    EXPECT_TRUE(is_palindrome_alnum("Madam"));
    EXPECT_TRUE(is_palindrome_alnum("No 'x' in Nixon"));
}

TEST(StringToolsTest, IsPalindromeAlnumWithNumbers) {
    EXPECT_TRUE(is_palindrome_alnum("12321"));
    EXPECT_FALSE(is_palindrome_alnum("12345"));
}
