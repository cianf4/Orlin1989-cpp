#pragma once
/**
 * metrics.h — Benchmarking and metrics collection for min-cost flow algorithms.
 */

#include <chrono>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <string>

struct Metrics {
  std::string algorithm_name = "";

  // Input size
  int num_nodes = 0;
  int num_arcs = 0;

  // Timing (nanoseconds for max precision)
  double total_time_ns = 0.0;

  // Algorithm counters (common)
  int64_t num_scaling_phases = 0;
  int64_t num_augmentations = 0;
  int64_t num_dijkstra_calls = 0;
  int64_t num_arc_scans = 0; // Total edges examined by Dijkstra
  int64_t total_flow = 0;    // Total flow pushed

  // Investigation: scaling phases analysis
  int64_t delta_init = 0;          // Initial Δ value
  int64_t max_initial_abs_e = 0;   // max|e(i)| at initialization
  int64_t sum_positive_e = 0;      // Σ e(i) for e(i)>0 (total supply on transformed graph)
  int64_t sum_negative_e = 0;      // Σ |e(i)| for e(i)<0 (total demand on transformed graph)

  // Orlin-specific counters
  int64_t num_contractions = 0;           // Total node contractions
  int64_t num_cost_redefinitions = 0;     // Phases where costs were redefined
  int64_t num_complete_regenerations = 0; // Times Δ was reset
  int contracted_nodes_final = 0;         // Nodes remaining in contracted graph

  // Result
  int64_t optimal_cost = 0;
  bool feasible = false;

  /// Print metrics in a human-readable format
  void print() const {
    std::cout << "=== " << algorithm_name << " ===" << std::endl;
    std::cout << "Feasible:         " << (feasible ? "YES" : "NO") << std::endl;
    if (feasible) {
      std::cout << "Optimal cost:     " << optimal_cost << std::endl;
    }

    // Time: show in appropriate unit with full precision
    if (total_time_ns < 1000.0) {
      std::cout << "Time:             " << std::fixed << std::setprecision(0)
                << total_time_ns << " ns" << std::endl;
    } else if (total_time_ns < 1000000.0) {
      std::cout << "Time:             " << std::fixed << std::setprecision(3)
                << total_time_ns / 1000.0 << " us" << std::endl;
    } else if (total_time_ns < 1000000000.0) {
      std::cout << "Time:             " << std::fixed << std::setprecision(3)
                << total_time_ns / 1000000.0 << " ms" << std::endl;
    } else {
      std::cout << "Time:             " << std::fixed << std::setprecision(3)
                << total_time_ns / 1000000000.0 << " s" << std::endl;
    }

    std::cout << "Scaling phases:   " << num_scaling_phases << std::endl;
    std::cout << "Augmentations:    " << num_augmentations << std::endl;
    std::cout << "Dijkstra calls:   " << num_dijkstra_calls << std::endl;
    std::cout << "Arc scans:        " << num_arc_scans << std::endl;
    if (num_contractions > 0) {
      std::cout << "Contractions:     " << num_contractions << std::endl;
    }
    if (num_cost_redefinitions > 0) {
      std::cout << "Cost redefs:      " << num_cost_redefinitions << std::endl;
    }
    if (num_complete_regenerations > 0) {
      std::cout << "Regenerations:    " << num_complete_regenerations
                << std::endl;
    }
    if (contracted_nodes_final > 0 && contracted_nodes_final < num_nodes) {
      std::cout << "Final nodes:      " << contracted_nodes_final << "/"
                << num_nodes << std::endl;
    }
    if (total_flow > 0) {
      std::cout << "Total flow:       " << total_flow << std::endl;
    }
    if (delta_init > 0) {
      std::cout << "Delta init:       " << delta_init << std::endl;
      std::cout << "Max |e(i)| init:  " << max_initial_abs_e << std::endl;
      std::cout << "Sum e>0 (supply): " << sum_positive_e << std::endl;
      std::cout << "Sum |e<0| (dem):  " << sum_negative_e << std::endl;
    }
    std::cout << std::endl;
  }

  /// Print CSV header
  static void print_csv_header() {
    std::cout << "file,algorithm,nodes,arcs,U,feasible,optimal_cost,time_ns,"
                 "scaling_phases,augmentations,dijkstra_calls,arc_scans,"
                 "contractions,cost_redefs,total_flow,"
                 "delta_init,max_initial_abs_e,sum_positive_e,sum_negative_e"
              << std::endl;
  }

  /// Print metrics as CSV line
  void print_csv(const std::string &filename, int64_t U) const {
    std::cout << filename << "," << algorithm_name << "," << num_nodes << ","
              << num_arcs << "," << U << "," << (feasible ? 1 : 0) << ","
              << optimal_cost << "," << std::fixed << std::setprecision(0)
              << total_time_ns << "," << num_scaling_phases << ","
              << num_augmentations << "," << num_dijkstra_calls << ","
              << num_arc_scans << "," << num_contractions << ","
              << num_cost_redefinitions << "," << total_flow << ","
              << delta_init << "," << max_initial_abs_e << ","
              << sum_positive_e << "," << sum_negative_e << std::endl;
  }
};

/**
 * Simple RAII timer that records elapsed time in nanoseconds.
 */
class Timer {
public:
  Timer() : start_(std::chrono::high_resolution_clock::now()) {}

  /// Elapsed time in nanoseconds since construction
  double elapsed_ns() const {
    auto now = std::chrono::high_resolution_clock::now();
    return std::chrono::duration<double, std::nano>(now - start_).count();
  }

  /// Reset the timer
  void reset() { start_ = std::chrono::high_resolution_clock::now(); }

private:
  std::chrono::high_resolution_clock::time_point start_;
};
