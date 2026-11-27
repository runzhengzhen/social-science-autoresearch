"""Adapters for the user's existing page-by-page reading work, without running legacy scripts."""
from __future__ import annotations

import ast
from collections import Counter
import json
import os
from pathlib import Path
import re

from .safety import ResearchError, atomic_write, digest, file_hash, private_directory


def _files(root: Path, suffix: str):
    if not root.is_dir():
        raise ResearchError("Reading project directory is missing")
    excluded={".venv","venv","__pycache__","node_modules",".git"}
    for base,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=sorted(n for n in dirs if n not in excluded and not (Path(base)/n).is_symlink())
        for name in sorted(names):
            path=Path(base)/name
            if path.suffix.lower()==suffix and not path.is_symlink():
                yield path


def inspect_reading(root: Path) -> dict:
    root=root.resolve()
    if not root.is_dir():
        raise ResearchError("Reading project directory is missing")
    scripts=[];issues=[]
    for path in _files(root,".py"):
        relative=path.relative_to(root)
        if any(p in {".venv","venv","__pycache__","node_modules",".git"} for p in relative.parts):
            continue
        if path.is_symlink() or path.stat().st_size>2_000_000:
            continue
        if getattr(path.stat(),"st_flags",0)&0x40000000:
            issues.append({"path":str(relative),"reason":"cloud_placeholder"});continue
        try:
            tree=ast.parse(path.read_text(encoding="utf-8-sig"))
        except (OSError,UnicodeError,SyntaxError) as exc:
            issues.append({"path":str(relative),"reason":type(exc).__name__});continue
        functions=[n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
        scripts.append({"path":str(relative),"sha256":file_hash(path),"functions":functions,"import_or_execution":"not_performed"})
    records,unsupported=load_knowledge(root)
    return {"scripts":scripts,"script_issues":issues,"knowledge_files":len(records),"knowledge_points":sum(len(r["points"]) for r in records),"layouts":dict(Counter(r["layout"] for r in records)),"unsupported_json_files":unsupported,"source_page_provenance":"unknown unless explicitly retained in the original cache"}


def load_knowledge(root: Path) -> tuple[list[dict],list[str]]:
    """Read both local variants: {paper, knowledge} and {paper, points}."""
    root=root.resolve()
    records=[];unsupported=[]
    for path in _files(root,".json"):
        relative=path.relative_to(root)
        if "knowledge_bases" not in relative.parts or path.is_symlink():
            continue
        if path.stat().st_size>8_000_000 or getattr(path.stat(),"st_flags",0)&0x40000000:
            unsupported.append(str(relative));continue
        try:
            data=json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError,ValueError,UnicodeError):
            unsupported.append(str(relative));continue
        key=next((k for k in ("knowledge","points") if isinstance(data,dict) and isinstance(data.get(k),list)),None)
        if key is None or not all(isinstance(p,str) for p in data[key]):
            unsupported.append(str(relative));continue
        points=[p for p in data[key] if p.strip()]
        if not points:
            unsupported.append(str(relative));continue
        records.append({"id":"reading-"+digest(str(relative))[:16],"title":str(data.get("paper") or path.stem),"relative_path":str(relative),"source_sha256":file_hash(path),"layout":key,"points":points,"provenance":"legacy_model_generated_knowledge","original_pdf_pages":"not_recorded_in_this_cache"})
    return records,unsupported


