import json
from pathlib import Path
import shutil

import pytest

from ssresearch.safety import ResearchError


def test_relation_metric_requires_both_endpoints():
    from ssresearch.evaluation import relation_metrics
    a={"document_id":"d","predicate":"affiliation","subject":{"start":0,"end":2},"object":{"start":3,"end":5}}
    b={**a,"object":{"start":4,"end":6}}
    assert relation_metrics([a],[b])["f1"]==0
    assert relation_metrics([a],[a])["f1"]==1


def test_explicit_model_orchestration_consumes_stage_context(tmp_path):
    from ssresearch.harness import Run
    root=tmp_path/"study";shutil.copytree(Path(__file__).parents[1]/"examples/demo",root)
    spec=root/"spec.json";data=json.loads(spec.read_text());data["llm"]={"base_url":"http://127.0.0.1:8000/v1","model":"unit-test-double"};spec.write_text(json.dumps(data))
    class ModelDouble:
        def __init__(self):self.stages=[]
        def generate(self,task,evidence,private=True):
            context=json.loads(task)["research_context"]
            self.stages.append(context["stage"])
            assert context["skill"]["name"].startswith("ss-")
            return {"text":"Test advice only","citations":[evidence[0]["id"]],"limitations":["Unit test; no live model call"]}
    model=ModelDouble();run=Run(tmp_path/"run",spec)
    run.execute(model=model);run.approve_design("test");run.execute(model=model)
    assert model.stages==["theory","design","write"]
    assert "Test advice only" in run.export().read_text()
    assert run.artifacts()["evaluate"]["conclusion_consistency"]=="model_advice_needs_expert_review"
    run.close()


def test_asset_materialization_integrity_and_traversal(tmp_path):
    import hashlib,sqlite3
    from ssresearch.assets import materialize
    database=tmp_path/"assets.sqlite";db=sqlite3.connect(database)
    db.executescript('CREATE TABLE files(project_id TEXT,relative_path TEXT,content_hash TEXT); CREATE TABLE blobs(sha256 TEXT,content BLOB);')
    content=b'print("local")\n';sha=hashlib.sha256(content).hexdigest()
    db.execute("INSERT INTO blobs VALUES (?,?)",(sha,content));db.execute("INSERT INTO files VALUES ('a','script.py',?)",(sha,));db.commit()
    assert materialize(database,"a",tmp_path/"good")["files"]==1
    assert (tmp_path/"good/script.py").read_bytes()==content
    db.execute("INSERT INTO files VALUES ('bad','../escape.py',?)",(sha,));db.commit()
    with pytest.raises(ResearchError,match="Unsafe"):materialize(database,"bad",tmp_path/"bad")
    db.close()


def test_all_skills_are_resolvable_and_layered():
    from ssresearch.skills import for_stage,catalog
    from ssresearch.pipeline import STAGES
    assert {s["stage"] for s in catalog()}==set(STAGES)
    assert len({s["layer"] for s in catalog()})==4
    for stage in STAGES:
        skill=for_stage(stage)
        assert skill["sha256"] and skill["instructions"].startswith("---\nname: "+skill["name"])


def test_redaction_preserves_hexadecimal_and_decimal_measurements():
    from ssresearch.safety import redact
    assert redact("0x13812345678 13812345678.32")=="0x13812345678 13812345678.32"
    assert "REDACTED_PHONE" in redact("phone: 13812345678")


def test_asset_path_collision_preserves_first_file(tmp_path):
    import hashlib,sqlite3
    from ssresearch.assets import materialize
    database=tmp_path/"assets.sqlite";db=sqlite3.connect(database)
    db.executescript('CREATE TABLE files(project_id TEXT,relative_path TEXT,content_hash TEXT); CREATE TABLE blobs(sha256 TEXT,content BLOB);')
    for data in (b'first',b'second'):
        sha=hashlib.sha256(data).hexdigest()
        db.execute('INSERT INTO blobs VALUES (?,?)',(sha,data))
        db.execute("INSERT INTO files VALUES ('a','same.py',?)",(sha,))
    db.commit();db.close()
    with pytest.raises(ResearchError,match="collision"):materialize(database,'a',tmp_path/'out')
    assert (tmp_path/'out/same.py').read_bytes()==b'first'
