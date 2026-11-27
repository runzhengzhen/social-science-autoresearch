# SPDX-License-Identifier: MIT
# Adapted reading workflow; see LICENSES/reading-workflows-MIT.txt and NOTICE.
"""Migrated convert review to docx workflow. Inputs and output are supplied by the CLI. See NOTICE for source and modifications."""
from .runtime import legacy_input, legacy_output, legacy_api_key, legacy_base_url, legacy_model
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
import re
MD_PATH = legacy_input()
DOCX_PATH = legacy_output() / 'review.docx'

def set_font(run, size=12, bold=False, color=None):
    run.font.name = '宋体'
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn('w:eastAsia'), '宋体')
    rFonts.set(qn('w:ascii'), 'Times New Roman')
    rFonts.set(qn('w:hAnsi'), 'Times New Roman')

def add_heading(doc, text, level):
    p = doc.add_paragraph()
    run = p.add_run(text)
    if level == 1:
        set_font(run, size=16, bold=True, color=(0, 0, 0))
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(12)
    elif level == 2:
        set_font(run, size=14, bold=True, color=(0, 0, 0))
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(6)
    elif level == 3:
        set_font(run, size=12, bold=True, color=(0, 0, 0))
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(4)

def add_rich(doc, text, size=12, indent=True, style=None):
    """处理 **bold** 与 *italic* 的段落。"""
    if style:
        p = doc.add_paragraph(style=style)
        p.paragraph_format.left_indent = Cm(0.75)
        p.paragraph_format.space_after = Pt(2)
    else:
        p = doc.add_paragraph()
        if indent:
            p.paragraph_format.first_line_indent = Pt(24)
        p.paragraph_format.space_after = Pt(4)
    parts = re.split('(\\*\\*[^*]+\\*\\*|\\*[^*]+\\*)', text)
    for part in parts:
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            run = p.add_run(part[2:-2])
            set_font(run, size=size, bold=True)
        elif part.startswith('*') and part.endswith('*'):
            run = p.add_run(part[1:-1])
            set_font(run, size=size)
            run.font.italic = True
        else:
            run = p.add_run(part)
            set_font(run, size=size)
    return p

def main():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(3.17)
    section.right_margin = Cm(3.17)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    in_reference = False
    for line in MD_PATH.read_text(encoding='utf-8').splitlines():
        line = line.rstrip()
        if line == '---':
            doc.add_paragraph()
            continue
        if line == '':
            continue
        if line.startswith('## 参考文献'):
            in_reference = True
        if line.startswith('### '):
            add_heading(doc, line[4:], 3)
        elif line.startswith('## '):
            add_heading(doc, line[3:], 2)
        elif line.startswith('# '):
            add_heading(doc, line[2:], 1)
        elif line.startswith('> '):
            p = add_rich(doc, line[2:], size=11, indent=False)
            p.paragraph_format.left_indent = Cm(0.75)
            p.paragraph_format.right_indent = Cm(0.75)
        elif line.startswith('- '):
            add_rich(doc, line[2:], size=11, indent=False, style='List Bullet')
        elif re.match('^\\d+\\. ', line):
            add_rich(doc, line, size=11, indent=in_reference)
        else:
            add_rich(doc, line, size=11 if in_reference else 12, indent=not in_reference)
    doc.save(DOCX_PATH)
    print(f'已保存：{DOCX_PATH}')
if __name__ == '__main__':
    main()
