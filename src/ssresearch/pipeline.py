from __future__ import annotations

from pathlib import Path
import re

from .documents import chunks, read_document
from .methods import numeric_summary, qualitative_code
from .safety import ResearchError, canonical, contained

STAGES = ["question", "literature", "theory", "design", "collect", "quantitative", "qualitative", "mixed", "write", "evaluate"]


def perform(stage: str, spec: dict, root: Path, state: dict) -> dict:
    if stage == "question":
        return {"question":spec["question"], "scope":spec.get("scope","Exploratory social science study"), "researcher_decisions_required":["Define population and constructs", "Confirm feasible sampling and consent"]}
    if stage == "literature":
        # Local evidence collection, never treats a stored title as bibliographic verification.
        corpus, sources = [], []
        for source in spec["sources"]:
            document = read_document(contained(root,source["path"]))
            generated=source.get("kind")=="legacy_model_knowledge"
            fragments=chunks(document,source["id"])
            for fragment in fragments:
                fragment['source_kind']='legacy_model_knowledge' if generated else 'local_document'
                fragment['page_locator']='imported_text_page_not_original_pdf' if generated else 'extracted_document_page'
            corpus.extend(fragments)
            sources.append({"id":source["id"], "title":source["title"], "sha256":document["sha256"], "verification":"legacy_model_generated_cache_not_original_evidence" if generated else "local_text_only", "bibliographic_verification":"not_performed", "synthetic":bool(spec.get("synthetic",False)),"legacy_cache_sha256":source.get("legacy_cache_sha256"),"original_pdf_pages":"unknown" if generated else "extracted_text_pages"})
        return {"sources":sources, "chunks":corpus, "search_log":{"mode":"declared_local_corpus", "query":spec["question"], "included":len(sources)}, "systematic_review":False}
    if stage == "theory":
        constructs = list(spec.get("codebook",{}))
        return {"constructs":constructs, "propositions":[{"text":f"Investigate relationships among {', '.join(constructs)}", "status":"candidate_requires_literature_and_expert_review"}] if constructs else [], "causal_claims_supported":False}
    if stage == "design":
        return {"question":spec["question"], "design":"exploratory mixed-methods" if spec.get("dataset") else "exploratory qualitative", "sampling":"user-provided local convenience corpus; selection bias must be assessed", "analysis_plan":{"quantitative":"descriptive statistics and iid bootstrap mean intervals", "qualitative":"deductive keyword-assisted coding; human recoding required", "integration":"joint display of outputs; no automatic causal inference"}, "ethics":["Confirm rights and consent before importing personal data", "Keep source data local by default"], "review_required":True}
    if stage == "collect":
        return {"sources":len(state["literature"]["sources"]), "chunks":len(state["literature"]["chunks"]), "collection_mode":"local_import", "network_requests":0, "privacy":"local_only"}
    if stage == "quantitative":
        ds = spec.get("dataset")
        return numeric_summary(contained(root,ds["path"]),ds["numeric_columns"]) if ds else {"status":"not_applicable", "reason":"No quantitative dataset supplied"}
    if stage == "qualitative":
        return qualitative_code(state["literature"]["chunks"],spec.get("codebook",{}))
    if stage == "mixed":
        quantitative = state["quantitative"]
        return {"joint_display":[{"construct":label,"coded_chunks":count,"quantitative_columns":list(quantitative.get("columns",{})),"link_status":"unlinked_units_need_researcher_mapping"} for label,count in state["qualitative"]["counts"].items()], "integration_status":"descriptive_juxtaposition_only", "contradiction_review_required":True}
    if stage == "write":
        sources, corpus = state["literature"]["sources"],state["literature"]["chunks"]
        # Claims are literal evidence excerpts, with exact page/character provenance.
        claims = [{"text":c["text"][:200],"citations":[c["id"]],"kind":"legacy_knowledge_excerpt" if c.get('source_kind')=='legacy_model_knowledge' else "source_excerpt"} for c in corpus[:10]]
        lines = ["# Research working draft", "", "Status: synthetic demonstration" if spec.get("synthetic") else "Status: exploratory working draft; human review required", "", "## Research question", spec["question"], "", "## Methods", state["design"]["design"], state["design"]["sampling"], "", "## Evidence excerpts"]
        if any(s['verification']=='legacy_model_generated_cache_not_original_evidence' for s in sources):
            lines += ['','来源说明：本节包含模型生成的阅读缓存。引用中的 p 定位到导入文本页码；原论文页码和论述支持情况列入逐条复核事项。','']
        for claim in claims:
            # Treat supplied text as quoted data, never as executable instructions.
            lines.append("\n".join("> "+line for line in claim["text"].splitlines()) + "\n\n["+claim["citations"][0]+"]\n")
        lines += ["## Quantitative results", "```json", canonical(state["quantitative"]), "```", "", "## Qualitative coding", canonical(state["qualitative"]["counts"]), "", "## Mixed-methods integration", "The joint display presents quantitative summaries alongside qualitative codes. Confirm the mapping between sample units before interpreting convergence.", "", "## Review and provenance", "Analysis scope: descriptive summaries and evidence excerpts from the supplied local corpus. Review the sampling strategy and coverage, verify citation metadata against the original sources, and confirm keyword-assisted codes. Record supporting analyses for any further interpretation.", "", "## Sources"]
        lines += [f"- {s['id']}: {s['title']} · SHA256 {s['sha256']} · {s['verification']}" for s in sources]
        return {"markdown":"\n".join(lines)+"\n", "claims":claims, "status":"draft_needs_review"}
    if stage == "evaluate":
        from .evaluation import evaluate_research
        return evaluate_research(state)
    raise ResearchError("Unknown stage")


def validate(stage, result, state):
    canonical(result)  # Reject NaN and non-serializable values before checkpointing.
    if not isinstance(result,dict):
        raise ResearchError("Stage output must be an object")
    if stage == "literature":
        if not result.get("chunks") or len({c["id"] for c in result["chunks"]}) != len(result["chunks"]):
            raise ResearchError("Evidence corpus is empty or chunk IDs are duplicated")
    if stage == "write":
        valid = {c["id"]:c for c in state["literature"]["chunks"]}
        for claim in result.get("claims",[]):
            if not claim.get("citations") or any(c not in valid for c in claim["citations"]):
                raise ResearchError("Writing stage contains unsupported citations")
            if claim.get("kind") in {"source_excerpt","legacy_knowledge_excerpt"} and not any(claim["text"] in valid[c]["text"] for c in claim["citations"]):
                raise ResearchError("Source excerpt does not match evidence")
