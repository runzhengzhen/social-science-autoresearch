from copy import deepcopy
from io import BytesIO
import json
from xml.dom import minidom
import zipfile

import pytest

from ssresearch.cli import main
from ssresearch.docx_notes import W, CT, REL, OFFICE_REL, add_footnotes, elements, text_of
from ssresearch.safety import ResearchError


def package(path, body, extra=None):
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{OFFICE_REL}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<w:document xmlns:w="{W}" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14"><w:body>{body}<w:sectPr/></w:body></w:document>',
        "word/media/preserved.bin": b"unaltered media bytes",
    }
    parts.update(extra or {})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return parts


def notes():
    return {"notes": [{"id": "a", "text": "Synthetic source A, p. 2."}]}


def xml_from(path, name):
    with zipfile.ZipFile(path) as archive:
        return minidom.parseString(archive.read(name))


def test_split_markers_become_native_notes_and_preserve_styles(tmp_path):
    source, output = tmp_path / "source.docx", tmp_path / "output.docx"
    package(source, '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Before [[ci</w:t></w:r><w:r><w:t>te:a]] after.</w:t></w:r></w:p>')
    original = source.read_bytes()
    result = add_footnotes(source, notes(), output)
    assert result["footnotes_added"] == 1
    assert result["existing_notes_preserved"] == 0
    assert source.read_bytes() == original
    doc = xml_from(output, "word/document.xml")
    assert len(doc.getElementsByTagNameNS(W, "footnoteReference")) == 1
    assert "".join(text_of(t) for t in doc.getElementsByTagNameNS(W, "t")) == "Before  after."
    assert len(doc.getElementsByTagNameNS(W, "b")) == 1
    assert doc.documentElement.getAttribute("xmlns:w14")
    footnotes = xml_from(output, "word/footnotes.xml")
    assert "Synthetic source A" in footnotes.toxml()
    with zipfile.ZipFile(output) as archive:
        assert archive.read("word/media/preserved.bin") == b"unaltered media bytes"
        assert archive.testzip() is None
    assert len(xml_from(output, "word/_rels/document.xml.rels").getElementsByTagNameNS(REL, "Relationship")) == 1
    assert any(n.getAttribute("PartName") == "/word/footnotes.xml" for n in xml_from(output, "[Content_Types].xml").getElementsByTagNameNS(CT, "Override"))


def test_existing_footnotes_and_repeated_citation_are_preserved(tmp_path):
    source, output = tmp_path / "source.docx", tmp_path / "output.docx"
    package(source, '<w:p><w:r><w:footnoteReference w:id="7"/></w:r><w:r><w:t>[[cite:a]] and [[cite:a]]</w:t></w:r></w:p>', {
        "word/footnotes.xml": f'<w:footnotes xmlns:w="{W}"><w:footnote w:id="7"><w:p><w:r><w:t>Original note</w:t></w:r></w:p></w:footnote></w:footnotes>',
        "word/_rels/document.xml.rels": f'<pr:Relationships xmlns:pr="{REL}"><pr:Relationship Id="rIdFootnotes1" Type="{OFFICE_REL}/footnotes" Target="footnotes.xml"/></pr:Relationships>',
    })
    result = add_footnotes(source, notes(), output)
    assert [r["footnote_id"] for r in result["citations"]] == [8, 9]
    footnotes = xml_from(output, "word/footnotes.xml")
    assert "Original note" in footnotes.toxml()
    assert len(footnotes.getElementsByTagNameNS(W, "footnote")) == 3


@pytest.mark.parametrize("body,config", [
    ('<w:p><w:r><w:t>[[cite:unknown]]</w:t></w:r></w:p>', notes()),
    ('<w:p><w:r><w:t>No markers.</w:t></w:r></w:p>', notes()),
    ('<w:p><w:r><w:t>[[cite:</w:t></w:r><w:hyperlink><w:r><w:t>a]]</w:t></w:r></w:hyperlink></w:p>', notes()),
    ('<w:p><w:r><w:t>[[cite:a]]</w:t></w:r></w:p>', {"notes": [{"id": "a", "text": "bad\u0001text"}]}),
])
def test_ambiguous_or_incomplete_inputs_leave_no_output(tmp_path, body, config):
    source, output = tmp_path / "source.docx", tmp_path / "output.docx"
    package(source, body)
    with pytest.raises(ResearchError):
        add_footnotes(source, config, output)
    assert not output.exists()


@pytest.mark.parametrize("extra", [
    {"../outside.txt": "escape"},
    {"_xmlsignatures/signature.xml": "signed"},
    {"word/document.xml": '<!DOCTYPE foo [<!ENTITY e "expanded">]><foo>&e;</foo>'},
    {"[Content_Types].xml": '<wrong/>'},
    {"word/_rels/document.xml.rels": '<wrong/>'},
    {"word/_rels/document.xml.rels": f'<Relationships xmlns="{REL}"><Relationship Id="other" Type="{OFFICE_REL}/footnotes" Target="https://example.org/notes.xml" TargetMode="External"/></Relationships>'},
])
def test_unsafe_packages_are_refused_before_writing(tmp_path, extra):
    source, output = tmp_path / "source.docx", tmp_path / "output.docx"
    package(source, '<w:p><w:r><w:t>[[cite:a]]</w:t></w:r></w:p>', extra)
    with pytest.raises(ResearchError):
        add_footnotes(source, notes(), output)
    assert not output.exists()


def test_duplicate_zip_members_are_rejected(tmp_path):
    source, output = tmp_path / "source.docx", tmp_path / "output.docx"
    package(source, '<w:p><w:r><w:t>[[cite:a]]</w:t></w:r></w:p>')
    with zipfile.ZipFile(source, "a") as archive, pytest.warns(UserWarning):
        archive.writestr("word/document.xml", "replacement")
    with pytest.raises(ResearchError, match="Duplicate"):
        add_footnotes(source, notes(), output)


def test_docx_cli_and_existing_output_protection(tmp_path):
    source, output = tmp_path / "source.docx", tmp_path / "output.docx"
    package(source, '<w:p><w:r><w:t>[[cite:a]]</w:t></w:r></w:p>')
    config = tmp_path / "notes.json"
    config.write_text(json.dumps(notes()))
    args = ["docx", "footnotes", "--input", str(source), "--notes", str(config), "--output", str(output)]
    assert main(args) == 0
    saved = output.read_bytes()
    assert main(args) == 2
    assert output.read_bytes() == saved
