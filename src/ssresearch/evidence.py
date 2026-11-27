"""Offline source manifests and byte-level change checks.

Generalized from local source-ledger and reproducibility-package workflows.
Only declared files are read; no directory crawling or source text is exported.
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from .safety import ResearchError, canonical, reject_symlink_path, write_new_file

MAX_FILE_BYTES = 64_000_000
MAX_REGISTRY_BYTES = 2_000_000


def read_registry(path):
    path = Path(path)
    reject_symlink_path(path)
    if path.stat().st_size > MAX_REGISTRY_BYTES:
        raise ResearchError("Source registry exceeds 2 MB")
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ResearchError("Source registry must be an object")
    return value


def validate_sources(value):
    rows = value.get("sources")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10000:
        raise ResearchError("Declare 1–10000 source records")
    ids, paths, result = set(), set(), []
    for row in rows:
        if not isinstance(row, dict):
            raise ResearchError("Source records must be objects")
        identity, path = row.get("id"), row.get("path")
        if not isinstance(identity, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identity) or identity in ids:
            raise ResearchError("Source IDs must be unique safe slugs")
        if not isinstance(path, str) or not path or "\\" in path:
            raise ResearchError("Source paths must be relative POSIX paths")
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts or ":" in path or str(relative) != path or path in paths:
            raise ResearchError("Source paths must be normalized, unique and inside the root")
        clean = {"id": identity, "path": path}
        for key in ("title", "kind", "date"):
            if key in row:
                if not isinstance(row[key], str) or len(row[key]) > 1000:
                    raise ResearchError("Source metadata must be text of at most 1000 characters")
                clean[key] = row[key]
        if clean.get("date"):
            try:
                date.fromisoformat(clean["date"])
            except ValueError as exc:
                raise ResearchError("Source date must be an ISO calendar date") from exc
        ids.add(identity)
        paths.add(path)
        result.append(clean)
    return result


def fingerprint(root, relative):
    path = Path(root) / relative
    reject_symlink_path(path)
    if not path.is_file():
        raise ResearchError("Declared source is missing or not a regular file")
    digest, size = hashlib.sha256(), 0
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            size += len(block)
            if size > MAX_FILE_BYTES:
                raise ResearchError("Declared source exceeds 64 MB")
            digest.update(block)
    return {"bytes": size, "sha256": digest.hexdigest()}


def snapshot(root, registry):
    root = Path(root)
    reject_symlink_path(root)
    if not root.is_dir():
        raise ResearchError("Source root must be a directory")
    sources = [{**row, **fingerprint(root, row["path"])} for row in validate_sources(registry)]
    return {"schema_version": 1, "sources": sources, "source_count": len(sources),
            "scope": "Declared file bytes and supplied metadata; source content is not copied"}


def verify(root, manifest):
    if manifest.get("schema_version") != 1:
        raise ResearchError("Unsupported evidence manifest schema")
    rows = validate_sources(manifest)
    root = Path(root)
    reject_symlink_path(root)
    if not root.is_dir():
        raise ResearchError("Source root must be a directory")
    findings = []
    for row, recorded in zip(rows, manifest["sources"]):
        expected_hash, expected_size = recorded.get("sha256"), recorded.get("bytes")
        if not isinstance(expected_hash, str) or not re.fullmatch(r"[a-f0-9]{64}", expected_hash) or type(expected_size) is not int or expected_size < 0:
            raise ResearchError("Manifest requires valid SHA-256 hashes and byte counts")
        path = root / row["path"]
        reject_symlink_path(path)
        if not path.is_file():
            findings.append({"id": row["id"], "path": row["path"], "status": "missing"})
            continue
        current = fingerprint(root, row["path"])
        if current != {"bytes": expected_size, "sha256": expected_hash}:
            findings.append({"id": row["id"], "path": row["path"], "status": "changed", "expected_sha256": expected_hash, "actual_sha256": current["sha256"]})
    return {"status": "changed" if findings else "passed", "checked_sources": len(rows), "findings": findings,
            "scope": "Declared source files only; additional files are not scanned"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("snapshot", help="Record hashes for an explicit source registry")
    create.add_argument("--input", type=Path, required=True)
    check = commands.add_parser("verify", help="Detect changed or missing declared sources")
    check.add_argument("--manifest", type=Path, required=True)
    for command in (create, check):
        command.add_argument("--root", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "snapshot":
        result = snapshot(args.root, read_registry(args.input))
        # The registry itself and declared inputs remain immutable.
        inputs = [args.input, *(args.root / r["path"] for r in result["sources"])]
    else:
        result = verify(args.root, read_registry(args.manifest))
        inputs = [args.manifest]
    if any(args.output.absolute() == p.absolute() for p in inputs):
        raise ResearchError("Output must be separate from inputs")
    write_new_file(args.output, canonical(result) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("status") == "changed" else 0
