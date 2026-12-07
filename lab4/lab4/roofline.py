"""Time, energy and power rooflines of the Lab 4 variants (same model as Lab 3's plot.py).
Roofs: config.json (measured by ./run.sh calibrate at 2400 MHz; Lab 1 scalar compute ceilings).
Points: the valid 2400 MHz rows of data/results.csv (the last run of each variant).
Usage: python3 roofline.py [variant ...]     e.g.  python3 roofline.py          (all measured variants)
                                                  python3 roofline.py P1 C1    (only these)
Output: the next free plots/rooflines_<n>.png, and a table in the terminal."""

import csv
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BLACK, GRAY = "#1f1f1f", "#8a8a84"
MEM, COMP, BALANCE, CEIL = "#6250d6", "#e34948", "#8c564b", "#b0aea5"
P_COLORS = ["#2a78d6", "#5fa8ef", "#1b4f91", "#8cc3f5"]                 # stage 1: blues, circles
C_COLORS = ["#eb6834", "#eda100", "#1baf7a", "#e87ba4", "#008300"]      # stage 2: squares
FREQ = "2400"


def load_config():
    try:
        with open("config.json") as f:
            cfg = json.load(f)
        r = cfg["lab3_2400"]
        roofs = [r["idle_power_w"], r["memory_roof"]["bandwidth_gb_s"], r["memory_roof"]["power_w"],
                 r["compute_roof"]["gflop_s"], r["compute_roof"]["power_w"]]
        oi = cfg["intensity"]
    except json.JSONDecodeError as e:
        sys.exit(f"config.json: invalid JSON at line {e.lineno} ({e.msg}); use null for values not filled in yet")
    except (OSError, KeyError, TypeError) as e:
        sys.exit(f"config.json: cannot read {e}")
    if None in roofs:
        sys.exit("config.json: the roofs are not measured yet: run ./run.sh calibrate first")
    if oi.get("preproc") is None or oi.get("conv") is None:
        sys.exit("config.json: fill in the operational intensity of both stages (your pre-lab answer)")
    pi0, bw, p_bw, peak, p_peak = map(float, roofs)
    if min(pi0, bw, peak) <= 0 or min(p_bw, p_peak) <= pi0:
        sys.exit("config.json: values must be positive and both roof powers above idle_power_w")
    ceilings = {k: v for k, v in cfg.get("lab1_ceilings", {}).items() if v}
    return pi0, bw, p_bw, peak, p_peak, ceilings, {"preproc": float(oi["preproc"]), "conv": float(oi["conv"])}


def model(pi0, bw, p_bw, peak, p_peak):
    """Lab 3 model: energy per FLOP and per byte (nJ) = power above idle / rate."""
    ef, em = (p_peak - pi0) / peak, (p_bw - pi0) / bw
    perf = lambda I: np.minimum(peak, bw * I)
    energy = lambda I: ef + em / I + pi0 / perf(I)
    ridge, best = peak / bw, 1 / (ef + pi0 / peak)
    eta = ef * best
    balance = (eta * em / ef + (1 - eta) * ridge) / (2 - eta)
    if balance >= ridge:
        balance = eta * em / ef
    return dict(peak=peak, bw=bw, pi0=pi0, ridge=ridge, best=best, balance=balance,
                perf=perf, eff=lambda I: 1 / energy(I), power=lambda I: energy(I) * perf(I))


def load_results(wanted):
    """Last valid row at 2400 MHz of each variant: {variant: row}."""
    rows = {}
    try:
        with open("data/results.csv") as f:
            for r in csv.DictReader(f):
                if r["freq_mhz"] == FREQ and r["valid"] == "1":
                    rows[r["variant"]] = r
    except OSError:
        sys.exit("data/results.csv not found: measure some variants first (./run.sh preproc 1, ...)")
    if wanted:
        missing = [v for v in wanted if v not in rows]
        if missing:
            sys.exit(f"no valid 2400 MHz measurement of {', '.join(missing)} yet")
        rows = {v: rows[v] for v in wanted}
    if not rows:
        sys.exit("no valid 2400 MHz measurement yet")
    return dict(sorted(rows.items(), key=lambda kv: (kv[0][0] != "P", kv[0])))


PANELS = [("perf", "Time roofline", "Performance (GFLOP/s)", lambda g, w: g, True),
          ("eff", "Energy roofline", "Energy efficiency (GFLOP/J)", lambda g, w: g / w, True),
          ("power", "Power roofline", "Average power (W)", lambda g, w: w, False)]
CURVE = {"perf": "Roofline (Lab 3)", "eff": "Energy roofline (Lab 3 model)", "power": "Power roofline (Lab 3 model)"}


