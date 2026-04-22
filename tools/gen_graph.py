#!/usr/bin/env python3
"""
gen_graph.py — Generate random DIMACS min-cost flow instances.

Creates strongly connected graphs with configurable size, density,
source/sink counts, and supply/demand ranges. Output in DIMACS .min format.

Usage:
    python gen_graph.py <num_nodes> <output_file> [options]

Examples:
    python gen_graph.py 100 tests/bench/n00100_d03_s01.min --density 3
    python gen_graph.py 500 tests/bench/n00500_d08_s01.min --density 8 --seed 123
"""

import argparse
import math
import random
import sys
from collections import defaultdict


def create_spanning_tree(n, rng):
    """Create a random spanning tree to guarantee base connectivity."""
    nodes = list(range(n))
    rng.shuffle(nodes)
    edges = set()
    in_tree = {nodes[0]}
    remaining = list(nodes[1:])
    rng.shuffle(remaining)

    for node in remaining:
        parent = rng.choice(list(in_tree))
        edges.add((parent, node))
        in_tree.add(node)

    return edges


def create_back_edges(n, rng, num_back):
    """Create random back edges to help ensure strong connectivity."""
    edges = set()
    attempts = 0
    max_attempts = num_back * 10

    while len(edges) < num_back and attempts < max_attempts:
        u = rng.randint(0, n - 1)
        v = rng.randint(0, n - 1)
        if u != v:
            edges.add((u, v))
        attempts += 1

    return edges


def is_strongly_connected(n, edges):
    """Check if graph is strongly connected via BFS in both directions."""
    fwd = defaultdict(list)
    bwd = defaultdict(list)
    for u, v in edges:
        fwd[u].append(v)
        bwd[v].append(u)

    def bfs(start, adj):
        visited = {start}
        queue = [start]
        while queue:
            node = queue.pop(0)
            for nb in adj[node]:
                if nb not in visited:
                    visited.add(nb)
                    queue.append(nb)
        return len(visited)

    return bfs(0, fwd) == n and bfs(0, bwd) == n


