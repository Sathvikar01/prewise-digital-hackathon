"""Small, dependency-free statistics (bootstrap, McNemar, ranks, calibration). Deterministic by seed."""
from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from typing import Any

LABELS = ("hot", "warm", "cold")


def safe_div(a: float, b: float) -> float | None:
    return a / b if b else None


def confusion(gold: Sequence[str], pred: Sequence[str | None]) -> dict[str, dict[str, int]]:
    cols = list(LABELS) + ["none"]
    m = {g: {p: 0 for p in cols} for g in LABELS}
    for g, p in zip(gold, pred):
        m[g][p if p in LABELS else "none"] += 1
    return m


def per_class(m: dict[str, dict[str, int]]) -> dict[str, dict[str, float | None]]:
    out = {}
    for c in LABELS:
        tp = m[c][c]
        fn = sum(m[c].values()) - tp
        fp = sum(m[g][c] for g in LABELS if g != c)
        p, r = safe_div(tp, tp + fp), safe_div(tp, tp + fn)
        f1 = (2 * p * r / (p + r)) if p is not None and r is not None and (p + r) else (0.0 if p is not None and r is not None else None)
        out[c] = {"precision": p, "recall": r, "f1": f1, "support": tp + fn}
    return out


def accuracy(gold: Sequence[str], pred: Sequence[str | None]) -> float | None:
    return safe_div(sum(g == p for g, p in zip(gold, pred)), len(gold))


def bootstrap_ci(items: Sequence[Any], stat: Callable[[Sequence[Any]], float | None], n: int = 2000,
                 seed: int = 7, alpha: float = 0.05) -> tuple[float | None, float | None]:
    if not items:
        return (None, None)
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        sample = [items[rng.randrange(len(items))] for _ in items]
        v = stat(sample)
        if v is not None:
            vals.append(v)
    if not vals:
        return (None, None)
    vals.sort()
    lo = vals[int((alpha / 2) * (len(vals) - 1))]
    hi = vals[int((1 - alpha / 2) * (len(vals) - 1))]
    return (lo, hi)


def bootstrap_multi(items: Sequence[Any], stat: Callable[[Sequence[Any]], dict[str, float | None]], n: int = 2000,
                    seed: int = 7, alpha: float = 0.05) -> dict[str, tuple[float | None, float | None]]:
    """Percentile intervals for several statistics from ONE set of resamples (the same resamples, in the same
    order, as `bootstrap_ci` with the same seed, so each interval equals the one `bootstrap_ci` would give)."""
    if not items:
        return {}
    rng = random.Random(seed)
    vals: dict[str, list[float]] = {}
    for _ in range(n):
        sample = [items[rng.randrange(len(items))] for _ in items]
        for k, v in stat(sample).items():
            lst = vals.setdefault(k, [])
            if v is not None:
                lst.append(v)
    out: dict[str, tuple[float | None, float | None]] = {}
    for k, vs in vals.items():
        if not vs:
            out[k] = (None, None)
            continue
        vs.sort()
        out[k] = (vs[int((alpha / 2) * (len(vs) - 1))], vs[int((1 - alpha / 2) * (len(vs) - 1))])
    return out


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value; b = A right & B wrong, c = A wrong & B right."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def auroc(scores: Sequence[float], positives: Sequence[bool]) -> float | None:
    """P(score of a random positive > score of a random negative), ties count half."""
    pos = [s for s, y in zip(scores, positives) if y]
    neg = [s for s, y in zip(scores, positives) if not y]
    if not pos or not neg:
        return None
    wins = 0.0
    for p in pos:
        for q in neg:
            wins += 1.0 if p > q else 0.5 if p == q else 0.0
    return wins / (len(pos) * len(neg))


def brier_multiclass(probs: Sequence[dict[str, float]], gold: Sequence[str]) -> float | None:
    if not probs:
        return None
    total = 0.0
    for p, g in zip(probs, gold):
        total += sum((p.get(c, 0.0) - (1.0 if c == g else 0.0)) ** 2 for c in LABELS)
    return total / len(probs)


def ece_equal_mass(conf: Sequence[float], correct: Sequence[bool], bins: int = 5) -> tuple[float | None, list[dict[str, Any]]]:
    if not conf:
        return None, []
    order = sorted(range(len(conf)), key=lambda i: conf[i])
    n = len(order)
    table, ece = [], 0.0
    for b in range(bins):
        idx = order[b * n // bins:(b + 1) * n // bins]
        if not idx:
            continue
        mc = sum(conf[i] for i in idx) / len(idx)
        acc = sum(correct[i] for i in idx) / len(idx)
        ece += len(idx) / n * abs(mc - acc)
        table.append({"bin": b + 1, "n": len(idx), "mean_confidence": mc, "accuracy": acc,
                      "range": [conf[idx[0]], conf[idx[-1]]]})
    return ece, table


def risk_coverage(conf: Sequence[float], correct: Sequence[bool]) -> list[dict[str, Any]]:
    """For thresholds at the observed confidences: coverage (share automated) and accuracy of automated."""
    out = []
    for t in sorted(set(round(c, 2) for c in conf)):
        keep = [k for c, k in zip(conf, correct) if c >= t]
        out.append({"threshold": t, "coverage": len(keep) / len(conf),
                    "accuracy_automated": safe_div(sum(keep), len(keep)), "routed_to_human": 1 - len(keep) / len(conf)})
    return out


def describe(xs: Sequence[float]) -> dict[str, float | None]:
    if not xs:
        return {"n": 0, "mean": None, "p50": None, "p95": None, "max": None}
    s = sorted(xs)

    def q(p: float) -> float:
        return s[min(len(s) - 1, int(round(p * (len(s) - 1))))]

    return {"n": len(s), "mean": sum(s) / len(s), "p50": q(0.5), "p95": q(0.95), "max": s[-1]}
