#!/usr/bin/env python3
"""
gen_instances.py — Define and generate test instances for experiments 1-5.

Usage:
    python tools/gen_instances.py              # genera tutte le istanze
    python tools/gen_instances.py --exp 4      # solo esperimento 4
    python tools/gen_instances.py --dry-run    # mostra senza generare
    python tools/gen_instances.py --force      # rigenera anche se esistono

Istanze generate in tests/exp{N}/.
"""

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN_SCRIPT = os.path.join(ROOT, "tools", "gen_graph.py")
TESTS_DIR = os.path.join(ROOT, "tests")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _u_label(U):
    """Compact U label: 100000 → '100K', 1000000 → '1M'."""
    if U >= 1_000_000_000:
        return f"{U // 1_000_000_000}B"
    if U >= 1_000_000:
        return f"{U // 1_000_000}M"
    if U >= 1_000:
        return f"{U // 1_000}K"
    return str(U)


def _d_from_p(p, n):
    """Calcola d target dato densità p = m/(n*(n-1)) e n nodi. Min 2."""
    return max(2, round(p * (n - 1)))


def _p_label(p):
    """Compact p label: 0.02 → '002', 0.10 → '010'."""
    return f"{int(round(p * 100)):03d}"


def _inst(exp, n, d, U_param, itype, seed, fname, extra_args, p_param=None):
    """Build a single instance descriptor dict."""
    exp_dir = os.path.join(TESTS_DIR, f"exp{exp}")
    fpath = os.path.join(exp_dir, fname)
    return {
        "exp": exp,
        "n_param": n,
        "d_param": d,
        "p_param": p_param,   # densità relativa p = m/(n*(n-1)), None se non usato
        "U_param": U_param,   # None for uncap experiments where U is not controlled
        "type": itype,        # "uncap" or "cap"
        "seed": seed,
        "fname": fname,
        "fpath": fpath,
        # Arguments passed to gen_graph.py (after sys.executable and script path)
        "gen_args": [str(n), fpath, "--density", str(d)] + extra_args + ["--seed", str(seed)],
    }


# ---------------------------------------------------------------------------
# Experiment grids
# ---------------------------------------------------------------------------

def get_exp1_instances():
    """Exp 1 — Scalabilità Uncapacitata.
    Variabile: n. Densità fissa per struttura: p in {0.02, 0.05, 0.10}.
    p = m/(n*(n-1)) → d(n) = round(p*(n-1)) cresce con n mantenendo
    la stessa densità relativa (sparse / medium / dense).
    Tre sotto-serie per U in {100, 100K, 100M}:
      - U=100:   RHS e Orlin quasi indistinguibili (log2(100)≈7 fasi)
      - U=100K:  regime intermedio
      - U=100M:  RHS penalizzato (log2(100M)≈27 fasi), vantaggio Orlin visibile
    3 seed per combinazione (n, p, U).
    """
    instances = []
    for U in [100, 100_000, 100_000_000]:
        ul = _u_label(U)
        for n in [50, 100, 200, 400, 800, 1600]:
            for p in [0.05, 0.1, 0.15]:
                d = _d_from_p(p, n)
                pl = _p_label(p)
                for off in [0, 1, 2]:
                    seed = n * 10000 + int(p * 1000) + 7777 + off
                    fname = f"n{n:05d}_p{pl}_U{ul}_s{seed:07d}.min"
                    extra = ["--max_cost", "100", "--target_u", str(U)]
                    instances.append(_inst(1, n, d, U, "uncap", seed, fname, extra, p_param=p))
    return instances


