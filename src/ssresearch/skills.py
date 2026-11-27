from __future__ import annotations

import json
from pathlib import Path

from .safety import ResearchError, file_hash

ROOT=Path(__file__).parent/"skills"


def catalog():
    return json.loads((ROOT/"registry.json").read_text(encoding="utf-8"))["skills"]


def for_stage(stage):
    matches=[s for s in catalog() if s["stage"]==stage]
    if len(matches)!=1:
        raise ResearchError("Each stage must resolve to one registered skill")
    record=matches[0]
    path=ROOT/record["name"]/"SKILL.md"
    return {**record,"sha256":file_hash(path),"instructions":path.read_text(encoding="utf-8")}


def bounded_context(question, state, stage, overlay=None, budget=24_000):
    """Goal + method + provenance + compact memory, within a character budget."""
    skill=for_stage(stage)
    context={"goal":question,"stage":stage,"skill":skill,"completed":list(state),"decisions":state.get("design",{}),"source_ids":[s["id"] for s in state.get("literature",{}).get("sources",[])],"advisory_overlay":overlay}
    from .safety import canonical
    if len(canonical(context))>budget:
        raise ResearchError("Context budget exceeded; narrow the research scope")
    return context
