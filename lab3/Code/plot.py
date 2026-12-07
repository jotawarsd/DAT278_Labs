"""Time, energy and power rooflines ("A Roofline Model of Energy", Choi et al., 2013).
Reads config_<label>.json; kernels still set to null are skipped. fma_<iters> has intensity iters / 4.
Usage: python3 plot.py [label ...]      e.g.  python3 plot.py 2400    or    python3 plot.py 2400 1500
       One label: one frequency. Two labels: both on the same plots (filled = first, hollow = second).
       Output: the next free plots/rooflines_<labels>_<n>.png"""

import json
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BLACK, GRAY = "#1f1f1f", "#8a8a84"
MEM, COMP, BALANCE = "#6250d6", "#e34948", "#8c564b"    # reference lines: violet, red, brown
COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]   # kernels
MARKERS = ["o", "s", "^", "D", "v", "p"]
STYLES = [dict(ls="-", ref="--", color=BLACK, fill=True),       # first config: solid curve, dashed references, filled points
          dict(ls="--", ref=":", color="#6b6b66", fill=False)]   # second config: dashed curve, dotted references, hollow points


def model(label):
    path = f"config_{label}.json"
    try:
        with open(path) as f:
            cfg = json.load(f)
        values = [cfg["idle_power_w"], cfg["memory_roof"]["bandwidth_gb_s"], cfg["memory_roof"]["power_w"],
                  cfg["compute_roof"]["gflop_s"], cfg["compute_roof"]["power_w"]]
    except json.JSONDecodeError as e:
        sys.exit(f"{path}: invalid JSON at line {e.lineno} ({e.msg}); use null for values not measured yet")
    except (OSError, KeyError, TypeError) as e:
        sys.exit(f"{path}: cannot read {e}")
    if None in values:
        sys.exit(f"{path}: fill in idle_power_w, memory_roof and compute_roof first (still null)")
    pi0, bw, p_bw, peak, p_peak = map(float, values)
    if min(pi0, bw, peak) <= 0 or min(p_bw, p_peak) <= pi0:
        sys.exit(f"{path}: values must be positive and both roof powers above idle_power_w")

    kernels = []
    for name, k in cfg.get("kernels", {}).items():
        if k.get("gflop_s") is None or k.get("power_w") is None:
            continue
        oi = k.get("intensity") or (int(name[4:]) / 4 if re.fullmatch(r"fma_\d+", name) else None)
        if not oi:
            sys.exit(f"{path}: kernels.{name} needs an \"intensity\"")
        kernels.append((name, float(oi), float(k["gflop_s"]), float(k["power_w"])))

    # energy per FLOP and per byte (nJ) = power above idle / rate
    ef, em = (p_peak - pi0) / peak, (p_bw - pi0) / bw
    perf = lambda I: np.minimum(peak, bw * I)                   # GFLOP/s
    energy = lambda I: ef + em / I + pi0 / perf(I)              # nJ per FLOP
    ridge, best = peak / bw, 1 / (ef + pi0 / peak)
    # Effective energy balance (Choi et al., eq. 6), constant power included: the intensity where
    # B(I) = eta * em/ef + (1 - eta) * max(0, ridge - I) equals I; there efficiency = best / 2
    eta = ef * best
    balance = (eta * em / ef + (1 - eta) * ridge) / (2 - eta)
    if balance >= ridge:
        balance = eta * em / ef
    return dict(label=label, peak=peak, bw=bw, pi0=pi0, ridge=ridge, best=best, balance=balance, kernels=kernels,
                perf=perf, eff=lambda I: 1 / energy(I), power=lambda I: energy(I) * perf(I))


# key, title, y label, measured value from (GFLOP/s, W), offset of the ridge label, log y
PANELS = [("perf", "Time roofline", "Performance (GFLOP/s)", lambda g, w: g, (10, 8), True),
          ("eff", "Energy roofline", "Energy efficiency (GFLOP/J)", lambda g, w: g / w, (12, -18), True),
          ("power", "Power roofline", "Average power (W)", lambda g, w: w, (14, 2), False)]
CURVE = {"perf": "Roofline", "eff": "Energy roofline (model)", "power": "Power roofline (model)"}
LEGEND2 = {"perf": "lower right", "eff": "lower right", "power": "upper left"}   # overlay legend positions


