#!/usr/bin/env python3
"""
summarize_results.py — Tabella Markdown aggregata dai CSV degli esperimenti.

Per ogni esperimento, aggrega sui seed (media) e mostra le metriche chiave
raggruppate per il parametro variabile principale.

Usage:
    python tools/summarize_results.py results/exp4_vary_U.csv
    python tools/summarize_results.py results/exp4_vary_U.csv -o results/exp4_summary.md
    python tools/summarize_results.py results/exp1_scalability_uncap.csv
"""

import argparse
import csv
import math
import os
from collections import defaultdict


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def fmt_time(ns):
    ns = float(ns)
    if ns == 0:
        return "0 ns"
    if ns < 1_000:
        return f"{ns:.0f} ns"
    if ns < 1_000_000:
        return f"{ns/1_000:.1f} µs"
    if ns < 1_000_000_000:
        return f"{ns/1_000_000:.1f} ms"
    return f"{ns/1_000_000_000:.2f} s"


def fmt_int(v):
    return f"{int(round(float(v))):,}".replace(",", ".")


def fmt_ratio(a, b):
    if float(b) == 0:
        return "—"
    return f"{float(a)/float(b):.2f}×"


def p_label(p):
    """Etichetta leggibile per la densità p: 0.02→'2% (sparse)', 0.10→'10% (dense)'."""
    pct = float(p) * 100
    if pct <= 2:
        tag = "sparse"
    elif pct <= 5:
        tag = "medium"
    else:
        tag = "dense"
    return f"{pct:.0f}% ({tag})"


def u_label(u):
    u = int(float(u))
    if u >= 1_000_000_000:
        return f"{u // 1_000_000_000}B"
    if u >= 1_000_000:
        return f"{u // 1_000_000}M"
    if u >= 1_000:
        return f"{u // 1_000}K"
    return str(u)


# ---------------------------------------------------------------------------
# Core: load + aggregate
# ---------------------------------------------------------------------------

def load_csv(path):
    for enc in ["utf-8-sig", "utf-16-le", "utf-8"]:
        try:
            with open(path, encoding=enc) as f:
                content = f.read()
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    content = content.replace("\x00", "").replace("\ufeff", "")
    return list(csv.DictReader(content.strip().splitlines()))


def avg(vals):
    vals = [float(v) for v in vals if v not in ("", None)]
    return sum(vals) / len(vals) if vals else 0.0


def aggregate(rows, group_keys, metrics):
    """Aggrega 'metrics' raggruppando per 'group_keys' (media sui seed)."""
    groups = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.get("feasible") not in ("1", "True", "true", 1):
            continue
        key = tuple(row.get(k, "") for k in group_keys)
        for m in metrics:
            if m in row and row[m] not in ("", None):
                groups[key][m].append(row[m])

    result = {}
    for key, data in groups.items():
        result[key] = {m: avg(data[m]) for m in metrics}
    return result


# ---------------------------------------------------------------------------
# Experiment-specific table builders
# ---------------------------------------------------------------------------

METRICS = [
    "time_ns", "scaling_phases", "augmentations",
    "arc_scans", "contractions", "arcs",
]


