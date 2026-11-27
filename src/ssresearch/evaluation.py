from __future__ import annotations

import math
from .safety import ResearchError, digest


def span_metrics(gold: list[dict], predicted: list[dict]) -> dict:
    """Exact span/type micro P/R/F1. Document ID prevents cross-document collisions."""
    def normalize(rows):
        result = set()
        for r in rows:
            if not isinstance(r,dict) or not all(isinstance(r.get(k),str) and r[k] for k in ("document_id","label")) or type(r.get("start")) is not int or type(r.get("end")) is not int or r["start"]<0 or r["end"]<=r["start"]:
                raise ResearchError("Invalid labeled span")
            result.add((r["document_id"],r["label"],r["start"],r["end"]))
        return result
    g,p = normalize(gold),normalize(predicted)
    tp,fp,fn = len(g&p),len(p-g),len(g-p)
    precision = tp/(tp+fp) if tp+fp else 0.0
    recall = tp/(tp+fn) if tp+fn else 0.0
    return {"tp":tp,"fp":fp,"fn":fn,"precision":precision,"recall":recall,"f1":2*precision*recall/(precision+recall) if precision+recall else 0.0,"metric":"exact-span-and-type micro F1","gold_spans":len(g),"predicted_spans":len(p),"empty_gold":not bool(g),"supports_96_percent_claim":False}


def relation_metrics(gold: list[dict], predicted: list[dict]) -> dict:
    def normalize(rows):
        result=set()
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("document_id"),str) or not row["document_id"] or not isinstance(row.get("predicate"),str) or not row["predicate"]:
                raise ResearchError("Invalid relation record")
            parts=[]
            for key in ("subject","object"):
                span=row.get(key,{})
                if not isinstance(span,dict) or type(span.get("start")) is not int or type(span.get("end")) is not int or not 0<=span["start"]<span["end"]:
                    raise ResearchError("Invalid relation span")
                parts.extend([span["start"],span["end"]])
            result.add((row["document_id"],row["predicate"],*parts))
        return result
    g,p=normalize(gold),normalize(predicted)
    tp=len(g&p); fp=len(p-g);fn=len(g-p)
    precision=tp/len(p) if p else 0.;recall=tp/len(g) if g else 0.
    return {"tp":tp,"fp":fp,"fn":fn,"precision":precision,"recall":recall,"f1":2*precision*recall/(precision+recall) if precision+recall else 0.,"metric":"exact-subject-object-spans-and-predicate micro F1","empty_gold":not bool(g)}


def evaluate_research(state) -> dict:
    chunks = {c["id"]:c for c in state["literature"]["chunks"]}
    claims = state["write"]["claims"]
    supported = sum(bool(c["citations"]) and all(k in chunks for k in c["citations"]) and any(c["text"] in chunks[k]["text"] for k in c["citations"] if k in chunks) for c in claims)
    return {"citation_reference_validity":supported/len(claims) if claims else None,"claim_count":len(claims),"source_authenticity":"local_hash_and_exact_excerpt_only","method_appropriateness":"human_review_required","analysis_reliability":"descriptive_computation_only","conclusion_consistency":"model_advice_needs_expert_review" if state["write"].get("model_advisory") else "no_causal_conclusion_generated","llm_as_judge":"not_run","human_review":"final_review_pending","benchmark_scope":"single_run_contract_checks; not scientific quality proof"}


def judge_research(model, state, *, private=True):
    """Optional judge; output is advisory, never a substitute for expert assessment."""
    result = model.generate("Assess source support, method suitability, analytic limitations, and conclusion consistency. Cite specific supplied evidence. Report disagreements and uncertainty.",state["literature"]["chunks"],private=private)
    return {"mode":"llm_as_judge_advisory", "judgment":result, "human_review_required":True}


def validate_benchmark_report(report):
    if not isinstance(report,dict) or not isinstance(report.get("suite"),str) or not report["suite"] or not isinstance(report.get("cases"),list) or not report["cases"]:
        raise ResearchError("Benchmark report must include suite and nonempty cases")
    ids=set()
    for case in report["cases"]:
        if not isinstance(case,dict) or not isinstance(case.get("id"),str) or not case["id"] or case["id"] in ids or type(case.get("passed")) is not bool:
            raise ResearchError("Invalid benchmark case")
        ids.add(case["id"])
    return report
