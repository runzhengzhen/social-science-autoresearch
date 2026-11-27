from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from .safety import ResearchError, atomic_write, canonical


def parser():
    p=argparse.ArgumentParser(prog="ssresearch",description="Local-first social science research workbench")
    sub=p.add_subparsers(dest="command",required=True)
    for command in ("run","review","export","status","verify"):
        s=sub.add_parser(command)
        s.add_argument("--spec",type=Path,required=True)
        s.add_argument("--work",type=Path,required=True)
        s.add_argument("--overlay",type=Path)
        if command=="run":
            s.add_argument("--until")
            s.add_argument("--allow-network",action="store_true")
            s.add_argument("--allow-private-upload",action="store_true")
        if command=="review":
            s.add_argument("--reviewer",required=True)
    sub.add_parser("skills")
    sub.add_parser("coding", help="Offline code grouping and Gioia alignment; use coding --help")
    sub.add_parser("evidence", help="Source manifests and change checks; use evidence --help")
    sub.add_parser("docx", help="Native Word footnotes; use docx --help")
    sub.add_parser("graph", help="Policy graph, evidence retrieval and analysis; use graph --help")
    s=sub.add_parser("ingest"); s.add_argument("path",type=Path); s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("search"); s.add_argument("query"); s.add_argument("--allow-network",action="store_true"); s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("serve"); s.add_argument("--model-dir",type=Path); s.add_argument("--schema",type=Path); s.add_argument("--port",type=int,default=8765)
    s=sub.add_parser("prepare-uie"); s.add_argument("annotations",type=Path); s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("score-uie"); s.add_argument("--gold",type=Path,required=True); s.add_argument("--predicted",type=Path,required=True); s.add_argument("--output",type=Path,required=True); s.add_argument("--relations",action="store_true")
    s=sub.add_parser("dream"); s.add_argument("runs",type=Path,nargs="+"); s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("promote"); s.add_argument("--candidate",type=Path,required=True); s.add_argument("--baseline",type=Path,required=True); s.add_argument("--proposed",type=Path,required=True); s.add_argument("--registry",type=Path,required=True); s.add_argument("--reviewer",required=True)
    s=sub.add_parser("rollback"); s.add_argument("--registry",type=Path,required=True); s.add_argument("--version",required=True)
    s=sub.add_parser("assets"); s.add_argument("--database",type=Path,required=True)
    s=sub.add_parser("unpack"); s.add_argument("project_id"); s.add_argument("--database",type=Path,required=True); s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("reading-assets");s.add_argument("--root",type=Path,required=True)
    s=sub.add_parser("legacy-read");s.add_argument("--profile",required=True);s.add_argument("--input",type=Path,required=True);s.add_argument("--output",type=Path,required=True);s.add_argument("--allow-network",action="store_true");s.add_argument("--model");s.add_argument("--base-url")
    s=sub.add_parser("search-reading");s.add_argument("query");s.add_argument("--root",type=Path,required=True);s.add_argument("--limit",type=int,default=10)
    s=sub.add_parser("import-reading");s.add_argument("--root",type=Path,required=True);s.add_argument("--output",type=Path,required=True);s.add_argument("--question",required=True);s.add_argument("--batch-size",type=int,default=80)
    s=sub.add_parser("compare-topics");s.add_argument("--left",type=Path,required=True);s.add_argument("--right",type=Path,required=True);s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("score-topics");s.add_argument("input",type=Path);s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("reading-to-graph");s.add_argument("--root",type=Path,required=True);s.add_argument("--output",type=Path,required=True)
    s=sub.add_parser("model-draft"); s.add_argument("--spec",type=Path,required=True); s.add_argument("--work",type=Path,required=True); s.add_argument("--base-url",required=True); s.add_argument("--model",required=True); s.add_argument("--allow-network",action="store_true"); s.add_argument("--allow-private-upload",action="store_true"); s.add_argument("--output",type=Path,required=True)
    return p


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in {"graph", "coding", "evidence", "docx"}:
        if argv[0] == "graph":
            from policygraph.cli import main as graph_main
        elif argv[0] == "coding":
            from .coding import main as graph_main
        elif argv[0] == "evidence":
            from .evidence import main as graph_main
        else:
            from .docx_notes import main as graph_main
        try:
            return graph_main(argv[1:]) or 0
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            from .safety import redact
            print(f"Error: {redact(str(exc))}", file=sys.stderr)
            return 2
    args=parser().parse_args(argv)
    try:
        if args.command in {"run","review","export","status","verify","model-draft"}:
            from .harness import Run
            run=Run(args.work,args.spec,getattr(args,"overlay",None))
            try:
                if args.command=="run":
                    model=None
                    if run.spec.get("llm"):
                        from .providers import JSONModel
                        cfg=run.spec["llm"]
                        model=JSONModel(cfg["base_url"],cfg["model"],allow_network=args.allow_network,allow_private_upload=args.allow_private_upload)
                    result=run.execute(until=args.until,model=model)
                elif args.command=="review":
                    run.approve_design(args.reviewer); result={"design":"approved"}
                elif args.command=="export":
                    result={"report":str(run.export())}
                elif args.command=="status":
                    result={"completed":list(run.artifacts()),"design_approved":run.design_approved(),"identity":run.identity}
                elif args.command=="model-draft":
                    from .providers import JSONModel
                    state=run.artifacts()
                    if "literature" not in state:
                        raise ResearchError("Run literature ingestion before requesting a model draft")
                    model=JSONModel(args.base_url,args.model,allow_network=args.allow_network,allow_private_upload=args.allow_private_upload)
                    result=model.generate(run.spec["question"],state["literature"]["chunks"],private=not run.spec.get("synthetic",False))
                    atomic_write(args.output,canonical({"status":"model_advisory_draft_needs_review",**result}))
                else:
                    result={"integrity":run.verify()}
            finally:
                run.close()
        elif args.command=="skills":
            from .skills import catalog
            result=catalog()
        elif args.command=="ingest":
            from .documents import read_document
            result=read_document(args.path); atomic_write(args.output,canonical(result)); result={"output":str(args.output),"pages":len(result["pages"])}
        elif args.command=="search":
            from .providers import crossref_search
            result=crossref_search(args.query,allow_network=args.allow_network); atomic_write(args.output,canonical(result))
        elif args.command=="serve":
            from .api import create_app
            engine=None
            if args.model_dir:
                from .extraction import UIEEngine
                if not args.schema:
                    raise ResearchError("Local model requires --schema")
                engine=UIEEngine(args.model_dir,read_json(args.schema))
            app=create_app(engine)
            app.run(host="127.0.0.1",port=args.port,debug=False)
            return 0
        elif args.command=="prepare-uie":
            from .training import prepare_doccano
            result=prepare_doccano(args.annotations,args.output)
        elif args.command=="score-uie":
            from .evaluation import span_metrics,relation_metrics
            scorer=relation_metrics if args.relations else span_metrics
            result=scorer(read_json(args.gold),read_json(args.predicted)); atomic_write(args.output,canonical(result))
        elif args.command=="dream":
            from .evolution import dream
            result=dream(args.runs,args.output)
        elif args.command=="promote":
            from .evolution import promote
            result=promote(read_json(args.candidate),read_json(args.baseline),read_json(args.proposed),args.registry,args.reviewer)
        elif args.command=="rollback":
            from .evolution import rollback
            rollback(args.registry,args.version); result={"active_version":args.version}
        elif args.command=="assets":
            from .assets import list_assets
            result=list_assets(args.database)
        elif args.command=="unpack":
            from .assets import materialize
            result=materialize(args.database,args.project_id,args.output)
        elif args.command=="compare-topics":
            from .topic_compare import compare_runs
            if args.output.exists() or args.output.is_symlink():
                raise ResearchError("Use a new output file")
            result=compare_runs(read_json(args.left),read_json(args.right))
            atomic_write(args.output,canonical(result))
        elif args.command=="score-topics":
            from .topic_metrics import evaluate
            if args.output.exists():
                raise ResearchError("Use a new output file")
            result=evaluate(read_json(args.input))
            atomic_write(args.output,canonical(result))
        elif args.command=="reading-to-graph":
            from .reading import export_graph_corpus
            result=export_graph_corpus(args.root,args.output)
        elif args.command=="reading-assets":
            from .reading import inspect_reading
            result=inspect_reading(args.root)
        elif args.command=="legacy-read":
            from .legacy_reading.runtime import run_legacy
            result=run_legacy(args.profile,args.input,args.output,allow_network=args.allow_network,model=args.model,base_url=args.base_url)
        elif args.command=="search-reading":
            from .reading import search_reading
            result=search_reading(args.root,args.query,limit=args.limit)
        elif args.command=="import-reading":
            from .reading import import_reading
            result=import_reading(args.root,args.output,question=args.question,batch_size=args.batch_size)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except (ResearchError,OSError,ValueError) as e:
        from .safety import redact
        print(f"Error: {redact(str(e))}",file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
