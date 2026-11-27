# SPDX-License-Identifier: MIT
# Adapted reading workflow; see LICENSES/reading-workflows-MIT.txt and NOTICE.
from .runtime import legacy_input, legacy_output, legacy_api_key, legacy_base_url, legacy_model
from pathlib import Path
from pydantic import BaseModel
import json
import fitz
import anthropic
from datetime import datetime
PAPERS_DIR = legacy_input()
OUTPUT_DIR = legacy_output()
KNOWLEDGE_DIR = OUTPUT_DIR / 'knowledge_bases'
SUMMARIES_DIR = OUTPUT_DIR / 'summaries'
MODEL = legacy_model()
EXTRACT_SYSTEM = '你是一位文学理论研究助手，正在阅读关于"新大众文艺"的学术论文。\n\n请从当前页面提取核心学术信息：\n- 核心论点与观点\n- 重要概念定义\n- 理论框架与分析视角\n- 关键结论与发现\n- 重要引用或表述\n\n若页面为目录、参考文献、致谢、版权页等无实质内容页，返回空列表。\n只返回JSON，格式：{"has_content": true/false, "points": ["...", "..."]}'
REVIEW_SYSTEM = '你是一位文学理论研究专家，请根据以下从多篇论文中提取的研究要点，撰写一篇规范的学术文献综述。\n\n综述要求：\n1. 约3000-5000字，结构完整\n2. 包含以下部分：\n   - 引言：研究背景与"新大众文艺"概念的提出\n   - 概念界定：各学者对"新大众文艺"内涵的界定与争论\n   - 历史脉络：从大众文艺到新大众文艺的历史演变\n   - 媒介逻辑：数字媒介、平台技术与新大众文艺生成机制\n   - 主体重构：生产主体、传播主体、接受主体的变迁\n   - 类型研究：网络文学、微短剧、出版等具体形态研究\n   - 价值取向：审美特质、意识形态与文化价值争议\n   - 国际传播：新大众文艺在对外传播中的作用\n   - 研究展望：现有研究的不足与未来方向\n3. 行文学术规范，适当引用具体学者观点（注明作者姓名）\n4. 揭示不同学者之间的对话、分歧与共识'

class PagePoints(BaseModel):
    has_content: bool
    points: list[str]

def extract_page(client: anthropic.Anthropic, page_text: str) -> list[str]:
    if not page_text.strip() or len(page_text.strip()) < 50:
        return []
    msg = client.messages.create(model=MODEL, max_tokens=1024, system=EXTRACT_SYSTEM, messages=[{'role': 'user', 'content': f'页面内容：\n{page_text[:3000]}'}])
    raw = msg.content[0].text.strip()
    if raw.startswith('```'):
        raw = raw.split('```')[1]
        if raw.startswith('json'):
            raw = raw[4:]
    try:
        data = json.loads(raw)
        if data.get('has_content'):
            return data.get('points', [])
    except Exception:
        pass
    return []

def process_paper(client: anthropic.Anthropic, pdf_path: Path) -> dict:
    paper_name = pdf_path.stem
    cache_file = KNOWLEDGE_DIR / f'{paper_name}.json'
    if cache_file.exists():
        print(f'  [缓存] {paper_name[:40]}')
        with open(cache_file, encoding='utf-8') as f:
            return json.load(f)
    print(f'  [处理] {paper_name[:40]}')
    doc = fitz.open(pdf_path)
    all_points = []
    for i, page in enumerate(doc):
        text = page.get_text()
        points = extract_page(client, text)
        if points:
            all_points.extend(points)
            print(f'    第{i + 1}页: +{len(points)}条')
    result = {'paper': paper_name, 'points': all_points}
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f'    共提取 {len(all_points)} 条要点')
    return result

def compress_paper(client: anthropic.Anthropic, name: str, points: list[str]) -> str:
    """把单篇论文的要点压缩成500字以内的核心摘要。"""
    author = name.split('_')[-1] if '_' in name else name
    points_text = '\n'.join((f'- {p}' for p in points[:60]))
    msg = client.messages.create(model=MODEL, max_tokens=600, messages=[{'role': 'user', 'content': f'论文作者：{author}\n论文题目：{name}\n\n以下是从该论文提取的研究要点：\n{points_text}\n\n请用300字以内概括该论文的核心论点、主要观点和关键结论，保留作者姓名，供文献综述引用。直接输出概括文字，不要加标题或前缀。'}])
    return f'【{author}】{msg.content[0].text.strip()}'

def generate_review(client: anthropic.Anthropic, all_papers: list[dict]) -> str:
    print('\n第一阶段：压缩各论文要点...')
    abstracts = []
    for i, paper in enumerate(all_papers):
        if not paper['points']:
            continue
        print(f"  压缩 ({i + 1}/{len(all_papers)}): {paper['paper'][:35]}")
        abstract = compress_paper(client, paper['paper'], paper['points'])
        abstracts.append(abstract)
    combined = '\n\n'.join(abstracts)
    print(f'\n第二阶段：生成综述（压缩后约 {len(combined)} 字符）...')
    result = []
    with client.messages.stream(model=MODEL, max_tokens=6000, system=REVIEW_SYSTEM, messages=[{'role': 'user', 'content': f'以下是本批论文各自的核心摘要，请据此撰写文献综述：\n\n{combined}'}]) as stream:
        for text in stream.text_stream:
            print(text, end='', flush=True)
            result.append(text)
    print()
    return ''.join(result)

def main():
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARIES_DIR.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic(api_key=legacy_api_key(), base_url=legacy_base_url())
    pdfs = sorted(PAPERS_DIR.glob('*.pdf'))
    print(f'找到 {len(pdfs)} 篇论文\n')
    all_papers = []
    for pdf in pdfs:
        result = process_paper(client, pdf)
        all_papers.append(result)
    review = generate_review(client, all_papers)
    out_file = SUMMARIES_DIR / f"新大众文艺文献综述_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
    out_file.write_text(review, encoding='utf-8')
    print(f'\n综述已保存至：{out_file}')
    print('\n--- 综述预览（前500字）---')
    print(review[:500])
if __name__ == '__main__':
    main()
