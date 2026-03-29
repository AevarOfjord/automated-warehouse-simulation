#pragma once

#include <cstdint>
#include <optional>
#include <random>
#include <string>
#include <unordered_map>
#include <vector>

namespace aw {

struct Cell {
  int col {};
  int row {};
};

struct HistoryPoint {
  double time {};
  double value {};
};

struct Slot {
  std::string id;
  std::string rack_id;
  std::string label;
  int index {};
  std::string item_type;
  std::string package_id;
  Cell visual_cell {};
  Cell cell {};
  std::vector<Cell> access_cells;
  bool reserved {false};
  std::string reserved_package_id;
};

struct Rack {
  std::string id;
  std::string label;
  std::string item_type;
  std::string position_id;
  int popularity_rank {};
  int index {};
  int col_start {};
  int row_start {};
  int col_end {};
  int row_end {};
  double distance_to_outbound {};
  bool is_buffer {false};
  int stock_level {};
  std::vector<Cell> slot_cells;
  std::vector<std::vector<Cell>> slot_access_cells;
  std::vector<Slot> slots;
};

struct DockZone {
  std::string label;
  int col_start {};
  int row_start {};
  int width {};
  int height {};
  Cell access_cell {};
};

struct PackageRecord {
  std::string id;
  std::string item_type;
  std::string location;
  std::string slot_id;
  int robot_id {-1};
  int created_at {};
  bool waiting_for_slot {false};
  bool waiting_logged {false};
};

struct OrderRecord {
  std::string id;
  std::string item_type;
  int created_at {};
  bool waiting_for_stock {false};
  bool waiting_logged {false};
};

struct TaskRecord {
  std::string id;
  std::string type;
  std::string item_type;
  std::string package_id;
  std::string order_id;
  std::string source_slot_id;
  std::string target_slot_id;
  std::string target_rack_id;
  Cell pickup_cell {};
  Cell deposit_cell {};
  std::vector<Cell> pickup_options;
  std::vector<Cell> deposit_options;
  int assigned_robot_id {-1};
  std::string status {"PENDING"};
  int created_at {};
  int assigned_at {-1};
  int completed_at {-1};
};

struct RobotRecord {
  int id {};
  std::string color;
  std::string state {"IDLE"};
  Cell cell {};
  Cell home_cell {};
  std::vector<Cell> path;
  std::vector<Cell> planned_path;
  std::string task_id;
  std::string carrying_package_id;
  int action_timer {};
  int move_timer {};
  int total_distance_traveled {};
  int tasks_completed {};
  int busy_ticks {};
};

struct EventRecord {
  std::string id;
  std::string level;
  std::string category;
  std::string message;
  int tick {};
  double time_seconds {};
};

struct Metrics {
  int inbound_received {};
  int outbound_completed {};
  int replenishments_completed {};
  int total_throughput {};
  int total_robot_distance {};
  int packages_in_transit {};
  int robots_active {};
  int queue_depth_inbound {};
  int queue_depth_outbound {};
  int queue_depth_waiting_inbound {};
  int queue_depth_waiting_outbound {};
  int cbs_conflicts_resolved {};
  int total_replans {};
  int cbs_nodes_expanded_total {};
  int cbs_nodes_expanded_samples {};
  double avg_nodes_expanded {};
  int longest_path {};
  int racks_at_threshold {};
  std::vector<int> completed_outbound_ticks;
  std::vector<HistoryPoint> throughput_history;
  std::vector<HistoryPoint> buffer_utilization_history;
  double weighted_assigned_distance {};
  double random_baseline_distance {};
  double gain_percent {};
};

class WarehouseCore {
 public:
  WarehouseCore();

  void reset(std::uint32_t seed = 1337);
  void step(int ticks = 1);
  void pause();
  void resume();
  void set_speed(double speed);
  [[nodiscard]] bool is_paused() const;
  [[nodiscard]] double speed() const;
  [[nodiscard]] std::string snapshot_json() const;
  [[nodiscard]] std::string health_json() const;

 private:
  struct Constraint {
    int robot_id {};
    bool is_edge {false};
    int col {};
    int row {};
    int from_col {};
    int from_row {};
    int to_col {};
    int to_row {};
    int t {};
  };

  struct CbsStats {
    int conflicts_resolved {};
    int nodes_expanded {};
    int longest_path {};
  };

