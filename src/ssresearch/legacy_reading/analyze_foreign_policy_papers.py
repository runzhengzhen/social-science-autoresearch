# SPDX-License-Identifier: MIT
# Adapted reading workflow; see LICENSES/reading-workflows-MIT.txt and NOTICE.
"""Migrated analyze foreign policy papers workflow. Inputs and output are supplied by the CLI. See NOTICE for source and modifications."""
from __future__ import annotations
from .runtime import legacy_input, legacy_output, legacy_api_key, legacy_base_url, legacy_model
import os
import json
import time
from pathlib import Path
from typing import List
from concurrent.futures import ThreadPoolExecutor, as_completed
from openai import OpenAI
import fitz
from termcolor import colored
from datetime import datetime
PAPERS_DIR = legacy_input()
BASE_DIR = legacy_output()
KNOWLEDGE_DIR = BASE_DIR / 'knowledge_bases'
SUMMARIES_DIR = BASE_DIR / 'summaries'
FINAL_DIR = BASE_DIR / 'final'
GROUP_DIR = FINAL_DIR / 'groups'
API_KEY = legacy_api_key()
BASE_URL = legacy_base_url()
MODEL = legacy_model()
MAX_RETRY = 3
WORKERS = 8
SKIP_PAGES_LIMIT = 60
GROUP_SIZE = 20
PAGE_CHAR_LIMIT = 12000
TEST_PAPERS = int(os.environ.get('FOREIGN_ANALYSIS_TEST_PAPERS', '0')) or None
TEST_PAGES = int(os.environ.get('FOREIGN_ANALYSIS_TEST_PAGES', '0')) or None
LOG_PATH = BASE_DIR / 'run.log'

def log(msg: str):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_PATH, 'a', encoding='utf-8') as f:
        f.write(line + '\n')

def setup_directories():
    for directory in [KNOWLEDGE_DIR, SUMMARIES_DIR, FINAL_DIR, GROUP_DIR]:
        directory.mkdir(parents=True, exist_ok=True)

def call_llm(client: OpenAI, messages: list, use_json: bool=False) -> str:
    """带重试的 API 调用，返回文本内容。"""
    kwargs = {'model': MODEL, 'messages': messages, 'timeout': 180}
    if use_json:
        kwargs['response_format'] = {'type': 'json_object'}
    last_err = None
    for attempt in range(1, MAX_RETRY + 1):
        try:
            completion = client.chat.completions.create(**kwargs)
            return completion.choices[0].message.content
        except Exception as e:
            last_err = e
            print(colored(f'   ⚠️  调用失败(第{attempt}次): {type(e).__name__}', 'red'), flush=True)
            time.sleep(2 * attempt)
    raise RuntimeError(f'API 连续 {MAX_RETRY} 次调用失败: {type(last_err).__name__}')

