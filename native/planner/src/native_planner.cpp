#include <algorithm>
#ifdef WAREHOUSE_PYTHON_EXTENSION
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#endif
#include <cmath>
#include <cstdint>
#include <functional>
#include <iostream>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <optional>
#include <queue>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <type_traits>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace {

constexpr double WAIT_COST = 0.82;
constexpr double WAIT_STREAK_PENALTY = 0.32;
constexpr double STRAIGHT_MOVE_COST = 1.0;
constexpr double TURN_COST = 0.12;
constexpr double ROUTE_DEVIATION_COST = 0.16;
constexpr double DYNAMIC_CONGESTION_MULTIPLIER = 0.28;
constexpr int MAX_WAIT_STREAK = 3;
// Steps a robot is assumed to stay on the last cell of its path, to pick up or drop off there.
constexpr int GOAL_HOLD_STEPS = 22;
// Joint planning: what an unresolved collision adds to the cost of a set of routes.
constexpr double COLLISION_COST = 2.0;

struct Cell {
  int col {};
  int row {};
  bool operator==(const Cell& other) const noexcept { return col == other.col && row == other.row; }
};

struct CellHash {
  std::size_t operator()(const Cell& cell) const noexcept {
    return (static_cast<std::size_t>(cell.col) << 32U) ^ static_cast<std::size_t>(cell.row);
  }
};

struct TupleHash {
  template <typename... Ts>
  std::size_t operator()(const std::tuple<Ts...>& value) const noexcept {
    std::size_t seed = 0;
    std::apply(
        [&](const auto&... items) {
          ((seed = seed * 1315423911U + std::hash<std::decay_t<decltype(items)>>{}(items)), ...);
        },
        value);
    return seed;
  }
};

struct StateKey {
  int col {};
  int row {};
  int time_step {};
  int prev_dc {};
  int prev_dr {};
  int wait_streak {};
  bool operator==(const StateKey& other) const noexcept {
    return col == other.col && row == other.row && time_step == other.time_step &&
           prev_dc == other.prev_dc && prev_dr == other.prev_dr && wait_streak == other.wait_streak;
  }
};

struct StateHash {
  std::size_t operator()(const StateKey& key) const noexcept {
    std::size_t seed = static_cast<std::size_t>(key.col);
    seed = seed * 1315423911U + static_cast<std::size_t>(key.row);
    seed = seed * 1315423911U + static_cast<std::size_t>(key.time_step);
    seed = seed * 1315423911U + static_cast<std::size_t>(key.prev_dc + 2);
    seed = seed * 1315423911U + static_cast<std::size_t>(key.prev_dr + 2);
    seed = seed * 1315423911U + static_cast<std::size_t>(key.wait_streak);
    return seed;
  }
};

struct OneWayAisle {
  int row {};
  int col_start {};
  int col_end {};
  int direction {};
};

struct ActiveRobot {
  int id {};
  Cell cell {};
  int priority {};
};

struct PlanInput {
  int planning_window {120};
  int commit_horizon {12};
  int width {};
  int height {};
  std::vector<std::vector<bool>> navigability;
  std::vector<OneWayAisle> one_way_aisles;
  std::unordered_set<Cell, CellHash> choke_points;
  std::unordered_set<Cell, CellHash> buffered_cells;
  std::unordered_map<Cell, double, CellHash> cell_costs;
  std::unordered_map<int, std::vector<Cell>> fixed_paths;
  std::unordered_map<int, std::vector<Cell>> preferred_paths;
  std::vector<ActiveRobot> active;
  std::unordered_map<int, Cell> goals;
  // Used by the joint planner only.
  int conflict_window {};
  int max_expansions {};
  std::vector<ActiveRobot> adjustable;
  std::unordered_map<Cell, int, CellHash> segment_of;
};

struct PlanOutput {
  std::unordered_map<int, std::vector<Cell>> paths;
  std::unordered_map<int, std::vector<Cell>> committed_paths;
  int conflicts_resolved {};
  int total_nodes {};
  int expansions {};
  bool solved {};
};

double distance(const Cell& a, const Cell& b) {
  return std::abs(a.col - b.col) + std::abs(a.row - b.row);
}

bool transition_allowed(const Cell& current, const Cell& next, const std::vector<OneWayAisle>& aisles) {
  if (current == next) {
    return true;
  }
  const int dc = next.col - current.col;
  const int dr = next.row - current.row;
  if (dr != 0) {
    return true;
  }
  for (const auto& aisle : aisles) {
    if (current.row != aisle.row || next.row != aisle.row) {
      continue;
    }
    if (!(aisle.col_start <= current.col && current.col <= aisle.col_end &&
          aisle.col_start <= next.col && next.col <= aisle.col_end)) {
      continue;
    }
    if (aisle.direction > 0 && dc < 0) {
      return false;
    }
    if (aisle.direction < 0 && dc > 0) {
      return false;
    }
  }
  return true;
}

