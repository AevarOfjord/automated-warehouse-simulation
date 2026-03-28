#include "warehouse_core.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <functional>
#include <iomanip>
#include <memory>
#include <numeric>
#include <optional>
#include <queue>
#include <set>
#include <sstream>
#include <string_view>
#include <tuple>

namespace aw {
namespace {

constexpr double kInboundMeanIntervalSeconds = 8.0;
constexpr double kOutboundMeanIntervalSeconds = 6.0;

constexpr std::array<const char*, 10> kItemTypes = {"A", "B", "C", "D", "E", "F", "G", "H", "I", "J"};
constexpr std::array<const char*, 5> kRobotColors = {"#d85a30", "#237a57", "#4c49c9", "#b5397b", "#0f6f8f"};

struct RackDefinition {
  std::string_view id;
  std::string_view label;
  std::string_view item_type;
  int col_start;
  int row_start;
  bool is_buffer;
};

constexpr std::array<RackDefinition, 12> kRackDefinitions {{
    {"A", "A", "A", 2, 0, false},
    {"B", "B", "B", 6, 0, false},
    {"C", "C", "C", 10, 0, false},
    {"D", "D", "D", 14, 0, false},
    {"E", "E", "E", 2, 7, false},
    {"F", "F", "F", 6, 7, false},
    {"G", "G", "G", 10, 7, false},
    {"H", "H", "H", 14, 7, false},
    {"I", "I", "I", 2, 14, false},
    {"J", "J", "J", 6, 14, false},
    {"BUF1", "BUF-1", "", 10, 14, true},
    {"BUF2", "BUF-2", "", 14, 14, true},
}};

std::string escape_json(const std::string& value) {
  std::ostringstream escaped;
  for (char ch : value) {
    switch (ch) {
      case '\\':
        escaped << "\\\\";
        break;
      case '"':
        escaped << "\\\"";
        break;
      case '\n':
        escaped << "\\n";
        break;
      default:
        escaped << ch;
        break;
    }
  }
  return escaped.str();
}

template <typename T, typename Fn>
std::string join_json(const std::vector<T>& items, Fn&& fn) {
  std::ostringstream out;
  out << "[";
  for (std::size_t index = 0; index < items.size(); ++index) {
    if (index > 0) {
      out << ",";
    }
    out << fn(items[index]);
  }
  out << "]";
  return out.str();
}

std::string cell_json(const Cell& cell) {
  std::ostringstream out;
  out << R"({"col":)" << cell.col << R"(,"row":)" << cell.row << "}";
  return out.str();
}

bool same_cell(const Cell& a, const Cell& b) {
  return a.col == b.col && a.row == b.row;
}

double manhattan_distance(const Cell& a, const Cell& b) {
  return std::abs(a.col - b.col) + std::abs(a.row - b.row);
}

double octile_distance(const Cell& a, const Cell& b) {
  const int dx = std::abs(a.col - b.col);
  const int dy = std::abs(a.row - b.row);
  const int diagonal = std::min(dx, dy);
  const int straight = std::max(dx, dy) - diagonal;
  return diagonal * std::sqrt(2.0) + static_cast<double>(straight);
}

double lerp(double start, double end, double amount) {
  return start + (end - start) * amount;
}

Cell get_position_at_time(const std::vector<Cell>& path, int t) {
  if (path.empty()) {
    return {};
  }
  if (t < static_cast<int>(path.size())) {
    return path[static_cast<std::size_t>(t)];
  }
  return path.back();
}

double orientation(const Cell& a, const Cell& b, const Cell& c) {
  return static_cast<double>(b.row - a.row) * static_cast<double>(c.col - b.col) -
         static_cast<double>(b.col - a.col) * static_cast<double>(c.row - b.row);
}

bool segments_intersect_strict(const Cell& a, const Cell& b, const Cell& c, const Cell& d) {
  std::set<std::pair<int, int>> endpoints {
      {a.col, a.row},
      {b.col, b.row},
      {c.col, c.row},
      {d.col, d.row},
  };
  if (endpoints.size() < 4) {
    return false;
  }

  const double o1 = orientation(a, b, c);
  const double o2 = orientation(a, b, d);
  const double o3 = orientation(c, d, a);
  const double o4 = orientation(c, d, b);

  return std::signbit(o1) != std::signbit(o2) && std::signbit(o3) != std::signbit(o4);
}

struct Conflict {
  std::string type;
  int robot1 {};
  int robot2 {};
  int col {};
  int row {};
  int t {};
  int robot1_from_col {};
  int robot1_from_row {};
  int robot1_col {};
  int robot1_row {};
  int robot2_from_col {};
  int robot2_from_row {};
  int robot2_col {};
  int robot2_row {};
};

std::optional<Conflict> find_first_conflict(const std::unordered_map<int, std::vector<Cell>>& paths) {
  std::vector<int> robot_ids;
  robot_ids.reserve(paths.size());
  int max_t = 0;
  for (const auto& [robot_id, path] : paths) {
    robot_ids.push_back(robot_id);
    max_t = std::max(max_t, static_cast<int>(path.size()));
  }

  for (int t = 0; t < max_t; ++t) {
    for (std::size_t i = 0; i < robot_ids.size(); ++i) {
      for (std::size_t j = i + 1; j < robot_ids.size(); ++j) {
        const int robot_i = robot_ids[i];
        const int robot_j = robot_ids[j];
        const Cell pos_i = get_position_at_time(paths.at(robot_i), t);
        const Cell pos_j = get_position_at_time(paths.at(robot_j), t);

        if (same_cell(pos_i, pos_j)) {
          return Conflict {.type = "vertex", .robot1 = robot_i, .robot2 = robot_j, .col = pos_i.col, .row = pos_i.row, .t = t};
        }

        if (t > 0) {
          const Cell prev_i = get_position_at_time(paths.at(robot_i), t - 1);
          const Cell prev_j = get_position_at_time(paths.at(robot_j), t - 1);
          if (same_cell(prev_i, pos_j) && same_cell(prev_j, pos_i)) {
            return Conflict {
                .type = "edge",
                .robot1 = robot_i,
                .robot2 = robot_j,
                .t = t,
                .robot1_from_col = prev_i.col,
                .robot1_from_row = prev_i.row,
                .robot1_col = pos_i.col,
                .robot1_row = pos_i.row,
                .robot2_from_col = prev_j.col,
                .robot2_from_row = prev_j.row,
                .robot2_col = pos_j.col,
                .robot2_row = pos_j.row,
            };
          }

          if (segments_intersect_strict(prev_i, pos_i, prev_j, pos_j)) {
            return Conflict {
                .type = "edge",
                .robot1 = robot_i,
                .robot2 = robot_j,
                .t = t,
                .robot1_from_col = prev_i.col,
                .robot1_from_row = prev_i.row,
                .robot1_col = pos_i.col,
                .robot1_row = pos_i.row,
                .robot2_from_col = prev_j.col,
                .robot2_from_row = prev_j.row,
                .robot2_col = pos_j.col,
                .robot2_row = pos_j.row,
            };
          }
        }
      }
    }
  }

  return std::nullopt;
}

}  // namespace

WarehouseCore::WarehouseCore() {
  reset();
}

void WarehouseCore::reset(std::uint32_t seed) {
  seed_ = seed;
  speed_multiplier_ = 1.0;
  speed_tick_accumulator_ = 0.0;
  paused_ = false;
  current_tick_ = 0;
  package_counter_ = 0;
  order_counter_ = 0;
  task_counter_ = 0;
  generator_.seed(seed_);
  next_inbound_tick_ = next_event_interval_ticks(kInboundMeanIntervalSeconds);
  next_outbound_tick_ = next_event_interval_ticks(kOutboundMeanIntervalSeconds);
  popularity_.clear();
  packages_.clear();
  inbound_queue_.clear();
  outbound_queue_.clear();
  waiting_inbound_.clear();
  waiting_outbound_.clear();
  tasks_.clear();
  robots_.clear();
  event_log_.clear();
  primary_racks_.clear();
  buffer_racks_.clear();
  parking_spots_.clear();
  navigability_grid_.clear();
  metrics_ = {};

  build_layout();
  seed_initial_state();
  update_metrics_history();
}

void WarehouseCore::pause() {
  paused_ = true;
}

void WarehouseCore::resume() {
  paused_ = false;
}

void WarehouseCore::set_speed(double speed) {
  speed_multiplier_ = std::max(0.1, speed);
}

bool WarehouseCore::is_paused() const {
  return paused_;
}

double WarehouseCore::speed() const {
  return speed_multiplier_;
}

void WarehouseCore::build_layout() {
  outbound_ = DockZone {.label = "OUTBOUND", .col_start = 19, .row_start = 0, .width = 3, .height = 5, .access_cell = {20, 1}};
  inbound_ = DockZone {.label = "INBOUND", .col_start = 19, .row_start = 14, .width = 3, .height = 5, .access_cell = {20, 16}};
  parking_spots_ = {{21, 7}, {21, 8}, {21, 9}, {21, 10}, {21, 11}};

  for (std::size_t index = 0; index < parking_spots_.size(); ++index) {
    robots_.push_back(RobotRecord {
        .id = static_cast<int>(index),
        .color = kRobotColors[index],
        .state = "IDLE",
        .cell = parking_spots_[index],
        .home_cell = parking_spots_[index],
    });
  }

  for (std::size_t index = 0; index < kRackDefinitions.size(); ++index) {
    const auto& definition = kRackDefinitions[index];
    Rack rack;
    rack.id = std::string(definition.id);
    rack.label = std::string(definition.label);
    rack.item_type = std::string(definition.item_type);
    rack.position_id = rack.id;
    rack.index = definition.is_buffer ? static_cast<int>(index - 10) : static_cast<int>(index);
    rack.col_start = definition.col_start;
    rack.row_start = definition.row_start;
    rack.col_end = definition.col_start + 1;
    rack.row_end = definition.row_start + 4;
    rack.is_buffer = definition.is_buffer;
    rack.distance_to_outbound = manhattan_distance({rack.col_end + 1, rack.row_start + 2}, outbound_.access_cell);

    for (int slot_index = 0; slot_index < 5; ++slot_index) {
      const Cell visual_cell {rack.col_start, rack.row_start + slot_index};
      const std::vector<Cell> access_cells = {{rack.col_start - 1, visual_cell.row}, {rack.col_end + 1, visual_cell.row}};
      rack.slot_cells.push_back(visual_cell);
      rack.slot_access_cells.push_back(access_cells);
      rack.slots.push_back(Slot {
          .id = rack.id + "-" + std::to_string(slot_index),
          .rack_id = rack.id,
          .label = rack.label,
          .index = slot_index,
          .item_type = rack.item_type,
          .visual_cell = visual_cell,
          .cell = access_cells[1],
          .access_cells = access_cells,
      });
    }

    if (rack.is_buffer) {
      buffer_racks_.push_back(rack);
    } else {
      primary_racks_.push_back(rack);
    }
  }

  build_navigability_grid();
}

void WarehouseCore::build_navigability_grid() {
  navigability_grid_ = std::vector<std::vector<bool>>(
      static_cast<std::size_t>(grid_height_),
      std::vector<bool>(static_cast<std::size_t>(grid_width_), false));

  for (int row = 0; row < grid_height_; ++row) {
    for (int col = 0; col < grid_width_; ++col) {
      navigability_grid_[static_cast<std::size_t>(row)][static_cast<std::size_t>(col)] =
          row > 0 && row < grid_height_ - 1 && col > 0 && col < grid_width_ - 1;
    }
  }

  auto mark_rack = [&](const Rack& rack) {
    for (int row = rack.row_start; row <= rack.row_end; ++row) {
      for (int col = rack.col_start; col <= rack.col_end; ++col) {
        navigability_grid_[static_cast<std::size_t>(row)][static_cast<std::size_t>(col)] = false;
      }
    }
    for (const auto& access_pair : rack.slot_access_cells) {
      for (const auto& access_cell : access_pair) {
        navigability_grid_[static_cast<std::size_t>(access_cell.row)][static_cast<std::size_t>(access_cell.col)] = true;
      }
    }
  };

  for (const auto& rack : primary_racks_) {
    mark_rack(rack);
  }
  for (const auto& rack : buffer_racks_) {
    mark_rack(rack);
  }

  auto mark_dock = [&](const DockZone& zone) {
    for (int row = zone.row_start; row < zone.row_start + zone.height; ++row) {
      for (int col = zone.col_start; col < zone.col_start + zone.width; ++col) {
        navigability_grid_[static_cast<std::size_t>(row)][static_cast<std::size_t>(col)] = true;
      }
    }
    navigability_grid_[static_cast<std::size_t>(zone.access_cell.row)][static_cast<std::size_t>(zone.access_cell.col)] = true;
  };

  mark_dock(outbound_);
  mark_dock(inbound_);

  for (const auto& spot : parking_spots_) {
    navigability_grid_[static_cast<std::size_t>(spot.row)][static_cast<std::size_t>(spot.col)] = true;
  }
}

void WarehouseCore::seed_initial_state() {
  std::uniform_int_distribution<int> popularity_dist(1, 100);
  for (const auto* item_type : kItemTypes) {
    popularity_.emplace(item_type, popularity_dist(generator_));
  }

  std::vector<std::pair<std::string, int>> popularity_entries(popularity_.begin(), popularity_.end());
  std::sort(popularity_entries.begin(), popularity_entries.end(), [](const auto& lhs, const auto& rhs) {
    return lhs.second > rhs.second;
  });

  for (std::size_t index = 0; index < popularity_entries.size(); ++index) {
    const auto& item_type = popularity_entries[index].first;
    for (auto& rack : primary_racks_) {
      if (rack.item_type == item_type) {
        rack.popularity_rank = static_cast<int>(index) + 1;
      }
    }
  }

  update_slotting_metrics();

  for (auto& rack : primary_racks_) {
    for (int slot_index = 0; slot_index < kInitialStockPerRack; ++slot_index) {
      PackageRecord package_record {
          .id = next_package_id(),
          .item_type = rack.item_type,
          .location = "rack",
          .slot_id = rack.slots[static_cast<std::size_t>(slot_index)].id,
          .created_at = current_tick_,
      };
      packages_[package_record.id] = package_record;
      fill_slot(rack.slots[static_cast<std::size_t>(slot_index)].id, package_record);
    }
  }

  for (int index = 0; index < kInitialInboundQueue; ++index) {
    PackageRecord package_record {
        .id = next_package_id(),
        .item_type = weighted_random_item(),
        .location = "inbound",
        .created_at = current_tick_,
    };
    packages_[package_record.id] = package_record;
    inbound_queue_.push_back(package_record);
    metrics_.inbound_received += 1;
  }

  push_event("info", "system", "Native C++ simulation core initialized");
}

void WarehouseCore::step(int ticks) {
  if (paused_) {
    return;
  }

  speed_tick_accumulator_ += static_cast<double>(ticks) * speed_multiplier_;
  while (speed_tick_accumulator_ >= 1.0) {
    simulation_step();
    speed_tick_accumulator_ -= 1.0;
  }
}

void WarehouseCore::simulation_step() {
  current_tick_ += 1;

  while (current_tick_ >= next_inbound_tick_) {
    apply_generated_inbound_event();
    next_inbound_tick_ += next_event_interval_ticks(kInboundMeanIntervalSeconds);
  }

  while (current_tick_ >= next_outbound_tick_) {
    apply_generated_outbound_event();
    next_outbound_tick_ += next_event_interval_ticks(kOutboundMeanIntervalSeconds);
  }

  fleet_manager_tick();
  for (auto& robot : robots_) {
    robot_tick(robot);
  }
  fleet_manager_tick();
  update_metrics_history();
}

void WarehouseCore::apply_generated_inbound_event() {
  PackageRecord package_record {
      .id = next_package_id(),
      .item_type = weighted_random_item(),
      .location = "inbound",
      .created_at = current_tick_,
  };
  packages_[package_record.id] = package_record;
  inbound_queue_.push_back(package_record);
  metrics_.inbound_received += 1;
  push_event("info", "inbound", "Inbound arrival: Item " + package_record.item_type + " (" + package_record.id + ")");
}

void WarehouseCore::apply_generated_outbound_event() {
  OrderRecord order {
      .id = next_order_id(),
      .item_type = weighted_random_item(),
      .created_at = current_tick_,
  };
  outbound_queue_.push_back(order);
  push_event("info", "outbound", "Outbound order: Item " + order.item_type + " (" + order.id + ")");
}

void WarehouseCore::update_slotting_metrics() {
  metrics_.weighted_assigned_distance = 0.0;
  double total_weight = 0.0;
  double average_distance_sum = 0.0;
  for (const auto& rack : primary_racks_) {
    const double popularity = static_cast<double>(popularity_[rack.item_type]);
    metrics_.weighted_assigned_distance += popularity * rack.distance_to_outbound;
    total_weight += popularity;
    average_distance_sum += rack.distance_to_outbound;
  }
  metrics_.random_baseline_distance =
      primary_racks_.empty() ? 0.0 : (average_distance_sum / static_cast<double>(primary_racks_.size())) * total_weight;
  metrics_.gain_percent =
      metrics_.random_baseline_distance > 0.0
          ? ((metrics_.random_baseline_distance - metrics_.weighted_assigned_distance) / metrics_.random_baseline_distance) * 100.0
          : 0.0;
}

void WarehouseCore::update_rack_stock_levels() {
  for (auto& rack : primary_racks_) {
    rack.stock_level = static_cast<int>(std::count_if(rack.slots.begin(), rack.slots.end(), [](const Slot& slot) {
      return !slot.package_id.empty();
    }));
  }
  for (auto& rack : buffer_racks_) {
    rack.stock_level = static_cast<int>(std::count_if(rack.slots.begin(), rack.slots.end(), [](const Slot& slot) {
      return !slot.package_id.empty();
    }));
  }
}

Slot* WarehouseCore::get_slot(const std::string& slot_id) {
  for (auto& rack : primary_racks_) {
    for (auto& slot : rack.slots) {
      if (slot.id == slot_id) {
        return &slot;
      }
    }
  }
  for (auto& rack : buffer_racks_) {
    for (auto& slot : rack.slots) {
      if (slot.id == slot_id) {
        return &slot;
      }
    }
  }
  return nullptr;
}

Rack* WarehouseCore::get_rack(const std::string& rack_id) {
  for (auto& rack : primary_racks_) {
    if (rack.id == rack_id) {
      return &rack;
    }
  }
  for (auto& rack : buffer_racks_) {
    if (rack.id == rack_id) {
      return &rack;
    }
  }
  return nullptr;
}

TaskRecord* WarehouseCore::get_task(const std::string& task_id) {
  for (auto& task : tasks_) {
    if (task.id == task_id) {
      return &task;
    }
  }
  return nullptr;
}

const TaskRecord* WarehouseCore::get_task(const std::string& task_id) const {
  for (const auto& task : tasks_) {
    if (task.id == task_id) {
      return &task;
    }
  }
  return nullptr;
}

PackageRecord* WarehouseCore::get_package(const std::string& package_id) {
  const auto it = packages_.find(package_id);
  if (it == packages_.end()) {
    return nullptr;
  }
  return &it->second;
}

Slot* WarehouseCore::find_storage_slot(const std::string& item_type) {
  for (auto& rack : primary_racks_) {
    if (rack.item_type != item_type) {
      continue;
    }
    for (auto& slot : rack.slots) {
      if (slot.package_id.empty() && !slot.reserved) {
        return &slot;
      }
    }
  }

  for (auto& rack : buffer_racks_) {
    for (auto& slot : rack.slots) {
      if (slot.package_id.empty() && !slot.reserved) {
        return &slot;
      }
    }
  }
  return nullptr;
}

Slot* WarehouseCore::find_item_slot(const std::string& item_type) {
  for (auto& rack : primary_racks_) {
    if (rack.item_type != item_type) {
      continue;
    }
    for (auto it = rack.slots.rbegin(); it != rack.slots.rend(); ++it) {
      if (!it->package_id.empty() && !it->reserved) {
        return &(*it);
      }
    }
  }

  for (auto& rack : buffer_racks_) {
    for (auto& slot : rack.slots) {
      if (!slot.package_id.empty() && slot.item_type == item_type && !slot.reserved) {
        return &slot;
      }
    }
  }
  return nullptr;
}

Slot* WarehouseCore::find_buffer_item(const std::string& item_type) {
  for (auto& rack : buffer_racks_) {
    for (auto& slot : rack.slots) {
      if (!slot.package_id.empty() && slot.item_type == item_type && !slot.reserved) {
        return &slot;
      }
    }
  }
  return nullptr;
}

Slot* WarehouseCore::find_empty_slot_in_rack(const std::string& rack_id) {
  Rack* rack = get_rack(rack_id);
  if (rack == nullptr) {
    return nullptr;
  }
  for (auto& slot : rack->slots) {
    if (slot.package_id.empty() && !slot.reserved) {
      return &slot;
    }
  }
  return nullptr;
}

bool WarehouseCore::reserve_slot(const std::string& slot_id, const std::string& package_id) {
  Slot* slot = get_slot(slot_id);
  if (slot == nullptr) {
    return false;
  }
  slot->reserved = true;
  slot->reserved_package_id = package_id;
  return true;
}

bool WarehouseCore::release_slot_reservation(const std::string& slot_id) {
  Slot* slot = get_slot(slot_id);
  if (slot == nullptr) {
    return false;
  }
  slot->reserved = false;
  slot->reserved_package_id.clear();
  return true;
}

bool WarehouseCore::fill_slot(const std::string& slot_id, const PackageRecord& package_record) {
  Slot* slot = get_slot(slot_id);
  if (slot == nullptr) {
    return false;
  }
  slot->package_id = package_record.id;
  slot->item_type = package_record.item_type;
  slot->reserved = false;
  slot->reserved_package_id.clear();
  update_rack_stock_levels();
  return true;
}

bool WarehouseCore::clear_slot(const std::string& slot_id) {
  Slot* slot = get_slot(slot_id);
  if (slot == nullptr) {
    return false;
  }
  slot->package_id.clear();
  slot->reserved = false;
  slot->reserved_package_id.clear();
  update_rack_stock_levels();
  return true;
}

bool WarehouseCore::task_exists_for_package(const std::string& package_id) const {
  return std::any_of(tasks_.begin(), tasks_.end(), [&](const TaskRecord& task) {
    return task.status != "COMPLETE" && task.package_id == package_id;
  });
}

bool WarehouseCore::task_exists_for_order(const std::string& order_id) const {
  return std::any_of(tasks_.begin(), tasks_.end(), [&](const TaskRecord& task) {
    return task.status != "COMPLETE" && task.order_id == order_id;
  });
}

int WarehouseCore::active_task_count() const {
  return static_cast<int>(std::count_if(tasks_.begin(), tasks_.end(), [](const TaskRecord& task) {
    return task.status != "COMPLETE";
  }));
}

void WarehouseCore::ensure_waiting_inbound(const PackageRecord& item) {
  const auto it = std::find_if(waiting_inbound_.begin(), waiting_inbound_.end(), [&](const PackageRecord& entry) {
    return entry.id == item.id;
  });
  if (it == waiting_inbound_.end()) {
    waiting_inbound_.push_back(item);
  }
}

void WarehouseCore::ensure_waiting_outbound(const OrderRecord& item) {
  const auto it = std::find_if(waiting_outbound_.begin(), waiting_outbound_.end(), [&](const OrderRecord& entry) {
    return entry.id == item.id;
  });
  if (it == waiting_outbound_.end()) {
    waiting_outbound_.push_back(item);
  }
}

void WarehouseCore::remove_waiting_inbound(const std::string& id) {
  waiting_inbound_.erase(std::remove_if(waiting_inbound_.begin(), waiting_inbound_.end(), [&](const PackageRecord& item) {
    return item.id == id;
  }), waiting_inbound_.end());
}

void WarehouseCore::remove_waiting_outbound(const std::string& id) {
  waiting_outbound_.erase(std::remove_if(waiting_outbound_.begin(), waiting_outbound_.end(), [&](const OrderRecord& item) {
    return item.id == id;
  }), waiting_outbound_.end());
}

void WarehouseCore::generate_store_tasks() {
  for (auto& pkg : inbound_queue_) {
    if (task_exists_for_package(pkg.id)) {
      continue;
    }

    Slot* target_slot = find_storage_slot(pkg.item_type);
    if (target_slot == nullptr) {
      pkg.waiting_for_slot = true;
      ensure_waiting_inbound(pkg);
      if (!pkg.waiting_logged) {
        push_event("warning", "storage", "Storage full: inbound package " + pkg.id + " (" + pkg.item_type + ") is waiting at the dock");
        pkg.waiting_logged = true;
      }
      continue;
    }

    pkg.waiting_for_slot = false;
    pkg.waiting_logged = false;
    remove_waiting_inbound(pkg.id);
    reserve_slot(target_slot->id, pkg.id);

    tasks_.push_back(TaskRecord {
        .id = next_task_id(),
        .type = "STORE",
        .item_type = pkg.item_type,
        .package_id = pkg.id,
        .pickup_cell = inbound_.access_cell,
        .deposit_cell = target_slot->cell,
        .deposit_options = target_slot->access_cells,
        .target_slot_id = target_slot->id,
        .created_at = current_tick_,
    });
  }
}

void WarehouseCore::generate_cross_dock_tasks() {
  for (const auto& order : outbound_queue_) {
    if (task_exists_for_order(order.id)) {
      continue;
    }

    auto package_it = std::find_if(inbound_queue_.begin(), inbound_queue_.end(), [&](const PackageRecord& pkg) {
      return pkg.item_type == order.item_type && !task_exists_for_package(pkg.id);
    });
    if (package_it == inbound_queue_.end()) {
      continue;
    }

    tasks_.push_back(TaskRecord {
        .id = next_task_id(),
        .type = "CROSS_DOCK",
        .item_type = order.item_type,
        .package_id = package_it->id,
        .order_id = order.id,
        .pickup_cell = inbound_.access_cell,
        .deposit_cell = outbound_.access_cell,
        .created_at = current_tick_,
    });
  }
}

void WarehouseCore::generate_retrieve_tasks() {
  for (auto& order : outbound_queue_) {
    if (task_exists_for_order(order.id)) {
      continue;
    }

    Slot* source_slot = find_item_slot(order.item_type);
    if (source_slot == nullptr) {
      order.waiting_for_stock = true;
      ensure_waiting_outbound(order);
      if (!order.waiting_logged) {
        push_event("error", "orders", "Rack " + order.item_type + " empty: outbound order " + order.id + " queued");
        order.waiting_logged = true;
      }
      continue;
    }

    order.waiting_for_stock = false;
    order.waiting_logged = false;
    remove_waiting_outbound(order.id);
    reserve_slot(source_slot->id, "");

    tasks_.push_back(TaskRecord {
        .id = next_task_id(),
        .type = "RETRIEVE",
        .item_type = order.item_type,
        .package_id = source_slot->package_id,
        .order_id = order.id,
        .source_slot_id = source_slot->id,
        .pickup_cell = source_slot->cell,
        .deposit_cell = outbound_.access_cell,
        .pickup_options = source_slot->access_cells,
        .created_at = current_tick_,
    });
  }
}

std::optional<Cell> WarehouseCore::nearest_cell_from(const Cell& origin, const std::vector<Cell>& candidates) const {
  if (candidates.empty()) {
    return std::nullopt;
  }

  auto best = candidates.front();
  auto best_distance = manhattan_distance(origin, best);
  for (const auto& candidate : candidates) {
    const auto distance = manhattan_distance(origin, candidate);
    if (distance < best_distance) {
      best = candidate;
      best_distance = distance;
    }
  }
  return best;
}

RobotRecord* WarehouseCore::nearest_robot(const std::vector<RobotRecord*>& robots, const std::vector<Cell>& targets) const {
  if (robots.empty() || targets.empty()) {
    return nullptr;
  }

  auto score = [&](const RobotRecord* robot) {
    double best = manhattan_distance(robot->cell, targets.front());
    for (const auto& target : targets) {
      best = std::min(best, manhattan_distance(robot->cell, target));
    }
    return best;
  };

  RobotRecord* best_robot = robots.front();
  double best_score = score(best_robot);
  for (RobotRecord* robot : robots) {
    const auto current_score = score(robot);
    if (current_score < best_score) {
      best_robot = robot;
      best_score = current_score;
    }
  }
  return best_robot;
}

void WarehouseCore::assign_task_to_robot(TaskRecord& task, RobotRecord& robot) {
  if (!task.pickup_options.empty()) {
    const auto pickup = nearest_cell_from(robot.cell, task.pickup_options);
    if (pickup.has_value()) {
      task.pickup_cell = *pickup;
    }
  }
  if (!task.deposit_options.empty()) {
    const auto deposit = nearest_cell_from(task.pickup_cell, task.deposit_options);
    if (deposit.has_value()) {
      task.deposit_cell = *deposit;
    }
  }
  task.assigned_robot_id = robot.id;
  task.assigned_at = current_tick_;
  task.status = "ASSIGNED";
  robot.task_id = task.id;
  robot.state = "MOVING_TO_PICKUP";
  robot.path.clear();
  robot.planned_path.clear();
  robot.move_timer = 0;
}

bool WarehouseCore::park_idle_robots() {
  bool parked_any = false;
  for (auto& robot : robots_) {
    if (robot.state != "IDLE" || !robot.task_id.empty()) {
      continue;
    }

    if (std::any_of(parking_spots_.begin(), parking_spots_.end(), [&](const Cell& spot) { return same_cell(spot, robot.cell); })) {
      continue;
    }

    std::vector<Cell> available_spots;
    for (const auto& spot : parking_spots_) {
      bool reserved = false;
      for (const auto& other_robot : robots_) {
        if (other_robot.id == robot.id) {
          continue;
        }
        if (same_cell(other_robot.cell, spot)) {
          reserved = true;
          break;
        }
        const TaskRecord* other_task = get_task(other_robot.task_id);
        if (other_task != nullptr && other_task->type == "PARK" && same_cell(other_task->pickup_cell, spot)) {
          reserved = true;
          break;
        }
      }
      if (!reserved) {
        available_spots.push_back(spot);
      }
    }

    if (available_spots.empty()) {
      continue;
    }

    const auto parking_spot = nearest_cell_from(robot.cell, available_spots);
    if (!parking_spot.has_value()) {
      continue;
    }

    TaskRecord task {
        .id = "park_" + std::to_string(robot.id) + "_" + std::to_string(current_tick_),
        .type = "PARK",
        .pickup_cell = *parking_spot,
        .assigned_robot_id = robot.id,
        .status = "ASSIGNED",
        .created_at = current_tick_,
        .assigned_at = current_tick_,
    };
    tasks_.push_back(task);
    robot.task_id = task.id;
    robot.state = "MOVING_TO_PICKUP";
    robot.path.clear();
    robot.planned_path.clear();
    robot.move_timer = 0;
    parked_any = true;
  }
  return parked_any;
}

std::optional<Cell> WarehouseCore::goal_for_robot(const RobotRecord& robot) const {
  const TaskRecord* task = get_task(robot.task_id);
  if (task == nullptr) {
    return std::nullopt;
  }
  if (robot.state == "MOVING_TO_DEPOSIT") {
    return task->deposit_cell;
  }
  return task->pickup_cell;
}

std::vector<Cell> WarehouseCore::a_star(const Cell& start, const Cell& goal, const std::vector<Constraint>& constraints) const {
  auto is_inside = [&](int col, int row) {
    return col >= 0 && row >= 0 && col < grid_width_ && row < grid_height_;
  };
  auto is_navigable = [&](int col, int row) {
    return is_inside(col, row) && navigability_grid_[static_cast<std::size_t>(row)][static_cast<std::size_t>(col)];
  };
  auto state_key = [](int col, int row, int t) {
    return std::to_string(col) + "," + std::to_string(row) + "," + std::to_string(t);
  };
  auto is_constrained = [&](int col, int row, int t) {
    return std::any_of(constraints.begin(), constraints.end(), [&](const Constraint& constraint) {
      return !constraint.is_edge && constraint.col == col && constraint.row == row && constraint.t == t;
    });
  };
  auto is_edge_constrained = [&](int from_col, int from_row, int to_col, int to_row, int t) {
    return std::any_of(constraints.begin(), constraints.end(), [&](const Constraint& constraint) {
      return constraint.is_edge && constraint.t == t && constraint.from_col == from_col && constraint.from_row == from_row &&
             constraint.to_col == to_col && constraint.to_row == to_row;
    });
  };

  if (!is_navigable(start.col, start.row) || !is_navigable(goal.col, goal.row)) {
    return {};
  }

  struct SearchNode {
    int col {};
    int row {};
    int t {};
    double g {};
    double h {};
    std::shared_ptr<SearchNode> parent;
  };

  struct CompareNode {
    bool operator()(const std::shared_ptr<SearchNode>& lhs, const std::shared_ptr<SearchNode>& rhs) const {
      return (lhs->g + lhs->h) > (rhs->g + rhs->h);
    }
  };

  std::priority_queue<std::shared_ptr<SearchNode>, std::vector<std::shared_ptr<SearchNode>>, CompareNode> open;
  std::unordered_map<std::string, double> best_cost;
  std::set<std::string> closed;
  int max_constraint_time = 0;
  for (const auto& constraint : constraints) {
    max_constraint_time = std::max(max_constraint_time, constraint.t);
  }
  const int max_time = std::max(grid_width_ * grid_height_, max_constraint_time + grid_width_ + grid_height_);

  auto start_node = std::make_shared<SearchNode>();
  start_node->col = start.col;
  start_node->row = start.row;
  start_node->h = octile_distance(start, goal);
  open.push(start_node);
  best_cost[state_key(start.col, start.row, 0)] = 0.0;

  const std::array<std::tuple<int, int, double>, 9> directions {{
      {1, 0, 1.0},
      {-1, 0, 1.0},
      {0, 1, 1.0},
      {0, -1, 1.0},
      {1, 1, std::sqrt(2.0)},
      {1, -1, std::sqrt(2.0)},
      {-1, 1, std::sqrt(2.0)},
      {-1, -1, std::sqrt(2.0)},
      {0, 0, 1.0},
  }};

  while (!open.empty()) {
    auto current = open.top();
    open.pop();
    const std::string current_key = state_key(current->col, current->row, current->t);
    if (closed.contains(current_key)) {
      continue;
    }
    closed.insert(current_key);

    if (current->col == goal.col && current->row == goal.row && current->t >= max_constraint_time &&
        !is_constrained(current->col, current->row, current->t)) {
      std::vector<Cell> path;
      for (auto node = current; node != nullptr; node = node->parent) {
        path.push_back({node->col, node->row});
      }
      std::reverse(path.begin(), path.end());
      return path;
    }

    if (current->t > max_time) {
      continue;
    }

    for (const auto& [dcol, drow, cost] : directions) {
      const int next_col = current->col + dcol;
      const int next_row = current->row + drow;
      const int next_t = current->t + 1;

      if (!is_navigable(next_col, next_row)) {
        continue;
      }

      if (std::abs(dcol) == 1 && std::abs(drow) == 1) {
        if (!is_navigable(current->col + dcol, current->row) || !is_navigable(current->col, current->row + drow)) {
          continue;
        }
      }

      if (is_constrained(next_col, next_row, next_t) || is_edge_constrained(current->col, current->row, next_col, next_row, next_t)) {
        continue;
      }

      const double next_g = current->g + cost;
      const std::string next_key = state_key(next_col, next_row, next_t);
      const auto best_it = best_cost.find(next_key);
      if (best_it != best_cost.end() && best_it->second <= next_g) {
        continue;
      }
      best_cost[next_key] = next_g;

      auto next_node = std::make_shared<SearchNode>();
      next_node->col = next_col;
      next_node->row = next_row;
      next_node->t = next_t;
      next_node->g = next_g;
      next_node->h = octile_distance({next_col, next_row}, goal);
      next_node->parent = current;
      open.push(next_node);
    }
  }

  return {};
}

std::optional<std::unordered_map<int, std::vector<Cell>>> WarehouseCore::cbs_plan(
    const std::vector<RobotRecord*>& active_robots,
    const std::unordered_map<int, Cell>& goals) {
  CbsStats stats {};
  if (active_robots.empty()) {
    return std::unordered_map<int, std::vector<Cell>> {};
  }

  struct CbsNode {
    std::vector<Constraint> constraints;
    std::unordered_map<int, std::vector<Cell>> paths;
    int cost {};
  };
  struct CompareNode {
    bool operator()(const CbsNode& lhs, const CbsNode& rhs) const {
      return lhs.cost > rhs.cost;
    }
  };

  auto sum_path_lengths = [](const std::unordered_map<int, std::vector<Cell>>& paths) {
    int sum = 0;
    for (const auto& [_, path] : paths) {
      sum += static_cast<int>(path.size());
    }
    return sum;
  };

  CbsNode root;
  for (const auto* robot : active_robots) {
    const auto planned_path = a_star(robot->cell, goals.at(robot->id), {});
    if (planned_path.empty()) {
      return std::nullopt;
    }
    root.paths[robot->id] = planned_path;
    stats.longest_path = std::max(stats.longest_path, static_cast<int>(planned_path.size()));
  }
  root.cost = sum_path_lengths(root.paths);

  std::priority_queue<CbsNode, std::vector<CbsNode>, CompareNode> open;
  open.push(root);

  while (!open.empty() && stats.nodes_expanded < kMaxCbsExpansions) {
    auto node = open.top();
    open.pop();
    stats.nodes_expanded += 1;

    const auto conflict = find_first_conflict(node.paths);
    if (!conflict.has_value()) {
      metrics_.cbs_conflicts_resolved += stats.conflicts_resolved;
      metrics_.cbs_nodes_expanded_total += stats.nodes_expanded;
      metrics_.cbs_nodes_expanded_samples += 1;
      metrics_.avg_nodes_expanded =
          static_cast<double>(metrics_.cbs_nodes_expanded_total) / static_cast<double>(std::max(1, metrics_.cbs_nodes_expanded_samples));
      metrics_.longest_path = std::max(metrics_.longest_path, stats.longest_path);
      return node.paths;
    }

    stats.conflicts_resolved += 1;

    for (const int robot_id : {conflict->robot1, conflict->robot2}) {
      auto robot_it = std::find_if(active_robots.begin(), active_robots.end(), [&](const RobotRecord* candidate) {
        return candidate->id == robot_id;
      });
      if (robot_it == active_robots.end()) {
        continue;
      }

      Constraint constraint;
      constraint.robot_id = robot_id;
      constraint.t = conflict->t;
      if (conflict->type == "edge") {
        constraint.is_edge = true;
        if (robot_id == conflict->robot1) {
          constraint.from_col = conflict->robot1_from_col;
          constraint.from_row = conflict->robot1_from_row;
          constraint.to_col = conflict->robot1_col;
          constraint.to_row = conflict->robot1_row;
        } else {
          constraint.from_col = conflict->robot2_from_col;
          constraint.from_row = conflict->robot2_from_row;
          constraint.to_col = conflict->robot2_col;
          constraint.to_row = conflict->robot2_row;
        }
      } else {
        constraint.col = conflict->col;
        constraint.row = conflict->row;
      }

      CbsNode child = node;
      child.constraints.push_back(constraint);

      std::vector<Constraint> robot_constraints;
      for (const auto& candidate : child.constraints) {
        if (candidate.robot_id == robot_id) {
          robot_constraints.push_back(candidate);
        }
      }

      const auto replanned = a_star((*robot_it)->cell, goals.at(robot_id), robot_constraints);
      if (replanned.empty()) {
        continue;
      }
      child.paths[robot_id] = replanned;
      child.cost = sum_path_lengths(child.paths);
      stats.longest_path = std::max(stats.longest_path, static_cast<int>(replanned.size()));
      open.push(child);
    }
  }

  return std::nullopt;
}

void WarehouseCore::replan_all_robots() {
  std::vector<RobotRecord*> active_robots;
  for (auto& robot : robots_) {
    if (!robot.task_id.empty()) {
      active_robots.push_back(&robot);
    }
  }

  if (active_robots.empty()) {
    return;
  }

  std::unordered_map<int, Cell> goals;
  for (const auto* robot : active_robots) {
    const auto goal = goal_for_robot(*robot);
    if (!goal.has_value()) {
      continue;
    }
    goals.emplace(robot->id, *goal);
  }

  std::optional<std::unordered_map<int, std::vector<Cell>>> planned_paths;
  if (active_robots.size() == 1) {
    const auto path = a_star(active_robots.front()->cell, goals.at(active_robots.front()->id), {});
    if (!path.empty()) {
      planned_paths = std::unordered_map<int, std::vector<Cell>> {{active_robots.front()->id, path}};
      metrics_.longest_path = std::max(metrics_.longest_path, static_cast<int>(path.size()));
    }
  } else {
    planned_paths = cbs_plan(active_robots, goals);
  }

  if (!planned_paths.has_value()) {
    push_event("error", "planner", "CBS could not find a conflict-free plan for the active robots");
    return;
  }

  for (auto* robot : active_robots) {
    auto path = planned_paths->at(robot->id);
    robot->planned_path = path;
    if (robot->state == "PICKING" || robot->state == "DEPOSITING") {
      robot->path.clear();
      continue;
    }
    if (!path.empty()) {
      path.erase(path.begin());
    }
    robot->path = path;
  }
  metrics_.total_replans += 1;
}

void WarehouseCore::check_replenishment() {
  int active_replenishments = 0;
  for (const auto& task : tasks_) {
    if (task.type == "REPLENISH" && task.status != "COMPLETE") {
      active_replenishments += 1;
    }
  }
  if (active_replenishments >= kMaxSimultaneousReplenish) {
    return;
  }

  std::vector<Rack*> candidate_racks;
  for (auto& rack : primary_racks_) {
    const bool has_existing = std::any_of(tasks_.begin(), tasks_.end(), [&](const TaskRecord& task) {
      return task.type == "REPLENISH" && task.status != "COMPLETE" && task.target_rack_id == rack.id;
    });
    if (has_existing) {
      continue;
    }
    if (find_buffer_item(rack.item_type) == nullptr) {
      continue;
    }
    if (find_empty_slot_in_rack(rack.id) == nullptr) {
      continue;
    }
    candidate_racks.push_back(&rack);
  }

  std::sort(candidate_racks.begin(), candidate_racks.end(), [](const Rack* lhs, const Rack* rhs) {
    return lhs->stock_level < rhs->stock_level || (lhs->stock_level == rhs->stock_level && lhs->index < rhs->index);
  });

  for (Rack* rack : candidate_racks) {
    if (active_replenishments >= kMaxSimultaneousReplenish) {
      break;
    }

    Slot* buffer_slot = find_buffer_item(rack->item_type);
    Slot* target_slot = find_empty_slot_in_rack(rack->id);
    if (buffer_slot == nullptr || target_slot == nullptr) {
      continue;
    }

    reserve_slot(buffer_slot->id, "");
    reserve_slot(target_slot->id, buffer_slot->package_id);

    tasks_.push_back(TaskRecord {
        .id = next_task_id(),
        .type = "REPLENISH",
        .item_type = rack->item_type,
        .package_id = buffer_slot->package_id,
        .source_slot_id = buffer_slot->id,
        .target_slot_id = target_slot->id,
        .target_rack_id = rack->id,
        .pickup_cell = buffer_slot->cell,
        .deposit_cell = target_slot->cell,
        .pickup_options = buffer_slot->access_cells,
        .deposit_options = target_slot->access_cells,
        .created_at = current_tick_,
    });

    push_event(rack->stock_level <= kReplenishmentThreshold ? "warning" : "info", "replenishment",
               rack->stock_level <= kReplenishmentThreshold
                   ? "Replenishment triggered: Item " + rack->item_type + " (rack " + rack->id + " at " + std::to_string(rack->stock_level) + "/5)"
                   : "Buffer return triggered: Item " + rack->item_type + " moved from buffer back to rack " + rack->id);
    active_replenishments += 1;
  }
}

void WarehouseCore::fleet_manager_tick() {
  if (active_task_count() < kMaxTasksInFlight) {
    generate_cross_dock_tasks();
    generate_retrieve_tasks();
    generate_store_tasks();
  }

  if (current_tick_ % 10 == 0) {
    check_replenishment();
  }

  std::vector<RobotRecord*> idle_robots;
  for (auto& robot : robots_) {
    if (robot.state == "IDLE" && robot.task_id.empty()) {
      idle_robots.push_back(&robot);
    }
  }

  if (!idle_robots.empty()) {
    std::vector<TaskRecord*> pending_tasks;
    for (auto& task : tasks_) {
      if (task.status == "PENDING") {
        pending_tasks.push_back(&task);
      }
    }

    std::sort(pending_tasks.begin(), pending_tasks.end(), [](const TaskRecord* lhs, const TaskRecord* rhs) {
      auto priority = [](const std::string& type) {
        if (type == "CROSS_DOCK") {
          return 0;
        }
        if (type == "RETRIEVE") {
          return 1;
        }
        if (type == "STORE") {
          return 2;
        }
        return 3;
      };
      const int delta = priority(lhs->type) - priority(rhs->type);
      return delta != 0 ? delta < 0 : lhs->created_at < rhs->created_at;
    });

    std::set<int> assigned_robot_ids;
    bool assignments_changed = false;
    for (TaskRecord* task : pending_tasks) {
      std::vector<RobotRecord*> available;
      for (RobotRecord* robot : idle_robots) {
        if (!assigned_robot_ids.contains(robot->id)) {
          available.push_back(robot);
        }
      }
      if (available.empty()) {
        break;
      }
      std::vector<Cell> candidates = task->pickup_options.empty() ? std::vector<Cell> {task->pickup_cell} : task->pickup_options;
      RobotRecord* robot = nearest_robot(available, candidates);
      if (robot == nullptr) {
        continue;
      }
      assign_task_to_robot(*task, *robot);
      assigned_robot_ids.insert(robot->id);
      assignments_changed = true;
    }

    if (!assignments_changed && std::none_of(tasks_.begin(), tasks_.end(), [](const TaskRecord& task) { return task.status == "PENDING"; })) {
      assignments_changed = park_idle_robots();
    }

    if (assignments_changed) {
      replan_all_robots();
    }
  } else {
    replan_all_robots();
  }
}

PackageRecord* WarehouseCore::claim_package(RobotRecord& robot, const TaskRecord& task) {
  if (task.type == "STORE" || task.type == "CROSS_DOCK") {
    auto inbound_it = std::find_if(inbound_queue_.begin(), inbound_queue_.end(), [&](const PackageRecord& pkg) {
      return pkg.id == task.package_id;
    });
    if (inbound_it != inbound_queue_.end()) {
      inbound_queue_.erase(inbound_it);
    }
    remove_waiting_inbound(task.package_id);
    PackageRecord* package = get_package(task.package_id);
    if (package != nullptr) {
      package->location = "robot";
      package->robot_id = robot.id;
    }
    return package;
  }

  if (task.type == "RETRIEVE" || task.type == "REPLENISH") {
    clear_slot(task.source_slot_id);
    PackageRecord* package = get_package(task.package_id);
    if (package != nullptr) {
      package->location = "robot";
      package->robot_id = robot.id;
    }
    return package;
  }

  return nullptr;
}

void WarehouseCore::complete_task(RobotRecord& robot, TaskRecord& task) {
  if (robot.carrying_package_id.empty()) {
    return;
  }

  PackageRecord* package = get_package(robot.carrying_package_id);
  if (package == nullptr) {
    return;
  }

  if (task.type == "STORE" || task.type == "REPLENISH") {
    fill_slot(task.target_slot_id, *package);
    Slot* target_slot = get_slot(task.target_slot_id);
    package->location = task.target_slot_id.rfind("BUF", 0) == 0 ? "buffer" : "rack";
    package->slot_id = task.target_slot_id;
    package->robot_id = -1;
    if (target_slot != nullptr) {
      package->item_type = target_slot->item_type;
    }
  }

  if (task.type == "RETRIEVE" || task.type == "CROSS_DOCK") {
    outbound_queue_.erase(std::remove_if(outbound_queue_.begin(), outbound_queue_.end(), [&](const OrderRecord& order) {
      return order.id == task.order_id;
    }), outbound_queue_.end());
    remove_waiting_outbound(task.order_id);
    metrics_.outbound_completed += 1;
    metrics_.total_throughput += 1;
    metrics_.completed_outbound_ticks.push_back(current_tick_);
    packages_.erase(task.package_id);
  }

  if (task.type == "REPLENISH") {
    metrics_.replenishments_completed += 1;
  }

  task.status = "COMPLETE";
  task.completed_at = current_tick_;
  robot.tasks_completed += 1;

  if (task.type == "STORE") {
    push_event("success", "task", "R" + std::to_string(robot.id) + " stored Item " + task.item_type + " (" + task.package_id + ") at " + task.target_slot_id);
  } else if (task.type == "RETRIEVE") {
    push_event("success", "task", "R" + std::to_string(robot.id) + " retrieved Item " + task.item_type + " (" + task.package_id + ") from " + task.source_slot_id + " to outbound dock");
  } else if (task.type == "CROSS_DOCK") {
    push_event("success", "task", "R" + std::to_string(robot.id) + " cross-docked Item " + task.item_type + " (" + task.package_id + ") from inbound to outbound");
  } else if (task.type == "REPLENISH") {
    push_event("warning", "replenishment",
               "R" + std::to_string(robot.id) + " replenished Item " + task.item_type + " (" + task.package_id + ") from " + task.source_slot_id + " to " + task.target_slot_id);
  }
}

void WarehouseCore::advance_along_path(RobotRecord& robot) {
  robot.move_timer += 1;
  if (robot.move_timer >= kTicksPerCell) {
    robot.move_timer = 0;
    if (!robot.path.empty()) {
      const Cell next_cell = robot.path.front();
      robot.path.erase(robot.path.begin());
      robot.cell = next_cell;
      robot.total_distance_traveled += 1;
      metrics_.total_robot_distance += 1;
    }
  }
}

void WarehouseCore::robot_tick(RobotRecord& robot) {
  if (robot.state != "IDLE") {
    robot.busy_ticks += 1;
  }

  if (robot.state == "IDLE") {
    return;
  }

  TaskRecord* task = get_task(robot.task_id);
  if (task == nullptr) {
    robot.state = "IDLE";
    robot.task_id.clear();
    robot.path.clear();
    robot.planned_path.clear();
    return;
  }

  if (robot.state == "MOVING_TO_PICKUP") {
    if (robot.path.empty()) {
      if (task->type == "PARK") {
        task->status = "COMPLETE";
        robot.task_id.clear();
        robot.state = "IDLE";
        robot.planned_path.clear();
        return;
      }
      robot.state = "PICKING";
      robot.action_timer = kPickupDurationTicks;
    } else {
      advance_along_path(robot);
    }
    return;
  }

  if (robot.state == "PICKING") {
    robot.action_timer -= 1;
    if (robot.action_timer <= 0) {
      PackageRecord* package = claim_package(robot, *task);
      robot.carrying_package_id = package != nullptr ? package->id : "";
      if (!task->deposit_options.empty()) {
        const auto deposit = nearest_cell_from(robot.cell, task->deposit_options);
        if (deposit.has_value()) {
          task->deposit_cell = *deposit;
        }
      }
      robot.state = "MOVING_TO_DEPOSIT";
      replan_all_robots();
    }
    return;
  }

  if (robot.state == "MOVING_TO_DEPOSIT") {
    if (robot.path.empty()) {
      robot.state = "DEPOSITING";
      robot.action_timer = kDepositDurationTicks;
    } else {
      advance_along_path(robot);
    }
    return;
  }

  if (robot.state == "DEPOSITING") {
    robot.action_timer -= 1;
    if (robot.action_timer <= 0) {
      complete_task(robot, *task);
      robot.carrying_package_id.clear();
      robot.task_id.clear();
      robot.state = "IDLE";
      robot.path.clear();
      robot.planned_path.clear();
      replan_all_robots();
    }
  }
}

void WarehouseCore::update_metrics_history() {
  const int throughput_window_start = current_tick_ - kThroughputWindowTicks;
  metrics_.completed_outbound_ticks.erase(
      std::remove_if(metrics_.completed_outbound_ticks.begin(), metrics_.completed_outbound_ticks.end(), [&](int tick) {
        return tick < throughput_window_start;
      }),
      metrics_.completed_outbound_ticks.end());

  const int packages_per_minute = static_cast<int>(metrics_.completed_outbound_ticks.size());
  int buffer_occupancy = 0;
  for (const auto& rack : buffer_racks_) {
    buffer_occupancy += rack.stock_level;
  }

  metrics_.packages_in_transit = static_cast<int>(std::count_if(robots_.begin(), robots_.end(), [](const RobotRecord& robot) {
    return !robot.carrying_package_id.empty();
  }));
  metrics_.robots_active = static_cast<int>(std::count_if(robots_.begin(), robots_.end(), [](const RobotRecord& robot) {
    return robot.state != "IDLE";
  }));
  metrics_.queue_depth_inbound = static_cast<int>(inbound_queue_.size());
  metrics_.queue_depth_outbound = static_cast<int>(outbound_queue_.size());
  metrics_.queue_depth_waiting_inbound = static_cast<int>(waiting_inbound_.size());
  metrics_.queue_depth_waiting_outbound = static_cast<int>(waiting_outbound_.size());
  metrics_.racks_at_threshold = static_cast<int>(std::count_if(primary_racks_.begin(), primary_racks_.end(), [](const Rack& rack) {
    return rack.stock_level <= kReplenishmentThreshold;
  }));

  if (current_tick_ % kMetricsSnapshotIntervalTicks == 0) {
    metrics_.throughput_history.push_back({static_cast<double>(current_tick_) / static_cast<double>(kTickRate), static_cast<double>(packages_per_minute)});
    if (metrics_.throughput_history.size() > 12) {
      metrics_.throughput_history.erase(metrics_.throughput_history.begin());
    }

    metrics_.buffer_utilization_history.push_back({static_cast<double>(current_tick_) / static_cast<double>(kTickRate), static_cast<double>(buffer_occupancy)});
    if (metrics_.buffer_utilization_history.size() > 12) {
      metrics_.buffer_utilization_history.erase(metrics_.buffer_utilization_history.begin());
    }
  }
}

void WarehouseCore::push_event(std::string level, std::string category, std::string message) {
  event_log_.insert(event_log_.begin(), EventRecord {
                                         .id = category + "_" + std::to_string(current_tick_) + "_" + std::to_string(event_log_.size()),
                                         .level = std::move(level),
                                         .category = std::move(category),
                                         .message = std::move(message),
                                         .tick = current_tick_,
                                         .time_seconds = static_cast<double>(current_tick_) / static_cast<double>(kTickRate),
                                     });
  if (event_log_.size() > kMaxEventLog) {
    event_log_.resize(kMaxEventLog);
  }
}

std::string WarehouseCore::weighted_random_item() {
  int total_weight = 0;
  for (const auto& [_, weight] : popularity_) {
    total_weight += weight;
  }
  if (total_weight <= 0) {
    return "A";
  }

  std::uniform_int_distribution<int> threshold_dist(1, total_weight);
  int threshold = threshold_dist(generator_);

  std::vector<std::string> keys;
  keys.reserve(popularity_.size());
  for (const auto& [key, _] : popularity_) {
    keys.push_back(key);
  }
  std::sort(keys.begin(), keys.end());

  for (const auto& key : keys) {
    threshold -= popularity_.at(key);
    if (threshold <= 0) {
      return key;
    }
  }
  return keys.back();
}

int WarehouseCore::next_event_interval_ticks(double mean_seconds) {
  std::uniform_real_distribution<double> unit_dist(0.0, 1.0);
  const double clamped = std::max(1e-9, 1.0 - unit_dist(generator_));
  return static_cast<int>(std::max(1.0, -std::log(clamped) * mean_seconds * static_cast<double>(kTickRate)));
}

std::string WarehouseCore::next_package_id() {
  package_counter_ += 1;
  std::ostringstream out;
  out << "pkg_" << std::setw(4) << std::setfill('0') << package_counter_;
  return out.str();
}

std::string WarehouseCore::next_order_id() {
  order_counter_ += 1;
  std::ostringstream out;
  out << "ord_" << std::setw(4) << std::setfill('0') << order_counter_;
  return out.str();
}

std::string WarehouseCore::next_task_id() {
  task_counter_ += 1;
  std::ostringstream out;
  out << "task_" << std::setw(4) << std::setfill('0') << task_counter_;
  return out.str();
}

std::string WarehouseCore::snapshot_warehouse_json() const {
  std::ostringstream out;
  out << R"({"width":)" << grid_width_
      << R"(,"height":)" << grid_height_
      << R"(,"cellSize":)" << cell_size_
      << R"(,"canvasWidth":)" << canvas_width_
      << R"(,"canvasHeight":)" << canvas_height_
      << R"(,"dockZones":{"outbound":{"label":"OUTBOUND","colStart":)" << outbound_.col_start
      << R"(,"rowStart":)" << outbound_.row_start
      << R"(,"width":)" << outbound_.width
      << R"(,"height":)" << outbound_.height
      << R"(,"accessCell":)" << cell_json(outbound_.access_cell)
      << R"(},"inbound":{"label":"INBOUND","colStart":)" << inbound_.col_start
      << R"(,"rowStart":)" << inbound_.row_start
      << R"(,"width":)" << inbound_.width
      << R"(,"height":)" << inbound_.height
      << R"(,"accessCell":)" << cell_json(inbound_.access_cell)
      << R"(}},"parkingSpots":)" << join_json<Cell>(parking_spots_, [](const Cell& cell) { return cell_json(cell); }) << "}";
  return out.str();
}

std::string WarehouseCore::snapshot_racks_json(const std::vector<Rack>& racks) const {
  return join_json<Rack>(racks, [](const Rack& rack) {
    std::ostringstream out;
    out << R"({"id":")" << rack.id
        << R"(","label":")" << rack.label
        << R"(","itemType":")" << rack.item_type
        << R"(","colStart":)" << rack.col_start
        << R"(,"rowStart":)" << rack.row_start
        << R"(,"colEnd":)" << rack.col_end
        << R"(,"rowEnd":)" << rack.row_end
        << R"(,"popularityRank":)" << rack.popularity_rank
        << R"(,"stockLevel":)" << rack.stock_level
        << R"(,"slots":)"
        << join_json<Slot>(rack.slots, [](const Slot& slot) {
             std::ostringstream slot_json;
             slot_json << R"({"index":)" << slot.index
                       << R"(,"itemType":")" << slot.item_type
                       << R"(","packageId":)";
             if (slot.package_id.empty()) {
               slot_json << "null";
             } else {
               slot_json << "\"" << slot.package_id << "\"";
             }
             slot_json << "}";
             return slot_json.str();
           })
        << "}";
    return out.str();
  });
}

