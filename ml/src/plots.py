"""Єдиний стиль графіків (підписи осей, одиниці, українська мова)."""
import os
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "screens")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "Segoe UI", "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": 0.25, "figure.dpi": 100, "axes.titlesize": 12, "axes.titleweight": "bold"})
C = {"base": "#8a8f98", "lr": "#d98a00", "rf": "#1d8a4f", "mlp": "#3556d8", "bad": "#c23a3a", "good": "#1d8a4f"}


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
