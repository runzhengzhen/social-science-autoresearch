"""Create a synthetic Word file for the native-footnotes example."""
import argparse
from io import BytesIO
from pathlib import Path
import zipfile

from ssresearch.docx_notes import W, REL, OFFICE_REL, CT
from ssresearch.safety import write_new_file


def create_demo(output):
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{OFFICE_REL}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Research evidence [[cite:source-a]].</w:t></w:r></w:p><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Another finding [[cite:</w:t></w:r><w:r><w:t>source-b]].</w:t></w:r></w:p><w:sectPr/></w:body></w:document>',
    }
    data = BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    write_new_file(output, data.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    create_demo(parser.parse_args().output)