std::string WarehouseCore::snapshot_queue_json(const std::vector<PackageRecord>& queue) const {
  return join_json<PackageRecord>(queue, [](const PackageRecord& item) {
    std::ostringstream out;
    out << R"({"id":")" << item.id << R"(","itemType":")" << item.item_type << R"("})";
    return out.str();
  });
}

std::string WarehouseCore::snapshot_orders_json(const std::vector<OrderRecord>& queue) const {
  return join_json<OrderRecord>(queue, [](const OrderRecord& item) {
    std::ostringstream out;
    out << R"({"id":")" << item.id << R"(","itemType":")" << item.item_type << R"("})";
    return out.str();
  });
}

std::string WarehouseCore::snapshot_robots_json() const {
  return join_json<RobotRecord>(robots_, [&](const RobotRecord& robot) {
    const TaskRecord* task = get_task(robot.task_id);
    const PackageRecord* package = robot.carrying_package_id.empty() ? nullptr : packages_.contains(robot.carrying_package_id) ? &packages_.at(robot.carrying_package_id) : nullptr;

    Cell next_cell = robot.cell;
    if ((robot.state == "MOVING_TO_PICKUP" || robot.state == "MOVING_TO_DEPOSIT") && !robot.path.empty()) {
      next_cell = robot.path.front();
    }
    const double progress =
        ((robot.state == "MOVING_TO_PICKUP" || robot.state == "MOVING_TO_DEPOSIT") && !robot.path.empty())
            ? static_cast<double>(robot.move_timer) / static_cast<double>(kTicksPerCell)
            : 0.0;

    const double start_x = robot.cell.col * cell_size_ + cell_size_ / 2.0;
    const double start_y = robot.cell.row * cell_size_ + cell_size_ / 2.0;
    const double end_x = next_cell.col * cell_size_ + cell_size_ / 2.0;
    const double end_y = next_cell.row * cell_size_ + cell_size_ / 2.0;
    const double pixel_x = lerp(start_x, end_x, progress);
    const double pixel_y = lerp(start_y, end_y, progress);

    std::vector<Cell> full_path = robot.planned_path;
    if (full_path.empty()) {
      full_path.push_back(robot.cell);
    }

    std::ostringstream out;
    out << R"({"id":)" << robot.id
        << R"(,"color":")" << robot.color
        << R"(","cell":)" << cell_json(robot.cell)
        << R"(,"homeCell":)" << cell_json(robot.home_cell)
        << R"(,"plannedPath":)" << join_json<Cell>(full_path, [](const Cell& cell) { return cell_json(cell); })
        << R"(,"pixelPos":{"x":)" << std::fixed << std::setprecision(2) << pixel_x
        << R"(,"y":)" << pixel_y
        << R"(},"targetPixelPos":{"x":)" << end_x
        << R"(,"y":)" << end_y
        << R"(},"task":)";
    if (task == nullptr) {
      out << "null";
    } else {
      out << R"({"type":")" << task->type << R"("})";
    }
    out << R"(,"carryingPackage":)";
    if (package == nullptr) {
      out << "null";
    } else {
      out << R"({"id":")" << package->id << R"(","itemType":")" << package->item_type << R"("})";
    }
    out << "}";
    return out.str();
  });
}

