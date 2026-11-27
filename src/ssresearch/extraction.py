"""PaddleNLP UIE adapter. A real local checkpoint is mandatory; no mock fallback."""
from __future__ import annotations

import json
from pathlib import Path
from threading import Lock

from .safety import ResearchError


def validate_schema(schema):
    count = 0
    def visit(value, depth=0):
        nonlocal count
        count += 1
        if count > 100 or depth > 4:
            raise ResearchError("Extraction schema is too complex")
        if isinstance(value,str):
            if not 1 <= len(value) <= 100:
                raise ResearchError("Invalid schema label")
        elif isinstance(value,list) and value:
            for v in value:
                visit(v,depth+1)
        elif isinstance(value,dict) and value:
            for k,v in value.items():
                visit(k,depth+1)
                visit(v,depth+1)
        else:
            raise ResearchError("Schema must contain labels or relation mappings")
    if not isinstance(schema,(list,dict)):
        raise ResearchError("Schema must be a list or mapping")
    visit(schema)
    return schema


class UIEEngine:
    backend = "paddlenlp-uie-local-checkpoint"

    def __init__(self, model_dir: Path, schema):
        validate_schema(schema)
        self.model_dir = model_dir.resolve()
        required = ["model_state.pdparams", "model_config.json", "vocab.txt"]
        # UIE versions may use config.json rather than model_config.json.
        if not self.model_dir.is_dir() or not (self.model_dir/required[0]).is_file() or not (self.model_dir/"vocab.txt").is_file() or not any((self.model_dir/f).is_file() for f in ("model_config.json","config.json")):
            raise ResearchError("Provide a complete local UIE checkpoint (weights, config, tokenizer vocabulary)")
        try:
            from paddlenlp import Taskflow
        except ImportError as e:
            raise ResearchError("PaddleNLP requires a separately validated compatible Python/Paddle environment") from e
        self.pipeline = Taskflow("information_extraction", task_path=str(self.model_dir), schema=schema, device_id=-1)
        self.lock = Lock()

    def extract(self,text: str):
        with self.lock:
            return self.pipeline(text)


def flatten_uie(result, document_id: str):
    """Keep entity and relation offsets; UIE character offsets refer to extracted text."""
    entities,relations = [],[]
    for item in result:
        for label,spans in item.items():
            for span in spans:
                if "start" not in span or "end" not in span:
                    continue
                entity = {"document_id":document_id,"label":label,"start":span["start"],"end":span["end"],"text":span.get("text","")}
                entities.append(entity)
                for predicate,objects in span.get("relations",{}).items():
                    for obj in objects:
                        if "start" in obj and "end" in obj:
                            relations.append({"document_id":document_id,"subject":{"start":span["start"],"end":span["end"],"label":label},"predicate":predicate,"object":{"start":obj["start"],"end":obj["end"],"text":obj.get("text","")}})
    return {"entities":entities,"relations":relations}
