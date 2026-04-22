/**
 * main.cpp — Entry point for min-cost flow algorithms.
 *
 * Reads a graph in DIMACS .min format from stdin or a file,
 * runs both RHS-Scaling and Orlin's algorithms, and outputs metrics.
 *
 * DIMACS format (uncapacitated min-cost flow):
 *   c <comment>
 *   p min <nodes> <arcs>
 *   n <id> <supply>            (1-indexed node id)
 *   a <from> <to> <cost>       (1-indexed, uncapacitated)
 *
 * Usage: alg_cpp [--csv] < input.min
 *        alg_cpp [--csv] input.min
 */

#include "capacitated.h"
#include "graph.h"
#include "metrics.h"
#include "orlin.h"
#include "rhs_scaling.h"

#include <cstring>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

/**
 * Parse a DIMACS .min file and return the constructed Graph.
 * Nodes in DIMACS are 1-indexed; we convert to 0-indexed internally.
 */
struct ParseResult {
  Graph g;
  bool is_capacitated = false;
};

ParseResult parse_dimacs(std::istream &in) {
  std::string line;
  int n = 0, m = 0;
  ParseResult result;

  while (std::getline(in, line)) {
    if (line.empty() || line[0] == 'c') {
      continue;
    }

    if (line[0] == 'p') {
      std::istringstream iss(line);
      std::string p_str, min_str;
      iss >> p_str >> min_str >> n >> m;
      result.g = Graph(n);

    } else if (line[0] == 'n') {
      std::istringstream iss(line);
      char n_char;
      int id;
      int64_t supply;
      iss >> n_char >> id >> supply;
      result.g.b[id - 1] = supply;

    } else if (line[0] == 'a') {
      // Auto-detect: 3 fields = uncapacitated, 5 fields = capacitated
      std::istringstream iss(line);
      char a_char;
      int from, to;
      int64_t v1, v2, v3;
      iss >> a_char >> from >> to >> v1;
      if (iss >> v2 >> v3) {
        // 5 fields: a from to low cap cost
        int64_t cap = v2;
        int64_t cost = v3;
        result.g.add_arc(from - 1, to - 1, cost, cap);
        result.is_capacitated = true;
      } else {
        // 3 fields: a from to cost
        int64_t cost = v1;
        result.g.add_arc(from - 1, to - 1, cost);
      }
    }
  }

  return result;
}

int main(int argc, char *argv[]) {
  // Parse command-line arguments
  bool csv_output = false;
  bool no_header = false;
  std::string filename;

  for (int i = 1; i < argc; i++) {
    if (std::strcmp(argv[i], "--csv") == 0) {
      csv_output = true;
    } else if (std::strcmp(argv[i], "--no-header") == 0) {
      no_header = true;
    } else {
      filename = argv[i];
    }
  }

  // Read input
  ParseResult parsed;
  if (!filename.empty()) {
    std::ifstream file(filename);
    if (!file.is_open()) {
      std::cerr << "Error: cannot open file '" << filename << "'" << std::endl;
      return 1;
    }
    parsed = parse_dimacs(file);
  } else {
    parsed = parse_dimacs(std::cin);
  }

  Graph g = parsed.g;
  int n_original = g.num_nodes;

  // Apply capacitated transformation if needed
  CapacitatedInfo cap_info;
  if (parsed.is_capacitated) {
    cap_info = transform_to_uncapacitated(g);
    g = cap_info.transformed;
  }

  // Calculate U = max|b[i]|
  int64_t max_u = 0;
  for (int i = 0; i < g.num_nodes; i++) {
    max_u = std::max(max_u, std::abs(g.b[i]));
  }

  // Extract basename
  std::string basename = filename;
  auto last_slash = basename.find_last_of("/\\");
  if (last_slash != std::string::npos) {
    basename = basename.substr(last_slash + 1);
  }
  auto dot_pos = basename.rfind(".min");
  if (dot_pos != std::string::npos) {
    basename = basename.substr(0, dot_pos);
  }

  if (!csv_output) {
    std::cout << "Graph loaded: " << n_original << " nodes, "
              << (parsed.is_capacitated ? cap_info.m_original : g.num_arcs())
              << " arcs, U=" << max_u;
    if (parsed.is_capacitated) {
      std::cout << " [CAPACITATED → transformed: " << g.num_nodes << " nodes, "
                << g.num_arcs() << " arcs]";
    }
    std::cout << std::endl;
  }

  // --- Run RHS-Scaling ---
  Graph g_rhs = g;
  Metrics rhs_metrics = RHSScaling::solve(g_rhs, n_original);

  // --- Run Orlin's Algorithm ---
  Graph g_orlin = g;
  Metrics orlin_metrics = Orlin::solve(g_orlin, n_original);

  // Override node/arc counts to show original graph size
  if (parsed.is_capacitated) {
    rhs_metrics.num_nodes = n_original;
    rhs_metrics.num_arcs = cap_info.m_original;
    orlin_metrics.num_nodes = n_original;
    orlin_metrics.num_arcs = cap_info.m_original;
  }

  // --- Output results ---
  if (csv_output) {
    if (!no_header) {
      Metrics::print_csv_header();
    }
    rhs_metrics.print_csv(basename, max_u);
    orlin_metrics.print_csv(basename, max_u);
  } else {
    rhs_metrics.print();
    orlin_metrics.print();

    if (rhs_metrics.feasible && orlin_metrics.feasible) {
      if (rhs_metrics.optimal_cost == orlin_metrics.optimal_cost) {
        std::cout << "✓ Both algorithms agree: optimal cost = "
                  << rhs_metrics.optimal_cost << std::endl;
      } else {
        std::cerr << "✗ MISMATCH! RHS=" << rhs_metrics.optimal_cost
                  << " vs Orlin=" << orlin_metrics.optimal_cost << std::endl;
      }
    }
  }

  return (rhs_metrics.feasible && orlin_metrics.feasible) ? 0 : 1;
}