std::vector<Cell> neighbors(const Cell& cell, const std::vector<std::vector<bool>>& navigability) {
  std::vector<Cell> result;
  const int height = static_cast<int>(navigability.size());
  const int width = height ? static_cast<int>(navigability.front().size()) : 0;
  constexpr int DELTAS[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};

  for (const auto& delta : DELTAS) {
    const int col = cell.col + delta[0];
    const int row = cell.row + delta[1];
    if (col < 0 || row < 0 || col >= width || row >= height) {
      continue;
    }
    if (!navigability[row][col]) {
      continue;
    }
    result.push_back({col, row});
  }
  result.push_back(cell);
  return result;
}

std::vector<Cell> parse_path_tokens(std::istringstream& stream) {
  int length = 0;
  stream >> length;
  std::vector<Cell> path;
  path.reserve(static_cast<std::size_t>(std::max(0, length)));
  for (int index = 0; index < length; ++index) {
    Cell cell;
    stream >> cell.col >> cell.row;
    path.push_back(cell);
  }
  return path;
}

using CellTimeSet = std::unordered_set<std::tuple<int, int, int>, TupleHash>;
using EdgeTimeSet = std::unordered_set<std::tuple<int, int, int, int, int>, TupleHash>;

// Fewest moves from every cell to the goal over walls and one-way aisles, ignoring other robots.
// Cells that cannot reach the goal are left at -1.
std::vector<std::vector<int>> steps_to_goal(const Cell& goal, const PlanInput& input) {
  const auto& grid = input.navigability;
  std::vector<std::vector<int>> steps(grid.size(), std::vector<int>(grid.empty() ? 0 : grid.front().size(), -1));
  if (goal.row < 0 || goal.col < 0 || goal.row >= static_cast<int>(steps.size()) ||
      goal.col >= static_cast<int>(steps.front().size())) {
    return steps;
  }
  std::queue<Cell> open;
  steps[goal.row][goal.col] = 0;
  open.push(goal);
  while (!open.empty()) {
    const Cell cell = open.front();
    open.pop();
    for (const auto& previous : neighbors(cell, grid)) {
      if (steps[previous.row][previous.col] >= 0 || !transition_allowed(previous, cell, input.one_way_aisles)) {
        continue;
      }
      steps[previous.row][previous.col] = steps[cell.row][cell.col] + 1;
      open.push(previous);
    }
  }
  return steps;
}

double congestion_cost_at(const Cell& cell, const PlanInput& input) {
  const auto it = input.cell_costs.find(cell);
  return it == input.cell_costs.end() ? 0.0 : DYNAMIC_CONGESTION_MULTIPLIER * it->second;
}

// Cheapest move plus congestion cost from every cell to the goal, ignoring other robots and turns.
std::vector<std::vector<double>> cost_to_goal(const Cell& goal, const PlanInput& input) {
  using Entry = std::tuple<double, int, int>;
  constexpr double UNREACHED = std::numeric_limits<double>::infinity();
  const auto& grid = input.navigability;
  std::vector<std::vector<double>> costs(grid.size(), std::vector<double>(grid.empty() ? 0 : grid.front().size(), UNREACHED));
  if (goal.row < 0 || goal.col < 0 || goal.row >= static_cast<int>(costs.size()) ||
      goal.col >= static_cast<int>(costs.front().size())) {
    return costs;
  }
  std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> open;
  costs[goal.row][goal.col] = 0.0;
  open.push({0.0, goal.col, goal.row});
  while (!open.empty()) {
    const auto [cost, col, row] = open.top();
    open.pop();
    if (cost > costs[row][col]) {
      continue;
    }
    const Cell cell {col, row};
    const double entered = cost + STRAIGHT_MOVE_COST + congestion_cost_at(cell, input);
    for (const auto& previous : neighbors(cell, grid)) {
      if (entered < costs[previous.row][previous.col] && transition_allowed(previous, cell, input.one_way_aisles)) {
        costs[previous.row][previous.col] = entered;
        open.push({entered, previous.col, previous.row});
      }
    }
  }
  return costs;
}

// For each time step, the first step from then on at which the goal is free, or -1 if there is none.
std::vector<int> next_free_goal_steps(const Cell& goal, const CellTimeSet& blocked_cells, int max_horizon) {
  std::vector<int> next_free(static_cast<std::size_t>(max_horizon) + 1, -1);
  int upcoming = -1;
  for (int t = max_horizon; t >= 0; --t) {
    if (blocked_cells.count({goal.col, goal.row, t}) == 0) {
      upcoming = t;
    }
    next_free[static_cast<std::size_t>(t)] = upcoming;
  }
  return next_free;
}

// Distances to one goal. They do not depend on other robots, so repeated searches can share them.
struct GoalMap {
  std::vector<std::vector<int>> steps;
  std::vector<std::vector<double>> costs;
  GoalMap(const Cell& goal, const PlanInput& input) : steps(steps_to_goal(goal, input)), costs(cost_to_goal(goal, input)) {}
};

