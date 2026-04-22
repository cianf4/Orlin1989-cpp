#pragma once
/**
 * orlin.h — Orlin's Strongly Polynomial min cost flow algorithm.
 *
 * Based on Orlin 1989 Sections 4.1-4.5 (uncapacitated case).
 * Four modifications over RHS-Scaling:
 *   1. Contraction: arcs with flow ≥ 3nΔ → merge endpoints via Union-Find
 *   2. Alpha threshold: S(αΔ), T(αΔ) with α = 3/4
 *   3. Δ initialization: max|e(i)| instead of power-of-2
 *   4. Complete regeneration: when all flows = 0 and all |e(i)| < Δ
 *
 * Followed by an expansion phase to recover flow on the original network.
 */

#include "graph.h"
#include "metrics.h"

class Orlin {
public:
  /**
   * Solve the minimum cost flow problem on graph g.
   * Modifies g.arcs[].flow in-place.
   * Returns metrics including optimal cost and performance data.
   */
  static Metrics solve(Graph &g, int n_original = 0);
};
