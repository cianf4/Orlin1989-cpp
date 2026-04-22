/**
 * orlin.cpp — Orlin's Strongly Polynomial min cost flow (Orlin 1989, Section
 * 4).
 *
 * Algorithm (Section 4.3 pseudocode):
 *   1. Init: x=0, π=0, e=b, Δ = max|e(i)|
 *   2. While unbalanced nodes exist:
 *      a. Complete regeneration check: if all flows=0 and all |e(i)|<Δ → Δ =
 * max|e(i)| b. Contraction: for each arc with flow ≥ 3nΔ → contract endpoints
 *         Redefine costs as reduced costs, reset π=0
 *      c. S(αΔ), T(αΔ) with α=3/4
 *      d. Augmentation loop (same as RHS-Scaling)
 *      e. Δ /= 2
 *   3. Expansion phase:
 *      a. Decontract: recover potentials in reverse order
 *      b. Build G₀ (arcs with reduced cost = 0), add super-source/sink
 *      c. Max-flow on G₀ → optimal flow on the original network
 */

#include "orlin.h"
#include "dijkstra.h"
#include "maxflow.h"
#include "union_find.h"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <vector>

/// Alpha parameter: any value in (1/2, 1). We use 3/4.
static constexpr double ALPHA = 0.75;

/**
 * Record of a single contraction operation, for decontraction.
 */
struct ContractionRecord {
  int node_u; ///< First node of the contracted pair
  int node_v; ///< Second node of the contracted pair
  int rep;    ///< Representative node after union
};

/**
 * We also need to track the original costs, since we redefine them.
 */
struct OriginalArcCost {
  int64_t cost;
};

