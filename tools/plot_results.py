"""
plot_results.py — Genera grafici PNG per tutti gli esperimenti.
Output: results/figures/*.png

Usage:
    python tools/plot_results.py            # tutti
    python tools/plot_results.py --exp 1    # solo exp1
"""

import argparse
import os
import sys
import math

try:
    import pandas as pd
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as ticker
    import numpy as np
except ImportError as e:
    print(f"ERRORE import: {e}")
    sys.exit(1)

ROOT    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "results")
OUTDIR  = os.path.join(RESULTS, "figures")
os.makedirs(OUTDIR, exist_ok=True)

# ── stile ──────────────────────────────────────────────────────────────────────
plt.rcParams.update({
    "figure.dpi":        150,
    "font.family":       "DejaVu Sans",
    "font.size":         10,
    "axes.titlesize":    11,
    "axes.labelsize":    10,
    "legend.fontsize":   9,
    "lines.linewidth":   2.0,
    "lines.markersize":  6,
    "axes.grid":         True,
    "grid.alpha":        0.3,
    "axes.spines.top":   False,
    "axes.spines.right": False,
})

RHS_COLOR = "#1565C0"
ORL_COLOR = "#C62828"

# colori per le 3 densità p
P_ORDER  = [0.05, 0.10, 0.15]
P_COLORS = {0.05: "#1565C0", 0.10: "#E65100", 0.15: "#2E7D32"}
P_LABELS = {0.05: "p = 5%",  0.10: "p = 10%", 0.15: "p = 15%"}

U_ORDER  = [100, 100_000, 100_000_000]
U_LABELS = {100: "U = 100", 100_000: "U = 100K", 100_000_000: "U = 100M"}


# ── helpers ────────────────────────────────────────────────────────────────────

def load(name):
    path = os.path.join(RESULTS, f"{name}.csv")
    if not os.path.exists(path):
        print(f"  WARN: {path} non trovato")
        return None
    df = pd.read_csv(path)
    num_cols = ["n_param","d_param","p_param","U_param","nodes","arcs","U",
                "feasible","time_ns","scaling_phases","augmentations",
                "dijkstra_calls","arc_scans","contractions","delta_init",
                "max_initial_abs_e","sum_positive_e","sum_negative_e"]
    for c in num_cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[df["feasible"] == 1].copy()
    # p_param arrotondato a 3 decimali per evitare floating point noise
    if "p_param" in df.columns:
        df["p_param"] = df["p_param"].round(3)
    return df


def pivot(df, group_cols, metric):
    """Ritorna df con colonne rhs/orl come media su seed."""
    r = (df[df["algorithm"] == "RHS-Scaling"]
         .groupby(group_cols)[metric].mean().rename("rhs"))
    o = (df[df["algorithm"] == "Orlin"]
         .groupby(group_cols)[metric].mean().rename("orl"))
    return pd.concat([r, o], axis=1).reset_index()


def ns_to_ms(x):
    return x / 1e6


def save(fig, name):
    path = os.path.join(OUTDIR, name + ".png")
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> results/figures/{name}.png")


def ref_line(ax, label="y = 1"):
    ax.axhline(1.0, color="black", lw=1, ls=":", zorder=0, label=label)


# ── funzione condivisa exp1/exp2 ──────────────────────────────────────────────

