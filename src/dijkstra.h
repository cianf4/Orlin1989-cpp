#pragma once
/**
 * dijkstra.h — Dijkstra shortest path with reduced costs.
 *
 * Uses a binary min-heap (std::priority_queue with greater<>).
 * Only traverses arcs with positive residual capacity.
 * Edge weights are reduced costs: c_ij^π = cost - π[from] + π[to].
 *
 * Two variants:
 *   - dijkstra(): standard, used by RHS-Scaling
 *   - dijkstra_contracted(): handles Union-Find contractions, used by Orlin
 */

#include "graph.h"
#include "union_find.h"
#include <cstdint>
#include <queue>
#include <vector>

/// Result of a Dijkstra run
struct DijkstraResult {
  std::vector<int64_t> dist; ///< Shortest distance from source to each node
  std::vector<int>
      parent_arc; ///< Arc index used to reach each node (-1 if unreachable)
  int64_t arc_scans = 0; ///< Number of arcs examined
};

/**
 * Run Dijkstra from source node `src` on the residual graph of `g`,
 * using reduced costs with potentials `pi`.
 *
 * Reduced cost of arc a: c_a^π = a.cost - pi[from] + pi[a.to]
 * Only considers arcs with residual_cap > 0.
 */
inline DijkstraResult dijkstra(const Graph &g, int src,
                               const std::vector<int64_t> &pi) {
  const int n = g.num_nodes;
  DijkstraResult res;
  res.dist.assign(n, INF);
  res.parent_arc.assign(n, -1);

  using Pair = std::pair<int64_t, int>;
  std::priority_queue<Pair, std::vector<Pair>, std::greater<Pair>> pq;

  res.dist[src] = 0;
  pq.push({0, src});

  while (!pq.empty()) {
    auto [d, u] = pq.top();
    pq.pop();

    if (d > res.dist[u])
      continue;

    for (int arc_idx : g.adj[u]) {
      const Arc &a = g.arcs[arc_idx];

      if (g.residual_cap(arc_idx) <= 0)
        continue;

      res.arc_scans++;
      int64_t reduced_cost = a.cost - pi[u] + pi[a.to];
      assert(reduced_cost >= 0);

      int64_t new_dist = d + reduced_cost;
      if (new_dist < res.dist[a.to]) {
        res.dist[a.to] = new_dist;
        res.parent_arc[a.to] = arc_idx;
        pq.push({new_dist, a.to});
      }
    }
  }

  return res;
}

/**
 * Dijkstra with Union-Find contraction support (used by Orlin's algorithm).
 *
 * Nodes are mapped to their representative via uf.find().
 * Distances are computed and stored at the representative level.
 *
 * To efficiently traverse all nodes in a component, we use the `components`
 * list which must be pre-built and passed to the function.
 */
inline DijkstraResult
dijkstra_contracted(const Graph &g, int src, const std::vector<int64_t> &pi,
                    UnionFind &uf,
                    const std::vector<std::vector<int>> &components) {
  const int n = g.num_nodes;
  DijkstraResult res;
  res.dist.assign(n, INF);
  res.parent_arc.assign(n, -1);

  using Pair = std::pair<int64_t, int>;
  std::priority_queue<Pair, std::vector<Pair>, std::greater<Pair>> pq;

  // Source must be a representative
  int src_rep = uf.find(src);
  res.dist[src_rep] = 0;
  pq.push({0, src_rep});

  while (!pq.empty()) {
    auto [d, u_rep] = pq.top();
    pq.pop();

    if (d > res.dist[u_rep])
      continue;

    // Scan all arcs leaving any node in the component u_rep
    for (int node : components[u_rep]) {
      for (int arc_idx : g.adj[node]) {
        const Arc &a = g.arcs[arc_idx];

        if (g.residual_cap(arc_idx) <= 0)
          continue;

        int to_rep = uf.find(a.to);
        if (to_rep == u_rep)
          continue; // Self-loop in the contracted graph

        res.arc_scans++;
        // Reduced cost: c_ij - pi[u_rep] + pi[to_rep]
        int64_t reduced_cost = a.cost - pi[u_rep] + pi[to_rep];
        // In some cases (due to unreachable node logic), reduced_cost might be
        // slightly < 0? Standard Dijkstra requires non-negative weights.
        if (reduced_cost < 0)
          reduced_cost = 0;

        int64_t new_dist = d + reduced_cost;
        if (new_dist < res.dist[to_rep]) {
          res.dist[to_rep] = new_dist;
          res.parent_arc[to_rep] = arc_idx;
          pq.push({new_dist, to_rep});
        }
      }
    }
  }

  return res;
}

