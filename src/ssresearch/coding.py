"""Offline coding curation adapted from local GTFlow workflows.

Suggested lexical similarity never changes labels. Applying a reviewed mapping
preserves every input record, evidence span and original label.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import unicodedata

from .gtflow_saturation import saturation_suite
from .safety import ResearchError, atomic_write, canonical, file_hash, private_directory


def load_codes(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    rows = [json.loads(line) for line in text.splitlines() if line.strip()] if path.suffix == ".jsonl" else json.loads(text)
    if not isinstance(rows, list):
        raise ValueError("Coding input must be a JSON array or JSONL records")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("seg_id"), str) or not row["seg_id"] or row["seg_id"] in seen:
            raise ValueError("Each coding record needs a unique nonempty seg_id")
        seen.add(row["seg_id"])
        codes = row.get("initial_codes")
        if not isinstance(codes, list) or any(not isinstance(c, dict) or not isinstance(c.get("code"), str) or not c["code"].strip() for c in codes):
            raise ValueError("initial_codes must contain objects with nonempty code labels")
    return rows


def lexical_key(label):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", label).casefold())


def suggest(rows, threshold=0.82):
    if not 0 < threshold <= 1:
        raise ValueError("Similarity threshold must be in (0, 1]")
    freq = Counter(c["code"] for row in rows for c in row["initial_codes"])
    ordered = sorted(freq, key=lambda c: (-freq[c], c))
    anchors = []
    proposals = []
    for code in ordered:
        key = lexical_key(code)
        scores = [(SequenceMatcher(None, key, lexical_key(a)).ratio(), a) for a in anchors if key and lexical_key(a)]
        score, anchor = max(scores, default=(0.0, ""), key=lambda pair: pair[0])
        if score >= threshold:
            proposals.append({"code": code, "suggested_label": anchor, "similarity": round(score, 6), "count": freq[code]})
        else:
            anchors.append(code)
    return {"status": "review_required", "method": "frequency_anchor_character_similarity",
            "threshold": threshold, "frequencies": dict(freq), "suggestions": proposals,
            "note": "Review meaning, negation and context before supplying an explicit mapping."}


def apply_mapping(rows, mapping):
    if not isinstance(mapping, dict):
        raise ValueError("Provide an explicit mapping object")
    labels = {c["code"] for row in rows for c in row["initial_codes"]}
    if set(mapping) - labels or any(not isinstance(v, str) or not v.strip() for v in mapping.values()):
        raise ValueError("Mapping keys must exist and targets must be nonempty labels")
    def resolve(label):
        seen = set()
        while label in mapping and mapping[label] != label:
            if label in seen:
                raise ValueError("Code mapping contains a cycle")
            seen.add(label)
            label = mapping[label]
        return label
    resolved = {code: resolve(code) for code in labels}
    output, changes = deepcopy(rows), []
    for row in output:
        for index, code in enumerate(row["initial_codes"]):
            original = code["code"]
            updated = resolved[original]
            if original != updated:
                code.setdefault("original_code", original)
                code["code"] = updated
                changes.append({"seg_id": row["seg_id"], "code_index": index, "from": original, "to": updated})
    return output, changes


def align_codebook(codebook, edits):
    """Apply complete reviewed Gioia rows without dropping omitted entries."""
    if not isinstance(codebook, dict):
        raise ValueError("Codebook must be an object")
    entries = codebook.get("entries")
    if not isinstance(entries, list) or any(not isinstance(e, dict) or not isinstance(e.get("code"), str) or not e["code"] for e in entries):
        raise ValueError("Codebook entries require code labels")
    originals = {e["code"]: e for e in entries}
    if len(originals) != len(entries) or not isinstance(edits, list):
        raise ValueError("Duplicate codebook entries or invalid edits")
    old = [e.get("old_code") for e in edits if isinstance(e, dict)]
    if len(old) != len(edits) or any(not isinstance(name, str) for name in old) or len(set(old)) != len(old) or set(old) != set(originals):
        raise ValueError("Edits must include every original code exactly once")
    output = deepcopy(codebook)
    output.update(entries=[], second_order_themes={}, aggregate_dimensions={})
    used, theme_dimensions = set(), {}
    for row in edits:
        name = row.get("code", row["old_code"])
        theme, dimension = row.get("second_order_theme", ""), row.get("aggregate_dimension", "")
        if not isinstance(name, str) or not name.strip() or name in used:
            raise ValueError("Edited code labels must be nonempty and unique")
        if not isinstance(theme, str) or not isinstance(dimension, str) or (dimension and not theme):
            raise ValueError("A dimension needs a second-order theme")
        theme, dimension = theme.strip(), dimension.strip()
        if dimension and not theme:
            raise ValueError("A dimension needs a nonempty second-order theme")
        if theme and theme in theme_dimensions and theme_dimensions[theme] != dimension:
            raise ValueError("Each second-order theme must have one consistent aggregate dimension")
        if theme:
            theme_dimensions[theme] = dimension
        used.add(name)
        entry = deepcopy(originals[row["old_code"]])
        entry["code"] = name
        if "definition" in row:
            if not isinstance(row["definition"], str):
                raise ValueError("Definition must be text")
            entry["definition"] = row["definition"]
        if name != row["old_code"]:
            entry.setdefault("original_code", row["old_code"])
        output["entries"].append(entry)
        if theme:
            output["second_order_themes"].setdefault(theme, []).append(name)
        if dimension:
            targets = output["aggregate_dimensions"].setdefault(dimension, [])
            if theme not in targets:
                targets.append(theme)
    return output


def fresh_directory(output, inputs):
    output = Path(output)
    if output.is_symlink() or (output.exists() and (not output.is_dir() or any(output.iterdir()))):
        raise ValueError("Use a new or empty output directory")
    root = output.resolve()
    if any(root == p.resolve() or root in p.resolve().parents for p in inputs):
        raise ValueError("Output directory cannot contain input files")
    private_directory(output)
    return output


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    s = commands.add_parser("suggest", help="Propose lexical code grouping for review")
    s.add_argument("--input", type=Path, required=True)
    s.add_argument("--threshold", type=float, default=0.82)
    s.add_argument("--output", type=Path, required=True)
    a = commands.add_parser("apply", help="Apply a reviewed mapping and retain an audit")
    a.add_argument("--input", type=Path, required=True)
    a.add_argument("--mapping", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--reviewer", required=True)
    g = commands.add_parser("align", help="Apply reviewed code/theme/dimension rows")
    g.add_argument("--codebook", type=Path, required=True)
    g.add_argument("--edits", type=Path, required=True)
    g.add_argument("--output", type=Path, required=True)
    g.add_argument("--reviewer", required=True)
    args = p.parse_args(argv)
    if args.command == "suggest":
        rows = load_codes(args.input)
        result = dict(suggest(rows, args.threshold), input_sha256=file_hash(args.input))
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("Use a new output file")
        atomic_write(args.output, canonical(result))
    else:
        if not args.reviewer.strip():
            raise ValueError("Reviewer must be nonempty")
        source = args.input if args.command == "apply" else args.codebook
        decision = args.mapping if args.command == "apply" else args.edits
        approval = json.loads(decision.read_text(encoding="utf-8"))
        if approval.get("input_sha256") != file_hash(source):
            raise ValueError("Reviewed decision does not match input SHA-256")
        if args.command == "apply":
            rows = load_codes(source)
            updated, changes = apply_mapping(rows, approval.get("mapping"))
            audit = {"changes": changes, "before": saturation_suite(rows), "after": saturation_suite(updated)}
        else:
            updated = align_codebook(json.loads(source.read_text(encoding="utf-8")), approval.get("rows"))
            audit = {"edited_codes": len(updated["entries"])}
        output = fresh_directory(args.output, [source, decision])
        filename = "open_codes.jsonl" if args.command == "apply" else "codebook.json"
        text = "".join(canonical(row) + "\n" for row in updated) if args.command == "apply" else canonical(updated)
        atomic_write(output / filename, text)
        audit.update(reviewer=args.reviewer, input_sha256=file_hash(source), decision_sha256=file_hash(decision), output_sha256=file_hash(output / filename))
        atomic_write(output / "audit.json", canonical(audit))
        result = {"output": filename, "audit": "audit.json", "status": "reviewed_mapping_applied"}
    print(json.dumps(result, ensure_ascii=False, indent=2))