Metrics Orlin::solve(Graph &g, int n_original) {
  const bool capacitated = (n_original > 0 && n_original < g.num_nodes);
  Metrics metrics;
  metrics.algorithm_name = "Orlin";
  metrics.num_nodes = g.num_nodes;
  metrics.num_arcs = g.num_arcs();
  Timer timer;

  const int n = g.num_nodes;
  const int m = static_cast<int>(g.arcs.size());

  // --- Step 1: Initialize ---
  g.reset_flow();
  std::vector<int64_t> pi(n, 0); // Node potentials
  std::vector<int64_t> e = g.b;  // Imbalance = supply/demand

  UnionFind uf(n);

  // Track contraction history for decontraction
  std::vector<ContractionRecord> contraction_history;

  // Save original costs before any redefinition (needed to compute final cost)
  std::vector<int64_t> original_costs(m / 2);
  for (int i = 0; i < m; i += 2) {
    original_costs[i / 2] = g.arcs[i].cost;
  }

  // Accumulated potential offset from cost redefinitions (Lemma 15)
  std::vector<int64_t> pi_accumulated(n, 0);

  // Compute initial Δ = max|e(i)|
  int64_t delta = 0;
  for (int i = 0; i < n; i++) {
    delta = std::max(delta, std::abs(e[i]));
  }

  // Check trivial case
  if (delta == 0) {
    metrics.feasible = true;
    metrics.optimal_cost = 0;
    metrics.total_time_ns = timer.elapsed_ns();
    return metrics;
  }

  // --- Investigation: log initial stats ---
  metrics.delta_init = delta;
  metrics.max_initial_abs_e = delta; // delta == max|e(i)| == max|b(i)| here
  for (int i = 0; i < n; i++) {
    if (e[i] > 0)
      metrics.sum_positive_e += e[i];
    if (e[i] < 0)
      metrics.sum_negative_e += (-e[i]);
  }

  // --- Step 2: Scaling phases ---
  while (delta >= 1) {
    metrics.num_scaling_phases++;

    // --- Complete regeneration check (Section 4.3) ---
    // Paper: "if x_ij = 0 for all (i,j) ∈ Ā" — Ā is the CONTRACTED network,
    // so we must skip self-loops (arcs between nodes in the same component).
    {
      bool all_flows_zero = true;
      for (int i = 0; i < m && all_flows_zero; i += 2) {
        int from = g.arcs[g.arcs[i].rev].to;
        int to = g.arcs[i].to;
        if (uf.find(from) == uf.find(to))
          continue; // Self-loop in contracted graph — skip
        if (g.arcs[i].flow != 0)
          all_flows_zero = false;
      }

      if (all_flows_zero) {
        int64_t max_e = 0;
        for (int i = 0; i < n; i++) {
          if (uf.find(i) == i) {
            max_e = std::max(max_e, std::abs(e[i]));
          }
        }
        if (max_e < delta && max_e > 0) {
          delta = max_e;
          metrics.num_complete_regenerations++;
        }
      }
    }

    // Cache components for Dijkstra efficiency and potential updates
    std::vector<std::vector<int>> components(n);
    for (int i = 0; i < n; i++) {
      components[uf.find(i)].push_back(i);
    }

    // --- Contraction step (Section 4.1) ---
    {
      int64_t threshold = 3LL * n * delta;
      bool contracted_this_phase = false;

      for (int i = 0; i < m; i += 2) {
        // For forward arc at index i, 'from' = reverse arc's 'to'
        int from_node = uf.find(g.arcs[g.arcs[i].rev].to);
        int to_node = uf.find(g.arcs[i].to);

        if (from_node == to_node)
          continue; // Already contracted

        if (g.arcs[i].flow >= threshold) {
          ContractionRecord rec;
          rec.node_u = from_node;
          rec.node_v = to_node;
          rec.rep = uf.unite(from_node, to_node);
          contraction_history.push_back(rec);

          // Merge imbalances into representative
          int other = (rec.rep == from_node) ? to_node : from_node;
          e[rec.rep] += e[other];
          e[other] = 0;

          components[rec.rep].insert(components[rec.rep].end(),
                                     components[other].begin(),
                                     components[other].end());
          components[other].clear();

          metrics.num_contractions++;
          contracted_this_phase = true;
        }
      }

      // After contracting, redefine costs as reduced costs and reset π
      // (Section 4.1: "redefine costs as current reduced costs")
      if (contracted_this_phase) {
        metrics.num_cost_redefinitions++;
        // Accumulate current π into the total offset
        for (int i = 0; i < n; i++) {
          pi_accumulated[i] += pi[i];
        }
        // Redefine arc costs: c_ij := c_ij^π = c_ij - π(from) + π(to)
        for (int i = 0; i < m; i += 2) {
          int from = g.arcs[g.arcs[i].rev].to;
          int to = g.arcs[i].to;
          g.arcs[i].cost = g.arcs[i].cost - pi[from] + pi[to];
          g.arcs[i + 1].cost = -g.arcs[i].cost;
        }
        // Reset potentials to zero
        std::fill(pi.begin(), pi.end(), 0);
      }
    }

    // --- Build S(αΔ) and T(αΔ) ---
    int64_t alpha_delta = static_cast<int64_t>(std::ceil(ALPHA * delta));
    std::vector<int> S, T_set;

    // components is already initialized and maintained during contraction

    for (int i = 0; i < n; i++) {
      if (uf.find(i) != i)
        continue;
      if (e[i] >= alpha_delta)
        S.push_back(i);
      if (e[i] <= -alpha_delta)
        T_set.push_back(i);
    }

    // --- Augmentation loop ---
    while (!S.empty() && !T_set.empty()) {
      int k = S.back();
      int v = T_set.back();

      metrics.num_dijkstra_calls++;
      DijkstraResult dijk =
          capacitated ? dijkstra_reduced_contracted(g, k, pi, uf, components,
                                                    n_original)
                      : dijkstra_contracted(g, k, pi, uf, components);
      metrics.num_arc_scans += dijk.arc_scans;

      // Compute distances for auxiliary nodes from their neighbors
      if (capacitated) {
        for (int aux = n_original; aux < n; aux++) {
          for (int back_arc : g.adj[aux]) {
            int fwd = g.arcs[back_arc].rev;
            int from = g.arcs[back_arc].to;
            if (g.residual_cap(fwd) <= 0)
              continue;
            if (dijk.dist[uf.find(from)] >= INF)
              continue;
            int64_t rc = g.arcs[fwd].cost - pi[uf.find(from)] + pi[aux];
            if (rc < 0)
              rc = 0;
            int64_t d = dijk.dist[uf.find(from)] + rc;
            if (d < dijk.dist[aux]) {
              dijk.dist[aux] = d;
              dijk.parent_arc[aux] = fwd;
            }
          }
        }
      }

      if (dijk.dist[v] >= INF) {
        T_set.pop_back();
        continue;
      }

      // Update potentials: π(i) -= d(i)
      int64_t d_max = 0;
      for (int i = 0; i < n; i++) {
        if (uf.find(i) == i && dijk.dist[i] < INF) {
          d_max = std::max(d_max, dijk.dist[i]);
        }
      }
      for (int i = 0; i < n; i++) {
        if (uf.find(i) == i) {
          int64_t d = (dijk.dist[i] < INF) ? dijk.dist[i] : d_max;
          for (int node : components[i]) {
            pi[node] -= d;
          }
        }
      }

      // Reconstruct shortest path and augment units
      // RIGOROUS BOTTLENECK: Must respect residual capacity (especially for
      // backward arcs) amount = min(e[k], -e[v], delta, min_path_residual_cap)
      std::vector<int> path =
          capacitated ? reconstruct_path_reduced_contracted(g, dijk, k, v, uf,
                                                            n_original)
                      : reconstruct_path_contracted(g, dijk, k, v, uf);
      if (path.empty()) {
        T_set.pop_back();
        continue;
      }

      int64_t path_cap = INF;
      for (int arc_idx : path) {
        path_cap = std::min(path_cap, g.residual_cap(arc_idx));
      }

      int64_t amount = std::min({e[k], -e[v], delta, path_cap});
      if (amount <= 0) {
        // If we can't push flow, this node combination is stuck for this delta
        T_set.pop_back();
        continue;
      }

      for (int arc_idx : path) {
        g.augment(arc_idx, amount);
      }
      metrics.num_augmentations++;

      // Update imbalances at representative nodes
      e[k] -= amount;
      e[v] += amount;

      // Rebuild S and T
      S.clear();
      T_set.clear();
      for (int i = 0; i < n; i++) {
        if (uf.find(i) != i)
          continue;
        if (e[i] >= alpha_delta)
          S.push_back(i);
        if (e[i] <= -alpha_delta)
          T_set.push_back(i);
      }
    }

    // Halve Δ
    if (delta > 1)
      delta = (delta + 1) / 2;
    else
      delta = 0;
  }

  // Count final contracted graph size (unique representatives)
  {
    int contracted_count = 0;
    for (int i = 0; i < n; i++) {
      if (uf.find(i) == i)
        contracted_count++;
    }
    metrics.contracted_nodes_final = contracted_count;
  }

  // --- Step 3: Expansion phase (Section 4.5) ---

  // Step 3a: Accumulate final potentials
  for (int i = 0; i < n; i++) {
    pi_accumulated[i] += pi[i];
  }

  // Step 3b: Potentials are already correct in pi_accumulated.
  // Section 4.5 of Orlin (1989) relies on Lemma 7 potentials
  // accumulated during all scaling phases. NO manual decontraction needed.

  // Step 3c: Satisfy residual imbalances using max-flow on G₀
  // G₀ = Residual network focused on arcs with reduced cost = 0.
  // In the uncapacitated case, forward arcs have cap ∞,
  // and backward arcs have cap f_ij (the flow we can push back).

  Graph g_maxflow(n + 2);
  int super_source = n;
  int super_sink = n + 1;

  // Track which original arcs map to which g_maxflow arcs
  std::vector<int> arc_mapping;

  for (int i = 0; i < m; i += 2) {
    int u = g.arcs[i + 1].to; // from
    int v = g.arcs[i].to;     // to

    int64_t red_cost =
        original_costs[i / 2] - pi_accumulated[u] + pi_accumulated[v];

    // Forward arc: can push flow if c^pi == 0
    if (red_cost == 0) {
      g_maxflow.add_arc(u, v, 0, INF);
      arc_mapping.push_back(i);
    }
    // Backward arc: can push flow BACK if c^pi == 0 AND f_ij > 0
    if (red_cost == 0 && g.arcs[i].flow > 0) {
      g_maxflow.add_arc(v, u, 0, g.arcs[i].flow);
      arc_mapping.push_back(i + 1);
    }
  }

  // Calculate residual imbalances b' = b_i - net_flow(i)
  // net_flow(i) = outgoing_flow - incoming_flow
  std::vector<int64_t> net_flows(n, 0);
  for (int i = 0; i < m; i += 2) {
    int u = g.arcs[i + 1].to;
    int v = g.arcs[i].to;
    int64_t f = g.arcs[i].flow;
    net_flows[u] += f;
    net_flows[v] -= f;
  }

  int64_t total_residual_supply = 0;
  for (int i = 0; i < n; i++) {
    int64_t residual_b = g.b[i] - net_flows[i];
    if (residual_b > 0) {
      g_maxflow.add_arc(super_source, i, 0, residual_b);
      total_residual_supply += residual_b;
    } else if (residual_b < 0) {
      g_maxflow.add_arc(i, super_sink, 0, -residual_b);
    }
  }

  // Solve max-flow for internal balancing
  int64_t max_residual_flow = edmonds_karp(g_maxflow, super_source, super_sink);

  // Check feasibility
  metrics.feasible = (max_residual_flow == total_residual_supply);

  // Transfer additional flows back
  for (int k = 0; k < static_cast<int>(arc_mapping.size()); k++) {
    int orig_idx = arc_mapping[k];
    int64_t f = g_maxflow.arcs[k * 2].flow;
    if (f > 0) {
      g.augment(orig_idx, f);
    }
  }

  // Calculate final optimal cost using original costs
  int64_t total_cost = 0;
  for (int i = 0; i < m; i += 2) {
    total_cost += g.arcs[i].flow * original_costs[i / 2];
  }

  // Calculate total system supply
  int64_t total_system_supply = 0;
  for (int i = 0; i < n; i++) {
    if (g.b[i] > 0)
      total_system_supply += g.b[i];
  }

  metrics.optimal_cost = total_cost;
  metrics.total_flow = total_system_supply;
  metrics.total_time_ns = timer.elapsed_ns();
  return metrics;
}
