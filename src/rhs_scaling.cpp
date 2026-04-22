/**
 * rhs_scaling.cpp — RHS-Scaling algorithm implementation (Orlin 1989, Section
 * 3, Figure 3).
 *
 * Algorithm:
 *   1. Init: x=0, π=0, e=b, Δ = 2^⌊log₂ U⌋
 *   2. While unbalanced nodes exist:
 *      a. Build S(Δ) = {i : e(i) ≥ Δ}, T(Δ) = {i : e(i) ≤ -Δ}
 *      b. While S(Δ) ≠ ∅ and T(Δ) ≠ ∅:
 *         - Pick k ∈ S(Δ), v ∈ T(Δ)
 *         - Dijkstra from k with reduced costs
 *         - Update potentials: π(i) -= d(i)
 *         - Augment Δ units along shortest path from k to v
 *         - Update e, S(Δ), T(Δ)
 *      c. Δ /= 2
 */

#include "rhs_scaling.h"
#include "dijkstra.h"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <vector>

Metrics RHSScaling::solve(Graph &g, int n_original) {
  // n_original > 0 means capacitated transformed graph
  const bool capacitated = (n_original > 0 && n_original < g.num_nodes);
  Metrics metrics;
  metrics.algorithm_name = "RHS-Scaling";
  metrics.num_nodes = g.num_nodes;
  metrics.num_arcs = g.num_arcs();
  Timer timer;

  const int n = g.num_nodes;

  // --- Step 1: Initialize ---
  g.reset_flow();
  std::vector<int64_t> pi(n, 0); // Node potentials
  std::vector<int64_t> e = g.b;  // Imbalance = supply/demand initially

  // Compute U = max |b(i)|
  int64_t U = 0;
  for (int i = 0; i < n; i++) {
    U = std::max(U, std::abs(e[i]));
  }

  // Check trivial case: no supply/demand
  if (U == 0) {
    metrics.feasible = true;
    metrics.optimal_cost = 0;
    metrics.total_time_ns = timer.elapsed_ns();
    return metrics;
  }

  // Δ = 2^⌊log₂ U⌋ (largest power of 2 ≤ U)
  int64_t delta = 1;
  while (delta * 2 <= U) {
    delta *= 2;
  }

  // --- Investigation: log initial stats ---
  metrics.delta_init = delta;
  metrics.max_initial_abs_e = U; // U == max|e(i)| == max|b(i)| at this point
  for (int i = 0; i < n; i++) {
    if (e[i] > 0) metrics.sum_positive_e += e[i];
    if (e[i] < 0) metrics.sum_negative_e += (-e[i]);
  }

  // --- Step 2: Scaling phases ---
  while (delta >= 1) {
    metrics.num_scaling_phases++;

    // Build S(Δ) and T(Δ)
    std::vector<int> S, T;
    for (int i = 0; i < n; i++) {
      if (e[i] >= delta)
        S.push_back(i);
      if (e[i] <= -delta)
        T.push_back(i);
    }

    // Augmentation loop within this phase
    while (!S.empty() && !T.empty()) {
      int k = S.back(); // Source node (excess ≥ Δ)
      int v = T.back(); // Sink node (deficit ≤ -Δ)

      // Dijkstra from k
      metrics.num_dijkstra_calls++;
      DijkstraResult dijk = capacitated ? dijkstra_reduced(g, k, pi, n_original)
                                        : dijkstra(g, k, pi);
      metrics.num_arc_scans += dijk.arc_scans;

      // Compute distances for auxiliary nodes from their neighbors
      if (capacitated) {
        for (int aux = n_original; aux < n; aux++) {
          for (int back_arc : g.adj[aux]) {
            int fwd = g.arcs[back_arc].rev;
            int from = g.arcs[back_arc].to;
            if (g.residual_cap(fwd) <= 0)
              continue;
            if (dijk.dist[from] >= INF)
              continue;
            int64_t rc = g.arcs[fwd].cost - pi[from] + pi[aux];
            if (rc < 0)
              rc = 0;
            int64_t d = dijk.dist[from] + rc;
            if (d < dijk.dist[aux]) {
              dijk.dist[aux] = d;
              dijk.parent_arc[aux] = fwd;
            }
          }
        }
      }

      // Check if v is reachable
      if (dijk.dist[v] >= INF) {
        T.pop_back();
        continue;
      }

      // Update potentials: π(i) -= d(i)  (Lemma 3)
      int64_t d_max = 0;
      for (int i = 0; i < n; i++) {
        if (dijk.dist[i] < INF) {
          d_max = std::max(d_max, dijk.dist[i]);
        }
      }
      for (int i = 0; i < n; i++) {
        int64_t d = (dijk.dist[i] < INF) ? dijk.dist[i] : d_max;
        pi[i] -= d;
      }

      // Reconstruct shortest path from k to v
      std::vector<int> path =
          capacitated ? reconstruct_path_reduced(g, dijk, k, v, n_original)
                      : reconstruct_path(g, dijk, k, v);
      assert(!path.empty());

      // Augment Δ units along the path
      for (int arc_idx : path) {
        g.augment(arc_idx, delta);
      }
      metrics.num_augmentations++;

      // Update imbalances
      e[k] -= delta;
      e[v] += delta;

      // Rebuild S(Δ) and T(Δ)
      // (Simple approach: rebuild from scratch each time.
      //  Could be optimized, but correctness first.)
      S.clear();
      T.clear();
      for (int i = 0; i < n; i++) {
        if (e[i] >= delta)
          S.push_back(i);
        if (e[i] <= -delta)
          T.push_back(i);
      }
    }

    // Halve Δ
    delta /= 2;
  }

  // --- Step 3: Compute results ---
  // Check feasibility: all imbalances should be zero
  metrics.feasible = true;
  for (int i = 0; i < n; i++) {
    if (e[i] != 0) {
      metrics.feasible = false;
      break;
    }
  }

  // Compute optimal cost: sum of cost * flow for forward arcs only
  int64_t total_cost = 0;
  for (int i = 0; i < static_cast<int>(g.arcs.size()); i += 2) {
    // Forward arcs are at even indices
    total_cost += g.arcs[i].cost * g.arcs[i].flow;
  }
  metrics.optimal_cost = total_cost;

  // Compute total flow (sum of flow on arcs leaving supply nodes)
  int64_t tflow = 0;
  for (int i = 0; i < n; i++) {
    if (g.b[i] > 0)
      tflow += g.b[i] - e[i];
  }
  // Simpler: total flow = sum of positive flows on forward arcs... but
  // easiest is just total supply minus remaining excess
  metrics.total_flow = tflow;

  metrics.total_time_ns = timer.elapsed_ns();
  return metrics;
}