std::vector<Cell> a_star(
    const Cell& start,
    const Cell& goal,
    const PlanInput& input,
    const GoalMap& goal_map,
    const CellTimeSet& blocked_cells,
    const EdgeTimeSet& blocked_edges,
    const std::vector<Cell>* preferred_path,
    int max_horizon) {
  struct QueueNode {
    double priority {};
    double cost {};
    StateKey key {};
  };
  struct CompareNode {
    bool operator()(const QueueNode& lhs, const QueueNode& rhs) const noexcept { return lhs.priority > rhs.priority; }
  };

  std::vector<Cell> preferred = preferred_path ? *preferred_path : std::vector<Cell>{};
  std::priority_queue<QueueNode, std::vector<QueueNode>, CompareNode> frontier;
  std::unordered_map<StateKey, double, StateHash> best_cost;
  std::unordered_map<StateKey, StateKey, StateHash> parent;
  std::unordered_set<StateKey, StateHash> has_parent;

  // Lower bound on the remaining cost: the larger of the cheapest route through current traffic and
  // the moves still needed plus the wait until the goal is free.
  // Negative means the goal cannot be reached inside the planning window from here.
  const auto& steps = goal_map.steps;
  const auto& route_costs = goal_map.costs;
  const auto next_free = next_free_goal_steps(goal, blocked_cells, max_horizon);
  const auto remaining_cost = [&](const Cell& cell, int t) -> double {
    const int moves = steps[cell.row][cell.col];
    if (moves < 0 || t + moves > max_horizon) {
      return -1.0;
    }
    const int arrival = next_free[static_cast<std::size_t>(t + moves)];
    if (arrival < 0) {
      return -1.0;
    }
    return std::max(route_costs[cell.row][cell.col], moves * STRAIGHT_MOVE_COST + (arrival - t - moves) * WAIT_COST);
  };

  StateKey start_key {start.col, start.row, 0, 0, 0, 0};
  frontier.push({distance(start, goal), 0.0, start_key});
  best_cost[start_key] = 0.0;

  while (!frontier.empty()) {
    const QueueNode node = frontier.top();
    frontier.pop();

    if (best_cost[node.key] + 1e-9 < node.cost) {
      continue;
    }

    const Cell current {node.key.col, node.key.row};
    if (current == goal) {
      std::vector<Cell> path;
      StateKey cursor = node.key;
      path.push_back({cursor.col, cursor.row});
      while (has_parent.count(cursor) > 0) {
        cursor = parent[cursor];
        path.push_back({cursor.col, cursor.row});
      }
      std::reverse(path.begin(), path.end());
      return path;
    }

    if (node.key.time_step >= max_horizon) {
      continue;
    }

    for (const auto& next : neighbors(current, input.navigability)) {
      const int next_t = node.key.time_step + 1;
      if (!transition_allowed(current, next, input.one_way_aisles)) {
        continue;
      }
      if (blocked_cells.count({next.col, next.row, next_t}) > 0 ||
          blocked_edges.count({current.col, current.row, next.col, next.row, next_t}) > 0) {
        continue;
      }
      const double remaining = remaining_cost(next, next_t);
      if (remaining < 0.0) {
        continue;
      }

      const int dc = next.col - current.col;
      const int dr = next.row - current.row;
      int next_wait_streak = 0;
      double move_cost = STRAIGHT_MOVE_COST;
      if (dc == 0 && dr == 0) {
        next_wait_streak = std::min(MAX_WAIT_STREAK, node.key.wait_streak + 1);
        move_cost = WAIT_COST + WAIT_STREAK_PENALTY * std::max(next_wait_streak - 1, 0);
      }

      double turn_cost = 0.0;
      if ((dc != 0 || dr != 0) && (node.key.prev_dc != 0 || node.key.prev_dr != 0) &&
          (dc != node.key.prev_dc || dr != node.key.prev_dr)) {
        turn_cost = TURN_COST;
      }

      double deviation_cost = 0.0;
      if (next_t < static_cast<int>(preferred.size()) &&
          !(preferred[static_cast<std::size_t>(next_t)] == next)) {
        deviation_cost = ROUTE_DEVIATION_COST;
      }

      const double next_cost =
          node.cost + move_cost + turn_cost + deviation_cost + congestion_cost_at(next, input);
      StateKey next_key {next.col, next.row, next_t, dc, dr, next_wait_streak};
      const auto best_it = best_cost.find(next_key);
      if (best_it != best_cost.end() && best_it->second <= next_cost + 1e-9) {
        continue;
      }
      best_cost[next_key] = next_cost;
      parent[next_key] = node.key;
      has_parent.insert(next_key);
      frontier.push({next_cost + remaining, next_cost, next_key});
    }
  }

  return {start};
}