def _plot_scalability(df, tag, x_label):
    """
    Genera i 5 grafici comuni a exp1 e exp2:
      - augmentations per U (3 figure)
      - arc_scans per U (3 figure)
      - ratio scans RHS/Orl  (1 figura, 3 pannelli)
      - ratio augm  Orl/RHS  (1 figura, 3 pannelli)
      - ratio tempo Orl/RHS  (1 figura, 3 pannelli)
    """

    # ── augmentations e arc_scans log-log — 3 pannelli (uno per U) ──────────
    for metric, ylabel, fname_suffix in [
        ("augmentations", "Augmentations", "augm"),
        ("arc_scans",     "Arc scans",     "scans"),
    ]:
        fig, axes = plt.subplots(1, 3, figsize=(15, 4), sharey=False)
        for ax, U in zip(axes, U_ORDER):
            sub = df[df["U_param"] == U]
            piv = pivot(sub, ["n_param", "p_param"], metric)
            for p in P_ORDER:
                g = piv[piv["p_param"] == p].sort_values("n_param")
                if g.empty:
                    continue
                c = P_COLORS[p]
                ax.plot(g["n_param"], g["rhs"], "o-",
                        color=c, label=f"RHS {P_LABELS[p]}")
                ax.plot(g["n_param"], g["orl"], "s--",
                        color=c, alpha=0.6, label=f"Orlin {P_LABELS[p]}")
            ax.set_xscale("log", base=2)
            ax.set_yscale("log")
            ax.xaxis.set_major_formatter(ticker.ScalarFormatter())
            ax.set_xlabel(x_label)
            ax.set_title(U_LABELS[U])
            if ax is axes[0]:
                ax.set_ylabel(ylabel)
            ax.legend(ncol=2, fontsize=8)
        fig.suptitle(f"{tag.upper()} — {ylabel}", y=1.01)
        fig.tight_layout()
        save(fig, f"{tag}_{fname_suffix}")

    # ── ratio (3 pannelli per U), per scans, augm e tempo ────────────────────
    for metric, ylabel, fname_suffix, direction, note in [
        ("arc_scans",     "Ratio arc scans  RHS / Orlin",   "ratio_scans",
         "rhs_over_orl",  "> 1 ⟹ Orlin esamina meno archi"),
        ("augmentations", "Ratio augm  Orlin / RHS",        "ratio_augm",
         "orl_over_rhs",  "< 1 ⟹ Orlin fa meno augm"),
        ("time_ns",       "Ratio tempo  Orlin / RHS",       "ratio_tempo",
         "orl_over_rhs",  "> 1 ⟹ RHS più veloce"),
    ]:
        fig, axes = plt.subplots(1, 3, figsize=(15, 4), sharey=False)
        for ax, U in zip(axes, U_ORDER):
            sub = df[df["U_param"] == U]
            piv = pivot(sub, ["n_param", "p_param"], metric)
            if direction == "rhs_over_orl":
                piv["ratio"] = piv["rhs"] / piv["orl"].replace(0, np.nan)
            else:
                piv["ratio"] = piv["orl"] / piv["rhs"].replace(0, np.nan)
            for p in P_ORDER:
                g = piv[piv["p_param"] == p].sort_values("n_param").dropna(subset=["ratio"])
                if g.empty:
                    continue
                ax.plot(g["n_param"], g["ratio"], "o-",
                        color=P_COLORS[p], label=P_LABELS[p])
            ref_line(ax, "parità")
            ax.set_xscale("log", base=2)
            ax.xaxis.set_major_formatter(ticker.ScalarFormatter())
            ax.set_xlabel(x_label)
            ax.set_title(U_LABELS[U])
            if ax is axes[0]:
                ax.set_ylabel(ylabel)
            ax.legend(fontsize=8)
        fig.suptitle(f"{tag.upper()} — {ylabel}  ({note})", y=1.01)
        fig.tight_layout()
        save(fig, f"{tag}_{fname_suffix}")


# ══════════════════════════════════════════════════════════════════════════════
# EXP 1 — Scalabilità uncap
# ══════════════════════════════════════════════════════════════════════════════

def plot_exp1(df):
    print("\n[Exp1] Scalabilità uncap")
    _plot_scalability(df, "exp1", "n  (nodi)")


# ══════════════════════════════════════════════════════════════════════════════
# EXP 2 — Scalabilità cap
# ══════════════════════════════════════════════════════════════════════════════

def plot_exp2(df):
    print("\n[Exp2] Scalabilità cap")
    _plot_scalability(df, "exp2", "n  (nodi originali)")


# ══════════════════════════════════════════════════════════════════════════════
# EXP 3 — Impatto densità
# ══════════════════════════════════════════════════════════════════════════════

