"""Portable topic-model diagnostics adapted from the local research pipeline."""
from __future__ import annotations

import math
from pathlib import Path
import json


def topic_diversity(topics, top_n=10):
    if not isinstance(top_n, int) or isinstance(top_n, bool) or top_n < 1:
        raise ValueError("top_n must be a positive integer")
    if not isinstance(topics, list) or any(not isinstance(t, list) or any(not isinstance(w, str) or not w for w in t) for t in topics):
        raise ValueError("topics must be lists of nonempty topic words")
    trimmed = [words[:top_n] for words in topics]
    denominator = sum(map(len, trimmed))
    return len({word for words in trimmed for word in words}) / denominator if denominator else 0.0


def gini(values):
    if not isinstance(values, (list, tuple)):
        raise ValueError("Topic sizes must be an array")
    array = sorted(float(value) for value in values)
    if any(not math.isfinite(value) or value < 0 for value in array):
        raise ValueError("Topic sizes must be finite and nonnegative")
    scale = max(array, default=0.0)
    array = [value / scale for value in array] if scale else array
    total = sum(array)
    return sum((2 * index - len(array) - 1) * value for index, value in enumerate(array, 1)) / (len(array) * total) if total else 0.0


def rbo(left, right, persistence=0.9):
    if not 0 < persistence < 1:
        raise ValueError("RBO persistence must be between zero and one")
    for ranking in (left, right):
        if not isinstance(ranking, list) or any(not isinstance(term, str) for term in ranking) or len(set(ranking)) != len(ranking):
            raise ValueError("Rankings must contain unique string terms")
    depth = max(len(left), len(right))
    if not depth:
        return 0.0
    score, overlap = 0.0, 0
    seen_left, seen_right = set(), set()
    for rank in range(1, depth + 1):
        if rank <= len(left):
            item = left[rank - 1]
            seen_left.add(item)
            overlap += item in seen_right
        if rank <= len(right):
            item = right[rank - 1]
            seen_right.add(item)
            overlap += item in seen_left
        score += overlap / rank * persistence ** (rank - 1)
    return (1 - persistence) * score + overlap / depth * persistence ** depth


def select_candidates(rows, objectives):
    """Return the Pareto frontier and equally weighted normalized ideal choice."""
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows) or not isinstance(objectives, dict) or not objectives:
        raise ValueError("Provide candidates and at least one objective")
    for name, direction in objectives.items():
        if direction not in {"maximize", "minimize"}:
            raise ValueError("Objective direction must be maximize or minimize")
        if any(name not in row or not math.isfinite(float(row[name])) for row in rows):
            raise ValueError("All candidates must contain finite objective values")
    def dominates(left, right):
        pairs = [(float(left[name]), float(right[name]), direction) for name, direction in objectives.items()]
        return all(a >= b if d == "maximize" else a <= b for a, b, d in pairs) and any(a > b if d == "maximize" else a < b for a, b, d in pairs)
    frontier = [row for row in rows if not any(dominates(other, row) for other in rows)]
    bounds = {name: (min(float(row[name]) for row in frontier), max(float(row[name]) for row in frontier)) for name in objectives}
    def distance(row):
        squared = 0.0
        for name, direction in objectives.items():
            low, high = bounds[name]
            value = float(row[name])
            if low == high:
                normalized = 1.0
            else:
                scale = max(abs(low), abs(high))
                lo, hi, val = low / scale, high / scale, value / scale
                normalized = (val - lo) / (hi - lo) if direction == "maximize" else (hi - val) / (hi - lo)
            squared += (1 - normalized) ** 2
        return squared
    return {"pareto_frontier": frontier, "selected": min(frontier, key=distance),
            "selection_method": "equal-weight normalized distance to ideal; ties retain input order"}


def evaluate(data):
    if not isinstance(data, dict):
        raise ValueError("Topic metrics input must be an object")
    result = {"topic_diversity": topic_diversity(data.get("topics", []), data.get("top_n", 10))}
    if "topic_sizes" in data:
        result["topic_size_gini"] = gini(data["topic_sizes"])
    if "rankings" in data:
        pairs = data["rankings"]
        if any(not isinstance(pair, list) or len(pair) != 2 for pair in pairs):
            raise ValueError("Each ranking comparison must contain two ranked lists")
        result["ranking_rbo"] = [rbo(*pair, persistence=data.get("persistence", 0.9)) for pair in pairs]
    if "candidates" in data:
        result.update(select_candidates(data["candidates"], data.get("objectives", {})))
    return result
