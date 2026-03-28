cmake_minimum_required(VERSION 3.20)
project(automated_warehouse_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_executable(warehouse_core
  src/main.cpp
  src/warehouse_core.cpp
)

target_include_directories(warehouse_core PRIVATE src)
target_compile_options(warehouse_core PRIVATE -Wall -Wextra -Wpedantic)

add_executable(warehouse_server
  src/server_main.cpp
  src/warehouse_core.cpp
)

target_include_directories(warehouse_server PRIVATE src)
target_compile_options(warehouse_server PRIVATE -Wall -Wextra -Wpedantic)