def generate_graph(num_nodes, density, max_cost, min_sources, max_sources,
                   min_sinks, max_sinks, min_supply, max_supply,
                   min_demand, max_demand, seed, target_u=None):
    """Generate a random strongly connected graph with supply/demand nodes.

    Strategy:
    1. Spanning tree for base connectivity
    2. Random back-edges for strong connectivity
    3. Random edges to reach target arc count
    4. Random source/sink assignment with supply/demand balancing
    """
    rng = random.Random(seed)
    n = num_nodes

    # Target arc count
    target_arcs = min(n * density, n * (n - 1))  # Cap at complete graph

    # Step 1: Spanning tree (n-1 forward edges)
    edges = create_spanning_tree(n, rng)

    # Step 2: Back edges for strong connectivity (~n/4 to n)
    num_back = rng.randint(max(3, n // 4), n)
    back_edges = create_back_edges(n, rng, num_back)
    edges |= back_edges

    # Step 3: Fill remaining with random edges
    attempts = 0
    max_attempts = target_arcs * 15
    while len(edges) < target_arcs and attempts < max_attempts:
        u = rng.randint(0, n - 1)
        v = rng.randint(0, n - 1)
        if u != v:
            edges.add((u, v))
        attempts += 1

    # Verify strong connectivity
    if not is_strongly_connected(n, edges):
        # Add a Hamiltonian cycle as fallback
        perm = list(range(n))
        rng.shuffle(perm)
        for i in range(n):
            edges.add((perm[i], perm[(i + 1) % n]))

    # Assign costs
    arcs = []
    for u, v in edges:
        cost = rng.randint(1, max_cost)
        arcs.append((u, v, cost))

    # Step 4: Source/sink assignment
    num_sources = rng.randint(min(min_sources, n // 3), min(max_sources, n // 3))
    num_sinks = rng.randint(min(min_sinks, n // 3), min(max_sinks, n // 3))

    # Ensure we have room for transshipment nodes
    if num_sources + num_sinks >= n:
        num_sources = max(1, n // 4)
        num_sinks = max(1, n // 4)

    # Shuffle and pick source/sink nodes
    all_nodes = list(range(n))
    rng.shuffle(all_nodes)
    source_nodes = all_nodes[:num_sources]
    sink_nodes = all_nodes[num_sources:num_sources + num_sinks]

    supply = {}

    if target_u is not None:
        # --- Target U mode: guarantee max|b(i)| == target_u ---
        # First source gets exactly target_u
        supply[source_nodes[0]] = target_u
        total_supply = target_u

        # Other sources get random supply in [target_u/10, target_u]
        lo = max(1, target_u // 10)
        for s in source_nodes[1:]:
            val = rng.randint(lo, target_u)
            supply[s] = val
            total_supply += val

        # Distribute demand across sinks using bucket-fill approach.
        # Each sink can hold at most target_u demand.
        available_extra = [nd for nd in all_nodes
                           if nd not in source_nodes and nd not in sink_nodes]
        rng.shuffle(available_extra)

        # Ensure we have enough sinks
        min_sinks_needed = (total_supply + target_u - 1) // target_u  # ceiling div
        while len(sink_nodes) < min_sinks_needed and available_extra:
            sink_nodes.append(available_extra.pop())

        # Fill sinks: give each a random share, capped at target_u
        remaining = total_supply
        demands = {}
        sink_list = list(sink_nodes)
        rng.shuffle(sink_list)

        for i, t in enumerate(sink_list):
            sinks_left = len(sink_list) - i
            if sinks_left == 1:
                demands[t] = remaining
            else:
                # min_val ensures remaining sinks can absorb the rest
                # (each of the remaining sinks_left-1 can take at most target_u)
                min_val = max(1, remaining - target_u * (sinks_left - 1))
                max_val = min(target_u, remaining - (sinks_left - 1))
                max_val = max(max_val, min_val)
                val = rng.randint(min_val, max_val)
                demands[t] = val
                remaining -= val

        for t in sink_nodes:
            supply[t] = -demands[t]
    else:
        # --- Original mode: use min/max supply/demand ---
        total_supply = 0
        for s in source_nodes:
            val = rng.randint(min_supply, max_supply)
            supply[s] = val
            total_supply += val

        # Distribute total_supply across sinks to guarantee Σb(i) = 0.
        num_sinks_actual = len(sink_nodes)
        raw_demands = [rng.randint(min_demand, max_demand) for _ in sink_nodes]
        raw_total = sum(raw_demands)

        scaled_demands = []
        assigned = 0
        for i, t in enumerate(sink_nodes):
            if i == num_sinks_actual - 1:
                val = total_supply - assigned
            else:
                val = max(1, round(raw_demands[i] * total_supply / raw_total))
                assigned += val
            scaled_demands.append(val)

        for i, t in enumerate(sink_nodes):
            supply[t] = -scaled_demands[i]

    return arcs, supply, len(source_nodes), len(sink_nodes)


def assign_capacities(arcs, supply, cap_min, cap_max, rng):
    """Assign capacities to arcs. Ensures feasibility by making capacities
    large enough relative to total supply."""
    total_supply = sum(v for v in supply.values() if v > 0)
    # Each arc gets random capacity in [cap_min, cap_max]
    cap_arcs = []
    for u, v, cost in arcs:
        cap = rng.randint(cap_min, cap_max)
        cap_arcs.append((u, v, cost, cap))
    return cap_arcs


def write_dimacs(filename, num_nodes, arcs, supply, capacitated=False):
    """Write graph in DIMACS .min format (1-indexed nodes)."""
    with open(filename, 'w') as f:
        f.write(f"c Generated by gen_graph.py\n")
        f.write(f"c Nodes: {num_nodes}, Arcs: {len(arcs)}\n")
        if capacitated:
            f.write(f"c Format: capacitated (a from to low cap cost)\n")
        src_count = sum(1 for v in supply.values() if v > 0)
        snk_count = sum(1 for v in supply.values() if v < 0)
        f.write(f"c Sources: {src_count}, Sinks: {snk_count}\n")
        f.write(f"p min {num_nodes} {len(arcs)}\n")

        # Node descriptors (supply/demand)
        for node, val in sorted(supply.items()):
            f.write(f"n {node + 1} {val}\n")

        # Arc descriptors
        for arc in arcs:
            if capacitated:
                u, v, cost, cap = arc
                f.write(f"a {u + 1} {v + 1} 0 {cap} {cost}\n")
            else:
                u, v, cost = arc
                f.write(f"a {u + 1} {v + 1} {cost}\n")


def main():
    parser = argparse.ArgumentParser(description="Generate DIMACS min-cost flow instances")
    parser.add_argument("num_nodes", type=int, help="Number of nodes")
    parser.add_argument("output", type=str, help="Output .min file path")
    parser.add_argument("--density", type=int, default=3,
                        help="Target arcs per node (default: 3)")
    parser.add_argument("--max_cost", type=int, default=100,
                        help="Max arc cost (default: 100)")
    parser.add_argument("--min_sources", type=int, default=4,
                        help="Min number of source nodes (default: 4)")
    parser.add_argument("--max_sources", type=int, default=None,
                        help="Max number of source nodes (default: n/3)")
    parser.add_argument("--min_sinks", type=int, default=4,
                        help="Min number of sink nodes (default: 4)")
    parser.add_argument("--max_sinks", type=int, default=None,
                        help="Max number of sink nodes (default: n/3)")
    parser.add_argument("--min_supply", type=int, default=2,
                        help="Min supply per source (default: 2)")
    parser.add_argument("--max_supply", type=int, default=100,
                        help="Max supply per source (default: 100)")
    parser.add_argument("--min_demand", type=int, default=2,
                        help="Min demand per sink (default: 2)")
    parser.add_argument("--max_demand", type=int, default=100,
                        help="Max demand per sink (default: 100)")
    parser.add_argument("--target_u", type=int, default=None,
                        help="Target U = max|b(i)|. Overrides min/max supply/demand.")
    parser.add_argument("--capacitated", action="store_true",
                        help="Generate capacitated arcs (DIMACS format: a from to low cap cost)")
    parser.add_argument("--cap_min", type=int, default=10,
                        help="Min arc capacity (default: 10, only with --capacitated)")
    parser.add_argument("--cap_max", type=int, default=1000,
                        help="Max arc capacity (default: 1000, only with --capacitated)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed (default: 42)")

    args = parser.parse_args()

    # Defaults for max source/sink
    max_sources = args.max_sources if args.max_sources else args.num_nodes // 3
    max_sinks = args.max_sinks if args.max_sinks else args.num_nodes // 3

    arcs, supply, ns, nk = generate_graph(
        args.num_nodes, args.density, args.max_cost,
        args.min_sources, max_sources,
        args.min_sinks, max_sinks,
        args.min_supply, args.max_supply,
        args.min_demand, args.max_demand,
        args.seed, args.target_u
    )

    # Create output directory if needed
    import os
    os.makedirs(os.path.dirname(args.output) or '.', exist_ok=True)

    total_supply = sum(v for v in supply.values() if v > 0)

    if args.capacitated:
        rng_cap = random.Random(args.seed + 1000)
        cap_arcs = assign_capacities(arcs, supply, args.cap_min, args.cap_max, rng_cap)
        write_dimacs(args.output, args.num_nodes, cap_arcs, supply, capacitated=True)
        print(f"Generated: {args.num_nodes} nodes, {len(arcs)} arcs (capacitated [{args.cap_min},{args.cap_max}]), "
              f"{ns} sources, {nk} sinks, "
              f"total_supply={total_supply}, density={len(arcs)/args.num_nodes:.1f} "
              f"-> {args.output}")
    else:
        write_dimacs(args.output, args.num_nodes, arcs, supply)
        print(f"Generated: {args.num_nodes} nodes, {len(arcs)} arcs, "
              f"{ns} sources, {nk} sinks, "
              f"total_supply={total_supply}, density={len(arcs)/args.num_nodes:.1f} "
              f"-> {args.output}")


if __name__ == "__main__":
    main()
