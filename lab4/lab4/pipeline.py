"""Tasks 4-5: combine the two stages into one frame and choose a configuration for each camera mode.
Candidates: the variants of the last sweep (data/sweep.txt, written by ./run.sh sweep Px Cy), last valid row of
each (variant, frequency) in data/results.csv. Each stage-1 variant is paired with each stage-2 variant,
and every frequency of one stage with every frequency of the other (the stages run one after the other).
Figure: all frequency pairs and the Pareto front of each variant pair. Table: the Pareto front, from fast
to slow; the reference (both stages at the highest frequency) is its first row.

  latency per frame   = latency of stage 1 + latency of stage 2         (must be <= the frame period)
  energy per frame    = energy of stage 1 + energy of stage 2
                        + idle power x (frame period - latency)          (the camera waits for the next frame)
  average power       = energy per frame / frame period
  battery life        = battery energy / average power

Idle power while waiting: idle power at 1500 MHz (config.json, lab3_1500, from ./run.sh calibrate).
Usage: python3 pipeline.py        Output: tables in the terminal and the next free plots/pipeline_<n>.png"""

import csv
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODES = [("Patrol", 1000 / 30), ("Event", 14.0)]   # camera modes: deadline = frame period (ms)
BATTERY_WH = 50                                 # 10 000 mAh at 5 V (Lab 2)
COLORS = ["#1f77b4", "#d95f02", "#7570b3", "#e7298a"]  # one clearly different colour per variant pair