def plot_exp3(df):
    print("\n[Exp3] Impatto densità")

    TYPE_META = {
        "uncap": "UNCAP  (n=500, U=100K)",
        "cap":   "CAP  (n=50, U≈15M)",
    }

    def prep(itype, metric):
        sub = df[df["type"] == itype]
        return pivot(sub, ["p_param", "d_param"], metric).sort_values("p_param")

    def set_xticks(ax, piv):
        labels = [f"p={p*100:.0f}%\n(d={int(d)})"
                  for p, d in zip(piv["p_param"], piv["d_param"])]
        xi = list(range(len(labels)))
        ax.set_xticks(xi)
        ax.set_xticklabels(labels, fontsize=8)
        return xi

    # ── 3a: tempo ─────────────────────────────────────────────────────────────
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=False)
    for ax, itype in zip(axes, ["uncap", "cap"]):
        piv = prep(itype, "time_ns")
        xi  = set_xticks(ax, piv)
        ax.plot(xi, ns_to_ms(piv["rhs"]), "o-", color=RHS_COLOR, label="RHS-Scaling")
        ax.plot(xi, ns_to_ms(piv["orl"]), "s--", color=ORL_COLOR, label="Orlin")
        ax.set_yscale("log")
        ax.set_ylabel("Tempo (ms)")
        ax.set_title(TYPE_META[itype])
        ax.legend()
    fig.suptitle("Exp3 — Tempo vs densità", fontweight="bold")
    fig.tight_layout()
    save(fig, "exp3_tempo")

    # ── 3b: arc scans ─────────────────────────────────────────────────────────
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=False)
    for ax, itype in zip(axes, ["uncap", "cap"]):
        piv = prep(itype, "arc_scans")
        xi  = set_xticks(ax, piv)
        ax.plot(xi, piv["rhs"], "o-", color=RHS_COLOR, label="RHS-Scaling")
        ax.plot(xi, piv["orl"], "s--", color=ORL_COLOR, label="Orlin")
        ax.set_yscale("log")
        ax.set_ylabel("Arc scans")
        ax.set_title(TYPE_META[itype])
        ax.legend()
    fig.suptitle("Exp3 — Arc scans vs densità", fontweight="bold")
    fig.tight_layout()
    save(fig, "exp3_scans")

    # ── 3c: ratio augm RHS/Orl ────────────────────────────────────────────────
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=False)
    for ax, itype in zip(axes, ["uncap", "cap"]):
        piv = prep(itype, "augmentations")
        piv = piv.copy()
        piv["ratio"] = piv["rhs"] / piv["orl"].replace(0, np.nan)
        xi = set_xticks(ax, piv)
        ax.plot(xi, piv["ratio"], "o-", color="#555555")
        ref_line(ax, "parità")
        ax.set_ylabel("Ratio augm  RHS / Orlin")
        ax.set_title(TYPE_META[itype])
        ax.legend(fontsize=8)
    fig.suptitle("Exp3 — Ratio augmentations RHS/Orlin vs densità", fontweight="bold")
    fig.tight_layout()
    save(fig, "exp3_ratio_augm")

    # ── 3d: ratio tempo RHS/Orl ───────────────────────────────────────────────
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=False)
    for ax, itype in zip(axes, ["uncap", "cap"]):
        piv = prep(itype, "time_ns")
        piv = piv.copy()
        piv["ratio"] = piv["rhs"] / piv["orl"].replace(0, np.nan)
        xi = set_xticks(ax, piv)
        ax.plot(xi, piv["ratio"], "o-", color="#555555")
        ref_line(ax, "parità")
        ax.set_ylabel("Ratio tempo  RHS / Orlin")
        ax.set_title(TYPE_META[itype])
        ax.legend(fontsize=8)
    fig.suptitle("Exp3 — Ratio tempo RHS/Orlin vs densità", fontweight="bold")
    fig.tight_layout()
    save(fig, "exp3_ratio_tempo")


# ══════════════════════════════════════════════════════════════════════════════
# EXP 4 — Vary U
# ══════════════════════════════════════════════════════════════════════════════