std::string WarehouseCore::snapshot_popularity_json() const {
  std::vector<std::string> keys;
  keys.reserve(popularity_.size());
  for (const auto& [key, _] : popularity_) {
    keys.push_back(key);
  }
  std::sort(keys.begin(), keys.end());

  std::ostringstream out;
  out << "{";
  for (std::size_t index = 0; index < keys.size(); ++index) {
    if (index > 0) {
      out << ",";
    }
    out << "\"" << keys[index] << "\":" << popularity_.at(keys[index]);
  }
  out << "}";
  return out.str();
}

std::string WarehouseCore::snapshot_events_json() const {
  return join_json<EventRecord>(event_log_, [](const EventRecord& event) {
    std::ostringstream out;
    out << R"({"id":")" << event.id
        << R"(","tick":)" << event.tick
        << R"(,"timeSeconds":)" << std::fixed << std::setprecision(1) << event.time_seconds
        << R"(,"level":")" << event.level
        << R"(","category":")" << event.category
        << R"(","message":")" << escape_json(event.message) << R"("})";
    return out.str();
  });
}

std::string WarehouseCore::snapshot_metrics_json() const {
  const int primary_stock = std::accumulate(primary_racks_.begin(), primary_racks_.end(), 0, [](int sum, const Rack& rack) {
    return sum + rack.stock_level;
  });
  const int buffer_stock = std::accumulate(buffer_racks_.begin(), buffer_racks_.end(), 0, [](int sum, const Rack& rack) {
    return sum + rack.stock_level;
  });
  const auto robot_utilization_json = join_json<RobotRecord>(robots_, [&](const RobotRecord& robot) {
    std::ostringstream out;
    const double utilization = current_tick_ > 0 ? (static_cast<double>(robot.busy_ticks) / static_cast<double>(current_tick_)) * 100.0 : 0.0;
    out << R"({"id":)" << robot.id << R"(,"utilization":)" << std::fixed << std::setprecision(1) << utilization << "}";
    return out.str();
  });
  const double avg_robot_utilization =
      robots_.empty()
          ? 0.0
          : std::accumulate(robots_.begin(), robots_.end(), 0.0, [&](double sum, const RobotRecord& robot) {
              return sum + (current_tick_ > 0 ? (static_cast<double>(robot.busy_ticks) / static_cast<double>(current_tick_)) * 100.0 : 0.0);
            }) /
                static_cast<double>(robots_.size());

  std::ostringstream out;
  out << R"({"inboundReceived":)" << metrics_.inbound_received
      << R"(,"outboundCompleted":)" << metrics_.outbound_completed
      << R"(,"replenishmentsCompleted":)" << metrics_.replenishments_completed
      << R"(,"totalThroughput":)" << metrics_.total_throughput
      << R"(,"totalRobotDistance":)" << metrics_.total_robot_distance
      << R"(,"packagesInTransit":)" << metrics_.packages_in_transit
      << R"(,"robotsActive":)" << metrics_.robots_active
      << R"(,"cbsConflictsResolved":)" << metrics_.cbs_conflicts_resolved
      << R"(,"totalReplans":)" << metrics_.total_replans
      << R"(,"avgNodesExpanded":)" << std::fixed << std::setprecision(1) << metrics_.avg_nodes_expanded
      << R"(,"longestPath":)" << metrics_.longest_path
      << R"(,"queueDepth":{"inbound":)" << metrics_.queue_depth_inbound
      << R"(,"outbound":)" << metrics_.queue_depth_outbound
      << R"(,"waitingInbound":)" << metrics_.queue_depth_waiting_inbound
      << R"(,"waitingOutbound":)" << metrics_.queue_depth_waiting_outbound
      << R"(},"racksAtThreshold":)" << metrics_.racks_at_threshold
      << R"(,"throughputHistory":)"
      << join_json<HistoryPoint>(metrics_.throughput_history, [](const HistoryPoint& point) {
           std::ostringstream point_json;
           point_json << R"({"time":)" << std::fixed << std::setprecision(1) << point.time << R"(,"throughput":)" << point.value << "}";
           return point_json.str();
         })
      << R"(,"bufferUtilizationHistory":)"
      << join_json<HistoryPoint>(metrics_.buffer_utilization_history, [](const HistoryPoint& point) {
           std::ostringstream point_json;
           point_json << R"({"time":)" << std::fixed << std::setprecision(1) << point.time << R"(,"value":)" << point.value << "}";
           return point_json.str();
         })
      << R"(,"robotUtilization":)" << robot_utilization_json
      << R"(,"stockSummary":{"primary":)" << primary_stock << R"(,"buffer":)" << buffer_stock
      << R"(},"avgRobotUtilization":)" << avg_robot_utilization
      << R"(,"slotting":{"weightedAssignedDistance":)" << metrics_.weighted_assigned_distance
      << R"(,"randomBaselineDistance":)" << metrics_.random_baseline_distance
      << R"(,"gainPercent":)" << metrics_.gain_percent
      << "}}";
  return out.str();
}