/**
 * Reconstruct the path from src to dst using DijkstraResult.
 * Returns list of arc indices from src to dst.
 * Returns empty vector if dst is unreachable.
 */
inline std::vector<int>
reconstruct_path(const Graph &g, const DijkstraResult &res, int src, int dst) {
  if (res.dist[dst] >= INF)
    return {};

  std::vector<int> path;
  for (int v = dst; v != src;) {
    int arc_idx = res.parent_arc[v];
    if (arc_idx == -1)
      return {}; // Safety
    path.push_back(arc_idx);
    // Find the 'from' node of this arc
    v = g.arcs[g.arcs[arc_idx].rev].to;
  }
  std::reverse(path.begin(), path.end());
  return path;
}

/**
 * Reconstruct path in the contracted graph.
 * Returns list of original arc indices.
 */
inline std::vector<int> reconstruct_path_contracted(const Graph &g,
                                                    const DijkstraResult &res,
                                                    int src_rep, int dst_rep,
                                                    UnionFind &uf) {
  if (res.dist[dst_rep] >= INF)
    return {};

  std::vector<int> path;
  for (int v_rep = dst_rep; v_rep != src_rep;) {
    int arc_idx = res.parent_arc[v_rep];
    if (arc_idx == -1)
      return {};
    path.push_back(arc_idx);
    // The 'from' node of this arc belongs to the PREVIOUS representative
    int from_orig = g.arcs[g.arcs[arc_idx].rev].to;
    v_rep = uf.find(from_orig);
  }
  std::reverse(path.begin(), path.end());
  return path;
}

// ============================================================
// Reduced-network Dijkstra variants for capacitated graphs
// (Orlin 1989, Section 5)
//
// Auxiliary nodes (index >= n_original) are SKIPPED.
// Their 2-arc paths become shortcut arcs between original nodes.
// Key property: π(k) cancels out, so shortcut reduced cost =
//   forward: c_ij - π(i) + π(j)   (if flow < cap, i.e. x_jk > 0)
//   backward: -c_ij - π(j) + π(i) (if flow > 0, i.e. x_ik > 0)
// ============================================================

/**
 * Reduced-network Dijkstra for RHS-Scaling on capacitated transformed graphs.
 *
 * Runs Dijkstra only on original nodes (index < n_original).
 * Arcs to auxiliary nodes are converted to shortcut arcs on-the-fly.
 * The parent_arc for shortcuts points to the FIRST arc (original→aux) for
 * path reconstruction.
 *
 * @param n_original  Number of original (non-auxiliary) nodes
 */
