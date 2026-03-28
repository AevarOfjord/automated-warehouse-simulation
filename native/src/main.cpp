#include "warehouse_core.hpp"

#include <cstdlib>
#include <iostream>
#include <string_view>

namespace {

int parse_int_arg(char* value, int fallback) {
  if (value == nullptr) {
    return fallback;
  }
  return std::atoi(value);
}

}  // namespace

int main(int argc, char** argv) {
  int ticks = 0;
  std::uint32_t seed = 1337;

  for (int index = 1; index < argc; ++index) {
    std::string_view arg = argv[index];
    if (arg == "--ticks") {
      ticks = parse_int_arg(index + 1 < argc ? argv[++index] : nullptr, ticks);
    } else if (arg == "--seed") {
      seed = static_cast<std::uint32_t>(parse_int_arg(index + 1 < argc ? argv[++index] : nullptr, static_cast<int>(seed)));
    }
  }

  aw::WarehouseCore core;
  core.reset(seed);
  core.step(ticks);
  std::cout << core.snapshot_json() << std::endl;
  return 0;
}