void reserve_path(
    std::unordered_map<std::tuple<int, int, int>, int, TupleHash>& reservations,
    std::unordered_map<std::tuple<int, int, int, int, int>, int, TupleHash>& edge_reservations,
    int robot_id,
    const std::vector<Cell>& path,
    const std::unordered_set<Cell, CellHash>& choke_points,
    const std::unordered_set<Cell, CellHash>& buffered_cells) {
  for (std::size_t index = 0; index < path.size(); ++index) {
    const auto& cell = path[index];
    reservations[{cell.col, cell.row, static_cast<int>(index)}] = robot_id;
    if (choke_points.count(cell) > 0) {
      for (int delta : {-1, 1}) {
        const int hold_t = static_cast<int>(index) + delta;
        if (hold_t >= 0) {
          reservations[{cell.col, cell.row, hold_t}] = robot_id;
        }
      }
    }
    if (buffered_cells.count(cell) > 0) {
      reservations[{cell.col, cell.row, static_cast<int>(index) + 1}] = robot_id;
    }
    if (index > 0) {
      const auto& previous = path[index - 1];
      edge_reservations[{previous.col, previous.row, cell.col, cell.row, static_cast<int>(index)}] = robot_id;
    }
  }
  if (!path.empty()) {
    const auto& final = path.back();
    for (int hold = static_cast<int>(path.size()); hold < static_cast<int>(path.size()) + GOAL_HOLD_STEPS; ++hold) {
      reservations[{final.col, final.row, hold}] = robot_id;
    }
  }
}

void commit_paths(const PlanInput& input, PlanOutput& output) {
  for (const auto& [robot_id, path] : output.paths) {
    const int commit_len = std::max(1, input.commit_horizon + 1);
    output.committed_paths[robot_id] = std::vector<Cell>(path.begin(), path.begin() + std::min<int>(commit_len, path.size()));
  }
}

PlanOutput prioritized_plan(const PlanInput& input) {
  std::unordered_map<std::tuple<int, int, int>, int, TupleHash> reservations;
  std::unordered_map<std::tuple<int, int, int, int, int>, int, TupleHash> edge_reservations;
  PlanOutput output;
  output.paths = input.fixed_paths;

  for (const auto& entry : output.paths) {
    reserve_path(reservations, edge_reservations, entry.first, entry.second, input.choke_points, input.buffered_cells);
    output.total_nodes += static_cast<int>(entry.second.size());
  }

  auto ordered = input.active;
  std::sort(ordered.begin(), ordered.end(), [&](const ActiveRobot& lhs, const ActiveRobot& rhs) {
    const auto lhs_goal = input.goals.at(lhs.id);
    const auto rhs_goal = input.goals.at(rhs.id);
    return std::tuple<int, double, int> {lhs.priority, distance(lhs.cell, lhs_goal), lhs.id} <
           std::tuple<int, double, int> {rhs.priority, distance(rhs.cell, rhs_goal), rhs.id};
  });

  for (const auto& robot : ordered) {
    CellTimeSet blocked_cells;
    EdgeTimeSet blocked_edges;
    blocked_cells.reserve(reservations.size());
    blocked_edges.reserve(edge_reservations.size());
    for (const auto& [key, reserved_robot] : reservations) {
      if (reserved_robot != robot.id) {
        blocked_cells.insert(key);
      }
    }
    for (const auto& [key, reserved_robot] : edge_reservations) {
      if (reserved_robot != robot.id) {
        // Block the reversed edge so two robots cannot swap cells.
        const auto& [from_col, from_row, to_col, to_row, t] = key;
        blocked_edges.insert({to_col, to_row, from_col, from_row, t});
      }
    }

    const auto preferred_it = input.preferred_paths.find(robot.id);
    const std::vector<Cell>* preferred = preferred_it == input.preferred_paths.end() ? nullptr : &preferred_it->second;
    const Cell goal = input.goals.at(robot.id);
    auto path = a_star(robot.cell, goal, input, GoalMap(goal, input), blocked_cells, blocked_edges, preferred, input.planning_window);
    if (path.size() == 1 && !(robot.cell == input.goals.at(robot.id))) {
      output.conflicts_resolved += 1;
    }
    output.total_nodes += static_cast<int>(path.size());
    reserve_path(reservations, edge_reservations, robot.id, path, input.choke_points, input.buffered_cells);
    output.paths[robot.id] = path;
  }

  commit_paths(input, output);
  return output;
}

// ── Joint planning by conflict-based search. Mirrors backend/simulation/joint_planning.py ──────────

double path_cost(const std::vector<Cell>& path, const std::vector<Cell>* preferred, const PlanInput& input) {
  double cost = 0.0;
  int heading_dc = 0;
  int heading_dr = 0;
  int wait_streak = 0;
  for (std::size_t t = 1; t < path.size(); ++t) {
    const int dc = path[t].col - path[t - 1].col;
    const int dr = path[t].row - path[t - 1].row;
    if (dc == 0 && dr == 0) {
      wait_streak = std::min(MAX_WAIT_STREAK, wait_streak + 1);
      cost += WAIT_COST + WAIT_STREAK_PENALTY * (wait_streak - 1);
    } else {
      wait_streak = 0;
      cost += STRAIGHT_MOVE_COST;
      if ((heading_dc != 0 || heading_dr != 0) && (dc != heading_dc || dr != heading_dr)) {
        cost += TURN_COST;
      }
    }
    heading_dc = dc;
    heading_dr = dr;
    if (preferred != nullptr && t < preferred->size() && !((*preferred)[t] == path[t])) {
      cost += ROUTE_DEVIATION_COST;
    }
    cost += congestion_cost_at(path[t], input);
  }
  return cost;
}