inline DijkstraResult dijkstra_reduced(const Graph &g, int src,
                                       const std::vector<int64_t> &pi,
                                       int n_original) {
  const int n = g.num_nodes;
  DijkstraResult res;
  res.dist.assign(n, INF);
  res.parent_arc.assign(n, -1);

  using Pair = std::pair<int64_t, int>;
  std::priority_queue<Pair, std::vector<Pair>, std::greater<Pair>> pq;

  res.dist[src] = 0;
  pq.push({0, src});

  while (!pq.empty()) {
    auto [d, u] = pq.top();
    pq.pop();

    if (d > res.dist[u])
      continue;

    for (int arc_idx : g.adj[u]) {
      const Arc &a = g.arcs[arc_idx];
      if (g.residual_cap(arc_idx) <= 0)
        continue;

      res.arc_scans++;
      int to = a.to;

      if (to < n_original) {
        // Normal arc to an original node — standard relaxation
        int64_t reduced_cost = a.cost - pi[u] + pi[to];
        assert(reduced_cost >= 0);
        int64_t new_dist = d + reduced_cost;
        if (new_dist < res.dist[to]) {
          res.dist[to] = new_dist;
          res.parent_arc[to] = arc_idx;
          pq.push({new_dist, to});
        }
      } else {
        // Arc to auxiliary node k — compute shortcuts through k
        // k has exactly the backward arcs in adj[k]
        for (int k_arc_idx : g.adj[to]) {
          const Arc &ka = g.arcs[k_arc_idx];
          if (g.residual_cap(k_arc_idx) <= 0)
            continue;
          int final_to = ka.to;
          if (final_to == u)
            continue; // Skip going back to where we came from
          if (final_to >= n_original)
            continue; // Shouldn't happen, but safety

          res.arc_scans++;
          // Shortcut reduced cost: π(k) cancels
          // = (a.cost - pi[u] + pi[k]) + (ka.cost - pi[k] + pi[final_to])
          // = a.cost + ka.cost - pi[u] + pi[final_to]
          int64_t shortcut_cost = a.cost + ka.cost - pi[u] + pi[final_to];
          if (shortcut_cost < 0)
            shortcut_cost = 0; // Numerical guard
          int64_t new_dist = d + shortcut_cost;
          if (new_dist < res.dist[final_to]) {
            res.dist[final_to] = new_dist;
            // Store the first arc of the shortcut for path reconstruction
            res.parent_arc[final_to] = arc_idx;
            pq.push({new_dist, final_to});
          }
        }
      }
    }
  }

  return res;
}

/**
 * Reduced-network Dijkstra with Union-Find contraction support.
 * For Orlin's algorithm on capacitated transformed graphs.
 *
 * Combines reduced network (skip aux nodes) with contraction (Union-Find).
 *
 * @param n_original  Number of original (non-auxiliary) nodes
 */
inline DijkstraResult dijkstra_reduced_contracted(
    const Graph &g, int src, const std::vector<int64_t> &pi, UnionFind &uf,
    const std::vector<std::vector<int>> &components, int n_original) {
  const int n = g.num_nodes;
  DijkstraResult res;
  res.dist.assign(n, INF);
  res.parent_arc.assign(n, -1);

  using Pair = std::pair<int64_t, int>;
  std::priority_queue<Pair, std::vector<Pair>, std::greater<Pair>> pq;

  int src_rep = uf.find(src);
  res.dist[src_rep] = 0;
  pq.push({0, src_rep});

  while (!pq.empty()) {
    auto [d, u_rep] = pq.top();
    pq.pop();

    if (d > res.dist[u_rep])
      continue;

    // Scan all arcs leaving any node in the component u_rep
    // Only consider original nodes in the component (aux nodes < n_original
    // check)
    for (int node : components[u_rep]) {
      for (int arc_idx : g.adj[node]) {
        const Arc &a = g.arcs[arc_idx];
        if (g.residual_cap(arc_idx) <= 0)
          continue;

        int to = a.to;

        if (to < n_original) {
          // Normal arc to original node
          int to_rep = uf.find(to);
          if (to_rep == u_rep)
            continue;

          res.arc_scans++;
          int64_t reduced_cost = a.cost - pi[u_rep] + pi[to_rep];
          if (reduced_cost < 0)
            reduced_cost = 0;
          int64_t new_dist = d + reduced_cost;
          if (new_dist < res.dist[to_rep]) {
            res.dist[to_rep] = new_dist;
            res.parent_arc[to_rep] = arc_idx;
            pq.push({new_dist, to_rep});
          }
        } else {
          // Arc to auxiliary node — compute shortcuts
          for (int k_arc_idx : g.adj[to]) {
            const Arc &ka = g.arcs[k_arc_idx];
            if (g.residual_cap(k_arc_idx) <= 0)
              continue;
            int final_to = ka.to;
            if (final_to >= n_original)
              continue;
            int final_rep = uf.find(final_to);
            if (final_rep == u_rep)
              continue;

            res.arc_scans++;
            int64_t shortcut_cost =
                a.cost + ka.cost - pi[u_rep] + pi[final_rep];
            if (shortcut_cost < 0)
              shortcut_cost = 0;
            int64_t new_dist = d + shortcut_cost;
            if (new_dist < res.dist[final_rep]) {
              res.dist[final_rep] = new_dist;
              res.parent_arc[final_rep] = arc_idx;
              pq.push({new_dist, final_rep});
            }
          }
        }
      }
    }
  }

  return res;
}