def label_points(ax, items, gap=13, dx=9):
    """Write the variant name next to each point. Points of one stage share the same OI, so a label
    that would overlap one already placed goes to the other side, or further down with a leader line."""
    px_to_pt = 72.0 / ax.figure.dpi
    pts = sorted(((ax.transData.transform((x, y)), (x, y), v, c) for v, x, y, c in items), key=lambda p: -p[0][1])
    placed = []                                 # (side, x, y) of the labels already drawn, in pixels

    def free(side, x, y):
        return all(s != side or abs(xp - x) > 40 or abs(yp - y) >= gap for s, xp, yp in placed)

    for (x, y), xy, v, color in pts:
        for side in (1, -1):
            if free(side, x, y):
                y_lab = y
                break
        else:
            side, y_lab = 1, y
            while not free(1, x, y_lab):
                y_lab -= gap
        placed.append((side, x, y_lab))
        moved = abs(y_lab - y) > 1
        ax.annotate(v, xy, textcoords="offset points",
                    xytext=(side * (dx + (14 if moved else 0)), (y_lab - y) * px_to_pt), va="center",
                    ha="left" if side > 0 else "right", fontsize=8, fontweight="bold", color=color, zorder=6,
                    arrowprops=dict(arrowstyle="-", color=color, lw=0.7, shrinkA=0, shrinkB=4) if moved else None)


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    wanted = [a.upper() for a in sys.argv[1:]]
    pi0, bw, p_bw, peak, p_peak, ceilings, oi = load_config()
    m = model(pi0, bw, p_bw, peak, p_peak)
    rows = load_results(wanted)

    pts = []                                    # (variant, OI, GFLOP/s, W, colour, marker)
    for v, r in rows.items():
        stage = r["stage"]
        colors = P_COLORS if stage == "preproc" else C_COLORS
        pts.append((v, oi[stage], float(r["gflops"]), float(r["power_w"]),
                    colors[(int(v[1:]) - 1) % len(colors)], "o" if stage == "preproc" else "s"))

    ois = [p[1] for p in pts] + [m["ridge"]]
    I = np.geomspace(min(ois) / 10, max(ois) * 10, 400)
    ylims = {"perf": (min(p[2] for p in pts + [("", 0, m["bw"] * I[0], 0, "", "")]) / 2, m["peak"] * 3),
             "eff": (min(p[2] / p[3] for p in pts) / 2, m["best"] * 3),
             "power": (0, max([float(m["power"](m["ridge"]))] + [p[3] for p in pts]) * 1.3)}

    fig, axes = plt.subplots(1, 3, figsize=(20, 5.5))
    for ax, (key, title, ylabel, value, logy) in zip(axes, PANELS):
        curve = m[key]
        if key == "perf":
            ax.plot(I, m["bw"] * I, "--", color=MEM, lw=1.2, label=f"Memory roof: {m['bw']:.2f} GB/s")
            ax.plot(I, np.full_like(I, m["peak"]), "--", color=COMP, lw=1.2, label=f"Compute roof: {m['peak']:.2f} GFLOP/s")
            for name, g in ceilings.items():
                text = name.replace("_gflop_s", "").replace("_", " ")
                ax.plot(I, np.minimum(m["bw"] * I, g), "-.", color=CEIL, lw=1.2)
                ax.annotate(f"{text} (Lab 1): {g:.1f}", (I[-1], g), textcoords="offset points", xytext=(-4, 3),
                            ha="right", fontsize=8, color=GRAY)
        if key == "eff":
            ax.axvline(m["balance"], ls="--", color=BALANCE, lw=1.2, label=f"Energy balance: {m['balance']:.2f} FLOP/B")
            ax.plot(I, np.full_like(I, m["best"]), "--", color=COMP, lw=1.2, label=f"Best efficiency: {m['best']:.2f} GFLOP/J")
        if key == "power":
            ax.plot(I, np.full_like(I, m["pi0"]), "--", color=GRAY, lw=1.2, label=f"Constant power: {m['pi0']:.2f} W")
        ax.plot(I, curve(I), color=BLACK, lw=2.5, label=CURVE[key])
        ax.scatter(m["ridge"], float(curve(m["ridge"])), color=BLACK, marker="x", s=80, zorder=4)

        for v, x, g, w, color, marker in pts:
            y = value(g, w)
            ax.scatter(x, y, marker=marker, s=70, zorder=5, facecolors=color, edgecolors="white", linewidths=1.5,
                       label=f"{v}: {y:.3g}")
            ax.plot([x, x], [y, float(curve(x))], ":", color=color, lw=1)

        ax.set_xscale("log")
        ax.set_yscale("log" if logy else "linear")
        ax.set_ylim(*ylims[key])
        ax.set_xlim(I[0] / 1.5, I[-1] * 1.5)
        label_points(ax, [(v, x, value(g, w), color) for v, x, g, w, color, _ in pts])
        ax.set(title=f"{title} ({FREQ} MHz)", xlabel="Operational Intensity (FLOP/B)", ylabel=ylabel)
        ax.grid(True, which="both", color="#e1e0d9", lw=0.5)
        ax.set_axisbelow(True)
        ax.legend(loc="upper left" if key == "power" else "lower right", fontsize=8)

    os.makedirs("plots", exist_ok=True)
    n = 1
    while os.path.exists(f"plots/rooflines_{n}.png"):
        n += 1
    out = f"plots/rooflines_{n}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=150)

    head = f"{'Variant':<8}{'OI':>7}{'Latency':>10}{'GFLOP/s':>9}{'% roof':>8}{'Power':>7}{'Energy':>9}{'GFLOP/J':>9}{'% best':>8}{'Const.':>8}"
    unit = f"{'':<8}{'FLOP/B':>7}{'ms':>10}{'':>9}{'':>8}{'W':>7}{'mJ':>9}{'':>9}{'eff.':>8}{'share':>8}"
    print(f"\n{head}\n{unit}\n" + "-" * len(head))
    for v, x, g, w, _, _ in pts:
        r = rows[v]
        print(f"{v:<8}{x:>7.3g}{float(r['latency_ms']):>10.2f}{g:>9.2f}{100 * g / float(m['perf'](x)):>7.0f}%"
              f"{w:>7.2f}{float(r['energy_mj']):>9.1f}{g / w:>9.3f}{100 * g / w / float(m['eff'](x)):>7.0f}%"
              f"{100 * m['pi0'] / w:>7.0f}%")
    print(f"\n% roof: performance / time roof at its OI.   % best eff.: GFLOP/J / energy roof at its OI.\n"
          f"Const. share: part of the energy spent on the constant power ({m['pi0']:.2f} W).\n"
          f"Plot saved to {out}")


if __name__ == "__main__":
    main()
