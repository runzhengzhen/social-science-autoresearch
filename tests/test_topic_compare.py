from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
import random
import pytest
from ssresearch.topic_compare import compare_runs, maximum_assignment, assignment_metrics
from ssresearch.cli import main


def examples():
    root=Path(__file__).parents[1]/"examples/topic_evaluation"
    return json.loads((root/"left.json").read_text()),json.loads((root/"right.json").read_text())


def test_hungarian_matches_exhaustive_optimum():
    rng=random.Random(42)
    for n,m in [(1,3),(2,3),(3,3),(4,2)]:
        matrix=[[rng.uniform(-1,1) for _ in range(m)] for _ in range(n)]
        pairs=maximum_assignment(matrix)
        score=sum(matrix[i][j] for i,j in pairs)
        if n<=m:optimum=max(sum(matrix[i][j] for i,j in enumerate(p)) for p in permutations(range(m),n))
        else:optimum=max(sum(matrix[i][j] for j,i in enumerate(p)) for p in permutations(range(n),m))
        assert score==pytest.approx(optimum)
        assert len({i for i,j in pairs})==len(pairs)==len({j for i,j in pairs})


def test_swapped_topics_and_reordered_documents_are_equivalent():
    left,right=examples();result=compare_runs(left,right)
    assert {(r["left_topic"],r["right_topic"]) for r in result["matches"]}=={("t0","t9"),("t1","t8")}
    assert result["mean_similarity"]==pytest.approx(1)
    assert result["assignments"]["ari"]==1
    assert result["assignments"]["nmi"]==pytest.approx(1)
    assert result["distributions"]["cosine"]==pytest.approx(1)
    assert result["distributions"]["js_divergence_bits"]==pytest.approx(0)


def test_partition_metrics_known_disagreement_and_degeneracy():
    assert assignment_metrics([0,0,1,1],[0,1,0,1])["ari"]==pytest.approx(-.5)
    assert assignment_metrics([0,0,1,1],[0,1,0,1])["nmi"]==pytest.approx(0)
    assert assignment_metrics([0,0],[1,1])["nmi"]==1
    assert assignment_metrics([0],[1])["ari"]==1


def test_missing_or_duplicate_documents_refused():
    left,right=examples()
    right["document_ids"][0]="missing"
    with pytest.raises(ValueError,match="match exactly"):compare_runs(left,right)
    right["document_ids"]=["d1","d1","d2"]
    with pytest.raises(ValueError,match="unique"):compare_runs(left,right)


def test_unmatched_mass_reported_without_inventing_distributions():
    left,right=examples()
    left["topics"].append({"id":"unmatched","terms":["other"],"centroid":[-1,0]})
    left["probabilities"]=[[0,0,1],[.2,.8,0],[.8,.2,0]]
    result=compare_runs(left,right)
    assert result["coverage"]==pytest.approx(2/3)
    assert result["distributions"]["zero_matched_mass_documents"]==1
    assert result["distributions"]["documents_scored"]==2


def test_invalid_vectors_and_weights():
    left,right=examples();right["topics"][0]["centroid"]=[float("nan"),0]
    with pytest.raises(ValueError):compare_runs(left,right)
    left,right=examples()
    with pytest.raises(ValueError):compare_runs(left,right,{"rbo":0,"jaccard":0,"centroid":0})


def test_topic_compare_cli_and_output_protection(tmp_path):
    base=Path(__file__).parents[1]/"examples/topic_evaluation"
    args=["compare-topics","--left",str(base/"left.json"),"--right",str(base/"right.json"),"--output",str(tmp_path/"result.json")]
    assert main(args)==0
    assert main(args)==2
