"""before-after.png from runs.json: the time from a key or click to the screen, before and after, at three stretch sizes.

  python chart.py
"""
import json, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, "runs.json")))["stretches"]
OPS = [("step next (arrow key)", "Step to the next frame"), ("click a frame far along", "Click a frame"), ("shift-click a run of 1,000", "Shift-click 1,000 frames"),
       ("remove one frame (Delete)", "Remove a frame"), ("undo", "Undo"), ("leave a target out (chip)", "Leave a target out"),
       ("other camera tab", "Other camera's tab"), ("pick 200 then Keep only (K)", "Keep only 200"), ("undo Keep only", "Undo Keep only")]
BEFORE, AFTER, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "Helvetica Neue", "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK})
fig, axes = plt.subplots(1, 3, figsize=(15, 6.2), sharex=True, sharey=True)
top = max(R[s]["operations"][k]["before"]["to_screen_ms"] for s in R for k, _ in OPS)
for ax, s in zip(axes, ("2567", "18581", "24830")):
    ops = R[s]["operations"]
    for i, (k, label) in enumerate(OPS):
        b, a = ops[k]["before"]["to_screen_ms"], ops[k]["after"]["to_screen_ms"]
        y = len(OPS) - 1 - i
        ax.barh(y + 0.19, b, height=0.34, color=BEFORE, label="Before" if i == 0 else None)
        ax.barh(y - 0.19, a, height=0.34, color=AFTER, label="After" if i == 0 else None)
        ax.text(b + top * 0.015, y + 0.19, f"{b:.0f}", va="center", ha="left", fontsize=9.5, color=INK)
        ax.text(a + top * 0.015, y - 0.19, f"{a:.0f}", va="center", ha="left", fontsize=9.5, color=INK)
    ax.set_title(f"{int(s):,} frames", loc="left", fontsize=13, fontweight="bold", pad=10)
    ax.set_yticks(range(len(OPS))); ax.set_yticklabels([l for _, l in reversed(OPS)])
    ax.set_xlim(0, top * 1.12); ax.set_xlabel("milliseconds from the key or click to the screen")
    ax.xaxis.grid(True, color=GRID, linewidth=1); ax.set_axisbelow(True)
    ax.axvline(33, color=MUTED, linewidth=1, linestyle=(0, (2, 3)))
    for side in ("top", "right", "left"): ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID); ax.tick_params(length=0)
axes[0].text(33, len(OPS) - 0.42, " 33 ms: the least this test can measure", fontsize=9, color=MUTED, va="bottom", ha="left")
axes[0].legend(loc="lower right", frameon=False, fontsize=11)
fig.suptitle("Movie Editor: one edit, from the key or click to the screen", x=0.012, y=0.985, ha="left", fontsize=15, fontweight="bold")
fig.tight_layout(rect=(0, 0, 1, 0.955))
fig.savefig(os.path.join(HERE, "before-after.png"), dpi=160, facecolor="white")
