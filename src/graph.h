#pragma once
/**
 * graph.h — Core graph data structures for min-cost flow algorithms.
 *
 * Arc representation: paired arcs (forward at index 2k, backward at 2k+1).
 * Supports uncapacitated networks (forward arcs have cap = INF).
 */

#include <vector>
#include <cstdint>
#include <limits>
#include <algorithm>
#include <cassert>

/// Infinity constant for uncapacitated arcs
static constexpr int64_t INF = std::numeric_limits<int64_t>::max() / 2;

/**
 * Arc in the network. Stored in a flat vector, paired as (forward=2k, backward=2k+1).
 */
struct Arc {
    int to;         ///< Target node
    int64_t cost;   ///< Cost of this arc (negative for backward arcs)
    int64_t cap;    ///< Capacity (INF for uncapacitated forward, 0 for backward)
    int64_t flow;   ///< Current flow on this arc
    int rev;        ///< Index of the reverse arc in the arcs vector
};

/**
 * Directed graph for min-cost flow.
 * Nodes are 0-indexed internally.
 */
class Graph {
public:
    int num_nodes;                   ///< Number of nodes
    std::vector<Arc> arcs;           ///< Flat arc storage (paired: fwd=2k, bwd=2k+1)
    std::vector<std::vector<int>> adj; ///< adj[i] = list of arc indices leaving node i
    std::vector<int64_t> b;          ///< Node supply/demand: b[i] > 0 = supply, < 0 = demand

    Graph() : num_nodes(0) {}

    explicit Graph(int n) : num_nodes(n), adj(n), b(n, 0) {}

    /// Number of original arcs (each original arc = 1 forward + 1 backward)
    int num_arcs() const { return static_cast<int>(arcs.size()) / 2; }

    /**
     * Add an arc from u to v with cost c.
     * For uncapacitated: cap = INF (default).
     * Creates both forward (u→v) and backward (v→u) arcs.
     * Returns the index of the forward arc.
     */
    int add_arc(int u, int v, int64_t cost, int64_t cap = INF) {
        int fwd_idx = static_cast<int>(arcs.size());
        int bwd_idx = fwd_idx + 1;

        arcs.push_back({v, cost, cap, 0, bwd_idx});   // forward
        arcs.push_back({u, -cost, 0, 0, fwd_idx});    // backward

        adj[u].push_back(fwd_idx);
        adj[v].push_back(bwd_idx);

        return fwd_idx;
    }

    /// Residual capacity of arc at index idx
    int64_t residual_cap(int idx) const {
        return arcs[idx].cap - arcs[idx].flow;
    }

    /**
     * Push delta units of flow along arc at index idx.
     * Updates both the arc and its reverse.
     */
    void augment(int idx, int64_t delta) {
        arcs[idx].flow += delta;
        arcs[arcs[idx].rev].flow -= delta;
    }

    /// Reset all flows to zero
    void reset_flow() {
        for (auto& a : arcs) {
            a.flow = 0;
        }
    }
};
