# SPDX-License-Identifier: MIT
# Adapted reading workflow; see LICENSES/reading-workflows-MIT.txt and NOTICE.
from .runtime import legacy_input, legacy_output, legacy_api_key, legacy_base_url, legacy_model
from pathlib import Path
from typing import Dict, Any, Optional
from pydantic import BaseModel
import json
from openai import OpenAI
import fitz
from termcolor import colored
from datetime import datetime
import shutil
PDF_NAME = legacy_input().name
BASE_DIR = legacy_output()
PDF_DIR = BASE_DIR / 'pdfs'
KNOWLEDGE_DIR = BASE_DIR / 'knowledge_bases'
SUMMARIES_DIR = BASE_DIR / 'summaries'
PDF_PATH = legacy_input()
OUTPUT_PATH = KNOWLEDGE_DIR / f"{PDF_NAME.replace('.pdf', '_knowledge.json')}"
ANALYSIS_INTERVAL = 20
MODEL = legacy_model()
ANALYSIS_MODEL = legacy_model()
TEST_PAGES = 60

class PageContent(BaseModel):
    has_content: bool
    knowledge: list[str]

def load_or_create_knowledge_base() -> Dict[str, Any]:
    if Path(OUTPUT_PATH).exists():
        with open(OUTPUT_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_knowledge_base(knowledge_base: list[str]):
    output_path = KNOWLEDGE_DIR / f"{PDF_NAME.replace('.pdf', '')}_knowledge.json"
    print(colored(f'💾 Saving knowledge base ({len(knowledge_base)} items)...', 'blue'))
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump({'knowledge': knowledge_base}, f, indent=2)

def process_page(client: OpenAI, page_text: str, current_knowledge: list[str], page_num: int) -> list[str]:
    print(colored(f'\n📖 Processing page {page_num + 1}...', 'yellow'))
    completion = client.beta.chat.completions.parse(model=MODEL, messages=[{'role': 'system', 'content': "Analyze this page as if you're studying from a book. \n            \n            SKIP content if the page contains:\n            - Table of contents\n            - Chapter listings\n            - Index pages\n            - Blank pages\n            - Copyright information\n            - Publishing details\n            - References or bibliography\n            - Acknowledgments\n            \n            DO extract knowledge if the page contains:\n            - Preface content that explains important concepts\n            - Actual educational content\n            - Key definitions and concepts\n            - Important arguments or theories\n            - Examples and case studies\n            - Significant findings or conclusions\n            - Methodologies or frameworks\n            - Critical analyses or interpretations\n            \n            For valid content:\n            - Set has_content to true\n            - Extract detailed, learnable knowledge points\n            - Include important quotes or key statements\n            - Capture examples with their context\n            - Preserve technical terms and definitions\n            \n            For pages to skip:\n            - Set has_content to false\n            - Return empty knowledge list"}, {'role': 'user', 'content': f'Page text: {page_text}'}], response_format=PageContent)
    result = completion.choices[0].message.parsed
    if result.has_content:
        print(colored(f'✅ Found {len(result.knowledge)} new knowledge points', 'green'))
    else:
        print(colored('⏭️  Skipping page (no relevant content)', 'yellow'))
    updated_knowledge = current_knowledge + (result.knowledge if result.has_content else [])
    save_knowledge_base(updated_knowledge)
    return updated_knowledge

def load_existing_knowledge() -> list[str]:
    knowledge_file = KNOWLEDGE_DIR / f"{PDF_NAME.replace('.pdf', '')}_knowledge.json"
    if knowledge_file.exists():
        print(colored('📚 Loading existing knowledge base...', 'cyan'))
        with open(knowledge_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            print(colored(f"✅ Loaded {len(data['knowledge'])} existing knowledge points", 'green'))
            return data['knowledge']
    print(colored('🆕 Starting with fresh knowledge base', 'cyan'))
    return []

def analyze_knowledge_base(client: OpenAI, knowledge_base: list[str]) -> str:
    if not knowledge_base:
        print(colored('\n⚠️  Skipping analysis: No knowledge points collected', 'yellow'))
        return ''
    print(colored('\n🤔 Generating final book analysis...', 'cyan'))
    completion = client.chat.completions.create(model=MODEL, messages=[{'role': 'system', 'content': "Create a comprehensive summary of the provided content in a concise but detailed way, using markdown format.\n           \n            Use markdown formatting:\n            - ## for main sections\n            - ### for subsections\n            - Bullet points for lists\n            - `code blocks` for any code or formulas\n            - **bold** for emphasis\n            - *italic* for terminology\n            - > blockquotes for important notes\n            \n            Return only the markdown summary, nothing else. Do not say 'here is the summary' or anything like that before or after"}, {'role': 'user', 'content': f'Analyze this content:\n' + '\n'.join(knowledge_base)}])
    print(colored('✨ Analysis generated successfully!', 'green'))
    return completion.choices[0].message.content

def setup_directories():
    for directory in (PDF_DIR, KNOWLEDGE_DIR, SUMMARIES_DIR):
        directory.mkdir(parents=True, exist_ok=True)

def save_summary(summary: str, is_final: bool=False):
    if not summary:
        print(colored('⏭️  Skipping summary save: No content to save', 'yellow'))
        return
    if is_final:
        existing_summaries = list(SUMMARIES_DIR.glob(f"{PDF_NAME.replace('.pdf', '')}_final_*.md"))
        next_number = len(existing_summaries) + 1
        summary_path = SUMMARIES_DIR / f"{PDF_NAME.replace('.pdf', '')}_final_{next_number:03d}.md"
    else:
        existing_summaries = list(SUMMARIES_DIR.glob(f"{PDF_NAME.replace('.pdf', '')}_interval_*.md"))
        next_number = len(existing_summaries) + 1
        summary_path = SUMMARIES_DIR / f"{PDF_NAME.replace('.pdf', '')}_interval_{next_number:03d}.md"
    markdown_content = f"# Book Analysis: {PDF_NAME}\nGenerated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n{summary}\n\n---\n*Analysis generated using AI Book Analysis Tool*\n"
    print(colored(f"\n📝 Saving {('final' if is_final else 'interval')} analysis to markdown...", 'cyan'))
    with open(summary_path, 'w', encoding='utf-8') as f:
        f.write(markdown_content)
    print(colored(f'✅ Analysis saved to: {summary_path}', 'green'))

def print_instructions():
    print(colored('\n📚 PDF Book Analysis Tool 📚\n---------------------------\n1. Place your PDF in the same directory as this script\n2. Update PDF_NAME constant with your PDF filename\n3. The script will:\n   - Process the book page by page\n   - Extract and save knowledge points\n   - Generate interval summaries (if enabled)\n   - Create a final comprehensive analysis\n\nConfiguration options:\n- ANALYSIS_INTERVAL: Set to None to skip interval analyses, or a number for analysis every N pages\n- TEST_PAGES: Set to None to process entire book, or a number for partial processing\n\nPress Enter to continue or Ctrl+C to exit...\n', 'cyan'))

def main():
    setup_directories()
    client = OpenAI(api_key=legacy_api_key(), base_url=legacy_base_url())
    knowledge_base = load_existing_knowledge()
    pdf_document = fitz.open(PDF_PATH)
    pages_to_process = TEST_PAGES if TEST_PAGES is not None else pdf_document.page_count
    print(colored(f'\n📚 Processing {pages_to_process} pages...', 'cyan'))
    for page_num in range(min(pages_to_process, pdf_document.page_count)):
        page = pdf_document[page_num]
        page_text = page.get_text()
        knowledge_base = process_page(client, page_text, knowledge_base, page_num)
        if ANALYSIS_INTERVAL:
            is_interval = (page_num + 1) % ANALYSIS_INTERVAL == 0
            is_final_page = page_num + 1 == pages_to_process
            if is_interval and (not is_final_page):
                print(colored(f'\n📊 Progress: {page_num + 1}/{pages_to_process} pages processed', 'cyan'))
                interval_summary = analyze_knowledge_base(client, knowledge_base)
                save_summary(interval_summary, is_final=False)
        if page_num + 1 == pages_to_process:
            print(colored(f'\n📊 Final page ({page_num + 1}/{pages_to_process}) processed', 'cyan'))
            final_summary = analyze_knowledge_base(client, knowledge_base)
            save_summary(final_summary, is_final=True)
    print(colored('\n✨ Processing complete! ✨', 'green', attrs=['bold']))
if __name__ == '__main__':
    main()
