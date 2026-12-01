cmake_minimum_required(VERSION 3.16)
project(ehss_cpp VERSION 0.5.0 LANGUAGES C CXX)

option(EHSS_BUILD_TESTS "Build EHSS unit and integration tests" ON)
option(EHSS_BUILD_BENCHMARK "Build EHSS benchmark executable" ON)
option(EHSS_BUILD_SHARED "Build shared C ABI library" ON)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Installed command-line programs and examples find the sibling shared library
# without requiring a global LD_LIBRARY_PATH on Linux.
if(UNIX AND NOT APPLE)
    set(CMAKE_INSTALL_RPATH "$ORIGIN/../lib")
    set(CMAKE_INSTALL_RPATH_USE_LINK_PATH TRUE)
endif()

if(MSVC)
    # Source files and public headers are UTF-8; keep MSVC's source and execution
    # character sets consistent with GCC/Clang and avoid ACP-936 token corruption.
    add_compile_options(/W4 /permissive- /utf-8)
else()
    add_compile_options(-Wall -Wextra -Wpedantic -Wconversion -Wshadow)
endif()

add_library(ehss_core STATIC
    src/parameters.cpp
    src/nonlinear.cpp
    src/linear.cpp
    src/simulator.cpp
    src/thermal_liquid.cpp
    src/dae.cpp
    src/tl_network.cpp
    src/fault.cpp
    src/dataset.cpp
)
target_include_directories(ehss_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
set_target_properties(ehss_core PROPERTIES POSITION_INDEPENDENT_CODE ON)

if(EHSS_BUILD_SHARED)
    add_library(ehss_c SHARED src/c_api.cpp)
    target_link_libraries(ehss_c PRIVATE ehss_core)
    target_include_directories(ehss_c PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_compile_definitions(ehss_c PRIVATE EHSS_C_API_BUILD)
    set_target_properties(ehss_c PROPERTIES OUTPUT_NAME ehss)
endif()

add_executable(ehss_cli apps/ehss_cli.cpp)
target_link_libraries(ehss_cli PRIVATE ehss_core)

add_executable(ehss_tl_cli apps/ehss_tl_cli.cpp)
target_link_libraries(ehss_tl_cli PRIVATE ehss_core)

add_executable(ehss_dataset_cli apps/ehss_dataset_cli.cpp)
target_link_libraries(ehss_dataset_cli PRIVATE ehss_core)

add_executable(ehss_tl_example examples/tl_session_example.cpp)
target_link_libraries(ehss_tl_example PRIVATE ehss_core)

if(EHSS_BUILD_SHARED)
    add_executable(ehss_c_example examples/c_api_example.c)
    target_link_libraries(ehss_c_example PRIVATE ehss_c)
    target_include_directories(ehss_c_example PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    add_executable(ehss_tl_c_example examples/tl_c_api_example.c)
    target_link_libraries(ehss_tl_c_example PRIVATE ehss_c)
    target_include_directories(ehss_tl_c_example PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    add_executable(ehss_tl_fault_c_example examples/tl_fault_c_api_example.c)
    target_link_libraries(ehss_tl_fault_c_example PRIVATE ehss_c)
    target_include_directories(ehss_tl_fault_c_example PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
endif()

if(EHSS_BUILD_TESTS)
    enable_testing()
    add_executable(ehss_tests tests/test_core.cpp)
    target_link_libraries(ehss_tests PRIVATE ehss_core)
    if(EHSS_BUILD_SHARED)
        target_link_libraries(ehss_tests PRIVATE ehss_c)
    endif()
    add_test(NAME ehss_tests COMMAND ehss_tests)
    add_executable(ehss_tl_tests tests/test_tl.cpp tests/test_tl_main.cpp)
    target_link_libraries(ehss_tl_tests PRIVATE ehss_core)
    add_test(NAME ehss_tl_tests COMMAND ehss_tl_tests)
endif()

if(EHSS_BUILD_BENCHMARK)
    add_executable(ehss_benchmark bench/benchmark.cpp)
    target_link_libraries(ehss_benchmark PRIVATE ehss_core)
    add_executable(ehss_tl_benchmark bench/tl_benchmark.cpp)
    target_link_libraries(ehss_tl_benchmark PRIVATE ehss_core)
endif()

install(TARGETS ehss_core ehss_cli ehss_tl_cli ehss_dataset_cli ehss_tl_example
    ARCHIVE DESTINATION lib
    RUNTIME DESTINATION bin
)
if(EHSS_BUILD_SHARED)
    install(TARGETS ehss_c ehss_c_example ehss_tl_c_example ehss_tl_fault_c_example
        LIBRARY DESTINATION lib
        RUNTIME DESTINATION bin
        ARCHIVE DESTINATION lib
    )
endif()
if(EHSS_BUILD_BENCHMARK)
    install(TARGETS ehss_benchmark ehss_tl_benchmark RUNTIME DESTINATION bin)
endif()
install(DIRECTORY include/ DESTINATION include)
install(DIRECTORY docs/ DESTINATION share/ehss/docs)
install(DIRECTORY schemas/ DESTINATION share/ehss/schemas)
install(DIRECTORY matlab/ DESTINATION share/ehss/matlab)
install(FILES python/ehss_ctypes.py python/align_simscape.py python/check_simscape_parameter_contract.py
    python/analyze_identifiability.py DESTINATION share/ehss/python)
install(FILES README.md CHANGELOG.md DESTINATION share/ehss)

# Optional local web workbench (Python standard library only).
install(DIRECTORY workbench/ DESTINATION share/ehss/workbench)