def table_exp4(rows, itype, label):
    """Tabella per Exp 4: righe = valori di U, colonne = RHS vs Orlin."""
    sub = [r for r in rows if r.get("type") == itype]
    if not sub:
        return []

    rhs_rows = [r for r in sub if r["algorithm"] == "RHS-Scaling"]
    orl_rows = [r for r in sub if r["algorithm"] == "Orlin"]

    rhs_agg = aggregate(rhs_rows, ["U_param"], METRICS)
    orl_agg = aggregate(orl_rows, ["U_param"], METRICS)

    U_vals = sorted(set(float(r["U_param"]) for r in sub if r["U_param"]))

    # archi medi (uguale per RHS e Orlin, prendo da RHS)
    arcs_agg = aggregate(rhs_rows, ["U_param"], ["arcs"])

    # delta_init: RHS = 2^⌊log₂U⌋, Orlin = max|e(i)| = U esatto
    rhs_delta_agg = aggregate(rhs_rows, ["U_param"], ["delta_init"])
    orl_delta_agg = aggregate(orl_rows, ["U_param"], ["delta_init"])
    # arc_scans e dijkstra_calls per entrambi
    rhs_extra = aggregate(rhs_rows, ["U_param"], ["arc_scans", "dijkstra_calls"])
    orl_extra  = aggregate(orl_rows, ["U_param"], ["arc_scans", "dijkstra_calls", "contractions"])

    # n, d, p fissi per exp4 — leggili dalla prima riga valida
    n_val = next((r["nodes"] for r in rhs_rows if r.get("nodes")), "?")
    d_val = next((r["d_param"] for r in rhs_rows if r.get("d_param")), "?")
    p_val = next((r["p_param"] for r in rhs_rows if r.get("p_param") not in ("", None)), None)
    p_str = f", p={float(p_val)*100:.0f}%" if p_val else ""

    lines = [f"### {label}\n"]
    lines.append(f"n={n_val}, d={d_val}{p_str}\n")
    lines.append(
        "| U | log₂(U) | m | "
        "RHS Δ₀ | Orl Δ₀ | "
        "RHS fasi | Orl fasi | "
        "RHS augm | Orl augm | Ratio augm | "
        "RHS scans | Orl scans | Ratio scans | Orl contr | "
        "RHS tempo | Orl tempo | Ratio tempo |"
    )
    lines.append(
        "|---|---------|---|"
        "--------|--------|"
        "----------|----------|"
        "----------|----------|------------|"
        "-----------|-----------|-------------|-----------|"
        "----------|-----------|-------------|"
    )

    for U in U_vals:
        key = (str(int(U)),)
        rhs = rhs_agg.get(key, {})
        orl = orl_agg.get(key, {})
        if not rhs or not orl:
            continue

        log2u = f"{math.log2(U):.1f}" if U > 0 else "—"
        m_mean = arcs_agg.get(key, {}).get("arcs", 0)
        rhs_d0 = rhs_delta_agg.get(key, {}).get("delta_init", 0)
        orl_d0 = orl_delta_agg.get(key, {}).get("delta_init", 0)
        rhs_ex = rhs_extra.get(key, {})
        orl_ex = orl_extra.get(key, {})

        lines.append(
            f"| {u_label(U)} | {log2u} "
            f"| {fmt_int(m_mean)} "
            f"| {fmt_int(rhs_d0)} | {fmt_int(orl_d0)} "
            f"| {fmt_int(rhs.get('scaling_phases', 0))} "
            f"| {fmt_int(orl.get('scaling_phases', 0))} "
            f"| {fmt_int(rhs.get('augmentations', 0))} "
            f"| {fmt_int(orl.get('augmentations', 0))} "
            f"| {fmt_ratio(rhs.get('augmentations',0), orl.get('augmentations',1))} "
            f"| {fmt_int(rhs_ex.get('arc_scans', 0))} "
            f"| {fmt_int(orl_ex.get('arc_scans', 0))} "
            f"| {fmt_ratio(rhs_ex.get('arc_scans',0), orl_ex.get('arc_scans',1))} "
            f"| {fmt_int(orl_ex.get('contractions', 0))} "
            f"| {fmt_time(rhs.get('time_ns', 0))} "
            f"| {fmt_time(orl.get('time_ns', 0))} "
            f"| {fmt_ratio(rhs.get('time_ns',0), orl.get('time_ns',1))} |"
        )
    return lines


