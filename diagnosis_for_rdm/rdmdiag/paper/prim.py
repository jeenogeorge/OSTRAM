"""Patient Rule Induction Method (PRIM) for scenario discovery.

A small, dependency-free version of the algorithm of Friedman and Fisher (1999)
as used for scenario discovery by Bryant and Lempert (2010). It peels only (no
pasting), which is the common setting in RDM studies.

Given the sampled uncertainties X (one row per future) and a 0/1 flag y
(1 = vulnerable), it repeatedly removes the slice of futures, alpha of those
left, at the low or high end of one uncertainty that raises the share of
vulnerable futures in the remaining box most. Every step is kept, so the whole
coverage-density trade-off ("peeling trajectory") can be reported.

    coverage = vulnerable futures in the box / all vulnerable futures
    density  = vulnerable futures in the box / all futures in the box
    mass     = futures in the box / all futures

If EMA Workbench is installed you may prefer its ``prim`` module, which adds
pasting and quasi-p-values; the box definitions are comparable.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Box:
    step: int
    lower: dict
    upper: dict
    coverage: float
    density: float
    mass: float
    n_in: int
    restricted: list[str]

    def describe(self, labels: dict | None = None, digits: int = 2) -> str:
        labels = labels or {}
        parts = []
        for c in self.restricted:
            lo, hi = self.lower[c], self.upper[c]
            name = c if not labels.get(c) else f"{c} ({labels[c]})"
            parts.append(f"{name} in [{lo:.{digits}f}, {hi:.{digits}f}]")
        return " and ".join(parts) if parts else "(whole space)"


def peel(X: pd.DataFrame, y: np.ndarray, alpha: float = 0.05, min_mass: float = 0.05) -> list[Box]:
    X = X.astype(float)
    y = np.asarray(y, dtype=float)
    n, total_y = len(y), max(y.sum(), 1e-12)
    full_lo, full_hi = X.min().to_dict(), X.max().to_dict()
    lo, hi = dict(full_lo), dict(full_hi)
    inside = np.ones(n, bool)

    def make(step):
        restricted = [c for c in X.columns if lo[c] > full_lo[c] + 1e-12 or hi[c] < full_hi[c] - 1e-12]
        k = inside.sum()
        return Box(step, dict(lo), dict(hi), y[inside].sum() / total_y, y[inside].mean() if k else 0.0,
                   k / n, int(k), restricted)

    traj = [make(0)]
    step = 0
    while inside.sum() / n > min_mass:
        best = None
        for c in X.columns:
            v = X[c].values
            vin = v[inside]
            for side in ("low", "high"):
                q = np.quantile(vin, alpha if side == "low" else 1 - alpha)
                keep = inside & ((v > q) if side == "low" else (v < q))
                k = keep.sum()
                if k == 0 or k == inside.sum() or k / n < min_mass:
                    continue
                score = y[keep].mean()
                if best is None or score > best[0]:
                    best = (score, c, side, q, keep)
        if best is None:
            break
        _, c, side, q, keep = best
        inside = keep
        if side == "low":
            lo[c] = float(X[c].values[inside].min())
        else:
            hi[c] = float(X[c].values[inside].max())
        step += 1
        traj.append(make(step))
    return traj


def choose(traj: list[Box], density_threshold: float = 0.8, max_dims: int | None = None) -> Box:
    """The box with the highest coverage among those dense enough (and simple enough)."""

    ok = [b for b in traj if b.density >= density_threshold and (max_dims is None or len(b.restricted) <= max_dims)]
    if not ok:
        ok = [max(traj, key=lambda b: b.density)]
    return max(ok, key=lambda b: (b.coverage, -len(b.restricted)))


def search(X: pd.DataFrame, y: np.ndarray, alpha: float = 0.05, min_mass: float = 0.05,
           density_threshold: float = 0.8, max_dims: int | None = 2) -> tuple[Box, list[Box]]:
    """Find an interpretable box.

    Peeling on all uncertainties at once tends to nibble at many of them, so
    boxes restrict six or seven dimensions by a few per cent each. When
    ``max_dims`` is set, PRIM is run on every subset of at most ``max_dims``
    uncertainties and the box with the highest coverage at the required
    density is kept (ties: fewer dimensions, then higher density). With
    ``max_dims`` = None, one peel over all uncertainties is used.
    """

    from itertools import combinations

    if not max_dims:
        traj = peel(X, y, alpha, min_mass)
        return choose(traj, density_threshold), traj
    best, densest = None, None
    for k in range(1, max_dims + 1):
        for cols in combinations(X.columns, k):
            traj = peel(X[list(cols)], y, alpha, min_mass)
            cand = [b for b in traj if b.restricted]
            if not cand:
                continue
            d = max(cand, key=lambda b: (b.density, b.coverage))
            if densest is None or (d.density, d.coverage) > (densest[1].density, densest[1].coverage):
                densest = ((d.density, d.coverage), d, traj)
            ok = [b for b in cand if b.density >= density_threshold]
            if not ok:
                continue
            b = max(ok, key=lambda b: (b.coverage, b.density))
            key = (b.coverage, -len(b.restricted), b.density)
            if best is None or key > best[0]:
                best = (key, b, traj)
    if best is None:
        # No box of at most max_dims uncertainties reaches the density threshold: keep the
        # densest such box (still interpretable) rather than a box restricting everything.
        # Its density is reported, so a reader sees that the threshold was not met.
        if densest is None:
            traj = peel(X, y, alpha, min_mass)
            return choose(traj, density_threshold), traj
        best = densest
    _, box, traj = best
    # Report the box in terms of every uncertainty (unrestricted ones at their full range).
    lo = X.min().to_dict()
    hi = X.max().to_dict()
    lo.update({c: box.lower[c] for c in box.restricted})
    hi.update({c: box.upper[c] for c in box.restricted})
    return Box(box.step, lo, hi, box.coverage, box.density, box.mass, box.n_in, box.restricted), traj


def trajectory_frame(traj: list[Box]) -> pd.DataFrame:
    return pd.DataFrame([{"Step": b.step, "Coverage": b.coverage, "Density": b.density, "Mass": b.mass,
                          "Futures_in_box": b.n_in, "Restricted_dims": len(b.restricted),
                          "Restricted": ", ".join(b.restricted)} for b in traj])