// Cells and moves one robot may not use.
struct Avoid {
  int robot_id {};
  std::vector<std::tuple<int, int, int>> cells;
  std::vector<std::tuple<int, int, int, int, int>> moves;
};

struct Conflict {
  int step {};
  Avoid first;
  Avoid second;
};

Avoid keep_out(int robot_id, const std::vector<Cell>& cells, int first, int last) {
  Avoid avoid {robot_id, {}, {}};
  for (const auto& cell : cells) {
    for (int t = first; t <= last; ++t) {
      avoid.cells.push_back({cell.col, cell.row, t});
    }
  }
  return avoid;
}

// Where a robot is at step t. It holds its last cell for a while, then no longer counts.
std::optional<Cell> cell_at(const std::vector<Cell>& path, int t) {
  const int length = static_cast<int>(path.size());
  if (t < length) {
    return path[static_cast<std::size_t>(t)];
  }
  if (t < length + GOAL_HOLD_STEPS) {
    return path.back();
  }
  return std::nullopt;
}

class JointPlanner {
 public:
  explicit JointPlanner(const PlanInput& input) : input_(input), preferred_(input.preferred_paths) {
    for (const auto& robot : input.adjustable) {
      preferred_[robot.id] = input.fixed_paths.at(robot.id);
      robots_[robot.id] = robot.cell;
    }
    for (const auto& robot : input.active) {
      robots_[robot.id] = robot.cell;
    }
    for (const auto& [robot_id, _] : robots_) {
      goal_maps_.emplace(robot_id, GoalMap(input.goals.at(robot_id), input));
    }
    for (const auto& [cell, segment] : input.segment_of) {
      segment_cells_[segment].push_back(cell);
    }
    hold_immovable_robots();
  }

  PlanOutput solve() {
    PlanOutput output;
    for (const auto& [robot_id, path] : input_.fixed_paths) {
      if (robots_.count(robot_id) == 0) {
        output.paths[robot_id] = path;
      }
    }

    auto root = std::make_shared<Node>();
    for (const auto& robot : input_.adjustable) {
      const auto& path = input_.fixed_paths.at(robot.id);
      const auto replacement = hits_immovable(path) ? route(robot.id, {}) : std::nullopt;
      root->paths[robot.id] = replacement.value_or(path);
    }
    for (const auto& robot : input_.active) {
      root->paths[robot.id] = route(robot.id, {}).value_or(std::vector<Cell> {robot.cell});
    }
    for (const auto& [robot_id, path] : root->paths) {
      root->costs[robot_id] = cost_of(robot_id, path);
    }
    find_conflicts(*root);

    using NodePtr = std::shared_ptr<const Node>;
    const auto later = [](const NodePtr& lhs, const NodePtr& rhs) {
      return std::tie(lhs->cost, lhs->conflicts, lhs->order) > std::tie(rhs->cost, rhs->conflicts, rhs->order);
    };
    std::priority_queue<NodePtr, std::vector<NodePtr>, decltype(later)> frontier(later);
    frontier.push(root);
    NodePtr best = root;
    int order = 0;
    while (!frontier.empty()) {
      const NodePtr node = frontier.top();
      frontier.pop();
      if (!node->conflict) {
        best = node;
        output.solved = true;
        break;
      }
      if (node->conflicts < best->conflicts) {
        best = node;
      }
      if (output.expansions >= input_.max_expansions) {
        break;
      }
      output.expansions += 1;
      for (const Avoid* avoid : {&node->conflict->first, &node->conflict->second}) {
        auto child = std::make_shared<Node>(*node);
        auto& avoids = child->avoid[avoid->robot_id];
        avoids.push_back(*avoid);
        const auto path = route(avoid->robot_id, avoids);
        if (!path) {
          continue;
        }
        child->paths[avoid->robot_id] = *path;
        child->costs[avoid->robot_id] = cost_of(avoid->robot_id, *path);
        child->depth += 1;
        child->order = ++order;
        find_conflicts(*child);
        frontier.push(child);
      }
    }

    for (const auto& [robot_id, path] : best->paths) {
      output.paths[robot_id] = path;
    }
    for (const auto& [_, path] : output.paths) {
      output.total_nodes += static_cast<int>(path.size());
    }
    output.conflicts_resolved = best->depth;
    commit_paths(input_, output);
    return output;
  }

