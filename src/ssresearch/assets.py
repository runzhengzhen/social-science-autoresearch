"""Read and materialize the private content-addressed source library safely."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3

from .safety import ResearchError, private_directory


def list_assets(database: Path):
    with sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True) as db:
        return [dict(zip(("id","name","files","category","review"),row)) for row in db.execute("SELECT id,name,files,category,review FROM projects ORDER BY category,name")]


def materialize(database: Path, project_id: str, output: Path):
    private_directory(output)
    if any(output.iterdir()):
        raise ResearchError("Materialization destination must be empty")
    with sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True) as db:
        rows=db.execute("SELECT relative_path,content_hash FROM files WHERE project_id=? AND content_hash IS NOT NULL",(project_id,)).fetchall()
        if not rows:
            raise ResearchError("No copied source files for this asset")
        for relative,sha in rows:
            path=Path(relative)
            target=(output/path).resolve()
            if path.is_absolute() or output.resolve() not in target.parents:
                raise ResearchError("Unsafe path in asset index")
            row=db.execute("SELECT content FROM blobs WHERE sha256=?",(sha,)).fetchone()
            if row is None or hashlib.sha256(row[0]).hexdigest()!=sha:
                raise ResearchError("Source blob integrity failure")
            target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            if target.exists():
                if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=sha:
                    raise ResearchError("Source path collision; existing output was preserved")
            else:
                target.write_bytes(row[0])
            target.chmod(0o600)
    return {"project_id":project_id,"files":len(rows),"execution":"not_performed","notice":"Review redaction changes, missing data/dependencies and original licenses before execution or redistribution"}
