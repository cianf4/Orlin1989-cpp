#pragma once
/**
 * capacitated.h — Capacitated → Uncapacitated transformation (Orlin 1989, §5).
 *
 * Transformation: each capacitated arc (i,j) cap u_ij, cost c_ij becomes:
 *   - Auxiliary node k, b(k) = -u_ij
 *   - Uncapacitated arc (i,k) cost c_ij
 *   - Uncapacitated arc (j,k) cost 0
 *   - b(j) += u_ij  (compensates lost incoming flow)
 *
 * After solving: flow on original arc (i,j) = flow on arc (i,k).
 *
 * Reduced network for Dijkstra: auxiliary nodes (index >= n_original) are
 * skipped. Their two arcs become shortcut arcs between original endpoints:
 *   - Forward shortcut (i→j): reduced cost = c_ij^π, residual = cap - flow
 *   - Backward shortcut (j→i): reduced cost = -c_ij^π, residual = flow
 * The π(k) terms cancel, so only original node potentials are needed.
 */

#include "graph.h"
#include <cstdint>
#include <vector>


/// Info about one capacitated arc that was transformed
struct TransformedArc {
  int orig_from;     ///< From node in original graph
  int orig_to;       ///< To node in original graph
  int64_t orig_cost; ///< Cost in original graph
  int64_t orig_cap;  ///< Capacity in original graph
  int aux_node;      ///< Auxiliary node index in transformed graph
  int arc_ik_idx;    ///< Index of forward arc (from → aux) in transformed graph
  int arc_jk_idx;    ///< Index of forward arc (to → aux) in transformed graph
};

/// Result of the capacitated-to-uncapacitated transformation
struct CapacitatedInfo {
  Graph transformed;
  std::vector<TransformedArc> arc_map;
  int n_original;       ///< Number of original nodes
  int m_original;       ///< Number of original arcs
  bool was_transformed; ///< True if any arcs were capacitated
};

/**
 * Transform a graph with capacitated arcs to an equivalent uncapacitated graph.
 * Arcs with cap == INF are copied as-is (already uncapacitated).
 */
inline CapacitatedInfo transform_to_uncapacitated(const Graph &orig) {
  CapacitatedInfo info;
  info.n_original = orig.num_nodes;
  info.m_original = orig.num_arcs();
  info.was_transformed = false;

  const int n = orig.num_nodes;
  const int m = static_cast<int>(orig.arcs.size());

  // Count capacitated arcs
  int num_cap = 0;
  for (int i = 0; i < m; i += 2) {
    if (orig.arcs[i].cap < INF)
      num_cap++;
  }

  if (num_cap == 0) {
    info.transformed = orig;
    return info;
  }

  info.was_transformed = true;
  int n_new = n + num_cap;
  info.transformed = Graph(n_new);

  // Copy original b values
  for (int i = 0; i < n; i++) {
    info.transformed.b[i] = orig.b[i];
  }

  int aux_idx = n;
  for (int i = 0; i < m; i += 2) {
    const Arc &fwd = orig.arcs[i];
    int from = orig.arcs[fwd.rev].to;
    int to = fwd.to;

    if (fwd.cap >= INF) {
      // Uncapacitated: copy directly
      info.transformed.add_arc(from, to, fwd.cost);
    } else {
      // Capacitated: add auxiliary node + 2 uncapacitated arcs
      int k = aux_idx++;

      int ik = info.transformed.add_arc(from, k, fwd.cost); // (i,k) cost c_ij
      int jk = info.transformed.add_arc(to, k, 0);          // (j,k) cost 0

      info.transformed.b[k] = -fwd.cap;  // Demand at aux node
      info.transformed.b[to] += fwd.cap; // Compensate node j

      TransformedArc ta;
      ta.orig_from = from;
      ta.orig_to = to;
      ta.orig_cost = fwd.cost;
      ta.orig_cap = fwd.cap;
      ta.aux_node = k;
      ta.arc_ik_idx = ik;
      ta.arc_jk_idx = jk;
      info.arc_map.push_back(ta);
    }
  }

  return info;
}

/**
 * Extract optimal cost from the solved transformed graph.
 * Cost = sum of flow * cost on all forward arcs (cost-0 arcs contribute 0).
 */
inline int64_t extract_cost(const CapacitatedInfo &info) {
  int64_t cost = 0;
  const auto &arcs = info.transformed.arcs;
  for (int i = 0; i < static_cast<int>(arcs.size()); i += 2) {
    cost += arcs[i].flow * arcs[i].cost;
  }
  return cost;
}

/**
 * Extract flow on original capacitated arcs.
 * For each TransformedArc, flow = flow on arc (i,k).
 */
inline std::vector<int64_t> extract_cap_flows(const CapacitatedInfo &info) {
  std::vector<int64_t> flows(info.arc_map.size());
  for (size_t i = 0; i < info.arc_map.size(); i++) {
    flows[i] = info.transformed.arcs[info.arc_map[i].arc_ik_idx].flow;
  }
  return flows;
}
