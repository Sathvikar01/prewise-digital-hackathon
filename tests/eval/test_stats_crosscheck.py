"""The harness's dependency-free statistics agree with scikit-learn and with brute-force definitions on random
inputs (Hypothesis). scikit-learn is a test-only dependency: the evaluator itself does not import it."""
import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from prewise_eval import stats as S

sk = pytest.importorskip("sklearn.metrics")

LAB = list(S.LABELS)
labels = st.sampled_from(LAB)
pairs = st.lists(st.tuples(labels, st.one_of(labels, st.none())), min_size=1, max_size=60)


@settings(max_examples=200, deadline=None)
@given(pairs)
def test_confusion_accuracy_per_class_match_sklearn(rows):
    gold = [g for g, _ in rows]
    pred = [p for _, p in rows]
    predn = [p if p is not None else "none" for p in pred]
    m = S.confusion(gold, pred)
    ref = sk.confusion_matrix(gold, predn, labels=LAB + ["none"])
    for i, g in enumerate(LAB):
        for j, p in enumerate(LAB + ["none"]):
            assert m[g][p] == ref[i][j]
    assert math.isclose(S.accuracy(gold, pred), sk.accuracy_score(gold, predn))
    pc = S.per_class(m)
    for c in LAB:
        tp = m[c][c]
        fp = sum(m[g][c] for g in LAB if g != c)
        fn = sum(m[c].values()) - tp
        if tp + fp:
            assert math.isclose(pc[c]["precision"], sk.precision_score(gold, predn, labels=[c], average="macro", zero_division=0))
        else:
            assert pc[c]["precision"] is None
        if tp + fn:
            assert math.isclose(pc[c]["recall"], sk.recall_score(gold, predn, labels=[c], average="macro", zero_division=0))
        else:
            assert pc[c]["recall"] is None


@settings(max_examples=200, deadline=None)
@given(st.lists(st.tuples(st.floats(0, 1, allow_nan=False), st.booleans()), min_size=2, max_size=50))
def test_auroc_matches_sklearn(rows):
    scores = [s for s, _ in rows]
    y = [b for _, b in rows]
    ours = S.auroc(scores, y)
    if all(y) or not any(y):
        assert ours is None
    else:
        assert math.isclose(ours, sk.roc_auc_score(y, scores), abs_tol=1e-9)


probs = st.lists(st.floats(0.001, 1, allow_nan=False), min_size=3, max_size=3).map(
    lambda xs: {c: x / sum(xs) for c, x in zip(LAB, xs)})


@settings(max_examples=200, deadline=None)
@given(st.lists(st.tuples(probs, labels), min_size=1, max_size=40))
def test_multiclass_brier_matches_definition(rows):
    p = [r[0] for r in rows]
    g = [r[1] for r in rows]
    ours = S.brier_multiclass(p, g)
    # sklearn's brier_score_loss is binary; the multiclass Brier is the sum of the one-vs-rest binary losses
    ref = sum(sk.brier_score_loss([gi == c for gi in g], [pi[c] for pi in p], pos_label=True) for c in LAB)
    assert math.isclose(ours, ref, rel_tol=1e-9, abs_tol=1e-12)


@settings(max_examples=200, deadline=None)
@given(st.integers(0, 30), st.integers(0, 30))
def test_mcnemar_exact_matches_binomial_definition(b, c):
    n = b + c
    if n == 0:
        assert S.mcnemar_exact(b, c) == 1.0
        return
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * 0.5 ** n
    assert math.isclose(S.mcnemar_exact(b, c), min(1.0, 2 * tail))
    assert S.mcnemar_exact(b, c) == S.mcnemar_exact(c, b)


@settings(max_examples=100, deadline=None)
@given(st.lists(st.tuples(st.floats(0, 1, allow_nan=False), st.booleans()), min_size=1, max_size=60),
       st.integers(1, 8))
def test_ece_is_a_weighted_mean_gap(rows, bins):
    conf = [c for c, _ in rows]
    ok = [k for _, k in rows]
    ece, table = S.ece_equal_mass(conf, ok, bins)
    assert sum(t["n"] for t in table) == len(rows)
    assert 0.0 <= ece <= 1.0 + 1e-12
    assert math.isclose(ece, sum(t["n"] / len(rows) * abs(t["mean_confidence"] - t["accuracy"]) for t in table))


def test_bootstrap_is_deterministic_and_brackets_the_mean():
    xs = [i % 3 == 0 for i in range(90)]
    mean = lambda v: sum(v) / len(v)  # noqa: E731
    a, b = S.bootstrap_ci(xs, mean), S.bootstrap_ci(xs, mean)
    assert a == b and a[0] <= mean(xs) <= a[1]


@given(st.lists(st.booleans(), min_size=1, max_size=12))
def test_auroc_brute_force_on_pairs(y):
    scores = [i / 10 for i in range(len(y))]
    if all(y) or not any(y):
        return
    pos = [s for s, t in zip(scores, y) if t]
    neg = [s for s, t in zip(scores, y) if not t]
    brute = sum(1.0 if p > q else 0.5 if p == q else 0 for p in pos for q in neg) / (len(pos) * len(neg))
    assert S.auroc(scores, y) == brute