 private:
  // Ordered maps keep every loop over robots, and so the result, the same on each run.
  struct Node {
    std::map<int, std::vector<Cell>> paths;
    std::map<int, double> costs;
    std::map<int, std::vector<Avoid>> avoid;
    std::optional<Conflict> conflict;
    double cost {};
    int conflicts {};
    int depth {};
    int order {};
  };

  int segment_at(const std::optional<Cell>& cell) const {
    if (!cell) {
      return -1;
    }
    const auto it = input_.segment_of.find(*cell);
    return it == input_.segment_of.end() ? -1 : it->second;
  }

  void hold_immovable_robots() {
    for (const auto& [robot_id, path] : input_.fixed_paths) {
      if (robots_.count(robot_id) > 0 || path.empty()) {
        continue;
      }
      const int length = static_cast<int>(path.size());
      for (int t = 0; t < length + GOAL_HOLD_STEPS; ++t) {
        const Cell cell = *cell_at(path, t);
        const int segment = segment_at(cell);
        for (const auto& blocked : segment < 0 ? std::vector<Cell> {cell} : segment_cells_.at(segment)) {
          held_cells_.insert({blocked.col, blocked.row, t});
        }
        if (t > 0 && t < length) {
          const Cell& previous = path[static_cast<std::size_t>(t) - 1];
          held_moves_.insert({cell.col, cell.row, previous.col, previous.row, t});
        }
      }
    }
  }

  bool hits_immovable(const std::vector<Cell>& path) const {
    const int last = std::min(static_cast<int>(path.size()), input_.conflict_window + 1);
    for (int t = 1; t < last; ++t) {
      const Cell& from = path[static_cast<std::size_t>(t) - 1];
      const Cell& to = path[static_cast<std::size_t>(t)];
      if (held_cells_.count({to.col, to.row, t}) > 0 || held_moves_.count({from.col, from.row, to.col, to.row, t}) > 0) {
        return true;
      }
    }
    return false;
  }

  const std::vector<Cell>* preferred(int robot_id) const {
    const auto it = preferred_.find(robot_id);
    return it == preferred_.end() || it->second.empty() ? nullptr : &it->second;
  }

  double cost_of(int robot_id, const std::vector<Cell>& path) const {
    return path_cost(path, preferred(robot_id), input_);
  }

  std::optional<std::vector<Cell>> route(int robot_id, const std::vector<Avoid>& avoids) const {
    const Cell& start = robots_.at(robot_id);
    const Cell& goal = input_.goals.at(robot_id);
    CellTimeSet blocked_cells = held_cells_;
    EdgeTimeSet blocked_moves = held_moves_;
    for (const auto& avoid : avoids) {
      for (const auto& entry : avoid.cells) {
        if (entry == std::tuple<int, int, int> {start.col, start.row, 0}) {
          return std::nullopt;
        }
        blocked_cells.insert(entry);
      }
      blocked_moves.insert(avoid.moves.begin(), avoid.moves.end());
    }
    auto path = a_star(start, goal, input_, goal_maps_.at(robot_id), blocked_cells, blocked_moves, preferred(robot_id),
                       input_.planning_window);
    if (!(path.back() == goal)) {
      return std::nullopt;
    }
    return path;
  }

  // First and last step of the visit to a segment that includes step t.
  std::pair<int, int> stay_in(const std::vector<Cell>& path, int segment, int t) const {
    int first = t;
    int last = t;
    while (first > 0 && segment_at(cell_at(path, first - 1)) == segment) {
      --first;
    }
    while (segment_at(cell_at(path, last + 1)) == segment) {
      ++last;
    }
    return {first, last};
  }

  bool is_padded(const Cell& cell) const {
    return input_.choke_points.count(cell) > 0 || input_.buffered_cells.count(cell) > 0;
  }

  std::optional<Conflict> find_conflict(
      int first_id, const std::vector<Cell>& first, int second_id, const std::vector<Cell>& second) const {
    Cell a_before = first.front();
    Cell b_before = second.front();
    const int a_end = static_cast<int>(first.size()) - 1;
    const int b_end = static_cast<int>(second.size()) - 1;
    // Two robots that already share a segment cannot undo that; one of them has to drive out first.
    int shared_segment = segment_at(a_before) == segment_at(b_before) ? segment_at(a_before) : -1;
    for (int t = 1; t <= input_.conflict_window; ++t) {
      const auto a_now = cell_at(first, t);
      const auto b_now = cell_at(second, t);
      if (!a_now || !b_now) {
        return std::nullopt;
      }
      const Cell a = *a_now;
      const Cell b = *b_now;
      if (a == b) {
        // A robot that has arrived stays there, so the other has to keep out for the whole stay.
        const int a_until = t >= b_end ? b_end + GOAL_HOLD_STEPS : t;
        const int b_until = t >= a_end ? a_end + GOAL_HOLD_STEPS : t;
        return Conflict {
            t, keep_out(first_id, {a}, std::min(t, a_end), a_until), keep_out(second_id, {b}, std::min(t, b_end), b_until)};
      }
      if (a == b_before && b == a_before) {
        return Conflict {
            t,
            Avoid {first_id, {}, {{a_before.col, a_before.row, a.col, a.row, t}}},
            Avoid {second_id, {}, {{b_before.col, b_before.row, b.col, b.row, t}}}};
      }
      const int segment = segment_at(a);
      if (segment < 0 || segment != segment_at(b)) {
        shared_segment = -1;
      } else if (segment != shared_segment) {
        const auto [a_in, a_out] = stay_in(first, segment, t);
        const auto [b_in, b_out] = stay_in(second, segment, t);
        const auto& cells = segment_cells_.at(segment);
        return Conflict {t, keep_out(first_id, cells, b_in, b_out), keep_out(second_id, cells, a_in, a_out)};
      }
      for (const auto& [shared, was_there] : {std::pair<Cell, Cell> {a, b_before}, std::pair<Cell, Cell> {b, a_before}}) {
        if (shared == was_there && is_padded(shared)) {
          return Conflict {t, keep_out(first_id, {shared}, t - 1, t), keep_out(second_id, {shared}, t - 1, t)};
        }
      }
      a_before = a;
      b_before = b;
    }
    return std::nullopt;
  }