def _algo_table_rows(rows, group_key):
    """Genera header + righe standard RHS vs Orlin.

    - Se p_param è presente e varia → mostra colonne n | p | d_eff
    - Se p_param è presente ma costante (subset già filtrato) → mostra n | d_eff
    - Se p_param assente → mostra n | d (comportamento legacy)
    """
    use_p = any(r.get("p_param") not in ("", None) for r in rows)
    p_values = set(r.get("p_param", "") for r in rows if r.get("p_param") not in ("", None))
    show_p_col = use_p and len(p_values) > 1  # sopprimi colonna p se costante
    density_key = "p_param" if use_p else "d_param"

    rhs_rows = [r for r in rows if r["algorithm"] == "RHS-Scaling"]
    orl_rows = [r for r in rows if r["algorithm"] == "Orlin"]
    rhs_agg = aggregate(rhs_rows, [group_key, density_key], METRICS)
    orl_agg = aggregate(orl_rows, [group_key, density_key], METRICS)

    # Mappa (group_val, density_val) → d_effettivo (solo utile quando use_p=True)
    d_by_key = {}
    for r in rows:
        k = (r.get(group_key, ""), r.get(density_key, ""))
        if k not in d_by_key and r.get("d_param"):
            d_by_key[k] = r["d_param"]

    combos = sorted(set(
        (r.get(group_key, ""), r.get(density_key, ""))
        for r in rows if r.get("feasible") in ("1",)
    ), key=lambda x: (float(x[1]) if x[1] else 0, float(x[0]) if x[0] else 0))

    lines = []
    if show_p_col:
        lines.append(
            "| n | p | d | RHS fasi | Orl fasi | "
            "RHS augm | Orl augm | Ratio augm | "
            "RHS scans | Orl scans | Ratio scans | "
            "Orl contr | "
            "RHS tempo | Orl tempo | Ratio tempo |"
        )
        lines.append(
            "|---|---|---|----------|----------|"
            "----------|----------|------------|"
            "-----------|-----------|-------------|"
            "-----------|"
            "----------|-----------|-------------|"
        )
    elif use_p:
        lines.append(
            "| n | d | RHS fasi | Orl fasi | "
            "RHS augm | Orl augm | Ratio augm | "
            "RHS scans | Orl scans | Ratio scans | "
            "Orl contr | "
            "RHS tempo | Orl tempo | Ratio tempo |"
        )
        lines.append(
            "|---|---|----------|----------|"
            "----------|----------|------------|"
            "-----------|-----------|-------------|"
            "-----------|"
            "----------|-----------|-------------|"
        )
    else:
        lines.append(
            "| n | d | RHS fasi | Orl fasi | "
            "RHS augm | Orl augm | Ratio augm | "
            "RHS scans | Orl scans | Ratio scans | "
            "Orl contr | "
            "RHS tempo | Orl tempo | Ratio tempo |"
        )
        lines.append(
            "|---|---|----------|----------|"
            "----------|----------|------------|"
            "-----------|-----------|-------------|"
            "-----------|"
            "----------|-----------|-------------|"
        )

    for n_val, density_val in combos:
        key = (n_val, density_val)
        rhs = rhs_agg.get(key, {})
        orl = orl_agg.get(key, {})
        if not rhs or not orl:
            continue
        if show_p_col:
            d_eff = d_by_key.get(key, "?")
            prefix = f"| {fmt_int(float(n_val))} | {density_val} | {d_eff} "
        elif use_p:
            d_eff = d_by_key.get(key, "?")
            prefix = f"| {fmt_int(float(n_val))} | {d_eff} "
        else:
            prefix = f"| {fmt_int(float(n_val))} | {density_val} "
        lines.append(
            prefix
            + f"| {fmt_int(rhs.get('scaling_phases', 0))} "
            f"| {fmt_int(orl.get('scaling_phases', 0))} "
            f"| {fmt_int(rhs.get('augmentations', 0))} "
            f"| {fmt_int(orl.get('augmentations', 0))} "
            f"| {fmt_ratio(rhs.get('augmentations',0), orl.get('augmentations',1))} "
            f"| {fmt_int(rhs.get('arc_scans', 0))} "
            f"| {fmt_int(orl.get('arc_scans', 0))} "
            f"| {fmt_ratio(rhs.get('arc_scans',0), orl.get('arc_scans',1))} "
            f"| {fmt_int(orl.get('contractions', 0))} "
            f"| {fmt_time(rhs.get('time_ns', 0))} "
            f"| {fmt_time(orl.get('time_ns', 0))} "
            f"| {fmt_ratio(rhs.get('time_ns',0), orl.get('time_ns',1))} |"
        )
    return lines


