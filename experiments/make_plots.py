"""Make the two README charts from the saved experiment results."""
import json
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SURFACE = "#ffffff"
INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
BASE = "#c2c2c2"
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "DejaVu Sans", "Arial"],
    "axes.edgecolor": BASE, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2,
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
})


def style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(BASE)
    ax.spines["bottom"].set_color(BASE)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def attack_chart(results, out):
    attacks = [("probe", "Direct probe"), ("differencing", "Differencing"),
               ("averaging", "Averaging 200 repeats")]
    series = [("exact", "Exact answers", ORANGE),
              ("suppress", "Exact, hide counts < 5", AQUA),
              ("naive", "Naive noise", YELLOW),
              ("veil", "Veil (total ε = 1)", BLUE)]
    fig, ax = plt.subplots(figsize=(9.5, 5.2), dpi=160)
    width, gap = 0.19, 0.012
    for gi, (key, _) in enumerate(attacks):
        for si, (mech, _, color) in enumerate(series):
            x = gi + (si - 1.5) * (width + gap)
            v = 100 * results[key][mech]
            ax.bar(x, v, width, color=color, edgecolor=SURFACE, linewidth=1.5, zorder=3)
            ax.text(x, v + 1.6, "%.0f%%" % v, ha="center", va="bottom",
                    fontsize=9, color=INK, zorder=4)
    bound = 100 * math.e / (1 + math.e)
    ax.axhline(50, color=INK2, linewidth=1, linestyle=(0, (4, 3)), zorder=2)
    ax.text(2.55, 50, "coin flip\n(50%)", ha="left", va="center", fontsize=9, color=INK2)
    ax.axhline(bound, color=BLUE, linewidth=1, linestyle=(0, (1, 2)), zorder=2)
    ax.text(2.55, bound, "Veil's proven\nlimit (%.0f%%)" % bound,
            ha="left", va="center", fontsize=9, color=BLUE)
    ax.set_xlim(-0.55, 3.0)
    ax.set_xticks(range(len(attacks)))
    ax.set_xticklabels([label for _, label in attacks], fontsize=11, color=INK)
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax.set_ylabel("Attacker accuracy at guessing if the target is in the data", fontsize=10)
    style(ax)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in series]
    ax.legend(handles, [name for _, name, _ in series], ncol=4, loc="upper center",
              bbox_to_anchor=(0.5, -0.09), frameon=False, fontsize=10, labelcolor=INK)
    fig.suptitle("Veil keeps attackers near a coin flip; the other defences break",
                 x=0.06, y=0.985, ha="left", fontsize=14, color=INK, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)


def ml_chart(ml, out):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.9), dpi=160, sharey=True)
    maj, nonpriv = 100 * ml["majority"], 100 * ml["non_private"]

    eps = sorted(float(k) for k in ml["epsilon_sweep"])
    priv = [100 * ml["epsilon_sweep"][("%g" % e)]["mean"] for e in eps]
    a1.axhline(nonpriv, color=INK2, linewidth=1.5)
    a1.axhline(maj, color=INK2, linewidth=1.5, linestyle=(0, (4, 3)))
    a1.plot(eps, priv, color=BLUE, linewidth=2, marker="o", markersize=7,
            markeredgecolor=SURFACE, markeredgewidth=2, zorder=3)
    a1.set_xscale("log")
    a1.set_xticks(eps)
    a1.set_xticklabels(["%g" % e for e in eps])
    a1.minorticks_off()
    a1.text(eps[-1], nonpriv + 0.35, "no privacy: %.1f%%" % nonpriv, ha="right", va="bottom",
            fontsize=9, color=INK2)
    a1.text(eps[-1], maj - 0.35, "always guess most common: %.1f%%" % maj, ha="right",
            va="top", fontsize=9, color=INK2)
    a1.text(eps[0], priv[0] - 0.9, "%.1f%%" % priv[0], ha="left", va="top", fontsize=9, color=BLUE)
    a1.set_xlabel("privacy budget ε  (left = more private)", fontsize=10)
    a1.set_ylabel("accuracy of the private model", fontsize=10)
    a1.set_title("Full dataset (176k rows): privacy is almost free",
                 loc="left", fontsize=11, color=INK)

    sizes = sorted(int(k) for k in ml["size_sweep"])
    sp = [100 * ml["size_sweep"][str(s)]["private"]["mean"] for s in sizes]
    sn = [100 * ml["size_sweep"][str(s)]["non_private"] for s in sizes]
    sm = [100 * ml["size_sweep"][str(s)]["majority"] for s in sizes]
    a2.plot(sizes, sn, color=INK2, linewidth=1.5)
    a2.plot(sizes, sm, color=INK2, linewidth=1.5, linestyle=(0, (4, 3)))
    a2.plot(sizes, sp, color=BLUE, linewidth=2, marker="o", markersize=7,
            markeredgecolor=SURFACE, markeredgewidth=2, zorder=3)
    a2.set_xscale("log")
    a2.set_xticks(sizes)
    a2.set_xticklabels(["{:,}".format(n) for n in sizes])
    a2.minorticks_off()
    a2.text(sizes[-1], sn[-1] + 0.35, "no privacy", ha="right", va="bottom", fontsize=9, color=INK2)
    a2.text(sizes[-1], sm[-1] - 0.35, "always guess", ha="right", va="top", fontsize=9, color=INK2)
    a2.text(sizes[0], sp[0] - 0.9, "%.1f%%" % sp[0], ha="left", va="top", fontsize=9, color=BLUE)
    a2.text(sizes[-1], sp[-1] - 1.0, "Veil, ε = %g" % ml["size_epsilon"], ha="right",
            va="top", fontsize=9, color=BLUE)
    a2.set_xlabel("rows in the dataset  (left = less data)", fontsize=10)
    a2.set_title("Same privacy (ε = %g): small data pays the price" % ml["size_epsilon"],
                 loc="left", fontsize=11, color=INK)

    for ax in (a1, a2):
        style(ax)
    a1.set_ylim(49, 70)
    a1.set_yticks([50, 55, 60, 65, 70])
    a1.set_yticklabels(["50%", "55%", "60%", "65%", "70%"])
    fig.suptitle("Private Naive Bayes, trained only through Veil's noisy counts",
                 x=0.04, y=0.985, ha="left", fontsize=14, color=INK, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(out, facecolor=SURFACE)
    plt.close(fig)


def main():
    os.makedirs("docs", exist_ok=True)
    with open("attacks/results.json") as f:
        attack_chart(json.load(f), "docs/attacks.png")
    with open("experiments/ml_results.json") as f:
        ml_chart(json.load(f), "docs/ml_tradeoff.png")
    print("Saved docs/attacks.png and docs/ml_tradeoff.png")


if __name__ == "__main__":
    main()