def get_exp2_instances():
    """Exp 2 — Scalabilità Capacitata.
    Variabile: n. Densità fissa per struttura: p in {0.02, 0.05, 0.10} (stesso di exp1).
    Grafo trasformato ha n' = n + m' ≈ n*(1+p*(n-1)) nodi.
    n=[10..125]: limitato dall'esplosione n' del grafo trasformato (n=150 andava in timeout).
    3 seed per combinazione (n, p, U).
    """
    instances = []
    for U in [100, 100_000, 100_000_000]:
        ul = _u_label(U)
        for n in [20, 40, 80, 160]:
            for p in [0.05, 0.1, 0.15]:
                d = _d_from_p(p, n)
                pl = _p_label(p)
                cap_min = max(10, U * n // (d * 2))
                cap_max = max(100, cap_min * 5)
                for off in [0, 1, 2]:
                    seed = n * 10000 + int(p * 1000) + 7777 + off
                    fname = f"n{n:05d}_p{pl}_U{ul}_s{seed:07d}.min"
                    extra = [
                        "--max_cost", "1000",
                        "--target_u", str(U),
                        "--capacitated",
                        "--cap_min", str(cap_min),
                        "--cap_max", str(cap_max),
                    ]
                    instances.append(_inst(2, n, d, U, "cap", seed, fname, extra, p_param=p))
    return instances


def get_exp3_instances():
    """Exp 3 — Impatto della Densità.
    n fisso → p = d/(n-1) è proporzionale a d: si passa p come parametro
    e si ricava d(n) = round(p*(n-1)). Stesso set di p per uncap e cap.
    Uncap: n=500, cap: n=50. U=100K fisso per entrambi.
    p raddoppia ad ogni step (progressione su m ≈ p*n*(n-1)).
    """
    instances = []
    U = 100_000
    # Stessi p per uncap e cap — densità comparabile
    P_VALS_UNCAP = [0.01, 0.02, 0.04, 0.08, 0.16, 0.32, 0.64]
    P_VALS_CAP   = [0.04, 0.08, 0.16, 0.32, 0.64]

    # Uncap: n fisso = 500
    n = 500
    for p in P_VALS_UNCAP:
        d = _d_from_p(p, n)
        pl = _p_label(p)
        for seed in [42, 142, 242]:
            fname = f"n{n:05d}_p{pl}_uncap_s{seed:06d}.min"
            extra = ["--max_cost", "100", "--target_u", str(U)]
            instances.append(_inst(3, n, d, U, "uncap", seed, fname, extra, p_param=p))

    # Cap: n fisso = 50
    n = 50
    for p in P_VALS_CAP:
        d = _d_from_p(p, n)
        pl = _p_label(p)
        cap_min = max(10, U * n // (d * 2))
        cap_max = max(100, cap_min * 5)
        for seed in [42, 142, 242]:
            fname = f"n{n:05d}_p{pl}_cap_s{seed:06d}.min"
            extra = [
                "--max_cost", "1000",
                "--target_u", str(U),
                "--capacitated",
                "--cap_min", str(cap_min),
                "--cap_max", str(cap_max),
            ]
            instances.append(_inst(3, n, d, U, "cap", seed, fname, extra, p_param=p))

    return instances


def get_exp4_instances():
    """Exp 4 — Impatto di U (Weakly vs Strongly Polynomial).
    CUORE TEORICO: fasi RHS ~ log2(U), fasi Orlin ~ log2(max|e|).
    Densità fissa p=0.10 (medium-dense) per entrambi i tipi.
    Due sotto-serie con stesso range U:
      - Uncap: n=500, p=0.10 → d=50, U varia su 9 valori
      - Cap:   n=50,  p=0.10 → d=5,  U varia su 9 valori
    U=[100..10B]: stesso range per entrambi.
    """
    instances = []
    U_VALS = [100, 1_000, 10_000, 100_000, 1_000_000, 10_000_000,
              100_000_000, 1_000_000_000, 10_000_000_000, 100_000_000_000]
    P = 0.10

    # Uncap: n=500, p=0.10 → d=round(0.10*499)=50
    n = 500
    d = _d_from_p(P, n)
    pl = _p_label(P)
    for U in U_VALS:
        for seed in [42, 142, 242]:
            ul = _u_label(U)
            fname = f"n{n:05d}_p{pl}_U{ul}_uncap_s{seed:06d}.min"
            extra = ["--max_cost", "100", "--target_u", str(U)]
            instances.append(_inst(4, n, d, U, "uncap", seed, fname, extra, p_param=P))

    # Cap: n=50, p=0.10 → d=round(0.10*49)=5
    n = 50
    d = _d_from_p(P, n)
    for U in U_VALS:
        cap_min = max(10, U * n // (d * 2))
        cap_max = max(100, cap_min * 5)
        for seed in [42, 142, 242]:
            ul = _u_label(U)
            fname = f"n{n:05d}_p{pl}_U{ul}_cap_s{seed:06d}.min"
            extra = [
                "--max_cost", "1000",
                "--target_u", str(U),
                "--capacitated",
                "--cap_min", str(cap_min),
                "--cap_max", str(cap_max),
            ]
            instances.append(_inst(4, n, d, U, "cap", seed, fname, extra, p_param=P))

    return instances


def get_exp5_instances():
    """Exp 5 — Overhead Trasformazione Cap vs Uncap.
    Per ogni (n, p, seed): genera sia versione uncap sia cap con U=100K fisso.
    p=[0.05, 0.10] → d(n) = round(p*(n-1)) mantiene densità strutturale costante.
    Colonna 'type' nel CSV permette il confronto diretto cap vs uncap.
    """
    instances = []
    U = 100_000

    for n in [10, 20, 40, 80, 160]:
        for p in [0.025, 0.05, 0.10]:
            d = _d_from_p(p, n)
            pl = _p_label(p)
            cap_min = max(10, U * n // (d * 2))
            cap_max = max(100, cap_min * 5)
            for seed in [42, 142, 242]:
                # Uncap
                fname = f"n{n:05d}_p{pl}_uncap_s{seed:06d}.min"
                extra = ["--max_cost", "100", "--target_u", str(U)]
                instances.append(_inst(5, n, d, U, "uncap", seed, fname, extra, p_param=p))
                # Cap (stesso grafo logico, con capacità)
                fname = f"n{n:05d}_p{pl}_cap_s{seed:06d}.min"
                extra = [
                    "--max_cost", "1000",
                    "--target_u", str(U),
                    "--capacitated",
                    "--cap_min", str(cap_min),
                    "--cap_max", str(cap_max),
                ]
                instances.append(_inst(5, n, d, U, "cap", seed, fname, extra, p_param=p))

    return instances


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_GETTERS = {
    1: get_exp1_instances,
    2: get_exp2_instances,
    3: get_exp3_instances,
    4: get_exp4_instances,
    5: get_exp5_instances,
}


def get_all_instances(exp_filter=None):
    """Return all instances, optionally filtered to a single experiment."""
    if exp_filter is not None:
        return _GETTERS[exp_filter]()
    return [inst for g in _GETTERS.values() for inst in g()]


def generate(instances, dry_run=False, force=False):
    """Generate .min files by calling gen_graph.py for each instance."""
    total = len(instances)
    generated = skipped = errors = 0

    for i, inst in enumerate(instances, 1):
        exp_dir = os.path.dirname(inst["fpath"])
        os.makedirs(exp_dir, exist_ok=True)

        ul = f"U={_u_label(inst['U_param'])}" if inst["U_param"] else "uncap"
        p_info = f", p={inst['p_param']}" if inst.get("p_param") is not None else ""
        print(
            f"[{i:3d}/{total}] {inst['fname']}"
            f"  (n={inst['n_param']}, d={inst['d_param']}{p_info}, {ul}, seed={inst['seed']})"
        )

        if dry_run:
            continue

        if os.path.exists(inst["fpath"]) and not force:
            print("  (skip — già esistente, usa --force per rigenerare)")
            skipped += 1
            continue

        cmd = [sys.executable, GEN_SCRIPT] + inst["gen_args"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  ERROR: {result.stderr.strip()}")
            errors += 1
        else:
            generated += 1

    if not dry_run:
        print(
            f"\nGenerati: {generated}  |  Saltati: {skipped}  |  Errori: {errors}"
            f"  |  Totale: {total}"
        )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Genera istanze .min per gli esperimenti 1-5."
    )
    parser.add_argument(
        "--exp", type=int, choices=[1, 2, 3, 4, 5],
        help="Genera solo questo esperimento (default: tutti)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Mostra cosa verrebbe generato senza fare nulla"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Rigenera anche se il file esiste già"
    )
    args = parser.parse_args()

    instances = get_all_instances(args.exp)
    exp_str = f"Exp {args.exp}" if args.exp else "Exp 1-5"

    print(f"{'='*65}")
    print(f"  GENERA ISTANZE: {exp_str}  ({len(instances)} istanze)")
    if args.dry_run:
        print("  [DRY-RUN — nessun file verrà creato]")
    print(f"{'='*65}\n")

    generate(instances, dry_run=args.dry_run, force=args.force)

    if not args.dry_run:
        print(f"\nIstanze in: tests/exp{args.exp or '1-5'}/ (gitignored)")


if __name__ == "__main__":
    main()