def _table_scalability(rows, label):
    """9 sotto-tabelle (3U × 3p) per exp1 e exp2."""
    lines = [f"### {label}\n"]
    U_order = sorted(set(r.get("U_param", "") for r in rows if r.get("U_param")),
                     key=lambda x: float(x))
    p_order = sorted(set(r.get("p_param", "") for r in rows if r.get("p_param") not in ("", None)),
                     key=lambda x: float(x))
    for u_param in U_order:
        for p_val in p_order:
            sub = [r for r in rows
                   if r.get("U_param") == u_param and str(r.get("p_param", "")) == str(p_val)]
            if not sub:
                continue
            lines.append(
                f"**U = {u_label(float(u_param))} (log₂U = {math.log2(float(u_param)):.1f})"
                f" — p = {p_label(p_val)}**\n"
            )
            lines += _algo_table_rows(sub, "n_param")
            lines.append("")
    return lines


def table_exp1(rows, label):
    """Exp 1 — 9 sotto-tabelle (3U × 3p), variabile n."""
    return _table_scalability(rows, label)


def table_exp2(rows, label):
    """Exp 2 — 9 sotto-tabelle (3U × 3p), variabile n."""
    return _table_scalability(rows, label)


def table_exp3(rows, label):
    """Tabella per Exp 3: righe = densità, separata per tipo."""
    lines = [f"### {label}\n"]
    for itype in ["uncap", "cap"]:
        sub = [r for r in rows if r.get("type") == itype]
        if not sub:
            continue
        n_val = sub[0].get("n_param", "?")
        u_vals = [float(r["U_param"]) for r in sub if r.get("U_param") not in ("", None)]
        u_mean = sum(u_vals) / len(u_vals) if u_vals else 0
        u_str = u_label(u_mean) if u_mean else "?"
        lines.append(f"**{itype.upper()} — n={n_val}, U={u_str}**\n")
        lines.append(
            "| p | d | RHS fasi | Orl fasi | "
            "RHS augm | Orl augm | Ratio augm | "
            "RHS scans | Orl scans | Ratio scans | "
            "Orl contr | "
            "RHS tempo | Orl tempo | Ratio tempo |"
        )
        lines.append(
            "|---|---|----------|----------|"
            "----------|----------|------------|"
            "-----------|-----------|-------------|"
            "-----------|"
            "----------|-----------|-------------|"
        )
        rhs_agg = aggregate(
            [r for r in sub if r["algorithm"] == "RHS-Scaling"],
            ["p_param"], METRICS,
        )
        orl_agg = aggregate(
            [r for r in sub if r["algorithm"] == "Orlin"],
            ["p_param"], METRICS,
        )
        # mappa p_param → d_effettivo
        d_by_p = {}
        for r in sub:
            if r.get("p_param") and r.get("d_param"):
                d_by_p.setdefault(r["p_param"], r["d_param"])
        p_vals = sorted(set(r["p_param"] for r in sub if r.get("p_param")),
                        key=lambda x: float(x))
        for p in p_vals:
            key = (p,)
            rhs = rhs_agg.get(key, {})
            orl = orl_agg.get(key, {})
            if not rhs or not orl:
                continue
            d_eff = d_by_p.get(p, "?")
            lines.append(
                f"| {p} | {d_eff} "
                f"| {fmt_int(rhs.get('scaling_phases', 0))} "
                f"| {fmt_int(orl.get('scaling_phases', 0))} "
                f"| {fmt_int(rhs.get('augmentations', 0))} "
                f"| {fmt_int(orl.get('augmentations', 0))} "
                f"| {fmt_ratio(rhs.get('augmentations',0), orl.get('augmentations',1))} "
                f"| {fmt_int(rhs.get('arc_scans', 0))} "
                f"| {fmt_int(orl.get('arc_scans', 0))} "
                f"| {fmt_ratio(rhs.get('arc_scans',0), orl.get('arc_scans',1))} "
                f"| {fmt_int(orl.get('contractions', 0))} "
                f"| {fmt_time(rhs.get('time_ns', 0))} "
                f"| {fmt_time(orl.get('time_ns', 0))} "
                f"| {fmt_ratio(rhs.get('time_ns',0), orl.get('time_ns',1))} |"
            )
        lines.append("")
    return lines