def references(ax, key, m, I, tag, ls):
    """Roofs, energy balance and best efficiency, constant power; tag names the config when overlaid."""
    if key == "perf":
        ax.plot(I, m["bw"] * I, ls, color=MEM, lw=1.2, label=f"Memory roof{tag}: {m['bw']:.2f} GB/s")
        ax.plot(I, np.full_like(I, m["peak"]), ls, color=COMP, lw=1.2, label=f"Compute roof{tag}: {m['peak']:.2f} GFLOP/s")
    if key == "eff":
        ax.axvline(m["balance"], ls=ls, color=BALANCE, lw=1.2, label=f"Energy balance{tag}: {m['balance']:.2f} FLOP/B")
        ax.plot(I, np.full_like(I, m["best"]), ls, color=COMP, lw=1.2, label=f"Best efficiency{tag}: {m['best']:.2f} GFLOP/J")
    if key == "power":
        ax.plot(I, np.full_like(I, m["pi0"]), ls, color=GRAY, lw=1.2, label=f"Constant power{tag}: {m['pi0']:.2f} W")


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    labels = sys.argv[1:] or ["2400"]
    if len(labels) > len(STYLES) or not all(re.fullmatch(r"[\w.-]+", l) for l in labels):
        sys.exit("usage: python3 plot.py [label ...]   e.g. 2400, or 2400 1500 (reads config_<label>.json)")
    models = [model(label) for label in labels]
    single = len(models) == 1

    names = list(dict.fromkeys(k[0] for m in models for k in m["kernels"]))   # one colour/marker per kernel name
    ois = [k[1] for m in models for k in m["kernels"]]
    ridges = [m["ridge"] for m in models]
    I = np.geomspace(min([r / 100 for r in ridges] + [x / 2 for x in ois]),
                     max([r * 100 for r in ridges] + [x * 2 for x in ois]), 400)
    ylims = {"perf": (min(m["bw"] for m in models) * I[0] / 2, max(m["peak"] for m in models) * 3),
             "eff": (None, max(m["best"] for m in models) * 3),
             "power": (0, max(float(m["power"](m["ridge"])) for m in models) * (1.25 if single else 1.45))}

    fig, axes = plt.subplots(1, 3, figsize=(20, 5.5))
    for ax, (key, title, ylabel, value, offset, logy) in zip(axes, PANELS):
        points = {}
        for m, style in zip(models, STYLES):
            curve, kind = m[key], "filled" if style["fill"] else "hollow"
            y = float(curve(m["ridge"]))
            references(ax, key, m, I, "" if single else f" ({m['label']})", style["ref"])
            if single:
                ax.plot(I, curve(I), color=BLACK, lw=2.5, label=CURVE[key])
                ax.scatter(m["ridge"], y, color=BLACK, marker="x", s=80, zorder=4)
                ax.annotate(f"({m['ridge']:.2f}, {y:.2f})", (m["ridge"], y), textcoords="offset points", xytext=offset,
                            fontsize=9, color=BLACK, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
            else:    # overlay: the ridge coordinates go in the legend so no label can hide them
                ax.plot(I, curve(I), ls=style["ls"], color=style["color"], lw=2.5,
                        label=f"{m['label']} MHz model ({kind} points)")
                ax.scatter(m["ridge"], y, color=style["color"], marker="x", s=80, zorder=7,
                           label=f"Ridge {m['label']}: ({m['ridge']:.2f}, {y:.2f})")

            for name, oi, g, w in m["kernels"]:
                i, v = names.index(name), value(g, w)
                color, marker = COLORS[i % len(COLORS)], MARKERS[i % len(MARKERS)]
                ax.scatter(oi, v, marker=marker, s=60, zorder=5, label=name if style["fill"] else None,
                           facecolors=color if style["fill"] else "white", edgecolors="white" if style["fill"] else color,
                           linewidths=1.5)
                ax.plot([oi, oi], [v, float(curve(oi))], ":", color=color, lw=1)     # gap to its own model
                points.setdefault(name, []).append((oi, v, color))

        for pts in points.values():               # the same kernel at both frequencies
            if len(pts) == 2:
                (x0, y0, color), (x1, y1, _) = pts
                ax.plot([x0, x1], [y0, y1], ":", color=color, lw=1)

        ax.set_xscale("log")
        ax.set_yscale("log" if logy else "linear")
        ax.set_ylim(*ylims[key])
        ax.set(title=title, xlabel="Operational Intensity (FLOP/B)", ylabel=ylabel)
        ax.grid(True, which="both", color="#e1e0d9", lw=0.5)
        ax.set_axisbelow(True)
        handles, texts = ax.get_legend_handles_labels()    # models and ridges first, then the kernels
        order = sorted(range(len(texts)), key=lambda j: texts[j] in names)
        gain = {n: f"{n} ({100 * (p[1][1] / p[0][1] - 1):+.0f}%)" for n, p in points.items() if len(p) == 2}
        ax.legend([handles[j] for j in order], [gain.get(texts[j], texts[j]) for j in order],
                  loc="lower right" if single else LEGEND2[key], fontsize=8)

    os.makedirs("plots", exist_ok=True)
    base, n = "plots/rooflines_" + "_vs_".join(labels), 1
    while os.path.exists(f"{base}_{n}.png"):
        n += 1
    out = f"{base}_{n}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    print(f"Plot saved to {out}")


if __name__ == "__main__":
    main()
