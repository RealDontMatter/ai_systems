cmake_minimum_required(VERSION 3.16)
project(sample_cpp_project LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS YES)

add_library(project_lib
    src/math_utils.cpp
    src/text/string_tools.cpp
    src/temperature.cpp
)
target_include_directories(project_lib PUBLIC include src)

add_executable(app_demo src/main.cpp)
target_link_libraries(app_demo PRIVATE project_lib)

enable_testing()
find_package(GTest REQUIRED)

file(GLOB_RECURSE GENERATED_TEST_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_*.cpp")
if(GENERATED_TEST_SOURCES)
    add_executable(unit_tests ${GENERATED_TEST_SOURCES})
    target_link_libraries(unit_tests PRIVATE project_lib GTest::gtest_main)
    include(GoogleTest)
    gtest_discover_tests(unit_tests)
endif()
