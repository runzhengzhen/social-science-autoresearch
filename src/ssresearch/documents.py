"""Text ingestion with source offsets. Does not execute office macros or converters."""
from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from .safety import ResearchError, file_hash


def read_document(path: Path) -> dict:
    suffix = path.suffix.lower()
    pages = []
    if path.stat().st_size > 8_000_000:
        raise ResearchError("Document exceeds 8 MB")
    if suffix in {".txt", ".md"}:
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                pages = [raw.decode(encoding)]
                break
            except UnicodeDecodeError:
                continue
        if not pages:
            raise ResearchError("Unsupported text encoding")
    elif suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as e:
            raise ResearchError("Install the pdf extra for PDF ingestion") from e
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ResearchError("Encrypted PDF requires a user-provided readable copy")
        if len(reader.pages) > 500:
            raise ResearchError("PDF exceeds 500 pages")
        pages = [p.extract_text() or "" for p in reader.pages]
    elif suffix in {".docx", ".wps"}:
        if not zipfile.is_zipfile(path):
            raise ResearchError("Legacy binary WPS/DOC must first be exported to DOCX or TXT in WPS")
        with zipfile.ZipFile(path) as z:
            try:
                info = z.getinfo("word/document.xml")
            except KeyError as e:
                raise ResearchError("WPS file is not a Word-compatible OOXML document") from e
            if info.file_size > 20_000_000:
                raise ResearchError("Expanded document exceeds limit")
            xml = z.read(info)
            if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
                raise ResearchError("XML entity declarations are not accepted")
            try:
                root = ET.fromstring(xml)
            except ET.ParseError as exc:
                raise ResearchError("Invalid Word document XML") from exc
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            pages = ["\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns)) for p in root.findall(".//w:p", ns))]
    else:
        raise ResearchError("Supported inputs: TXT, MD, PDF, DOCX, OOXML WPS")
    if not any(p.strip() for p in pages):
        raise ResearchError("No text found; scanned documents require OCR and human proofreading")
    if sum(map(len, pages)) > 2_000_000:
        raise ResearchError("Extracted text exceeds two million characters")
    return {"sha256": file_hash(path), "pages": pages, "text": "\n\f\n".join(pages)}


def chunks(document: dict, source_id: str, limit=1200):
    result = []
    for page, text in enumerate(document["pages"], 1):
        for start in range(0, len(text), limit):
            fragment = text[start:start + limit]
            if fragment.strip():
                result.append({"id": f"{source_id}:p{page}:{start}", "source_id": source_id, "page": page, "start": start, "end": start+len(fragment), "text": fragment, "document_sha256": document["sha256"]})
    return result