  void find_conflicts(Node& node) const {
    node.conflicts = 0;
    node.conflict.reset();
    node.cost = 0.0;
    for (const auto& [_, cost] : node.costs) {
      node.cost += cost;
    }
    for (auto first = node.paths.begin(); first != node.paths.end(); ++first) {
      for (auto second = std::next(first); second != node.paths.end(); ++second) {
        auto found = find_conflict(first->first, first->second, second->first, second->second);
        if (!found) {
          continue;
        }
        node.conflicts += 1;
        node.cost += COLLISION_COST;
        if (!node.conflict || found->step < node.conflict->step) {
          node.conflict = std::move(found);
        }
      }
    }
  }

  const PlanInput& input_;
  std::unordered_map<int, std::vector<Cell>> preferred_;
  std::map<int, Cell> robots_;
  std::unordered_map<int, GoalMap> goal_maps_;
  std::unordered_map<int, std::vector<Cell>> segment_cells_;
  CellTimeSet held_cells_;
  EdgeTimeSet held_moves_;
};

int parse_count(const std::string& line, const std::string& label) {
  std::istringstream stream(line);
  std::string token;
  int count = 0;
  stream >> token >> count;
  if (token != label) {
    throw std::runtime_error("expected section " + label);
  }
  return count;
}

PlanInput read_plan_input(std::istream& in, bool joint) {
  PlanInput input;
  input.navigability.clear();

  std::string line;
  std::getline(in, line); // WINDOW
  {
    std::istringstream stream(line);
    std::string token;
    stream >> token >> input.planning_window;
  }
  std::getline(in, line); // COMMIT
  {
    std::istringstream stream(line);
    std::string token;
    stream >> token >> input.commit_horizon;
  }
  std::getline(in, line); // GRID
  {
    std::istringstream stream(line);
    std::string token;
    stream >> token >> input.width >> input.height;
    input.navigability.assign(static_cast<std::size_t>(input.height), std::vector<bool>(static_cast<std::size_t>(input.width), true));
  }

  auto read_cells = [&](const std::string& label, auto&& callback) {
    std::getline(in, line);
    const int count = parse_count(line, label);
    for (int i = 0; i < count; ++i) {
      std::getline(in, line);
      std::istringstream stream(line);
      callback(stream);
    }
  };

  read_cells("BLOCKED", [&](std::istringstream& stream) {
    int col = 0;
    int row = 0;
    stream >> col >> row;
    input.navigability[static_cast<std::size_t>(row)][static_cast<std::size_t>(col)] = false;
  });

  read_cells("ONEWAY", [&](std::istringstream& stream) {
    OneWayAisle aisle;
    stream >> aisle.row >> aisle.col_start >> aisle.col_end >> aisle.direction;
    input.one_way_aisles.push_back(aisle);
  });

  read_cells("CHOKE", [&](std::istringstream& stream) {
    Cell cell;
    stream >> cell.col >> cell.row;
    input.choke_points.insert(cell);
  });

  read_cells("BUFFER", [&](std::istringstream& stream) {
    Cell cell;
    stream >> cell.col >> cell.row;
    input.buffered_cells.insert(cell);
  });

  read_cells("CELL_COST", [&](std::istringstream& stream) {
    Cell cell;
    double cost = 0.0;
    stream >> cell.col >> cell.row >> cost;
    input.cell_costs[cell] = cost;
  });

  read_cells("FIXED", [&](std::istringstream& stream) {
    int robot_id = 0;
    stream >> robot_id;
    input.fixed_paths[robot_id] = parse_path_tokens(stream);
  });

  read_cells("PREFERRED", [&](std::istringstream& stream) {
    int robot_id = 0;
    stream >> robot_id;
    input.preferred_paths[robot_id] = parse_path_tokens(stream);
  });

  read_cells("ACTIVE", [&](std::istringstream& stream) {
    ActiveRobot robot;
    stream >> robot.id >> robot.cell.col >> robot.cell.row >> robot.priority;
    input.active.push_back(robot);
  });

  read_cells("GOALS", [&](std::istringstream& stream) {
    int robot_id = 0;
    Cell goal;
    stream >> robot_id >> goal.col >> goal.row;
    input.goals[robot_id] = goal;
  });

  if (joint) {
    std::getline(in, line); // SEARCH
    {
      std::istringstream stream(line);
      std::string token;
      stream >> token >> input.conflict_window >> input.max_expansions;
    }
    read_cells("ADJUSTABLE", [&](std::istringstream& stream) {
      ActiveRobot robot;
      stream >> robot.id >> robot.cell.col >> robot.cell.row >> robot.priority;
      input.adjustable.push_back(robot);
    });
    int segment = 0;
    read_cells("SEGMENTS", [&](std::istringstream& stream) {
      for (const auto& cell : parse_path_tokens(stream)) {
        input.segment_of[cell] = segment;
      }
      segment += 1;
    });
  }

  std::getline(in, line);
  if (line != "END") {
    throw std::runtime_error("missing END marker");
  }
  return input;
}

