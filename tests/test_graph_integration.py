import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from policygraph.cli import main as graph_main
from policygraph.extract import ModelClient
from policygraph.io import load_corpus
from policygraph.retrieve import retrieve
from ssresearch.cli import main


def corpus(tmp_path):
    path = tmp_path / "corpus.jsonl"
    path.write_text(json.dumps({"id": "synthetic", "text": "教育部通过专项资金支持数字教材。"}, ensure_ascii=False))
    return path


def test_remote_models_require_both_gates_before_any_request(tmp_path):
    source = corpus(tmp_path)
    with patch("urllib.request.urlopen") as request:
        for flags in ([], ["--allow-network"], ["--allow-private-upload"]):
            with pytest.raises(ValueError, match="requires"):
                graph_main(["build", "--input", str(source), "--output", str(tmp_path / "remote"), "--llm-model", "test", *flags])
        with pytest.raises(ValueError):
            ModelClient("test")
        request.assert_not_called()
    assert not (tmp_path / "remote").exists()


def test_existing_output_and_nested_input_are_preserved(tmp_path):
    source = corpus(tmp_path)
    output = tmp_path / "research"
    output.mkdir()
    original = output / "graph.json"
    original.write_text("original result")
    with pytest.raises(ValueError, match="Output"):
        graph_main(["build", "--input", str(source), "--output", str(output)])
    assert original.read_text() == "original result"
    nested = tmp_path / "nested"
    with pytest.raises(ValueError, match="outside"):
        graph_main(["build", "--input", str(tmp_path), "--output", str(nested)])
    assert not nested.exists()


def test_reading_cache_to_graph_preserves_provenance(tmp_path, capsys):
    source = tmp_path / "reading" / "knowledge_bases"
    source.mkdir(parents=True)
    cache = source / "synthetic.json"
    cache.write_text(json.dumps({"paper": "合成阅读", "points": ["教育部支持数字教材。", "出版社保障出版质量。"]}, ensure_ascii=False))
    exported = tmp_path / "reading.jsonl"
    assert main(["reading-to-graph", "--root", str(source.parent), "--output", str(exported)]) == 0
    docs, units = load_corpus(exported)
    assert len(docs) == 1 and len(units) == 2
    assert units[0]["provenance"] == "legacy_model_generated_knowledge"
    assert len(units[0]["source_sha256"]) == 64
    graph_dir = tmp_path / "graph"
    assert main(["graph", "build", "--input", str(exported), "--output", str(graph_dir), "--community", "components"]) == 0
    graph = json.loads((graph_dir / "graph.json").read_text())
    hit = retrieve(graph, "数字教材")["hits"][0]
    assert hit["provenance"] == "legacy_model_generated_knowledge"
    assert hit["source_file"] == "knowledge_bases/synthetic.json"
    assert hit["source_sha256"] == units[0]["source_sha256"]
    assert str(tmp_path) not in json.dumps(graph)
    assert cache.exists()
    assert main(["reading-to-graph", "--root", str(source.parent), "--output", str(exported)]) == 2


def test_live_database_requires_explicit_gates(tmp_path):
    with patch("policygraph.cli.export_neo4j") as export:
        for flags in ([], ["--allow-network"], ["--allow-private-upload"]):
            with pytest.raises(ValueError, match="requires"):
                graph_main(["export-neo4j", "--graph", "unused.json", "--output", str(tmp_path / "db"), "--apply", *flags])
        export.assert_not_called()


def test_local_query_model_mismatch_stops_before_encoding(tmp_path):
    class FakeEncoder:
        identity = {"kind": "local_sentence_transformer", "model": "snapshot", "fingerprint": "wrong"}
        def __init__(self, path):
            pass
        def embeddings(self, texts):
            raise AssertionError("must not encode using mismatched model")
    graph = tmp_path / "graph.json"
    graph.write_text(json.dumps({"embedding_provider": {"kind": "local_sentence_transformer", "model": "snapshot", "fingerprint": "expected"}}))
    with patch("policygraph.local_embeddings.LocalEncoder", FakeEncoder):
        with pytest.raises(ValueError, match="differs"):
            graph_main(["query", "--graph", str(graph), "--question", "教材", "--dense-query", "--local-embedding-model", "snapshot"])