def table_exp5(rows, label):
    """Tabella per Exp 5: slowdown cap vs uncap."""
    lines = [f"### {label}\n"]
    lines.append(
        "| n | d | RHS uncap | RHS cap | Slowdown RHS | "
        "Orl uncap | Orl cap | Slowdown Orl |"
    )
    lines.append(
        "|---|---|-----------|---------|--------------|"
        "-----------|---------|--------------|"
    )

    rhs = {r: d for r, d in aggregate(
        [x for x in rows if x["algorithm"] == "RHS-Scaling"],
        ["n_param", "d_param", "type"], METRICS,
    ).items()}
    orl = {r: d for r, d in aggregate(
        [x for x in rows if x["algorithm"] == "Orlin"],
        ["n_param", "d_param", "type"], METRICS,
    ).items()}

    combos = sorted(set(
        (r["n_param"], r["d_param"])
        for r in rows if r.get("feasible") in ("1",)
    ), key=lambda x: (float(x[1]), float(x[0])))

    for n_val, d_val in combos:
        rhs_u = rhs.get((n_val, d_val, "uncap"), {})
        rhs_c = rhs.get((n_val, d_val, "cap"), {})
        orl_u = orl.get((n_val, d_val, "uncap"), {})
        orl_c = orl.get((n_val, d_val, "cap"), {})
        if not rhs_u or not rhs_c:
            continue
        lines.append(
            f"| {fmt_int(float(n_val))} | {d_val} "
            f"| {fmt_time(rhs_u.get('time_ns',0))} "
            f"| {fmt_time(rhs_c.get('time_ns',0))} "
            f"| {fmt_ratio(rhs_c.get('time_ns',0), rhs_u.get('time_ns',1))} "
            f"| {fmt_time(orl_u.get('time_ns',0))} "
            f"| {fmt_time(orl_c.get('time_ns',0))} "
            f"| {fmt_ratio(orl_c.get('time_ns',0), orl_u.get('time_ns',1))} |"
        )
    return lines


# ---------------------------------------------------------------------------
# Auto-detect experiment from filename
# ---------------------------------------------------------------------------

def build_report(csv_path, rows):
    fname = os.path.basename(csv_path)
    lines = [f"# Risultati: {fname}\n"]
    lines.append(f"> Media su 3 seed — {sum(1 for r in rows if r.get('feasible') in ('1',)) // 2} istanze feasible\n")

    if "exp4" in fname:
        lines += table_exp4(rows, "uncap", "Non-capacitato (n=500, p=10%, d=50)")
        lines.append("")
        lines += table_exp4(rows, "cap", "Capacitato (n=50, p=10%, d=5)")
    elif "exp1" in fname:
        lines += table_exp1(rows, "Scalabilità uncapacitata")
    elif "exp2" in fname:
        lines += table_exp2(rows, "Scalabilità capacitata")
    elif "exp3" in fname:
        lines += table_exp3(rows, "Impatto densità")
    elif "exp5" in fname:
        lines += table_exp5(rows, "Overhead trasformazione cap vs uncap")
    else:
        lines.append("_Formato non riconosciuto. Usa results_to_md.py per tabelle raw._")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Genera tabella Markdown aggregata da un CSV esperimento."
    )
    parser.add_argument("csv_file", help="CSV da results/ (es. results/exp4_vary_U.csv)")
    parser.add_argument("-o", "--output", help="File .md di output (default: stdout)")
    args = parser.parse_args()

    rows = load_csv(args.csv_file)
    report = build_report(args.csv_file, rows)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"Scritto: {args.output}")
    else:
        print(report)


if __name__ == "__main__":
    main()