def process_page(client: OpenAI, page_text: str, page_num: int) -> List[str]:
    """分析单页，返回该页提取出的知识点列表。"""
    if not page_text.strip():
        return []
    if len(page_text) > PAGE_CHAR_LIMIT:
        page_text = page_text[:PAGE_CHAR_LIMIT]
    system_prompt = '你是一名严谨的学术研究助理，正在逐页研读一篇关于「学术出版领域 AI/AIGC 政策」的国外英文研究论文。\n\n如果本页属于以下内容，请跳过（返回空列表）：\n- 目录、页眉页脚、刊头信息\n- 参考文献、注释、致谢\n- 作者简介、基金项目说明、版权信息\n- 空白页或纯图表无文字说明的页\n\n如果本页包含以下内容，请提取知识点：\n- 研究背景、问题与目标\n- 核心概念、定义、政策术语\n- 研究方法与数据来源\n- 主要发现、论点、政策分类\n- 各出版机构/期刊的具体政策条款与差异\n- 治理框架、对策建议、结论\n\n要求：\n- 知识点要具体、可学习，保留关键数据、政策名称、机构名称、专业术语\n- 用中文表述，每条知识点为一句完整的话\n\n请严格返回如下 JSON 格式（不要输出任何额外文字）：\n{"has_content": true 或 false, "knowledge": ["知识点1", "知识点2", ...]}\n若本页应跳过，则 has_content 为 false，knowledge 为空数组 []。'
    content = call_llm(client, messages=[{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': f'以下是本页文字内容：\n{page_text}'}], use_json=True)
    try:
        data = json.loads(content)
        if data.get('has_content') and isinstance(data.get('knowledge'), list):
            knowledge = [str(k).strip() for k in data['knowledge'] if str(k).strip()]
            return knowledge
        else:
            return []
    except json.JSONDecodeError:
        return []

def summarize_paper(client: OpenAI, paper_name: str, knowledge: List[str]) -> str:
    """基于单篇论文的知识点生成 Markdown 总结（与原版提示词一致）。"""
    if not knowledge:
        return ''
    system_prompt = '你是一名学术综述写作专家。请根据提供的知识点，为这篇研究论文撰写一份结构清晰、详尽的中文总结。\n\n使用 Markdown 格式：\n- ## 用于主要部分（如 研究主题、研究方法、核心发现、政策要点、对策建议、结论）\n- ### 用于子部分\n- 列表用于罗列要点\n- **加粗** 用于强调关键概念\n- > 引用块用于重要论断\n\n直接输出 Markdown 内容，不要写「以下是总结」之类的开场白或结尾语。'
    summary = call_llm(client, messages=[{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': f'论文标题：{paper_name}\n\n知识点如下：\n' + '\n'.join((f'- {k}' for k in knowledge))}])
    return summary

def save_markdown(path: Path, title: str, body: str):
    content = f"# {title}\n生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n{body}\n\n---\n*由 AI 论文分析工具自动生成（模型：{MODEL}）*\n"
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)

def process_one_paper(client: OpenAI, pdf_path: Path, idx: int, total: int) -> dict:
    paper_name = pdf_path.stem
    kb_path = KNOWLEDGE_DIR / f'{paper_name}_knowledge.json'
    summary_path = SUMMARIES_DIR / f'{paper_name}_总结.md'
    if TEST_PAGES is None and kb_path.exists():
        with open(kb_path, encoding='utf-8') as f:
            knowledge = json.load(f).get('knowledge', [])
        log(f'[{idx}/{total}] {paper_name[:45]}：已缓存 {len(knowledge)} 条知识点，跳过逐页提取')
    else:
        doc = fitz.open(pdf_path)
        page_count = doc.page_count
        if page_count > SKIP_PAGES_LIMIT:
            doc.close()
            log(f'[{idx}/{total}] {paper_name[:45]}：⚠️ {page_count} 页超长 PDF，跳过（单独记录）')
            return {'name': paper_name, 'skipped_long': page_count}
        pages_to_process = page_count if TEST_PAGES is None else min(TEST_PAGES, page_count)
        knowledge: List[str] = []
        try:
            for page_num in range(pages_to_process):
                page_text = doc[page_num].get_text()
                knowledge.extend(process_page(client, page_text, page_num))
        finally:
            doc.close()
        if TEST_PAGES is None:
            with open(kb_path, 'w', encoding='utf-8') as f:
                json.dump({'paper': paper_name, 'knowledge': knowledge}, f, ensure_ascii=False, indent=2)
        log(f'[{idx}/{total}] {paper_name[:45]}：提取完成，共 {len(knowledge)} 条知识点（{pages_to_process} 页）')
    if not knowledge:
        log(f'[{idx}/{total}] {paper_name[:45]}：无知识点，跳过总结')
        return {'name': paper_name, 'summary': ''}
    summary = summarize_paper(client, paper_name, knowledge)
    if summary:
        if TEST_PAGES is None:
            save_markdown(summary_path, f'论文总结：{paper_name}', summary)
        return {'name': paper_name, 'summary': summary}
    else:
        log(f'[{idx}/{total}] {paper_name[:45]}：⚠️ 总结为空')
        return {'name': paper_name, 'summary': ''}

def safe_process_one_paper(args) -> dict:
    client, pdf_path, idx, total = args
    try:
        return process_one_paper(client, pdf_path, idx, total)
    except Exception as e:
        log(f'[{idx}/{total}] {pdf_path.stem[:45]}：❌ 失败：{type(e).__name__}')
        return {'name': pdf_path.stem, 'error': str(e), 'summary': ''}

def make_cross_analysis(client: OpenAI, paper_summaries: List[dict]) -> str:
    """基于一批论文的总结，生成跨论文综合分析（六节结构与原版完全一致）。"""
    combined = []
    for i, item in enumerate(paper_summaries, 1):
        combined.append(f"\n\n===== 论文 {i}：{item['name']} =====\n{item['summary']}")
    system_prompt = '你是一名资深学术综述专家。下面提供了多篇关于「学术出版领域 AI/AIGC 政策」的国外英文研究论文的各自总结。\n\n请基于这些论文，撰写一份跨论文的综合分析报告（中文，Markdown 格式），要求覆盖：\n\n## 一、整体概览\n- 这批论文的研究主题分布、研究对象（国内/国外、不同学科领域期刊与出版机构）\n\n## 二、研究方法对比\n- 各论文采用的方法（文本分析、扎根理论、BERTopic、案例调查等）及其特点\n\n## 三、核心共识\n- 这些研究在 AI/AIGC 政策方面达成的主要共识\n\n## 四、主要差异与争议\n- 不同研究、不同机构/期刊在政策立场、披露要求、责任界定等方面的差异\n\n## 五、治理框架与对策建议\n- 综合各论文提出的治理路径、框架与建议\n\n## 六、研究空白与未来方向\n- 现有研究尚未充分覆盖的问题，以及值得进一步研究的方向\n\n要求论述充分、有条理，在合适处引用具体论文的观点（用论文标题或作者指代）。直接输出 Markdown，不要开场白。'
    analysis = call_llm(client, messages=[{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': '以下是各篇论文的总结：' + ''.join(combined)}])
    return analysis

def merge_group_analyses(client: OpenAI, group_analyses: List[str]) -> str:
    """把各分组报告合并为一份完整的跨论文综合分析。"""
    combined = '\n\n'.join((f'===== 分组 {i} =====\n{ga}' for i, ga in enumerate(group_analyses, 1)))
    system_prompt = '你是一名资深学术综述专家。下面是多组关于「学术出版领域 AI/AIGC 政策」国外英文研究论文的分组综合分析报告。\n\n请将它们合并整合为一份完整、连贯的跨论文综合分析报告（中文，Markdown 格式），结构与分组报告一致，要求覆盖：\n\n## 一、整体概览\n## 二、研究方法对比\n## 三、核心共识\n## 四、主要差异与争议\n## 五、治理框架与对策建议\n## 六、研究空白与未来方向\n\n要求：论述充分、有条理，合并各分组的重复内容并保留其独有发现，在合适处引用具体论文的观点（用论文标题或作者指代）。直接输出 Markdown，不要开场白。'
    analysis = call_llm(client, messages=[{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': combined}])
    return analysis

def main():
    if not PAPERS_DIR.exists():
        raise FileNotFoundError(f'找不到论文文件夹：{PAPERS_DIR}')
    setup_directories()
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    pdf_files = sorted(PAPERS_DIR.glob('*.pdf'))
    if not pdf_files:
        raise FileNotFoundError(f'{PAPERS_DIR} 下没有找到 PDF 文件')
    if TEST_PAPERS:
        pdf_files = pdf_files[:TEST_PAPERS]
    mode_note = f"（测试模式：{TEST_PAPERS or '?'} 篇 × {TEST_PAGES or '?'} 页）" if TEST_PAPERS else ''
    log(f'📚 共发现 {len(pdf_files)} 篇 PDF，开始处理{mode_note}（并发 {WORKERS}）...')
    results = []
    tasks = [(client, p, i, len(pdf_files)) for i, p in enumerate(pdf_files, 1)]
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {ex.submit(safe_process_one_paper, t): t for t in tasks}
        for fut in as_completed(futures):
            results.append(fut.result())
    skipped = sorted([r for r in results if r.get('skipped_long')], key=lambda r: r['name'])
    if skipped:
        skip_path = BASE_DIR / 'skipped_long_pdfs.txt'
        with open(skip_path, 'w', encoding='utf-8') as f:
            for r in skipped:
                f.write(f"{r['name']}.pdf\t{r['skipped_long']} 页\n")
        log(f'⚠️ 跳过 {len(skipped)} 篇超长 PDF，清单见 {skip_path.name}')
    failed = [r for r in results if r.get('error')]
    if failed:
        fail_path = BASE_DIR / 'failed_papers.txt'
        with open(fail_path, 'w', encoding='utf-8') as f:
            for r in failed:
                f.write(f"{r['name']}.pdf\t{r['error']}\n")
        log(f'❌ {len(failed)} 篇处理失败，清单见 {fail_path.name}')
    paper_summaries = [r for r in results if r.get('summary')]
    group_analyses = []
    groups = [paper_summaries[i:i + GROUP_SIZE] for i in range(0, len(paper_summaries), GROUP_SIZE)]
    for gi, group in enumerate(groups, 1):
        log(f'🔬 生成分组综合分析 {gi}/{len(groups)}（{len(group)} 篇）...')
        analysis = make_cross_analysis(client, group)
        if TEST_PAGES is None:
            gpath = GROUP_DIR / f'分组综合分析_{gi:03d}.md'
            save_markdown(gpath, f'学术出版AI政策国外论文 · 分组综合分析 {gi}', analysis)
        group_analyses.append(analysis)
    if group_analyses:
        if len(group_analyses) > 1:
            log(f'🧩 合并 {len(group_analyses)} 份分组报告为最终综合分析...')
            final_analysis = merge_group_analyses(client, group_analyses)
        else:
            final_analysis = group_analyses[0]
        if TEST_PAGES is None:
            final_path = FINAL_DIR / '跨论文综合分析.md'
            save_markdown(final_path, '学术出版AI政策国外论文 · 跨论文综合分析', final_analysis)
            log(f'✨ 全部完成！综合分析已保存至：{final_path}')
    else:
        log('⚠️ 没有任何论文产出总结，未生成综合分析')
    log(f'📂 所有结果位于：{BASE_DIR.resolve()}')
if __name__ == '__main__':
    main()
