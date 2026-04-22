#!/usr/bin/env python3
"""
compare_nx.py — Compare custom algorithms with NetworkX's network_simplex.

Parses DIMACS .min files (both uncapacitated and capacitated), solves with
NetworkX's network_simplex, and compares results with alg_cpp.exe output.

Usage:
    python tools/compare_nx.py tests/default/test1.min
    python tools/compare_nx.py tests/bench2/ --output results_nx.md
    python tools/compare_nx.py tests/bench_cap/ --output results_nx_cap.md
"""

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

try:
    import networkx as nx
except ImportError:
    print("NetworkX not installed. Run: pip install networkx")
    sys.exit(1)

INF_CAP = 10**18
EXE = os.path.join("build", "alg_cpp.exe")


def parse_dimacs(filepath):
    """Parse DIMACS .min file into NetworkX DiGraph.
    
    Handles both formats:
        Uncapacitated: a <from> <to> <cost>
        Capacitated:   a <from> <to> <low> <cap> <cost>
    """
    G = nx.DiGraph()
    n_nodes = 0
    n_arcs = 0
    demands = {}  # node -> demand (negative of supply)
    capacitated = False

    with open(filepath, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("c"):
                continue

            parts = line.split()
            if parts[0] == "p":
                # p min <nodes> <arcs>
                n_nodes = int(parts[2])
                n_arcs = int(parts[3])
                for i in range(1, n_nodes + 1):
                    G.add_node(i, demand=0)

            elif parts[0] == "n":
                # n <node> <supply>
                node = int(parts[1])
                supply = int(parts[2])
                # NetworkX uses demand = -supply
                demands[node] = -supply

            elif parts[0] == "a":
                if len(parts) == 4:
                    # Uncapacitated: a <from> <to> <cost>
                    u, v, cost = int(parts[1]), int(parts[2]), int(parts[3])
                    G.add_edge(u, v, capacity=INF_CAP, weight=cost)
                elif len(parts) >= 6:
                    # Capacitated: a <from> <to> <low> <cap> <cost>
                    capacitated = True
                    u, v = int(parts[1]), int(parts[2])
                    low, cap, cost = int(parts[3]), int(parts[4]), int(parts[5])
                    G.add_edge(u, v, capacity=cap, weight=cost)

    # Set demands
    for node, dem in demands.items():
        G.nodes[node]["demand"] = dem

    return G, n_nodes, n_arcs, capacitated


def solve_nx(G):
    """Solve min-cost flow with NetworkX's network_simplex.
    
    Returns (feasible, cost, time_s).
    """
    t0 = time.perf_counter()
    try:
        flow_cost, flow_dict = nx.network_simplex(G)
        elapsed = time.perf_counter() - t0
        return True, flow_cost, elapsed
    except nx.NetworkXUnfeasible:
        elapsed = time.perf_counter() - t0
        return False, 0, elapsed
    except Exception as e:
        elapsed = time.perf_counter() - t0
        print(f"  NetworkX error: {e}")
        return False, 0, elapsed


def parse_alg_output(text):
    """Parse human-readable output from alg_cpp.exe."""
    results = {}
    current_algo = None

    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("=== ") and line.endswith(" ==="):
            current_algo = line.strip("= ")
            results[current_algo] = {}
            continue

        if current_algo and ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip()

            if key == "Feasible":
                results[current_algo]["feasible"] = val == "YES"
            elif key == "Optimal cost":
                results[current_algo]["cost"] = int(val)
            elif key == "Time":
                results[current_algo]["time_str"] = val
                m = re.match(r"([\d.]+)\s*(ns|ms|s)", val)
                if m:
                    t = float(m.group(1))
                    unit = m.group(2)
                    if unit == "s":
                        t *= 1e9
                    elif unit == "ms":
                        t *= 1e6
                    results[current_algo]["time_ns"] = t
                else:
                    results[current_algo]["time_ns"] = 0

    return results


def run_alg(filepath):
    """Run alg_cpp.exe on a file, return parsed results."""
    try:
        result = subprocess.run([EXE, filepath], capture_output=True,
                                text=True, timeout=120)
        return parse_alg_output(result.stdout)
    except subprocess.TimeoutExpired:
        return {"timeout": True}
    except FileNotFoundError:
        return None


def fmt_time(seconds):
    if seconds < 0.001:
        return f"{seconds*1e6:.0f} µs"
    elif seconds < 1:
        return f"{seconds*1e3:.1f} ms"
    else:
        return f"{seconds:.2f} s"


def fmt_num(n):
    return f"{int(n):,}".replace(",", ".")


def process_files(files, output_md=None):
    """Process multiple files, compare NetworkX vs custom algorithms."""
    all_results = []

    print(f"\n{'='*75}")
    print(f"  COMPARISON: NetworkX vs RHS-Scaling vs Orlin  ({len(files)} files)")
    print(f"{'='*75}\n")

    for i, fpath in enumerate(files):
        fname = os.path.basename(fpath)
        print(f"[{i+1}/{len(files)}] {fname}...", end=" ", flush=True)

        # Parse and solve with NetworkX
        G, n_nodes, n_arcs, capacitated = parse_dimacs(fpath)
        nx_feasible, nx_cost, nx_time = solve_nx(G)

        # Run custom algorithms
        alg_results = run_alg(fpath)

        rhs = alg_results.get("RHS-Scaling", {}) if alg_results else {}
        orl = alg_results.get("Orlin", {}) if alg_results else {}

        result = {
            "file": fname,
            "nodes": n_nodes,
            "arcs": n_arcs,
            "capacitated": capacitated,
            "nx_feasible": nx_feasible,
            "nx_cost": nx_cost,
            "nx_time": nx_time,
            "rhs_feasible": rhs.get("feasible", False),
            "rhs_cost": rhs.get("cost", 0),
            "rhs_time_ns": rhs.get("time_ns", 0),
            "orl_feasible": orl.get("feasible", False),
            "orl_cost": orl.get("cost", 0),
            "orl_time_ns": orl.get("time_ns", 0),
        }

        # Check agreement
        if nx_feasible and rhs.get("feasible") and orl.get("feasible"):
            all_match = nx_cost == rhs["cost"] == orl["cost"]
            result["match"] = all_match
            status = "✓ ALL MATCH" if all_match else f"✗ MISMATCH (NX={nx_cost}, RHS={rhs['cost']}, Orl={orl['cost']})"
        elif not nx_feasible and not rhs.get("feasible") and not orl.get("feasible"):
            result["match"] = True
            status = "INFEASIBLE (all agree)"
        else:
            result["match"] = False
            status = f"✗ DISAGREE (NX={'F' if nx_feasible else 'I'}, RHS={'F' if rhs.get('feasible') else 'I'}, Orl={'F' if orl.get('feasible') else 'I'})"

        print(f"{status}  [NX: {fmt_time(nx_time)}]")
        all_results.append(result)

    # Summary
    total = len(all_results)
    matches = sum(1 for r in all_results if r.get("match"))
    mismatches = sum(1 for r in all_results if r.get("match") == False)

    print(f"\n{'='*75}")
    print(f"  SUMMARY: {matches}/{total} match, {mismatches} mismatch")
    print(f"{'='*75}")

    # Write CSV
    csv_file = (output_md or "results_nx").replace(".md", ".csv")
    write_csv(all_results, csv_file)
    print(f"\nCSV:      {csv_file}")

    # Write MD
    md_file = output_md or "results_nx.md"
    write_md(all_results, md_file)
    print(f"Markdown: {md_file}")


def write_csv(results, filepath):
    """Write CSV comparison."""
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("file,nodes,arcs,capacitated,nx_feasible,nx_cost,nx_time_s,"
                "rhs_feasible,rhs_cost,rhs_time_ns,"
                "orl_feasible,orl_cost,orl_time_ns,match\n")
        for r in results:
            f.write(",".join([
                r["file"], str(r["nodes"]), str(r["arcs"]),
                str(int(r["capacitated"])),
                str(int(r["nx_feasible"])), str(r["nx_cost"]),
                f"{r['nx_time']:.6f}",
                str(int(r["rhs_feasible"])), str(r["rhs_cost"]),
                str(int(r["rhs_time_ns"])),
                str(int(r["orl_feasible"])), str(r["orl_cost"]),
                str(int(r["orl_time_ns"])),
                str(int(r["match"])),
            ]) + "\n")


def write_md(results, filepath):
    """Write Markdown comparison table."""
    lines = []
    lines.append("# Comparison: NetworkX vs RHS-Scaling vs Orlin\n")
    lines.append(f"> {len(results)} instances — NetworkX network_simplex as reference solver\n")
    lines.append("## Results\n")
    lines.append("| Instance | N | M | Cap | Cost | NX Time | RHS Time | Orlin Time | NX/RHS | NX/Orl | Match |")
    lines.append("|----------|---|---|-----|------|---------|----------|------------|--------|--------|-------|")

    for r in results:
        fname = r["file"]
        n = r["nodes"]
        m = r["arcs"]
        cap = "✓" if r["capacitated"] else "—"

        if not r["nx_feasible"]:
            lines.append(f"| {fname} | {n} | {m} | {cap} | INFEASIBLE | — | — | — | — | — | {'✓' if r['match'] else '✗'} |")
            continue

        cost = fmt_num(r["nx_cost"])
        nx_t = r["nx_time"]
        rhs_t = r["rhs_time_ns"] / 1e9  # convert to seconds
        orl_t = r["orl_time_ns"] / 1e9

        # Ratio: NX time / our time (>1 means we're faster)
        nx_rhs = f"{nx_t / rhs_t:.1f}x" if rhs_t > 0 else "—"
        nx_orl = f"{nx_t / orl_t:.1f}x" if orl_t > 0 else "—"

        match = "✓" if r["match"] else "✗"

        lines.append(f"| {fname} | {n} | {m} | {cap} | {cost} | {fmt_time(nx_t)} | {fmt_time(rhs_t)} | {fmt_time(orl_t)} | {nx_rhs} | {nx_orl} | {match} |")

    # Summary
    feasible = [r for r in results if r["nx_feasible"]]
    if feasible:
        total_nx = sum(r["nx_time"] for r in feasible)
        total_rhs = sum(r["rhs_time_ns"] / 1e9 for r in feasible)
        total_orl = sum(r["orl_time_ns"] / 1e9 for r in feasible)
        lines.append("")
        lines.append("## Summary\n")
        lines.append("| Solver | Total Time | vs NetworkX |")
        lines.append("|--------|------------|-------------|")
        lines.append(f"| NetworkX | {fmt_time(total_nx)} | 1.00x |")
        rhs_ratio = f"{total_nx / total_rhs:.2f}x" if total_rhs > 0 else "—"
        orl_ratio = f"{total_nx / total_orl:.2f}x" if total_orl > 0 else "—"
        lines.append(f"| RHS-Scaling | {fmt_time(total_rhs)} | {rhs_ratio} |")
        lines.append(f"| Orlin | {fmt_time(total_orl)} | {orl_ratio} |")
        lines.append(f"\n> Ratio > 1 means NetworkX is slower (our implementation is faster)")
        lines.append("")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(
        description="Compare custom min-cost flow with NetworkX")
    parser.add_argument("path", type=str,
                        help="Path to .min file or directory of .min files")
    parser.add_argument("--output", "-o", type=str, default=None,
                        help="Output markdown file (default: results_nx.md)")
    args = parser.parse_args()

    path = Path(args.path)
    if path.is_file():
        files = [str(path)]
    elif path.is_dir():
        files = sorted(str(f) for f in path.glob("*.min"))
    else:
        print(f"Error: {path} not found")
        sys.exit(1)

    if not files:
        print(f"No .min files found in {path}")
        sys.exit(1)

    process_files(files, args.output)


if __name__ == "__main__":
    main()
