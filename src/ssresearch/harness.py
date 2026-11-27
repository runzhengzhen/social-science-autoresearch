"""Transactional local harness with evidence hashes and immutable run identity."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3

from .safety import ResearchError, atomic_write, canonical, contained, digest, file_hash, private_directory, redact

PACKAGE = Path(__file__).parent


def runtime_fingerprint() -> str:
    files = sorted(list(PACKAGE.glob("*.py")) + list((PACKAGE / "skills").rglob("*")))
    return digest({str(p.relative_to(PACKAGE)):file_hash(p) for p in files if p.is_file() and p.suffix in {".py", ".json", ".md"}})


def load_spec(path: Path) -> tuple[dict, Path]:
    if path.stat().st_size > 200_000:
        raise ResearchError("Specification exceeds 200 KB")
    spec = json.loads(path.read_text(encoding="utf-8"))
    import re
    if not isinstance(spec, dict) or not isinstance(spec.get("question"),str) or not 5 <= len(spec["question"]) <= 1000:
        raise ResearchError("Research question must contain 5–1000 characters")
    if "synthetic" in spec and type(spec["synthetic"]) is not bool:
        raise ResearchError("synthetic must be a boolean")
    if spec.get("llm"):
        cfg=spec["llm"]
        if not isinstance(cfg,dict) or not all(isinstance(cfg.get(k),str) and cfg[k] for k in ("base_url","model")):
            raise ResearchError("LLM config requires base_url and model strings")
    sources = spec.get("sources", [])
    if not isinstance(sources,list) or not sources or len(sources)>100:
        raise ResearchError("Declare 1–100 local sources")
    ids = set()
    for source in sources:
        if not isinstance(source,dict) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", source.get("id", "")) or source["id"] in ids:
            raise ResearchError("Source IDs must be unique safe slugs")
        ids.add(source["id"])
        if not isinstance(source.get("title"),str) or not source["title"].strip():
            raise ResearchError("Source requires a title")
        contained(path.parent,source.get("path"))
    if spec.get("dataset"):
        ds = spec["dataset"]
        if not isinstance(ds,dict) or not isinstance(ds.get("numeric_columns"),list) or not ds["numeric_columns"] or not all(isinstance(s,str) for s in ds["numeric_columns"]) or len(ds["numeric_columns"])>20:
            raise ResearchError("Dataset requires 1–20 numeric column names")
        contained(path.parent,ds.get("path"))
    return spec, path.parent.resolve()


def input_fingerprint(spec, root):
    paths = [s["path"] for s in spec["sources"]]
    if spec.get("dataset"):
        paths.append(spec["dataset"]["path"])
    return digest({p:file_hash(contained(root,p)) for p in paths})


class Run:
    def __init__(self, directory: Path, spec_path: Path, overlay_dir: Path | None = None):
        self.directory = directory.resolve()
        private_directory(directory)
        self.spec, self.root = load_spec(spec_path.resolve())
        self.overlay = None
        if overlay_dir:
            from .evolution import active_guidance
            self.overlay=active_guidance(overlay_dir)
        self.identity = {"spec":digest(self.spec), "inputs":input_fingerprint(self.spec,self.root), "runtime":runtime_fingerprint(), "overlay":digest(self.overlay)}
        db = self.directory / "run.db"
        if db.is_symlink():
            raise ResearchError("Refusing symlink database")
        self.db = sqlite3.connect(db, timeout=0, isolation_level=None)
        os.chmod(db, 0o600)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS artifacts (stage TEXT PRIMARY KEY, body TEXT NOT NULL, sha256 TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, previous TEXT NOT NULL, sha256 TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reviews (stage TEXT PRIMARY KEY, artifact_hash TEXT NOT NULL, reviewer TEXT NOT NULL, decision TEXT NOT NULL);
        """)
        with self.transaction():
            old = self.db.execute("SELECT value FROM meta WHERE key='identity'").fetchone()
            if old is None:
                self.db.execute("INSERT INTO meta VALUES ('identity',?)", (canonical(self.identity),))
                self.event("run_created", "run")
            elif json.loads(old[0]) != self.identity:
                raise ResearchError("Harness drift: spec, inputs, or runtime changed. Create a new run directory.")
        self.verify()

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        try:
            self.db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as e:
            raise ResearchError("Another writer is using this run; retry after it finishes") from e
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def event(self, kind: str, stage: str, **fields):
        last = self.db.execute("SELECT sha256 FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        previous = last[0] if last else "0"*64
        body = {"kind":kind, "stage":stage, "time":datetime.now(timezone.utc).isoformat(), **fields}
        self.db.execute("INSERT INTO events(body,previous,sha256) VALUES (?,?,?)", (canonical(body), previous, digest({"body":body,"previous":previous})))

    def verify(self):
        previous = "0"*64
        for body, old, sha in self.db.execute("SELECT body,previous,sha256 FROM events ORDER BY seq"):
            if old != previous or sha != digest({"body":json.loads(body),"previous":old}):
                raise ResearchError("Event chain integrity failure")
            previous = sha
        for body, sha in self.db.execute("SELECT body,sha256 FROM artifacts"):
            if digest(json.loads(body)) != sha:
                raise ResearchError("Checkpoint integrity failure")
        return True

    def artifacts(self) -> dict:
        return {stage:json.loads(body) for stage,body in self.db.execute("SELECT stage,body FROM artifacts")}

    def approve_design(self, reviewer: str):
        if not isinstance(reviewer,str) or not reviewer.strip() or len(reviewer)>100:
            raise ResearchError("A reviewer label is required")
        with self.transaction():
            self.verify()
            row = self.db.execute("SELECT sha256 FROM artifacts WHERE stage='design'").fetchone()
            if not row:
                raise ResearchError("Run through design before recording review")
            self.db.execute("INSERT OR REPLACE INTO reviews VALUES ('design',?,?,?)",(row[0],redact(reviewer),"approved"))
            self.event("human_review", "design", decision="approved", artifact_hash=row[0])

    def design_approved(self):
        return bool(self.db.execute("SELECT 1 FROM reviews r JOIN artifacts a ON a.stage=r.stage AND a.sha256=r.artifact_hash WHERE r.stage='design' AND r.decision='approved'").fetchone())

    def execute(self, *, until: str | None = None, model=None) -> dict:
        from .pipeline import STAGES, perform, validate
        if until is not None and until not in STAGES:
            raise ResearchError("Unknown stage")
        for stage in STAGES:
            try:
                with self.transaction():
                    self.verify()
                    if input_fingerprint(self.spec,self.root) != self.identity["inputs"] or runtime_fingerprint()!=self.identity["runtime"]:
                        raise ResearchError("Inputs or runtime changed during this run")
                    state = self.artifacts()
                    if stage not in state:
                        if stage == "collect" and not self.design_approved():
                            return {"status":"awaiting_design_review", "completed":list(state)}
                        from .skills import bounded_context
                        context=bounded_context(self.spec["question"],state,stage,self.overlay)
                        result = perform(stage,self.spec,self.root,state)
                        if self.spec.get("llm") and stage in {"theory","design","write"}:
                            if model is None:
                                raise ResearchError("This spec requires an LLM; explicitly configure network/private-upload permissions")
                            task=canonical({"research_context":context,"request":"Provide evidence-grounded research advice for this stage. Distinguish hypotheses, evidence and limitations. Follow the supplied JSON contract."})
                            result["model_advisory"]=model.generate(task,state["literature"]["chunks"],private=not self.spec.get("synthetic",False))
                            if stage=="write":
                                advice=result["model_advisory"]
                                result["markdown"]+="\n## Model-assisted advisory draft\n\nRequires expert review of every inference.\n\n"+advice["text"]+"\n\nEvidence IDs: "+", ".join(advice["citations"])+"\n\nLimitations: "+"; ".join(advice["limitations"])+"\n"
                        result["_skill"]={k:context["skill"][k] for k in ("name","version","sha256","layer")}
                        result["_context"]={"sha256":digest(context),"characters":len(canonical(context)),"budget":24_000,"overlay_version":self.overlay.get("version") if self.overlay else None}
                        validate(stage,result,state)
                        self.db.execute("INSERT INTO artifacts VALUES (?,?,?)", (stage, canonical(result), digest(result)))
                        self.event("stage_completed",stage,artifact_hash=digest(result))
            except Exception as e:
                # Exception class only: request URLs, credentials, and raw source text are not logged.
                with self.transaction():
                    self.event("stage_failed",stage,error_type=type(e).__name__)
                raise
            if stage == until:
                return {"status":"checkpointed", "completed":list(self.artifacts())}
        return {"status":"draft_complete_needs_human_review", "completed":list(self.artifacts())}

    def export(self) -> Path:
        self.verify()
        state = self.artifacts()
        report = state.get("write",{}).get("markdown")
        if report is None:
            raise ResearchError("Writing stage has not completed")
        output = self.directory / "research-draft.md"
        atomic_write(output,redact(report))
        atomic_write(self.directory / "run-summary.json", canonical({"identity":self.identity, "completed":list(state), "evaluation":state.get("evaluate"), "status":"research_draft_needs_review"}))
        return output
