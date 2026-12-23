"""Plot training and validation loss of a run.

Usage:
    python plot_losses.py science-v01             # saves runs/science-v01/losses.png
    python plot_losses.py science-v01 smoke_r08   # several runs in one plot
"""
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt

fig, ax = plt.subplots(figsize=(8, 5))
for name in sys.argv[1:]:
    log = json.loads(Path(f"runs/{name}/info.json").read_text())["log"]
    train = [(r["step"], r["loss"]) for r in log if "loss" in r]
    valid = [(r["step"], r["eval_loss"]) for r in log if "eval_loss" in r]
    line, = ax.plot(*zip(*train), label=f"{name} train")
    ax.plot(*zip(*valid), "o--", color=line.get_color(), label=f"{name} valid")
    print(f"{name}: last train loss {train[-1][1]:.3f}, last valid loss {valid[-1][1]:.3f}")

ax.set_xlabel("step")
ax.set_ylabel("loss")
ax.legend()
ax.grid(alpha=0.3)
out = Path(f"runs/{sys.argv[1]}/losses.png") if len(sys.argv) == 2 else Path("runs/losses.png")
fig.savefig(out, dpi=120, bbox_inches="tight")
print(f"saved {out}")