void write_plan_output(const PlanOutput& output, std::ostream& out, bool joint) {
  out << "OK\n";
  out << "CONFLICTS " << output.conflicts_resolved << "\n";
  out << "NODES " << output.total_nodes << "\n";
  if (joint) {
    out << "SEARCH " << (output.solved ? 1 : 0) << " " << output.expansions << "\n";
  }
  out << "PATHS " << output.paths.size() << "\n";
  std::vector<int> ids;
  ids.reserve(output.paths.size());
  for (const auto& [robot_id, _] : output.paths) {
    ids.push_back(robot_id);
  }
  std::sort(ids.begin(), ids.end());
  for (const int robot_id : ids) {
    const auto& path = output.paths.at(robot_id);
    out << robot_id << " " << path.size();
    for (const auto& cell : path) {
      out << " " << cell.col << " " << cell.row;
    }
    out << "\n";
  }
  out << "COMMITTED " << output.committed_paths.size() << "\n";
  for (const int robot_id : ids) {
    const auto& path = output.committed_paths.at(robot_id);
    out << robot_id << " " << path.size();
    for (const auto& cell : path) {
      out << " " << cell.col << " " << cell.row;
    }
    out << "\n";
  }
  out << "END\n";
}

std::string solve_payload(const std::string& payload) {
  std::istringstream input_stream(payload);
  std::string command;
  std::getline(input_stream, command);
  const bool joint = command == "JOINT";
  if (command != "PLAN" && !joint) {
    throw std::runtime_error("unsupported command: " + command);
  }
  const PlanInput input = read_plan_input(input_stream, joint);
  std::ostringstream output_stream;
  write_plan_output(joint ? JointPlanner(input).solve() : prioritized_plan(input), output_stream, joint);
  return output_stream.str();
}

}  // namespace

#ifdef WAREHOUSE_PYTHON_EXTENSION
static PyObject* py_plan(PyObject*, PyObject* args) {
  const char* payload = nullptr;
  Py_ssize_t payload_size = 0;
  if (!PyArg_ParseTuple(args, "s#", &payload, &payload_size)) {
    return nullptr;
  }

  try {
    const std::string result = solve_payload(std::string(payload, static_cast<std::size_t>(payload_size)));
    return PyUnicode_FromStringAndSize(result.c_str(), static_cast<Py_ssize_t>(result.size()));
  } catch (const std::exception& exc) {
    PyErr_SetString(PyExc_RuntimeError, exc.what());
    return nullptr;
  }
}

static PyMethodDef module_methods[] = {
    {"plan", py_plan, METH_VARARGS, "Plan multi-robot paths from a serialized payload."},
    {nullptr, nullptr, 0, nullptr},
};

static struct PyModuleDef module_def = {
    PyModuleDef_HEAD_INIT,
    "warehouse_planner_ext",
    "Warehouse native planner extension",
    -1,
    module_methods,
};

PyMODINIT_FUNC PyInit_warehouse_planner_ext(void) {
  return PyModule_Create(&module_def);
}
#else
int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);

  try {
    for (std::string command; std::getline(std::cin, command);) {
      if (command == "QUIT") {
        return 0;
      }
      if (command.empty()) {
        continue;
      }
      if (command != "PLAN" && command != "JOINT") {
        std::cerr << "unsupported command: " << command << "\n";
        return 1;
      }
      std::ostringstream payload;
      payload << command << "\n" << std::cin.rdbuf();
      std::cout << solve_payload(payload.str());
      std::cout.flush();
      return 0;
    }
  } catch (const std::exception& exc) {
    std::cerr << exc.what() << "\n";
    return 1;
  }

  return 0;
}
#endif
