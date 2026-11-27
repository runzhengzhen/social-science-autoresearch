"""Insert native Word footnotes at explicit [[cite:ID]] markers.

Generalized from local OOXML footnote tooling. The source archive and existing
notes are preserved; markers may span adjacent text runs in one paragraph.
"""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
from xml.dom import Node, minidom
import zipfile

from .safety import ResearchError, file_hash, reject_symlink_path, write_new_file

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
XML = "http://www.w3.org/XML/1998/namespace"
FOOTNOTE_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
MARKER = re.compile(r"\[\[cite:([A-Za-z0-9_-]{1,64})\]\]")


def parse_xml(data):
    try:
        text = data.decode("utf-8-sig")
        if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, re.I):
            raise ResearchError("XML entity declarations are not accepted")
        return minidom.parseString(data)
    except Exception as exc:
        # XML parsers have implementation-specific exception classes.
        if isinstance(exc, ResearchError):
            raise
        raise ResearchError("Invalid UTF-8 OOXML part") from exc


def elements(node, namespace=None, name=None):
    return [c for c in node.childNodes if c.nodeType == Node.ELEMENT_NODE
            and (namespace is None or c.namespaceURI == namespace)
            and (name is None or c.localName == name)]


def element(doc, name, text=None):
    node = doc.createElementNS(W, "w:" + name)
    if text is not None:
        node.appendChild(doc.createTextNode(text))
    return node


def text_of(node):
    return "".join(c.data for c in node.childNodes if c.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE))


def run_text(run):
    return "".join(text_of(t) for t in elements(run, W, "t"))


def simple_run(run):
    return run.namespaceURI == W and run.localName == "r" and all(
        c.namespaceURI == W and c.localName in {"rPr", "t"} for c in elements(run))


def text_piece(run, value):
    result = run.cloneNode(False)
    for prop in elements(run, W, "rPr"):
        result.appendChild(prop.cloneNode(True))
    text = element(run.ownerDocument, "t", value)
    text.setAttributeNS(XML, "xml:space", "preserve")
    result.appendChild(text)
    return result


def reference_run(doc, note_id):
    run = element(doc, "r")
    props = element(doc, "rPr")
    style = element(doc, "rStyle")
    style.setAttributeNS(W, "w:val", "FootnoteReference")
    props.appendChild(style)
    vertical = element(doc, "vertAlign")
    vertical.setAttributeNS(W, "w:val", "superscript")
    props.appendChild(vertical)
    run.appendChild(props)
    ref = element(doc, "footnoteReference")
    ref.setAttributeNS(W, "w:id", str(note_id))
    run.appendChild(ref)
    return run


def append_note(notes, note_id, text):
    doc = notes.ownerDocument
    note = element(doc, "footnote")
    note.setAttributeNS(W, "w:id", str(note_id))
    paragraph = element(doc, "p")
    marker = element(doc, "r")
    marker.appendChild(element(doc, "footnoteRef"))
    paragraph.appendChild(marker)
    run = element(doc, "r")
    value = element(doc, "t", " " + text)
    value.setAttributeNS(XML, "xml:space", "preserve")
    run.appendChild(value)
    paragraph.appendChild(run)
    note.appendChild(paragraph)
    notes.appendChild(note)


