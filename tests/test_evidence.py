import json
from pathlib import Path

import pytest

from ssresearch.cli import main
from ssresearch.evidence import snapshot, verify
from ssresearch.safety import ResearchError, write_new_file


def registry():
    return {"sources": [{"id": "source-a", "path": "a.txt", "title": "Synthetic source", "date": "2026-01-01"}]}


def test_snapshot_and_change_detection_preserve_input(tmp_path):
    source = tmp_path / "a.txt"
    source.write_text("synthetic text")
    manifest = snapshot(tmp_path, registry())
    assert manifest["sources"][0]["bytes"] == len(source.read_bytes())
    assert str(tmp_path) not in json.dumps(manifest)
    assert "synthetic text" not in json.dumps(manifest)
    assert verify(tmp_path, manifest)["status"] == "passed"
    source.write_text("changed source")
    result = verify(tmp_path, manifest)
    assert result["findings"][0]["status"] == "changed"
    source.unlink()
    assert verify(tmp_path, manifest)["findings"][0]["status"] == "missing"


@pytest.mark.parametrize("path", ["../private.txt", "/private/file", "a/../a.txt", "a\\b", "C:/private", "./a.txt"])
def test_source_paths_are_bounded_before_reading(tmp_path, path):
    value = registry()
    value["sources"][0]["path"] = path
    with pytest.raises(ResearchError):
        snapshot(tmp_path, value)


def test_duplicate_ids_and_duplicate_paths_are_rejected(tmp_path):
    (tmp_path / "a.txt").write_text("source")
    value = registry()
    value["sources"].append(dict(value["sources"][0]))
    with pytest.raises(ResearchError, match="unique"):
        snapshot(tmp_path, value)
    value["sources"][1]["id"] = "other"
    with pytest.raises(ResearchError, match="unique"):
        snapshot(tmp_path, value)


def test_linked_source_and_linked_parent_are_rejected(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "a.txt").write_text("private")
    source = tmp_path / "source"
    source.mkdir()
    (source / "a.txt").symlink_to(outside / "a.txt")
    with pytest.raises(ResearchError, match="Symlink"):
        snapshot(source, registry())
    (tmp_path / "linked").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ResearchError, match="Symlink"):
        snapshot(tmp_path / "linked", registry())


def test_verify_rejects_corrupt_hash_metadata(tmp_path):
    (tmp_path / "a.txt").write_text("source")
    manifest = snapshot(tmp_path, registry())
    manifest["sources"][0]["sha256"] = "not-a-digest"
    with pytest.raises(ResearchError, match="SHA-256"):
        verify(tmp_path, manifest)


def test_evidence_cli_reports_drift_and_preserves_outputs(tmp_path):
    source = tmp_path / "a.txt"
    source.write_text("source")
    config = tmp_path / "sources.json"
    config.write_text(json.dumps(registry()))
    manifest = tmp_path / "manifest.json"
    args = ["evidence", "snapshot", "--input", str(config), "--root", str(tmp_path), "--output", str(manifest)]
    assert main(args) == 0
    before = manifest.read_bytes()
    assert main(args) == 2
    assert manifest.read_bytes() == before
    source.write_text("changed")
    result = tmp_path / "check.json"
    assert main(["evidence", "verify", "--manifest", str(manifest), "--root", str(tmp_path), "--output", str(result)]) == 1
    assert json.loads(result.read_text())["status"] == "changed"


def test_new_output_rejects_dangling_link_and_parent_link(tmp_path):
    target = tmp_path / "target"
    link = tmp_path / "out"
    link.symlink_to(target)
    with pytest.raises(ResearchError):
        write_new_file(link, "never written")
    assert not target.exists()
    folder = tmp_path / "folder"
    folder.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(folder, target_is_directory=True)
    with pytest.raises(ResearchError):
        write_new_file(linked / "out.txt", "never written")
    assert not (folder / "out.txt").exists()