def plot_exp4(df):
    print("\n[Exp4] Vary U")
    df = df.copy()
    df["log2U"] = np.log2(df["U_param"].clip(lower=1))

    for itype in ["uncap", "cap"]:
        sub = df[df["type"] == itype]
        n_label = "n=500, p=10%, d=50" if itype == "uncap" else "n=50, p=10%, d=5"

        piv_ph   = pivot(sub, ["U_param", "log2U"], "scaling_phases").sort_values("log2U")
        piv_t    = pivot(sub, ["U_param", "log2U"], "time_ns").sort_values("log2U")
        piv_augm = pivot(sub, ["U_param", "log2U"], "augmentations").sort_values("log2U")
        piv_d0   = pivot(sub, ["U_param", "log2U"], "delta_init").sort_values("log2U")

        # ── 4a: fasi vs log2(U) — linearità teorica ─────────────────────────
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot(piv_ph["log2U"], piv_ph["rhs"], "o-",
                color=RHS_COLOR, label="RHS-Scaling")
        ax.plot(piv_ph["log2U"], piv_ph["orl"], "s--",
                color=ORL_COLOR, label="Orlin")
        # linea di riferimento log2U + offset
        xs = piv_ph["log2U"].values
        offset = round((piv_ph["rhs"] - piv_ph["log2U"]).mean())
        ax.plot(xs, xs + offset, ":", color="gray", lw=1.2,
                label=f"y = log₂U + {offset:.0f}")
        ax.set_xlabel("log₂(U)")
        ax.set_ylabel("Fasi di scaling")
        ax.set_title(f"Fasi vs log₂U — {itype.upper()} ({n_label})")
        ax.legend()
        fig.tight_layout()
        save(fig, f"exp4_fasi_{itype}")

        # ── 4b: tempo vs U (log-log) ─────────────────────────────────────────
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot(piv_t["U_param"], ns_to_ms(piv_t["rhs"]), "o-",
                color=RHS_COLOR, label="RHS-Scaling")
        ax.plot(piv_t["U_param"], ns_to_ms(piv_t["orl"]), "s--",
                color=ORL_COLOR, label="Orlin")
        ax.set_xscale("log", base=10)
        ax.set_yscale("log")
        ax.set_xlabel("U  (supply massimo)")
        ax.set_ylabel("Tempo (ms)")
        ax.set_title(f"Tempo vs U — {itype.upper()} ({n_label})")
        ax.legend()
        fig.tight_layout()
        save(fig, f"exp4_tempo_{itype}")

        # ── 4b2: augmentations vs U (log-log) ───────────────────────────────
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot(piv_augm["U_param"], piv_augm["rhs"], "o-",
                color=RHS_COLOR, label="RHS-Scaling")
        ax.plot(piv_augm["U_param"], piv_augm["orl"], "s--",
                color=ORL_COLOR, label="Orlin")
        ax.set_xscale("log", base=10)
        ax.set_yscale("log")
        ax.set_xlabel("U  (supply massimo)")
        ax.set_ylabel("Augmentations")
        ax.set_title(f"Augmentations vs U — {itype.upper()} ({n_label})")
        ax.legend()
        fig.tight_layout()
        save(fig, f"exp4_augm_{itype}")

        # ── 4c: Δ₀ vs U (log-log) con riga y=U ──────────────────────────────
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot(piv_d0["U_param"], piv_d0["rhs"], "o-",
                color=RHS_COLOR, label="RHS Δ₀")
        ax.plot(piv_d0["U_param"], piv_d0["orl"], "s--",
                color=ORL_COLOR, label="Orlin Δ₀")
        xs = piv_d0["U_param"].values
        ax.plot(xs, xs, ":", color="gray", lw=1.2, label="Δ₀ = U (ideale)")
        ax.set_xscale("log", base=10)
        ax.set_yscale("log")
        ax.set_xlabel("U_param  (target)")
        ax.set_ylabel("Δ₀  (delta iniziale)")
        ax.set_title(f"Delta iniziale vs U — {itype.upper()} ({n_label})")
        ax.legend()
        fig.tight_layout()
        save(fig, f"exp4_delta0_{itype}")

        # ── 4d: ratio tempo Orl/RHS vs log2(U) ───────────────────────────────
        piv_r = piv_t.copy()
        piv_r["ratio"] = piv_r["orl"] / piv_r["rhs"].replace(0, np.nan)
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot(piv_r["log2U"], piv_r["ratio"], "o-", color="#555555")
        ref_line(ax, "parità")
        ax.set_xlabel("log₂(U)")
        ax.set_ylabel("Ratio tempo  Orlin / RHS")
        ax.set_title(f"Ratio tempo vs log₂U — {itype.upper()} ({n_label})")
        ax.legend()
        fig.tight_layout()
        save(fig, f"exp4_ratio_tempo_{itype}")


# ══════════════════════════════════════════════════════════════════════════════
# EXP 5 — Cap overhead
# ══════════════════════════════════════════════════════════════════════════════

