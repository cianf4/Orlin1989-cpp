#pragma once
/**
 * maxflow.h — Edmonds-Karp max-flow (BFS augmenting paths).
 *
 * Used by Orlin's expansion phase to recover optimal flow from optimal
 * potentials. Operates on the same Graph structure but on a restricted subgraph
 * G₀.
 *
 * Simple and correct. Runs once at the end, so performance is less critical.
 * Complexity: O(V * E^2)
 */

#include "graph.h"
#include <algorithm>
#include <cstdint>
#include <queue>
#include <vector>


/**
 * Run Edmonds-Karp max-flow from super_source to super_sink on graph g.
 * Only uses arcs whose indices are in `allowed_arcs` (arcs with reduced cost =
 * 0). All other arcs are ignored.
 *
 * Modifies g.arcs[].flow in-place.
 * Returns the total flow pushed.
 */
inline int64_t edmonds_karp(Graph &g, int source, int sink) {
  const int n = g.num_nodes;
  int64_t total_flow = 0;

  while (true) {
    // BFS to find augmenting path
    std::vector<int> parent_arc(n, -1);
    std::vector<bool> visited(n, false);
    std::queue<int> bfs;

    visited[source] = true;
    bfs.push(source);

    while (!bfs.empty() && !visited[sink]) {
      int u = bfs.front();
      bfs.pop();

      for (int arc_idx : g.adj[u]) {
        const Arc &a = g.arcs[arc_idx];
        if (!visited[a.to] && g.residual_cap(arc_idx) > 0) {
          visited[a.to] = true;
          parent_arc[a.to] = arc_idx;
          bfs.push(a.to);
        }
      }
    }

    if (!visited[sink])
      break; // No more augmenting paths

    // Find bottleneck capacity along the path
    int64_t bottleneck = INF;
    for (int v = sink; v != source;) {
      int aidx = parent_arc[v];
      bottleneck = std::min(bottleneck, g.residual_cap(aidx));
      v = g.arcs[g.arcs[aidx].rev].to; // go to 'from' node
    }

    // Augment flow along the path
    for (int v = sink; v != source;) {
      int aidx = parent_arc[v];
      g.augment(aidx, bottleneck);
      v = g.arcs[g.arcs[aidx].rev].to;
    }

    total_flow += bottleneck;
  }

  return total_flow;
}
