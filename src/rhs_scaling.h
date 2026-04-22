#pragma once
/**
 * rhs_scaling.h — RHS-Scaling algorithm for min-cost flow (Orlin 1989, Section
 * 3).
 *
 * Weakly polynomial: O(n log U * S(n,m)) where S(n,m) = O(m + n log n) with
 * Dijkstra. Works on uncapacitated networks.
 */

#include "graph.h"
#include "metrics.h"

/**
 * RHS-Scaling algorithm.
 * Solves the uncapacitated min-cost flow problem via bit-scaling on
 * supply/demand values.
 */
class RHSScaling {
public:
  /**
   * Run the RHS-Scaling algorithm on the given graph.
   * The graph's flow will be modified in-place to contain the optimal solution.
   *
   * @param g  The graph (modified in-place)
   * @return   Metrics with algorithm stats and optimal cost
   */
  static Metrics solve(Graph &g, int n_original = 0);
};