def load():
    try:
        with open("config.json") as f:
            idle = json.load(f)["lab3_1500"]["idle_power_w"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as e:
        sys.exit(f"config.json: cannot read lab3_1500.idle_power_w ({e})")
    if idle is None:
        sys.exit("config.json: the idle power is not measured yet: run ./run.sh calibrate first")
    rows = {}
    try:
        with open("data/results.csv") as f:
            for r in csv.DictReader(f):
                if r["valid"] == "1":           # the last valid run of each (variant, frequency)
                    rows[(r["variant"], int(r["freq_mhz"]))] = (float(r["latency_ms"]), float(r["energy_mj"]))
    except OSError:
        sys.exit("data/results.csv not found: measure the variants first")
    return float(idle), rows


def frame(p, c, rows, idle, period):
    (t1, e1), (t2, e2) = rows[p], rows[c]
    t = t1 + t2
    e = e1 + e2 + idle * max(0.0, period - t)  # W x ms = mJ
    return dict(p=p, c=c, t=t, active=e1 + e2, e=e, ok=t <= period, power=e / period)


def name(f):
    return f"{f['p'][0]}@{f['p'][1]} + {f['c'][0]}@{f['c'][1]}"


def place_labels(ax, fs, color, gap=14, width=75):
    """Label points "P MHz/C MHz". Labels go right of the point; one that would overlap a label
    already placed is moved to the left, or else pushed down, and joined to its point by an arrow."""
    px_to_pt = 72.0 / ax.figure.dpi
    pts = sorted(((ax.transData.transform((f["t"], f["e"])), f) for f in fs), key=lambda p: -p[0][1])
    placed = []                         # (side, x, y) of the labels already drawn, in pixels

    def clash(side, x, y):
        return any(s == side and abs(xp - x) < width and abs(yp - y) < gap for s, xp, yp in placed)

    for (x, y), f in pts:
        side, y_lab = 1, y
        if clash(1, x, y):
            side = -1
            while clash(-1, x, y_lab):
                y_lab -= gap
        placed.append((side, x, y_lab))
        moved = side < 0
        ax.annotate(f"{f['p'][1]}/{f['c'][1]}", (f["t"], f["e"]), textcoords="offset points",
                    xytext=(side * (22 if moved else 6), (y_lab - y) * px_to_pt), va="center",
                    ha="left" if side > 0 else "right", fontsize=7.5, color=color,
                    arrowprops=dict(arrowstyle="->", color=color, lw=0.8, shrinkA=1, shrinkB=2) if moved else None)


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    idle, rows = load()
    # Candidates = the variants measured at several frequencies (the sweep)
    freqs = {}
    for v, mhz in rows:
        freqs.setdefault(v, []).append(mhz)
    swept = {v: sorted(fs, reverse=True) for v, fs in freqs.items() if len(fs) > 1}
    try:                                # only the variants of the last sweep (run.sh writes them)
        with open("data/sweep.txt") as f:
            last = f.read().split()
        swept = {v: fs for v, fs in swept.items() if v in last}
    except OSError:
        pass
    p_vars = sorted(v for v in swept if v.startswith("P"))
    c_vars = sorted(v for v in swept if v.startswith("C"))
    if not p_vars or not c_vars:
        sys.exit("sweep one variant of each stage first (./run.sh sweep Px Cy)")
    pairs = [(p, c) for p in p_vars for c in c_vars]
    color = {pc: COLORS[i % len(COLORS)] for i, pc in enumerate(pairs)}

    fig, axes = plt.subplots(1, len(MODES), figsize=(7.5 * len(MODES), 6.5))
    for ax, (mode, period) in zip(axes, MODES):
        fps = 1000.0 / period
        frames = {pc: [frame((pc[0], fp), (pc[1], fc), rows, idle, period)
                       for fp in swept[pc[0]] for fc in swept[pc[1]]] for pc in pairs}
        everything = [f for fs in frames.values() for f in fs]
        # reference ("race to halt"): both stages at their highest frequency, the fastest variant pair
        ref = min((fs[0] for fs in frames.values()), key=lambda f: f["t"])

        # Table: the Pareto front of each variant pair, from fast to slow
        print(f"\n=== {mode} mode: deadline {period:.1f} ms per frame ({fps:.0f} frames/s) ===")
        print(f"{'Configuration (variant@MHz)':<28}{'Latency':>9}{'Active':>9}{'Idle':>8}{'Frame':>8}{'Avg P':>7}{'Battery':>9}")
        print(f"{'':<28}{'ms':>9}{'mJ':>9}{'mJ':>8}{'mJ':>8}{'W':>7}{'h':>9}")

        def line(f, tag=""):
            tags = [t for t in (tag, "" if f["ok"] else "MISSES THE DEADLINE") if t]
            p_h = f"{f['power']:>7.2f}{BATTERY_WH / f['power']:>9.1f}" if f["ok"] else f"{'-':>7}{'-':>9}"
            print(f"{name(f):<28}{f['t']:>9.2f}{f['active']:>9.1f}{f['e'] - f['active']:>8.1f}{f['e']:>8.1f}"
                  + p_h + ("  <- " + ", ".join(tags) if tags else ""))

        fronts, labels = {}, {}
        for pc in pairs:
            front, e_min = [], float("inf") # Pareto front: no other pair is both faster and cheaper
            for f in sorted(frames[pc], key=lambda f: (f["t"], f["e"])):
                if f["e"] < e_min:
                    front.append(f)
                    e_min = f["e"]
            fronts[pc] = front
            for f in front:
                line(f, "reference (race to halt)" if f is ref else "")
            print()
            p_min = min(swept[pc[0]])       # labels: stage 1 at its lowest frequency, and the reference
            labels[pc] = [f for f in front if f["p"][1] == p_min or f is ref]
        if not any(f["ok"] for f in everything):
            print("No configuration meets the deadline.")

        # Figure: all frequency pairs as dots, the Pareto front of each variant pair as a line
        for pc in pairs:
            for ok_ in (True, False):
                fs = [f for f in frames[pc] if f["ok"] == ok_]
                ax.scatter([f["t"] for f in fs], [f["e"] for f in fs], s=16, color=color[pc],
                           alpha=0.55 if ok_ else 0.3, edgecolors="none")
            fr = fronts[pc]
            ax.plot([f["t"] for f in fr], [f["e"] for f in fr], "o-", color=color[pc], lw=1.4, ms=3.5,
                    label=f"{pc[0]} + {pc[1]}: Pareto front (labels: {pc[0]} MHz / {pc[1]} MHz)")
        ax.scatter([], [], s=16, color="#8a8a84", alpha=0.7, label="all frequency pairs")
        ax.axvline(period, color="#e34948", ls="--", lw=1.2, label=f"deadline {period:.1f} ms")
        ts = [f["t"] for f in everything] + [period]
        ax.set_xlim(min(ts) * 0.9, max(ts) * 1.05)
        ax.axvspan(period, ax.get_xlim()[1] * 2, color="#e34948", alpha=0.06)
        ax.scatter(ref["t"], ref["e"], s=80, facecolors="none", edgecolors="#1f1f1f", lw=1.3, zorder=5,
                   label=f"reference (race to halt): {name(ref)}")
        ax.set(title=f"{mode} mode (deadline {period:.1f} ms)", xlabel="Latency per frame (ms)",
               ylabel="Energy per frame (mJ)")
        ax.grid(True, color="#e1e0d9", lw=0.5)
        ax.set_axisbelow(True)
        ax.autoscale_view()
        ax.set_ylim(ax.get_ylim())      # fix the limits so the labels can be placed in screen space
        for pc in pairs:
            place_labels(ax, labels[pc], color[pc])
        ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False)

    print(f"\nIdle power while waiting for the next frame: {idle:.2f} W (1500 MHz). "
          f"Battery: {BATTERY_WH} Wh.")
    os.makedirs("plots", exist_ok=True)
    n = 1
    while os.path.exists(f"plots/pipeline_{n}.png"):
        n += 1
    fig.tight_layout()
    fig.savefig(f"plots/pipeline_{n}.png", dpi=150, bbox_inches="tight")
    print(f"Plot saved to plots/pipeline_{n}.png")


if __name__ == "__main__":
    main()
