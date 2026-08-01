"""Pareto-front extraction and plotting over the logged run history.

Works directly off the flattened DataFrame from database.fetch_all_runs_df,
so it reflects everything you've actually measured -- independent of
whatever the live Ax model currently believes.
"""

from __future__ import annotations

import pandas as pd

from etch_optimizer.config import load_objectives_config

METRIC_PREFIX = "meas_"


def _objective_columns(df: pd.DataFrame) -> dict[str, str]:
    obj_cfg = load_objectives_config()
    cols = {}
    for name in obj_cfg:
        col = f"{METRIC_PREFIX}{name}"
        if col in df.columns:
            cols[name] = col
    return cols


def is_pareto_efficient(df: pd.DataFrame) -> pd.Series:
    """Return a boolean mask of non-dominated rows, using the direction
    (minimize/maximize) declared in configs/objectives.yaml. Rows with
    missing values on any objective are excluded from consideration."""
    obj_cfg = load_objectives_config()
    cols = _objective_columns(df)
    if not cols:
        return pd.Series(False, index=df.index)

    sub = df.dropna(subset=list(cols.values()))
    if sub.empty:
        return pd.Series(False, index=df.index)

    # convert everything to a "higher is better" matrix
    mat = sub[list(cols.values())].to_numpy(dtype=float).copy()
    for i, name in enumerate(cols.keys()):
        if obj_cfg[name]["direction"] == "minimize":
            mat[:, i] = -mat[:, i]

    n = mat.shape[0]
    efficient = [True] * n
    for i in range(n):
        if not efficient[i]:
            continue
        for j in range(n):
            if i == j or not efficient[j]:
                continue
            # j dominates i if j >= i on all objectives and > on at least one
            if all(mat[j] >= mat[i]) and any(mat[j] > mat[i]):
                efficient[i] = False
                break

    mask = pd.Series(False, index=df.index)
    mask.loc[sub.index[efficient]] = True
    return mask


def pareto_front(df: pd.DataFrame) -> pd.DataFrame:
    mask = is_pareto_efficient(df)
    return df.loc[mask]


def plot_pareto_2d(df: pd.DataFrame, metric_x: str, metric_y: str, out_path: str, color_by: str = "ctx_material"):
    """Scatter plot of two measured objectives, Pareto-efficient points
    highlighted, colored by a context variable (default: material)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    col_x = f"{METRIC_PREFIX}{metric_x}" if f"{METRIC_PREFIX}{metric_x}" in df.columns else metric_x
    col_y = f"{METRIC_PREFIX}{metric_y}" if f"{METRIC_PREFIX}{metric_y}" in df.columns else metric_y

    mask = is_pareto_efficient(df)

    fig, ax = plt.subplots(figsize=(7, 5))
    for group, sub in df.groupby(color_by):
        ax.scatter(sub[col_x], sub[col_y], label=str(group), alpha=0.6)

    pf = df.loc[mask].sort_values(col_x)
    ax.plot(pf[col_x], pf[col_y], "k--", linewidth=1, label="Pareto front")
    ax.scatter(pf[col_x], pf[col_y], facecolors="none", edgecolors="black", s=120, linewidths=1.5)

    ax.set_xlabel(metric_x)
    ax.set_ylabel(metric_y)
    ax.set_title(f"{metric_y} vs {metric_x} (Pareto front outlined)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path
