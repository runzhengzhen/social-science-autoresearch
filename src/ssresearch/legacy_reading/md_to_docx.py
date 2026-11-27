# SPDX-License-Identifier: MIT
# Adapted reading workflow; see LICENSES/reading-workflows-MIT.txt and NOTICE.
from .runtime import legacy_input, legacy_output, legacy_api_key, legacy_base_url, legacy_model
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
import re
MD_PATH = legacy_input()
DOCX_PATH = legacy_output() / 'review.docx'

def set_font(run, size=12, bold=False, color=None):
    run.font.name = '宋体'
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn('w:eastAsia'), '宋体')
    rFonts.set(qn('w:ascii'), 'Times New Roman')

def add_heading(doc, text, level):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run(text)
    if level == 1:
        set_font(run, size=18, bold=True, color=(0, 0, 0))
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

def add_paragraph(doc, text):
    """处理含有 **bold** 的段落。"""
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.space_after = Pt(4)
    parts = re.split('(\\*\\*[^*]+\\*\\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            run = p.add_run(part[2:-2])
            set_font(run, size=12, bold=True)
        else:
            run = p.add_run(part)
            set_font(run, size=12)
    return p

def add_bullet(doc, text):
    p = doc.add_paragraph(style='List Bullet')
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.space_after = Pt(2)
    parts = re.split('(\\*\\*[^*]+\\*\\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            run = p.add_run(part[2:-2])
            set_font(run, size=11, bold=True)
        else:
            run = p.add_run(part)
            set_font(run, size=11)

def main():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(3.17)
    section.right_margin = Cm(3.17)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    lines = MD_PATH.read_text(encoding='utf-8').splitlines()
    for line in lines:
        line = line.rstrip()
        if line.startswith('### '):
            add_heading(doc, line[4:], 3)
        elif line.startswith('## '):
            add_heading(doc, line[3:], 2)
        elif line.startswith('# '):
            add_heading(doc, line[2:], 1)
        elif line.startswith('- '):
            add_bullet(doc, line[2:])
        elif line.startswith('---'):
            doc.add_paragraph()
        elif line == '':
            continue
        else:
            add_paragraph(doc, line)
    doc.save(DOCX_PATH)
    print(f'已保存：{DOCX_PATH}')
if __name__ == '__main__':
    main()
