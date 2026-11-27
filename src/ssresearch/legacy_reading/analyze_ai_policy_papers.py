# SPDX-License-Identifier: MIT
# Adapted reading workflow; see LICENSES/reading-workflows-MIT.txt and NOTICE.
"""Migrated analyze ai policy papers workflow. Inputs and output are supplied by the CLI. See NOTICE for source and modifications."""
from __future__ import annotations
from .runtime import legacy_input, legacy_output, legacy_api_key, legacy_base_url, legacy_model
import os
import json
import time
from pathlib import Path
from typing import List
from openai import OpenAI
import fitz
from termcolor import colored
from datetime import datetime
PAPERS_DIR = legacy_input()
BASE_DIR = legacy_output()
KNOWLEDGE_DIR = BASE_DIR / 'knowledge_bases'
SUMMARIES_DIR = BASE_DIR / 'summaries'
FINAL_DIR = BASE_DIR / 'final'
API_KEY = legacy_api_key()
BASE_URL = legacy_base_url()
MODEL = legacy_model()
TEST_PAGES = None
MAX_RETRY = 3

def setup_directories():
    for directory in [KNOWLEDGE_DIR, SUMMARIES_DIR, FINAL_DIR]:
        directory.mkdir(parents=True, exist_ok=True)

def call_llm(client: OpenAI, messages: list, use_json: bool=False) -> str:
    """带重试的 API 调用，返回文本内容。"""
    kwargs = {'model': MODEL, 'messages': messages}
    if use_json:
        kwargs['response_format'] = {'type': 'json_object'}
    last_err = None
    for attempt in range(1, MAX_RETRY + 1):
        try:
            completion = client.chat.completions.create(**kwargs)
            return completion.choices[0].message.content
        except Exception as e:
            last_err = e
            print(colored(f'   ⚠️  调用失败(第{attempt}次): {type(e).__name__}', 'red'))
            time.sleep(2 * attempt)
    raise RuntimeError(f'API 连续 {MAX_RETRY} 次调用失败: {type(last_err).__name__}')