  void build_layout();
  void build_navigability_grid();
  void seed_initial_state();
  void simulation_step();
  void apply_generated_inbound_event();
  void apply_generated_outbound_event();
  void update_metrics_history();
  void update_slotting_metrics();
  void update_rack_stock_levels();
  void generate_store_tasks();
  void generate_cross_dock_tasks();
  void generate_retrieve_tasks();
  void fleet_manager_tick();
  void check_replenishment();
  void replan_all_robots();
  void robot_tick(RobotRecord& robot);
  void advance_along_path(RobotRecord& robot);
  void complete_task(RobotRecord& robot, TaskRecord& task);
  PackageRecord* claim_package(RobotRecord& robot, const TaskRecord& task);
  void assign_task_to_robot(TaskRecord& task, RobotRecord& robot);
  bool park_idle_robots();
  std::optional<Cell> goal_for_robot(const RobotRecord& robot) const;
  std::optional<Cell> nearest_cell_from(const Cell& origin, const std::vector<Cell>& candidates) const;
  RobotRecord* nearest_robot(const std::vector<RobotRecord*>& robots, const std::vector<Cell>& targets) const;
  std::vector<Cell> a_star(const Cell& start, const Cell& goal, const std::vector<Constraint>& constraints) const;
  std::optional<std::unordered_map<int, std::vector<Cell>>> cbs_plan(const std::vector<RobotRecord*>& active_robots, const std::unordered_map<int, Cell>& goals);

  Slot* find_storage_slot(const std::string& item_type);
  Slot* find_item_slot(const std::string& item_type);
  Slot* find_buffer_item(const std::string& item_type);
  Slot* find_empty_slot_in_rack(const std::string& rack_id);
  Slot* get_slot(const std::string& slot_id);
  Rack* get_rack(const std::string& rack_id);
  TaskRecord* get_task(const std::string& task_id);
  const TaskRecord* get_task(const std::string& task_id) const;
  PackageRecord* get_package(const std::string& package_id);
  bool reserve_slot(const std::string& slot_id, const std::string& package_id);
  bool release_slot_reservation(const std::string& slot_id);
  bool fill_slot(const std::string& slot_id, const PackageRecord& package_record);
  bool clear_slot(const std::string& slot_id);
  bool task_exists_for_package(const std::string& package_id) const;
  bool task_exists_for_order(const std::string& order_id) const;
  int active_task_count() const;
  void ensure_waiting_inbound(const PackageRecord& item);
  void ensure_waiting_outbound(const OrderRecord& item);
  void remove_waiting_inbound(const std::string& id);
  void remove_waiting_outbound(const std::string& id);

  void push_event(std::string level, std::string category, std::string message);
  [[nodiscard]] std::string weighted_random_item();
  [[nodiscard]] int next_event_interval_ticks(double mean_seconds);
  std::string next_package_id();
  std::string next_order_id();
  std::string next_task_id();
  [[nodiscard]] std::string snapshot_warehouse_json() const;
  [[nodiscard]] std::string snapshot_racks_json(const std::vector<Rack>& racks) const;
  [[nodiscard]] std::string snapshot_queue_json(const std::vector<PackageRecord>& queue) const;
  [[nodiscard]] std::string snapshot_orders_json(const std::vector<OrderRecord>& queue) const;
  [[nodiscard]] std::string snapshot_robots_json() const;
  [[nodiscard]] std::string snapshot_popularity_json() const;
  [[nodiscard]] std::string snapshot_events_json() const;
  [[nodiscard]] std::string snapshot_metrics_json() const;

  std::uint32_t seed_ {1337};
  double speed_multiplier_ {1.0};
  double speed_tick_accumulator_ {0.0};
  bool paused_ {false};
  int current_tick_ {};
  int package_counter_ {};
  int order_counter_ {};
  int task_counter_ {};
  int next_inbound_tick_ {20};
  int next_outbound_tick_ {16};
  std::mt19937 generator_ {1337};

  int grid_width_ {22};
  int grid_height_ {19};
  int cell_size_ {24};
  int canvas_width_ {528};
  int canvas_height_ {456};

  DockZone outbound_ {};
  DockZone inbound_ {};
  std::vector<Cell> parking_spots_;
  std::vector<Rack> primary_racks_;
  std::vector<Rack> buffer_racks_;
  std::vector<std::vector<bool>> navigability_grid_;

  std::unordered_map<std::string, int> popularity_;
  std::unordered_map<std::string, PackageRecord> packages_;
  std::vector<PackageRecord> inbound_queue_;
  std::vector<OrderRecord> outbound_queue_;
  std::vector<PackageRecord> waiting_inbound_;
  std::vector<OrderRecord> waiting_outbound_;
  std::vector<TaskRecord> tasks_;
  std::vector<RobotRecord> robots_;
  std::vector<EventRecord> event_log_;
  Metrics metrics_ {};

  static constexpr int kTickRate = 10;
  static constexpr int kPickupDurationTicks = 10;
  static constexpr int kDepositDurationTicks = 10;
  static constexpr int kTicksPerCell = 5;
  static constexpr int kInitialStockPerRack = 2;
  static constexpr int kInitialInboundQueue = 3;
  static constexpr int kReplenishmentThreshold = 2;
  static constexpr int kMaxSimultaneousReplenish = 2;
  static constexpr int kMaxTasksInFlight = 9;
  static constexpr int kMaxEventLog = 50;
  static constexpr int kMetricsSnapshotIntervalTicks = 50;
  static constexpr int kThroughputWindowTicks = 600;
  static constexpr int kMaxCbsExpansions = 200;
};

}  // namespace aw
