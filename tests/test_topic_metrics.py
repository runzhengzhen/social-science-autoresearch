import json
import pytest
from ssresearch.topic_metrics import evaluate, gini, rbo, select_candidates, topic_diversity
from ssresearch.cli import main


def test_diversity_and_unequal_topic_sizes():
    assert topic_diversity([["a", "b"], ["b", "c"]], 2) == 0.75
    assert topic_diversity([]) == 0
    assert gini([5, 5, 5]) == 0
    assert gini([0, 0, 9]) == pytest.approx(2 / 3)
    with pytest.raises(ValueError):
        gini([-1, 2])
    with pytest.raises(ValueError):
        gini([float("nan")])


def test_rank_stability_and_invalid_inputs():
    assert rbo(["a", "b", "c"], ["a", "b", "c"]) == pytest.approx(1)
    assert rbo(["a"], ["z"]) == 0
    assert rbo([], []) == 0
    with pytest.raises(ValueError):
        rbo(["a", "a"], ["a"])
    with pytest.raises(ValueError):
        rbo(["a"], ["a"], 1)


def test_multiobjective_selection_retains_tradeoffs():
    rows = [{"id": "balanced", "quality": 0.8, "outlier": 0.2}, {"id": "quality", "quality": 0.9, "outlier": 0.4}, {"id": "weak", "quality": 0.7, "outlier": 0.5}]
    result = select_candidates(rows, {"quality": "maximize", "outlier": "minimize"})
    assert [r["id"] for r in result["pareto_frontier"]] == ["balanced", "quality"]
    assert result["selected"]["id"] == "balanced"
    with pytest.raises(ValueError):
        select_candidates(rows, {"quality": "unknown"})


def test_real_cli_example_and_overwrite_protection(tmp_path):
    source = tmp_path / "metrics.json"
    source.write_text(json.dumps({"topics": [["a", "b"]], "topic_sizes": [5], "rankings": [[["a"], ["a"]]]}))
    output = tmp_path / "score.json"
    assert main(["score-topics", str(source), "--output", str(output)]) == 0
    result = json.loads(output.read_text())
    assert result["topic_diversity"] == 1 and result["ranking_rbo"] == [1]
    assert main(["score-topics", str(source), "--output", str(output)]) == 2