/**
 * Reconstruct path from reduced-network Dijkstra.
 * Expands shortcuts through auxiliary nodes into their 2-arc paths.
 */
inline std::vector<int> reconstruct_path_reduced(const Graph &g,
                                                 const DijkstraResult &res,
                                                 int src, int dst,
                                                 int n_original) {
  if (res.dist[dst] >= INF)
    return {};

  std::vector<int> path;
  for (int v = dst; v != src;) {
    int arc_idx = res.parent_arc[v];
    if (arc_idx == -1)
      return {};

    const Arc &a = g.arcs[arc_idx];
    if (a.to >= n_original && a.to != v) {
      // Shortcut: arc goes to aux node k (transit). Find second arc k→v.
      int k = a.to;
      int second_arc = -1;
      for (int k_arc : g.adj[k]) {
        if (g.arcs[k_arc].to == v && g.residual_cap(k_arc) > 0) {
          second_arc = k_arc;
          break;
        }
      }
      if (second_arc == -1)
        return {};
      path.push_back(second_arc);
      path.push_back(arc_idx);
    } else {
      // Normal arc (to original node, or direct arc to aux destination)
      path.push_back(arc_idx);
    }
    int from = g.arcs[g.arcs[arc_idx].rev].to;
    v = from;
  }
  std::reverse(path.begin(), path.end());
  return path;
}

/**
 * Reconstruct path from reduced-network contracted Dijkstra.
 */
inline std::vector<int>
reconstruct_path_reduced_contracted(const Graph &g, const DijkstraResult &res,
                                    int src_rep, int dst_rep, UnionFind &uf,
                                    int n_original) {
  if (res.dist[dst_rep] >= INF)
    return {};

  std::vector<int> path;
  for (int v_rep = dst_rep; v_rep != src_rep;) {
    int arc_idx = res.parent_arc[v_rep];
    if (arc_idx == -1)
      return {};

    const Arc &a = g.arcs[arc_idx];
    if (a.to >= n_original && a.to != v_rep) {
      int k = a.to;
      int second_arc = -1;
      for (int k_arc : g.adj[k]) {
        if (g.residual_cap(k_arc) > 0 && uf.find(g.arcs[k_arc].to) == v_rep) {
          second_arc = k_arc;
          break;
        }
      }
      if (second_arc == -1)
        return {};
      path.push_back(second_arc);
      path.push_back(arc_idx);
    } else {
      path.push_back(arc_idx);
    }
    int from_orig = g.arcs[g.arcs[arc_idx].rev].to;
    v_rep = uf.find(from_orig);
  }
  std::reverse(path.begin(), path.end());
  return path;
}

/**
 * Update potentials for auxiliary nodes after reduced Dijkstra.
 * d(k) = min over incoming arcs of (d(from) + reduced_cost_to_k).
 */
inline void update_aux_potentials(const Graph &g, int n_original,
                                  std::vector<int64_t> &pi,
                                  const DijkstraResult &dijk, int64_t d_max) {
  const int n = g.num_nodes;
  for (int k = n_original; k < n; k++) {
    int64_t dk = INF;
    for (int back_arc : g.adj[k]) {
      int fwd_arc = g.arcs[back_arc].rev;
      int from = g.arcs[back_arc].to;
      if (g.residual_cap(fwd_arc) <= 0)
        continue;
      if (dijk.dist[from] >= INF)
        continue;
      int64_t rc = g.arcs[fwd_arc].cost - pi[from] + pi[k];
      dk = std::min(dk, dijk.dist[from] + rc);
    }
    if (dk >= INF)
      dk = d_max;
    pi[k] -= dk;
  }
}
