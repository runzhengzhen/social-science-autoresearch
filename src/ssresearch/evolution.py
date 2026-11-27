"""Offline failure aggregation and gated, versioned skill overlays."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
import sqlite3

from .evaluation import validate_benchmark_report
from .safety import ResearchError, atomic_write, canonical, digest, private_directory


def dream(run_dirs: list[Path], output: Path) -> dict:
    counts=Counter()
    for directory in run_dirs:
        dbpath = directory / "run.db"
        if not dbpath.is_file():
            raise ResearchError("Trajectory database is missing")
        with sqlite3.connect(dbpath.resolve().as_uri()+"?mode=ro",uri=True) as db:
            for (body,) in db.execute("SELECT body FROM events"):
                event=json.loads(body)
                if event.get("kind")=="stage_failed":
                    counts[(event["stage"],event.get("error_type","unknown"))]+=1
    candidates=[]
    for (stage,error),count in sorted(counts.items()):
        slug=re.sub(r"[^a-z0-9-]","-",f"recover-{stage}-{error.lower()}")
        candidates.append({"id":slug,"stage":stage,"failure_type":error,"occurrences":count,"proposed_guidance":"Revalidate the input contract, inspect the failed stage, and rerun from the last verified checkpoint. Do not alter evidence or invent missing outputs.","status":"candidate_requires_review_and_regression"})
    result={"mode":"offline-rule-based-failure-aggregation","candidates":candidates,"automatic_activation":False,"scientific_improvement_demonstrated":False}
    private_directory(output.parent)
    atomic_write(output,canonical(result))
    return result


def promote(candidate: dict, baseline: dict, proposed: dict, registry_dir: Path, reviewer: str) -> dict:
    validate_benchmark_report(baseline); validate_benchmark_report(proposed)
    if baseline["suite"]!=proposed["suite"] or baseline.get("dataset_hash")!=proposed.get("dataset_hash") or not baseline.get("dataset_hash"):
        raise ResearchError("Compare the same suite and frozen dataset")
    b={c["id"]:c["passed"] for c in baseline["cases"]}; p={c["id"]:c["passed"] for c in proposed["cases"]}
    if b.keys()!=p.keys() or any(b[k] and not p[k] for k in b) or not all(p.values()):
        raise ResearchError("Candidate must pass all frozen cases without regressions")
    if not reviewer.strip() or not candidate.get("proposed_guidance") or not re.fullmatch(r"[a-z0-9-]{1,64}",candidate.get("id","")):
        raise ResearchError("Reviewed candidate with a safe ID required")
    private_directory(registry_dir)
    version=digest({"candidate":candidate,"baseline":baseline,"proposed":proposed})[:16]
    record={"version":version,"candidate":candidate,"baseline_hash":digest(baseline),"evaluation_hash":digest(proposed),"reviewer":reviewer,"type":"advisory_skill_overlay","execution_permissions_changed":False}
    atomic_write(registry_dir/(version+".json"),canonical(record))
    atomic_write(registry_dir/"active.json",canonical({"version":version}))
    return record


def rollback(registry_dir: Path, version: str):
    if not re.fullmatch(r"[a-f0-9]{16}",version) or not (registry_dir/(version+".json")).is_file():
        raise ResearchError("Unknown archived overlay version")
    atomic_write(registry_dir/"active.json",canonical({"version":version}))


def active_guidance(registry_dir: Path) -> dict:
    pointer=json.loads((registry_dir/"active.json").read_text())
    version=pointer.get("version","")
    if not re.fullmatch(r"[a-f0-9]{16}",version):
        raise ResearchError("Invalid overlay version")
    return json.loads((registry_dir/(version+".json")).read_text())