def validate_notes(value):
    if not isinstance(value, dict) or not isinstance(value.get("notes"), list) or not 1 <= len(value["notes"]) <= 10000:
        raise ResearchError("Provide 1–10000 notes with id and text")
    notes = {}
    for row in value["notes"]:
        if not isinstance(row, dict):
            raise ResearchError("Notes must be objects")
        identity, text = row.get("id"), row.get("text")
        if not isinstance(identity, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", identity) or identity in notes:
            raise ResearchError("Note IDs must be unique safe slugs")
        if not isinstance(text, str) or not text.strip() or len(text) > 10000:
            raise ResearchError("Footnotes need 1–10000 characters of text")
        if any(not (c in "\t\r\n" or 0x20 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF) for c in text):
            raise ResearchError("Footnote text contains invalid XML characters")
        notes[identity] = text
    return notes


def load_package(path):
    path = Path(path)
    reject_symlink_path(path)
    if path.stat().st_size > 32_000_000:
        raise ResearchError("DOCX exceeds 32 MB")
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            names = [i.filename for i in infos]
            if len(set(names)) != len(names) or len(names) > 10000:
                raise ResearchError("Duplicate or excessive DOCX package members")
            if sum(i.file_size for i in infos) > 64_000_000:
                raise ResearchError("Expanded DOCX exceeds 64 MB")
            for info in infos:
                name = PurePosixPath(info.filename)
                if name.is_absolute() or ".." in name.parts or "\\" in info.filename or info.flag_bits & 1:
                    raise ResearchError("Unsafe or encrypted DOCX package member")
                if info.filename.startswith("_xmlsignatures/"):
                    raise ResearchError("Use an unsigned DOCX copy for editing")
            parts = {i.filename: archive.read(i) for i in infos}
    except zipfile.BadZipFile as exc:
        raise ResearchError("Input must be a valid DOCX archive") from exc
    if not {"word/document.xml", "[Content_Types].xml", "_rels/.rels"} <= parts.keys():
        raise ResearchError("Input is missing required DOCX parts")
    return infos, parts


def add_footnotes(source, notes_config, output):
    source, output = Path(source), Path(output)
    notes = validate_notes(notes_config)
    infos, parts = load_package(source)
    document = parse_xml(parts["word/document.xml"])
    if document.documentElement.namespaceURI != W or document.documentElement.localName != "document":
        raise ResearchError("Invalid Word document part")
    document.documentElement.setAttribute("xmlns:w", W)
    note_doc = parse_xml(parts.get("word/footnotes.xml", ('<w:footnotes xmlns:w="' + W + '"/>').encode()))
    note_root = note_doc.documentElement
    if note_root.namespaceURI != W or note_root.localName != "footnotes":
        raise ResearchError("Invalid footnotes part")
    note_root.setAttribute("xmlns:w", W)
    if "word/footnotes.xml" not in parts:
        for identity, kind in ((-1, "separator"), (0, "continuationSeparator")):
            control = element(note_doc, "footnote")
            control.setAttributeNS(W, "w:id", str(identity))
            control.setAttributeNS(W, "w:type", kind)
            paragraph, run = element(note_doc, "p"), element(note_doc, "r")
            run.appendChild(element(note_doc, kind))
            paragraph.appendChild(run)
            control.appendChild(paragraph)
            note_root.appendChild(control)
    existing_ids = []
    for node in elements(note_root, W, "footnote"):
        try:
            existing_ids.append(int(node.getAttributeNS(W, "id")))
        except ValueError as exc:
            raise ResearchError("Invalid existing footnote ID") from exc
    if len(existing_ids) != len(set(existing_ids)):
        raise ResearchError("Duplicate existing footnote IDs")
    preserved_notes = len(existing_ids) if "word/footnotes.xml" in parts else 0
    for ref in document.getElementsByTagNameNS(W, "footnoteReference"):
        try:
            valid = int(ref.getAttributeNS(W, "id")) in existing_ids
        except ValueError:
            valid = False
        if not valid:
            raise ResearchError("Existing footnote reference has no matching note")
    next_id, used, inserted = max([0, *existing_ids]) + 1, set(), []
    for paragraph in list(document.getElementsByTagNameNS(W, "p")):
        groups, group = [], []
        for child in elements(paragraph):
            if simple_run(child):
                group.append(child)
            else:
                if group:
                    groups.append(group)
                group = []
        if group:
            groups.append(group)
        for group in groups:
            text = "".join(run_text(run) for run in group)
            matches = list(MARKER.finditer(text))
            if not matches:
                continue
            offsets, offset = [], 0
            for run in group:
                size = len(run_text(run))
                offsets.append((offset, offset + size, run))
                offset += size
            replacement = []
            def copy_text(start, end):
                for left, right, run in offsets:
                    if max(left, start) < min(right, end):
                        replacement.append(text_piece(run, text[max(left, start):min(right, end)]))
            cursor = 0
            for match in matches:
                identity = match.group(1)
                if identity not in notes:
                    raise ResearchError("Citation marker is absent from the notes registry")
                copy_text(cursor, match.start())
                replacement.append(reference_run(document, next_id))
                append_note(note_root, next_id, notes[identity])
                inserted.append({"citation_id": identity, "footnote_id": next_id})
                used.add(identity)
                next_id += 1
                cursor = match.end()
            copy_text(cursor, len(text))
            for node in replacement:
                paragraph.insertBefore(node, group[0])
            for run in group:
                paragraph.removeChild(run)
    remaining = "".join(text_of(t) for t in document.getElementsByTagNameNS(W, "t"))
    if "[[cite:" in remaining:
        raise ResearchError("Unresolved marker: use plain adjacent text runs in one paragraph")
    if used != set(notes):
        raise ResearchError("Notes registry includes unreferenced citation IDs")
    rel_path = "word/_rels/document.xml.rels"
    rels = parse_xml(parts.get(rel_path, ('<Relationships xmlns="' + REL + '"/>').encode()))
    relation_root = rels.documentElement
    if relation_root.namespaceURI != REL or relation_root.localName != "Relationships":
        raise ResearchError("Invalid Word relationship part")
    footnote_rels = [r for r in elements(relation_root, REL, "Relationship") if r.getAttribute("Type") == OFFICE_REL + "/footnotes"]
    if len(footnote_rels) > 1:
        raise ResearchError("Multiple footnote relationships are not supported")
    if footnote_rels:
        relation = footnote_rels[0]
        if relation.getAttribute("Target") not in {"footnotes.xml", "/word/footnotes.xml"} or relation.getAttribute("TargetMode") == "External":
            raise ResearchError("Footnotes must use the local word/footnotes.xml part")
    else:
        used_ids = {r.getAttribute("Id") for r in elements(relation_root, REL, "Relationship")}
        suffix = 1
        while "rIdFootnotes" + str(suffix) in used_ids:
            suffix += 1
        relation = rels.createElementNS(REL, "Relationship")
        relation.setAttribute("xmlns", REL)
        for key, value in {"Id": "rIdFootnotes" + str(suffix), "Type": OFFICE_REL + "/footnotes", "Target": "footnotes.xml"}.items():
            relation.setAttribute(key, value)
        relation_root.appendChild(relation)
    types = parse_xml(parts["[Content_Types].xml"])
    if types.documentElement.namespaceURI != CT or types.documentElement.localName != "Types":
        raise ResearchError("Invalid content-types part")
    overrides = [r for r in elements(types.documentElement, CT, "Override") if r.getAttribute("PartName") == "/word/footnotes.xml"]
    if len(overrides) > 1 or any(r.getAttribute("ContentType") != FOOTNOTE_TYPE for r in overrides):
        raise ResearchError("Conflicting footnote content type")
    if not overrides:
        override = types.createElementNS(CT, "Override")
        override.setAttribute("xmlns", CT)
        override.setAttribute("PartName", "/word/footnotes.xml")
        override.setAttribute("ContentType", FOOTNOTE_TYPE)
        types.documentElement.appendChild(override)
    updates = {"word/document.xml": document.toxml(encoding="utf-8"),
               "word/footnotes.xml": note_doc.toxml(encoding="utf-8"),
               rel_path: rels.toxml(encoding="utf-8"),
               "[Content_Types].xml": types.toxml(encoding="utf-8")}
    result = BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
        for info in infos:
            archive.writestr(info, updates.get(info.filename, parts[info.filename]))
        for name in updates.keys() - parts.keys():
            archive.writestr(name, updates[name])
    write_new_file(output, result.getvalue())
    return {"status": "written", "source_sha256": file_hash(source), "output_sha256": file_hash(output),
            "footnotes_added": len(inserted), "citations": inserted, "existing_notes_preserved": preserved_notes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("footnotes", help="Convert explicit markers into native Word footnotes")
    command.add_argument("--input", type=Path, required=True)
    command.add_argument("--notes", type=Path, required=True)
    command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    reject_symlink_path(args.notes)
    if args.notes.stat().st_size > 2_000_000:
        raise ResearchError("Notes registry exceeds 2 MB")
    result = add_footnotes(args.input, json.loads(args.notes.read_text(encoding="utf-8-sig")), args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
