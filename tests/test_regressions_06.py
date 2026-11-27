from copy import deepcopy
import json
import math

import pytest

from ssresearch.cli import main
from ssresearch.coding import align_codebook
from ssresearch.documents import read_document
from ssresearch.safety import ResearchError
from ssresearch.topic_compare import compare_runs, cosine
from ssresearch.training import prepare_doccano


def test_training_preparation_preserves_existing_output(tmp_path):
    source = tmp_path / "annotations.jsonl"
    source.write_text("\n".join(json.dumps({"text": f"Item {i}", "label": [[0, 4, "item"]]}) for i in range(4)))
    output = tmp_path / "split"
    output.mkdir()
    saved = output / "train.txt"
    saved.write_text("reviewed training data")
    with pytest.raises(ResearchError, match="empty"):
        prepare_doccano(source, output)
    assert saved.read_text() == "reviewed training data"
    assert sorted(p.name for p in output.iterdir()) == ["train.txt"]


def test_gioia_rejects_one_theme_under_conflicting_dimensions():
    book = {"entries": [{"code": "a"}, {"code": "b"}]}
    edits = [
        {"old_code": "a", "second_order_theme": "shared", "aggregate_dimension": "one"},
        {"old_code": "b", "second_order_theme": "shared", "aggregate_dimension": "two"},
    ]
    with pytest.raises(ValueError, match="dimension"):
        align_codebook(book, edits)


def test_centroid_cosine_is_stable_at_extreme_scales():
    assert cosine([1e308, 1e308], [1e308, 1e308]) == pytest.approx(1)
    assert cosine([1e-300, 1e-300], [1e-300, 1e-300]) == pytest.approx(1)
    assert math.isfinite(cosine([1e308, 0], [-1e308, 0]))


@pytest.mark.parametrize("change", [
    lambda r: r.update(topics=[None]),
    lambda r: r.update(topics=[{"id": "a", "terms": ["a"], "centroid": ["bad"]}]),
    lambda r: r.update(document_ids=["d"], probabilities=None),
    lambda r: r.update(document_ids=["d"], probabilities=[[1e308, 1e308]]),
    lambda r: r.update(document_ids=["d"], labels={"a": 1}),
])
def test_topic_cli_reports_malformed_inputs_without_traceback(tmp_path, capsys, change):
    run = {"topics": [{"id": "a", "terms": ["a"], "centroid": [1, 0]}, {"id": "b", "terms": ["b"], "centroid": [0, 1]}]}
    left, right = tmp_path / "left.json", tmp_path / "right.json"
    right.write_text(json.dumps(run))
    change(run)
    left.write_text(json.dumps(run))
    output = tmp_path / "out.json"
    assert main(["compare-topics", "--left", str(left), "--right", str(right), "--output", str(output)]) == 2
    assert "Error:" in capsys.readouterr().err
    assert not output.exists()


def test_empty_explicit_topic_weights_are_rejected():
    run = {"topics": [{"id": "a", "terms": ["a"], "centroid": [1]}]}
    with pytest.raises(ValueError):
        compare_runs(run, deepcopy(run), weights={})


def test_encrypted_pdf_returns_actionable_error(tmp_path):
    from pypdf import PdfWriter
    path = tmp_path / "encrypted.pdf"
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.encrypt("synthetic-test")
    with path.open("wb") as handle:
        writer.write(handle)
    with pytest.raises(ResearchError, match="Encrypted"):
        read_document(path)


def test_invalid_codebook_ids_raise_validation_error():
    with pytest.raises(ValueError):
        align_codebook({"entries": [{"code": "a"}]}, [{"old_code": []}])


def test_malformed_word_input_has_clean_cli_error(tmp_path, capsys):
    import zipfile
    source, output = tmp_path / "bad.docx", tmp_path / "out.json"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("word/document.xml", "<broken")
    assert main(["ingest", str(source), "--output", str(output)]) == 2
    assert "Invalid Word" in capsys.readouterr().err
    assert not output.exists()


def test_gini_handles_large_finite_topic_sizes():
    from ssresearch.topic_metrics import gini
    assert gini([1e308, 1e308]) == pytest.approx(0)
    assert gini([0, 1e308]) == pytest.approx(0.5)


def test_pareto_ideal_distance_handles_extreme_finite_objectives():
    from ssresearch.topic_metrics import select_candidates
    candidates = [{"id": "edge", "x": 1e308, "y": -1e308}, {"id": "middle", "x": 0, "y": 0}, {"id": "other", "x": -1e308, "y": 1e308}]
    assert select_candidates(candidates, {"x": "maximize", "y": "maximize"})["selected"]["id"] == "middle"


def test_rbo_matches_known_unequal_prefix_agreement():
    from ssresearch.topic_metrics import rbo
    # Prefix overlaps at depths 1/2/3 are 0, 1 and 2.
    assert rbo(["a", "b"], ["b", "c", "a"], 0.5) == pytest.approx(7 / 24)
