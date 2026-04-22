#pragma once
/**
 * union_find.h — Disjoint Set Union (DSU) for node contractions.
 *
 * Path compression + union by rank for near O(1) amortized operations.
 * Used by Orlin's algorithm to merge contracted nodes.
 */

#include <numeric>
#include <vector>


class UnionFind {
public:
  explicit UnionFind(int n) : parent_(n), rank_(n, 0) {
    std::iota(parent_.begin(), parent_.end(), 0); // parent[i] = i
  }

  /// Find representative of v with path compression
  int find(int v) {
    if (parent_[v] != v) {
      parent_[v] = find(parent_[v]);
    }
    return parent_[v];
  }

  /// Merge sets containing u and v. Returns the new representative.
  int unite(int u, int v) {
    u = find(u);
    v = find(v);
    if (u == v)
      return u;

    // Union by rank
    if (rank_[u] < rank_[v])
      std::swap(u, v);
    parent_[v] = u;
    if (rank_[u] == rank_[v])
      rank_[u]++;
    return u;
  }

  bool connected(int u, int v) { return find(u) == find(v); }

private:
  std::vector<int> parent_;
  std::vector<int> rank_;
};