def process_page(client: OpenAI, page_text: str, page_num: int) -> List[str]:
    """分析单页，返回该页提取出的知识点列表。"""
    if not page_text.strip():
        return []
    system_prompt = '你是一名严谨的学术研究助理，正在逐页研读一篇关于「学术出版领域 AI/AIGC 政策」的中文研究论文。\n\n如果本页属于以下内容，请跳过（返回空列表）：\n- 目录、页眉页脚、刊头信息\n- 参考文献、注释、致谢\n- 作者简介、基金项目说明、版权信息\n- 空白页或纯图表无文字说明的页\n\n如果本页包含以下内容，请提取知识点：\n- 研究背景、问题与目标\n- 核心概念、定义、政策术语\n- 研究方法与数据来源\n- 主要发现、论点、政策分类\n- 各出版机构/期刊的具体政策条款与差异\n- 治理框架、对策建议、结论\n\n要求：\n- 知识点要具体、可学习，保留关键数据、政策名称、机构名称、专业术语\n- 用中文表述，每条知识点为一句完整的话\n\n请严格返回如下 JSON 格式（不要输出任何额外文字）：\n{"has_content": true 或 false, "knowledge": ["知识点1", "知识点2", ...]}\n若本页应跳过，则 has_content 为 false，knowledge 为空数组 []。'
    content = call_llm(client, messages=[{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': f'以下是本页文字内容：\n{page_text}'}], use_json=True)
    try:
        data = json.loads(content)
        if data.get('has_content') and isinstance(data.get('knowledge'), list):
            knowledge = [str(k).strip() for k in data['knowledge'] if str(k).strip()]
            print(colored(f'   ✅ 第{page_num + 1}页：提取 {len(knowledge)} 条知识点', 'green'))
            return knowledge
        else:
            print(colored(f'   ⏭️  第{page_num + 1}页：跳过(无有效内容)', 'yellow'))
            return []
    except json.JSONDecodeError:
        print(colored(f'   ⚠️  第{page_num + 1}页：返回非 JSON，已跳过', 'red'))
        return []

def summarize_paper(client: OpenAI, paper_name: str, knowledge: List[str]) -> str:
    """基于单篇论文的知识点生成 Markdown 总结。"""
    if not knowledge:
        return ''
    print(colored(f'   🤔 正在生成《{paper_name}》的总结...', 'cyan'))
    system_prompt = '你是一名学术综述写作专家。请根据提供的知识点，为这篇研究论文撰写一份结构清晰、详尽的中文总结。\n\n使用 Markdown 格式：\n- ## 用于主要部分（如 研究主题、研究方法、核心发现、政策要点、对策建议、结论）\n- ### 用于子部分\n- 列表用于罗列要点\n- **加粗** 用于强调关键概念\n- > 引用块用于重要论断\n\n直接输出 Markdown 内容，不要写「以下是总结」之类的开场白或结尾语。'
    summary = call_llm(client, messages=[{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': f'论文标题：{paper_name}\n\n知识点如下：\n' + '\n'.join((f'- {k}' for k in knowledge))}])
    return summary

def make_cross_analysis(client: OpenAI, paper_summaries: List[dict]) -> str:
    """基于所有论文的总结，生成跨论文综合分析。"""
    print(colored('\n🔬 正在生成跨论文综合分析...', 'cyan', attrs=['bold']))
    combined = []
    for i, item in enumerate(paper_summaries, 1):
        combined.append(f"\n\n===== 论文 {i}：{item['name']} =====\n{item['summary']}")
    system_prompt = '你是一名资深学术综述专家。下面提供了多篇关于「学术出版领域 AI/AIGC 政策」研究论文的各自总结。\n\n请基于这些论文，撰写一份跨论文的综合分析报告（中文，Markdown 格式），要求覆盖：\n\n## 一、整体概览\n- 这批论文的研究主题分布、研究对象（国内/国外、不同学科领域期刊与出版机构）\n\n## 二、研究方法对比\n- 各论文采用的方法（文本分析、扎根理论、BERTopic、案例调查等）及其特点\n\n## 三、核心共识\n- 这些研究在 AI/AIGC 政策方面达成的主要共识\n\n## 四、主要差异与争议\n- 不同研究、不同机构/期刊在政策立场、披露要求、责任界定等方面的差异\n\n## 五、治理框架与对策建议\n- 综合各论文提出的治理路径、框架与建议\n\n## 六、研究空白与未来方向\n- 现有研究尚未充分覆盖的问题，以及值得进一步研究的方向\n\n要求论述充分、有条理，在合适处引用具体论文的观点（用论文标题或作者指代）。直接输出 Markdown，不要开场白。'
    analysis = call_llm(client, messages=[{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': '以下是各篇论文的总结：' + ''.join(combined)}])
    return analysis

def save_markdown(path: Path, title: str, body: str):
    content = f"# {title}\n生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n{body}\n\n---\n*由 AI 论文分析工具自动生成（模型：{MODEL}）*\n"
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(colored(f'   💾 已保存：{path}', 'blue'))

def main():
    if not PAPERS_DIR.exists():
        raise FileNotFoundError(f'找不到论文文件夹：{PAPERS_DIR}')
    setup_directories()
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    pdf_files = sorted(PAPERS_DIR.glob('*.pdf'))
    if not pdf_files:
        raise FileNotFoundError(f'{PAPERS_DIR} 下没有找到 PDF 文件')
    print(colored(f'\n📚 共发现 {len(pdf_files)} 篇 PDF，开始处理...\n', 'cyan', attrs=['bold']))
    paper_summaries = []
    for idx, pdf_path in enumerate(pdf_files, 1):
        paper_name = pdf_path.stem
        print(colored(f"\n{'=' * 70}", 'magenta'))
        print(colored(f'📖 [{idx}/{len(pdf_files)}] {paper_name}', 'magenta', attrs=['bold']))
        print(colored(f"{'=' * 70}", 'magenta'))
        try:
            doc = fitz.open(pdf_path)
        except Exception as e:
            print(colored(f'   ❌ 无法打开 PDF，跳过：{type(e).__name__}', 'red'))
            continue
        page_count = doc.page_count
        pages_to_process = page_count if TEST_PAGES is None else min(TEST_PAGES, page_count)
        knowledge: List[str] = []
        for page_num in range(pages_to_process):
            page_text = doc[page_num].get_text()
            knowledge.extend(process_page(client, page_text, page_num))
        doc.close()
        kb_path = KNOWLEDGE_DIR / f'{paper_name}_knowledge.json'
        with open(kb_path, 'w', encoding='utf-8') as f:
            json.dump({'paper': paper_name, 'knowledge': knowledge}, f, ensure_ascii=False, indent=2)
        print(colored(f'   💾 知识点已保存（{len(knowledge)} 条）：{kb_path}', 'blue'))
        summary = summarize_paper(client, paper_name, knowledge)
        if summary:
            summary_path = SUMMARIES_DIR / f'{paper_name}_总结.md'
            save_markdown(summary_path, f'论文总结：{paper_name}', summary)
            paper_summaries.append({'name': paper_name, 'summary': summary})
        else:
            print(colored('   ⚠️  无知识点，跳过总结', 'yellow'))
    if paper_summaries:
        analysis = make_cross_analysis(client, paper_summaries)
        final_path = FINAL_DIR / '跨论文综合分析.md'
        save_markdown(final_path, '学术出版AI政策研究论文 · 跨论文综合分析', analysis)
        print(colored(f'\n✨ 全部完成！综合分析已保存至：{final_path}', 'green', attrs=['bold']))
    else:
        print(colored('\n⚠️  没有任何论文产出总结，未生成综合分析', 'yellow'))
    print(colored(f'\n📂 所有结果位于：{BASE_DIR.resolve()}', 'cyan'))
if __name__ == '__main__':
    main()