std::string WarehouseCore::snapshot_json() const {
  std::ostringstream out;
  out << R"({"currentTick":)" << current_tick_
      << R"(,"simulationSeconds":)" << std::fixed << std::setprecision(1) << (static_cast<double>(current_tick_) / static_cast<double>(kTickRate))
      << R"(,"warehouse":)" << snapshot_warehouse_json()
      << R"(,"robots":)" << snapshot_robots_json()
      << R"(,"inboundQueue":)" << snapshot_queue_json(inbound_queue_)
      << R"(,"outboundQueue":)" << snapshot_orders_json(outbound_queue_)
      << R"(,"waitingInbound":)" << snapshot_queue_json(waiting_inbound_)
      << R"(,"waitingOutbound":)" << snapshot_orders_json(waiting_outbound_)
      << R"(,"primaryRacks":)" << snapshot_racks_json(primary_racks_)
      << R"(,"bufferRacks":)" << snapshot_racks_json(buffer_racks_)
      << R"(,"popularity":)" << snapshot_popularity_json()
      << R"(,"metrics":)" << snapshot_metrics_json()
      << R"(,"eventLog":)" << snapshot_events_json()
      << "}";
  return out.str();
}

std::string WarehouseCore::health_json() const {
  std::ostringstream out;
  out << R"({"ok":true,"paused":)" << (paused_ ? "true" : "false")
      << R"(,"speed":)" << std::fixed << std::setprecision(1) << speed_multiplier_
      << R"(,"currentTick":)" << current_tick_ << "}";
  return out.str();
}

}  // namespace aw
