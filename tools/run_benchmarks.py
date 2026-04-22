#!/usr/bin/env python3
"""
run_benchmarks.py — Esegue alg_cpp.exe sulle istanze degli esperimenti e raccoglie CSV.

Richiede che le istanze siano già state generate (gen_instances.py).
Il CSV prodotto unisce colonne di contesto (exp, n_param, ...) con l'output
nativo dell'eseguibile.

Usage:
    python tools/run_benchmarks.py              # tutti gli esperimenti
    python tools/run_benchmarks.py --exp 1      # solo exp 1
    python tools/run_benchmarks.py --exp 2 --timeout 600
    python tools/run_benchmarks.py --dry-run    # mostra istanze senza eseguire
"""

import argparse
import csv
import os
import subprocess
import sys

# Aggiungi tools/ al path per poter importare gen_instances
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_instances import get_all_instances  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXE = os.path.join(ROOT, "build", "alg_cpp.exe")
RESULTS_DIR = os.path.join(ROOT, "results")

# File CSV di output per esperimento
EXP_OUTFILES = {
    1: "exp1_scalability_uncap.csv",
    2: "exp2_scalability_cap.csv",
    3: "exp3_density.csv",
    4: "exp4_vary_U.csv",
    5: "exp5_cap_overhead.csv",
}

# Timeout di default per esperimento (secondi)
EXP_TIMEOUTS = {
    1: 1000,
    2: 1000,
    3: 300,
    4: 300,
    5: 600,
}

# Colonne di contesto aggiunte da questo script
CONTEXT_COLS = ["exp", "n_param", "d_param", "p_param", "U_param", "type", "seed"]

# Colonne native dell'output CSV di alg_cpp.exe (metrics.h::print_csv_header)
EXE_COLS = [
    "file", "algorithm", "nodes", "arcs", "U",
    "feasible", "optimal_cost", "time_ns",
    "scaling_phases", "augmentations", "dijkstra_calls", "arc_scans",
    "contractions", "cost_redefs", "total_flow",
    "delta_init", "max_initial_abs_e", "sum_positive_e", "sum_negative_e",
]

HEADER = CONTEXT_COLS + EXE_COLS


# ---------------------------------------------------------------------------
# Esecuzione singola istanza
# ---------------------------------------------------------------------------

def run_instance(inst, timeout):
    """
    Esegue alg_cpp.exe su un'istanza. Restituisce lista di dict (una per algoritmo),
    o lista vuota in caso di errore/timeout.
    """
    fpath = inst["fpath"]
    if not os.path.exists(fpath):
        print("SKIP (file non trovato)")
        return []

    try:
        result = subprocess.run(
            [EXE, fpath, "--csv", "--no-header"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        print(f"TIMEOUT (>{timeout}s)")
        return []

    # returncode 0 = OK, 1 = infeasible (entrambi accettabili)
    if result.returncode not in (0, 1):
        print(f"FAILED (rc={result.returncode}): {result.stderr.strip()[:80]}")
        return []

    rows = []
    for line in result.stdout.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(",")
        if len(parts) != len(EXE_COLS):
            continue  # riga non-CSV (es. "Both algorithms agree: ...")
        exe_data = dict(zip(EXE_COLS, parts))
        ctx = {
            "exp":     inst["exp"],
            "n_param": inst["n_param"],
            "d_param": inst["d_param"],
            "p_param": inst.get("p_param", "") if inst.get("p_param") is not None else "",
            "U_param": inst["U_param"] if inst["U_param"] is not None else "",
            "type":    inst["type"],
            "seed":    inst["seed"],
        }
        rows.append({**ctx, **exe_data})

    return rows


# ---------------------------------------------------------------------------
# Esecuzione per esperimento
# ---------------------------------------------------------------------------

def run_experiment(exp_num, instances, timeout, dry_run=False):
    """Esegue tutte le istanze di un esperimento e scrive il CSV di output."""
    os.makedirs(RESULTS_DIR, exist_ok=True)
    outfile = os.path.join(RESULTS_DIR, EXP_OUTFILES[exp_num])

    print(f"\n{'='*65}")
    print(f"  EXP {exp_num}: {EXP_OUTFILES[exp_num]}  ({len(instances)} istanze, timeout={timeout}s)")
    print(f"{'='*65}\n")

    if dry_run:
        for inst in instances:
            print(f"  {inst['fname']}")
        return

    all_rows = []
    ok = timeout_count = fail = 0

    for i, inst in enumerate(instances, 1):
        print(f"[{i:3d}/{len(instances)}] {inst['fname']}...", end=" ", flush=True)
        rows = run_instance(inst, timeout)

        if not rows:
            fail += 1
            continue

        # Controlla match costi tra i due algoritmi
        costs = {r["algorithm"]: r["optimal_cost"] for r in rows}
        if len(set(costs.values())) == 1:
            cost_val = list(costs.values())[0]
            print(f"cost={cost_val}  ✓")
        else:
            print(f"✗ MISMATCH: {costs}")

        all_rows.extend(rows)
        ok += 1

    # Scrivi CSV
    with open(outfile, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(all_rows)

    feasible = sum(1 for r in all_rows if r["feasible"] == "1" and r["algorithm"] == "RHS-Scaling")
    print(
        f"\nScritto: {outfile}"
        f"\n  OK={ok}  FAIL/TIMEOUT={fail}  FEASIBLE={feasible}/{ok}"
        f"  ({len(all_rows)} righe CSV)"
    )
    return all_rows


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Esegui benchmark su istanze generate da gen_instances.py."
    )
    parser.add_argument(
        "--exp", type=int, choices=[1, 2, 3, 4, 5],
        help="Esegui solo questo esperimento (default: tutti)"
    )
    parser.add_argument(
        "--timeout", type=int, default=None,
        help="Timeout in secondi per istanza (override default per-exp)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Mostra cosa verrebbe eseguito senza lanciare nulla"
    )
    args = parser.parse_args()

    if not os.path.exists(EXE):
        print(f"ERRORE: eseguibile non trovato: {EXE}")
        print("Esegui prima: cmake --build build")
        sys.exit(1)

    # Raggruppa istanze per esperimento
    all_instances = get_all_instances(args.exp)
    by_exp = {}
    for inst in all_instances:
        by_exp.setdefault(inst["exp"], []).append(inst)

    exp_nums = sorted(by_exp.keys())
    total_instances = sum(len(v) for v in by_exp.values())

    print(f"{'='*65}")
    print(f"  RUN BENCHMARKS: Exp {exp_nums}  ({total_instances} istanze totali)")
    if args.dry_run:
        print("  [DRY-RUN — nessun eseguibile verrà lanciato]")
    print(f"{'='*65}")

    for exp_num in exp_nums:
        timeout = args.timeout if args.timeout else EXP_TIMEOUTS[exp_num]
        run_experiment(exp_num, by_exp[exp_num], timeout=timeout, dry_run=args.dry_run)

    print(f"\nRisultati in: results/")


if __name__ == "__main__":
    main()