def plot_exp5(df):
    print("\n[Exp5] Cap overhead")

    merge_keys = ["n_param", "p_param"]

    p_vals   = sorted(df["p_param"].unique())
    p_labels = {p: f"p = {p*100:.1f}%" for p in p_vals}

    def get_slowdown(algo):
        sub   = df[df["algorithm"] == algo]
        cap   = (sub[sub["type"] == "cap"]
                 .groupby(merge_keys)["time_ns"].mean().rename("t_cap").reset_index())
        uncap = (sub[sub["type"] == "uncap"]
                 .groupby(merge_keys)["time_ns"].mean().rename("t_uncap").reset_index())
        m = cap.merge(uncap, on=merge_keys)
        m["slowdown"] = m["t_cap"] / m["t_uncap"].replace(0, np.nan)
        return m.sort_values("n_param")

    sd_rhs = get_slowdown("RHS-Scaling")
    sd_orl = get_slowdown("Orlin")

    # ── 5a: slowdown RHS e Orlin — 3 pannelli per p ───────────────────────────
    fig, axes = plt.subplots(1, len(p_vals), figsize=(13, 4.5), sharey=False)
    for ax, p in zip(axes, p_vals):
        rhs_p = sd_rhs[sd_rhs["p_param"] == p].sort_values("n_param").dropna(subset=["slowdown"])
        orl_p = sd_orl[sd_orl["p_param"] == p].sort_values("n_param").dropna(subset=["slowdown"])
        ax.plot(rhs_p["n_param"], rhs_p["slowdown"], "o-", color=RHS_COLOR, label="RHS-Scaling")
        ax.plot(orl_p["n_param"], orl_p["slowdown"], "s--", color=ORL_COLOR, label="Orlin")
        ref_line(ax, "slowdown = 1")
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.xaxis.set_major_formatter(ticker.ScalarFormatter())
        ax.set_xlabel("n  (nodi)")
        if ax is axes[0]:
            ax.set_ylabel("Slowdown  t_cap / t_uncap")
        ax.set_title(p_labels[p])
        ax.legend(fontsize=8)
    fig.suptitle("Exp5 — Slowdown cap/uncap per densità  (RHS vs Orlin)", fontweight="bold")
    fig.tight_layout()
    save(fig, "exp5_slowdown")

    # ── 5b: tempo assoluto — 3 pannelli per p ────────────────────────────────
    fig, axes = plt.subplots(1, len(p_vals), figsize=(13, 4.5), sharey=False)
    for ax, p in zip(axes, p_vals):
        for algo, color, ls_u, ls_c, lbl_u, lbl_c in [
            ("RHS-Scaling", RHS_COLOR, "o-",  "o--", "RHS uncap", "RHS cap"),
            ("Orlin",       ORL_COLOR, "s-",  "s--", "Orl uncap", "Orl cap"),
        ]:
            sub = df[(df["algorithm"] == algo) & (df["p_param"] == p)]
            unc = sub[sub["type"] == "uncap"].groupby("n_param")["time_ns"].mean().reset_index()
            cap = sub[sub["type"] == "cap"  ].groupby("n_param")["time_ns"].mean().reset_index()
            ax.plot(unc["n_param"], ns_to_ms(unc["time_ns"]), ls_u,
                    color=color, label=lbl_u)
            ax.plot(cap["n_param"], ns_to_ms(cap["time_ns"]), ls_c,
                    color=color, alpha=0.55, label=lbl_c)
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.xaxis.set_major_formatter(ticker.ScalarFormatter())
        ax.set_xlabel("n  (nodi)")
        if ax is axes[0]:
            ax.set_ylabel("Tempo (ms)")
        ax.set_title(p_labels[p])
        ax.legend(fontsize=7, ncol=2)
    fig.suptitle("Exp5 — Tempo assoluto cap vs uncap", fontweight="bold")
    fig.tight_layout()
    save(fig, "exp5_tempo_abs")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

EXP_MAP = {
    1: ("exp1_scalability_uncap", plot_exp1),
    2: ("exp2_scalability_cap",   plot_exp2),
    3: ("exp3_density",           plot_exp3),
    4: ("exp4_vary_U",            plot_exp4),
    5: ("exp5_cap_overhead",      plot_exp5),
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--exp", type=int, choices=[1,2,3,4,5],
                        help="Genera solo i grafici di questo esperimento")
    args = parser.parse_args()

    exps = [args.exp] if args.exp else [1, 2, 3, 4, 5]
    print(f"Output: results/figures/")

    for e in exps:
        csv_name, fn = EXP_MAP[e]
        df = load(csv_name)
        if df is not None:
            fn(df)

    print(f"\nDone. Totale PNG in results/figures/")