def search_reading(root: Path, query: str, *, limit: int=10) -> dict:
    """Literal all-term search over local knowledge points, without external services."""
    terms=list(dict.fromkeys(re.findall(r'\S+',query.casefold())))
    if not terms or len(query)>200 or not 1<=limit<=100:
        raise ResearchError("Use a nonempty query up to 200 characters and limit 1–100")
    records,unsupported=load_knowledge(root)
    matches=[]
    for record in records:
        title=record['title'].casefold()
        for number,point in enumerate(record['points'],1):
            text=point.casefold();combined=title+'\n'+text
            if not all(term in combined for term in terms):continue
            score=sum(3*title.count(term)+text.count(term) for term in terms)
            first=min((text.find(t) for t in terms if t in text),default=0)
            start=max(0,first-100)
            matches.append({'title':record['title'],'cache_path':record['relative_path'],
                            'point_number':number,'excerpt':point[start:start+700],
                            'excerpt_start':start,'source_sha256':record['source_sha256'],
                            'score':score,'provenance':record['provenance'],'original_pdf_page':'unknown'})
    matches.sort(key=lambda m:(-m['score'],m['cache_path'],m['point_number']))
    return {'query':query,'mode':'local_literal_all_terms','total_matches':len(matches),
            'matches':matches[:limit],'documents_searched':len(records),
            'unsupported_json_files':unsupported,'network_calls':0}


def import_reading(root: Path, output: Path, *, question: str, batch_size=80) -> dict:
    root=root.resolve();output=output.resolve()
    if not 1<=batch_size<=100 or not isinstance(question,str) or not 5<=len(question)<=1000:
        raise ResearchError("Use 1–100 documents per batch and a 5–1000 character question")
    if root==output or root in output.parents:
        raise ResearchError("Choose a separate output directory; original reading assets are preserved")
    if output.exists() and any(output.iterdir()):
        raise ResearchError("Import destination must be a fresh empty directory")
    records,unsupported=load_knowledge(root)
    if not records:
        raise ResearchError("No supported nonempty reading knowledge caches were found")
    private_directory(output)
    sources=[];manifest=[]
    for record in records:
        relative="sources/"+record["id"]+".txt"
        text="\n".join(["来源类型：已有模型生成的阅读知识点，尚未逐条与论文原文复核。", "原缓存未保留逐条 PDF 页码，以下行号属于导入副本，不能视为原论文页码。", "",record["title"],"",*[(str(i)+". "+p) for i,p in enumerate(record["points"],1)]])+"\n"
        atomic_write(output/relative,text)
        sources.append({"id":record["id"],"title":record["title"],"path":relative,"kind":"legacy_model_knowledge","legacy_cache_sha256":record["source_sha256"],"original_pdf_pages":"unknown"})
        manifest.append({k:v for k,v in record.items() if k!="points"})
        manifest[-1]["point_count"]=len(record["points"])
    batches=[]
    for start in range(0,len(sources),batch_size):
        name=f"spec-{len(batches)+1:03d}.json"
        spec={"question":question,"scope":"Existing private reading knowledge import; original-text verification remains required","synthetic":False,"sources":sources[start:start+batch_size],"codebook":{}}
        atomic_write(output/name,json.dumps(spec,ensure_ascii=False,indent=2));batches.append(name)
    result={"source_project":"AI-reads-books-page-by-page local variants","documents":len(records),"knowledge_points":sum(len(r["points"]) for r in records),"batches":batches,"records":manifest,"unsupported_json_files":unsupported,"network_calls":0,"legacy_scripts_executed":False,"verification":"Imported legacy knowledge is model-generated research material, not verified original-paper evidence"}
    atomic_write(output/"reading-import-manifest.json",json.dumps(result,ensure_ascii=False,indent=2))
    return {k:v for k,v in result.items() if k!="records"}


def export_graph_corpus(root: Path, output: Path) -> dict:
    """Bridge reading caches to graph records with point-level provenance."""
    root = root.resolve()
    output = output.resolve()
    if output == root or root in output.parents or output.exists():
        raise ResearchError("Use a new output file outside the reading project")
    records, unsupported = load_knowledge(root)
    if not records:
        raise ResearchError("No supported reading caches found")
    rows = []
    for record in records:
        for number, point in enumerate(record["points"], 1):
            rows.append({"doc_id": record["id"], "para_id": str(number),
                         "title": record["title"], "text": point,
                         "source_file": record["relative_path"],
                         "source_sha256": record["source_sha256"],
                         "provenance": record["provenance"]})
    private_directory(output.parent)
    atomic_write(output, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    return {"documents": len(records), "points": len(rows), "network_calls": 0,
            "unsupported_json_files": unsupported, "output": str(output)}
