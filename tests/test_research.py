import copy
import json
from pathlib import Path
import shutil
import sqlite3
from unittest.mock import patch
import zipfile

import pytest

from ssresearch.harness import Run
from ssresearch.safety import ResearchError, contained, digest

EXAMPLE=Path(__file__).parents[1]/"examples/demo"


@pytest.fixture
def study(tmp_path):
    root=tmp_path/"study"
    shutil.copytree(EXAMPLE,root)
    return root/"spec.json",tmp_path/"run"


def complete(study):
    spec,work=study
    run=Run(work,spec)
    assert run.execute()["status"]=="awaiting_design_review"
    run.approve_design("test-reviewer")
    run.execute()
    return run


def test_pipeline_requires_review_and_can_resume_without_duplicate_steps(study):
    run=complete(study)
    assert len(run.artifacts())==10
    original=run.db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    assert run.execute()["status"]=="draft_complete_needs_human_review"
    assert run.db.execute("SELECT COUNT(*) FROM events").fetchone()[0]==original
    state=run.artifacts()
    assert state["quantitative"]["columns"]["convenience"]["mean"]==4.125
    assert state["evaluate"]["citation_reference_validity"]==1
    assert state["mixed"]["integration_status"]=="descriptive_juxtaposition_only"
    assert "synthetic demonstration" in run.export().read_text()
    run.close()


def test_failure_retains_prior_checkpoints_and_successful_retry(study):
    import ssresearch.pipeline as pipeline
    run=Run(study[1],study[0]);run.execute();run.approve_design("test")
    original=pipeline.perform
    def failing(stage,*args):
        if stage=="qualitative":raise ResearchError("controlled failure")
        return original(stage,*args)
    with patch.object(pipeline,"perform",failing),pytest.raises(ResearchError):run.execute()
    assert "quantitative" in run.artifacts() and "qualitative" not in run.artifacts()
    assert run.verify()
    run.execute()
    assert "evaluate" in run.artifacts()
    assert any(json.loads(r[0])["kind"]=="stage_failed" for r in run.db.execute("SELECT body FROM events"))
    run.close()


def test_changed_input_refuses_old_run(study):
    run=Run(study[1],study[0]);run.execute(until="question");run.close()
    (study[0].parent/"interview-a.txt").write_text("Changed evidence")
    with pytest.raises(ResearchError,match="drift"):Run(study[1],study[0])


def test_changed_input_during_execution_is_detected(study):
    run=Run(study[1],study[0]);run.execute(until="question")
    (study[0].parent/"interview-a.txt").write_text("Changed evidence")
    with pytest.raises(ResearchError,match="changed"):run.execute()
    assert list(run.artifacts())==["question"]
    run.close()


def test_modified_checkpoint_is_rejected(study):
    run=Run(study[1],study[0]);run.execute(until="question")
    run.db.execute("UPDATE artifacts SET body='{}'")
    with pytest.raises(ResearchError,match="Checkpoint"):run.verify()
    run.close()


def test_modified_event_is_rejected(study):
    run=Run(study[1],study[0]);run.db.execute("UPDATE events SET previous='bad'")
    with pytest.raises(ResearchError,match="Event"):run.verify()
    run.close()


def test_concurrent_writer_is_rejected(study):
    run=Run(study[1],study[0])
    second=sqlite3.connect(study[1]/"run.db",isolation_level=None)
    second.execute("BEGIN IMMEDIATE")
    with pytest.raises(ResearchError,match="Another writer"):
        with run.transaction():pass
    second.rollback();second.close();run.close()


def test_spec_cannot_escape_root(study,tmp_path):
    (tmp_path/"outside.txt").write_text("private")
    spec=json.loads(study[0].read_text());spec["sources"][0]["path"]="../outside.txt"
    study[0].write_text(json.dumps(spec))
    with pytest.raises(ResearchError,match="escapes"):Run(study[1],study[0])


def test_symlink_cannot_escape_root(tmp_path):
    root=tmp_path/"project";root.mkdir();(tmp_path/"private.txt").write_text("private")
    (root/"input.txt").symlink_to(tmp_path/"private.txt")
    with pytest.raises(ResearchError):contained(root,"input.txt")


def test_export_rejects_symlink(study,tmp_path):
    run=complete(study)
    victim=tmp_path/"victim";victim.write_text("preserve")
    (study[1]/"research-draft.md").symlink_to(victim)
    with pytest.raises(ResearchError,match="symlink"):run.export()
    assert victim.read_text()=="preserve"
    run.close()


def test_hallucinated_citations_rejected():
    from ssresearch.pipeline import validate
    with pytest.raises(ResearchError,match="unsupported"):
        validate("write",{"claims":[{"text":"invented","citations":["absent"]}]},{"literature":{"chunks":[]}})


def test_wrong_quote_with_real_id_rejected():
    from ssresearch.pipeline import validate
    with pytest.raises(ResearchError,match="does not match"):
        validate("write",{"claims":[{"text":"invented","citations":["c1"],"kind":"source_excerpt"}]},{"literature":{"chunks":[{"id":"c1","text":"original"}]}})


@pytest.mark.parametrize("question,book",[("医院知识传播中的专业信任如何形成？",{"信任":["信任"]}),("课堂数字学习便利性如何影响体验？",{"便利性":["便利"]}),("公共图书馆的信息核验成本如何变化？",{"核验":["核验"]})])
def test_synthetic_cross_context_contracts(study,question,book):
    data=json.loads(study[0].read_text());data.update(question=question,codebook=book)
    study[0].write_text(json.dumps(data,ensure_ascii=False))
    run=complete(study)
    assert run.artifacts()["write"]["status"]=="draft_needs_review"
    assert run.artifacts()["evaluate"]["citation_reference_validity"]==1
    run.close()


def test_wps_ooxml_and_legacy_detection(tmp_path):
    from ssresearch.documents import read_document
    path=tmp_path/"sample.wps"
    with zipfile.ZipFile(path,"w") as z:
        z.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>研究机构</w:t></w:r></w:p></w:body></w:document>')
    assert read_document(path)["text"]=="研究机构"
    path.write_bytes(b"legacy binary")
    with pytest.raises(ResearchError,match="Legacy binary"):read_document(path)


def test_scan_only_pdf_does_not_silently_succeed(tmp_path):
    from pypdf import PdfWriter
    from ssresearch.documents import read_document
    path=tmp_path/"scan.pdf";writer=PdfWriter();writer.add_blank_page(200,200)
    with path.open("wb") as f:writer.write(f)
    with pytest.raises(ResearchError,match="OCR"):read_document(path)


def test_character_offsets_roundtrip(tmp_path):
    from ssresearch.documents import read_document,chunks
    path=tmp_path/"text.txt";path.write_text("中文证据ABC"*30)
    doc=read_document(path)
    for c in chunks(doc,"s",limit=17):
        assert doc["pages"][c["page"]-1][c["start"]:c["end"]]==c["text"]


def test_non_finite_numeric_values_rejected(tmp_path):
    from ssresearch.methods import numeric_summary
    p=tmp_path/"x.csv";p.write_text("x\nNaN\n")
    with pytest.raises(ResearchError,match="Non-finite"):numeric_summary(p,["x"])


def test_missing_values_not_imputed(tmp_path):
    from ssresearch.methods import numeric_summary
    p=tmp_path/"x.csv";p.write_text("x,y\n1,a\n,b\n3,c\n")
    result=numeric_summary(p,["x"])
    assert result["columns"]["x"]["missing"]==1
    assert result["columns"]["x"]["mean"]==2


def test_kappa_perfect_and_degenerate():
    from ssresearch.methods import agreement
    assert agreement(["a","b"],["a","b"])["cohen_kappa"]==1
    assert agreement(["a","a"],["a","a"])["cohen_kappa"] is None


def test_metric_separates_documents():
    from ssresearch.evaluation import span_metrics
    a={"document_id":"A","label":"institution","start":0,"end":2}
    b={**a,"document_id":"B"}
    score=span_metrics([a],[b])
    assert (score["tp"],score["fp"],score["fn"],score["f1"])==(0,1,1,0)
    assert score["metric"] == "exact-span-and-type micro F1"


def test_empty_gold_cannot_yield_perfect_metric():
    from ssresearch.evaluation import span_metrics
    assert span_metrics([],[])["f1"]==0
    assert span_metrics([],[])["empty_gold"]


def test_train_dev_test_no_document_leakage(tmp_path):
    from ssresearch.training import prepare_doccano
    p=tmp_path/"annotations.jsonl"
    rows=[{"text":f"研究院{i}参与研究","label":[[0,4,"机构"]]} for i in range(10)]
    rows+=rows[:2]
    p.write_text("\n".join(json.dumps(r,ensure_ascii=False) for r in rows))
    report=prepare_doccano(p,tmp_path/"split")
    splits=[set(x["document_hashes"]) for x in report["splits"].values()]
    assert sum(map(len,splits))==10
    assert not (splits[0]&splits[1] or splits[0]&splits[2] or splits[1]&splits[2])


def test_offline_search_does_not_make_network_call():
    from ssresearch.providers import crossref_search
    with patch("ssresearch.providers.urlopen") as network:
        with pytest.raises(ResearchError,match="disabled"):crossref_search("public question")
        network.assert_not_called()


def test_private_model_upload_requires_explicit_enablement():
    from ssresearch.providers import JSONModel
    model=JSONModel("https://example.org/v1","model",allow_network=True)
    with patch("ssresearch.providers.urlopen") as network:
        with pytest.raises(ResearchError,match="Private"):model.generate("question",[],private=True)
        network.assert_not_called()


def test_provider_unsupported_citation_rejected():
    from ssresearch.providers import JSONModel
    model=JSONModel("http://127.0.0.1:1234/v1","model",allow_network=True)
    response={"choices":[{"message":{"content":json.dumps({"text":"claim","citations":["fake"],"limitations":[]})}}]}
    with patch("ssresearch.providers.fetch_json",return_value=response):
        with pytest.raises(ResearchError,match="citations"):model.generate("question",[{"id":"real","text":"data"}],private=False)


def test_api_requires_strong_token():
    from ssresearch.api import create_app
    with pytest.raises(ResearchError,match="token"):create_app(token="short")


def test_api_auth_model_missing_and_path_rejection():
    from ssresearch.api import create_app
    token="unit-test-only-token-1234567890"
    client=create_app(token=token).test_client()
    assert client.post("/v1/extract",json={"text":"test"}).status_code==401
    auth={"Authorization":"Bearer "+token}
    assert client.post("/v1/extract",json={"text":"test"},headers=auth).status_code==503
    assert client.post("/v1/extract",json={"text":"test","path":"/private/file"},headers=auth).status_code==400


def test_api_preserves_relation_offsets_with_explicit_test_double():
    from ssresearch.api import create_app
    class TestDouble:
        backend="unit-test-double-no-model-inference"
        def extract(self,text):
            return [{"作者":[{"start":0,"end":2,"text":"甲乙","relations":{"所属机构":[{"start":3,"end":5,"text":"机构"}]}}]}]
    token="unit-test-only-token-1234567890"
    client=create_app(TestDouble(),token=token).test_client()
    response=client.post("/v1/extract",json={"text":"甲乙在机构"},headers={"Authorization":"Bearer "+token})
    assert response.status_code==200
    assert response.json["result"]["relations"][0]["object"]["start"]==3
    assert response.json["metrics"] is None


def test_promote_rejects_regression_and_dataset_swap(tmp_path):
    from ssresearch.evolution import promote
    baseline={"suite":"frozen","dataset_hash":"same","cases":[{"id":"a","passed":True}]}
    candidate={"id":"recovery","proposed_guidance":"Inspect input schema"}
    regressed={**baseline,"cases":[{"id":"a","passed":False}]}
    with pytest.raises(ResearchError,match="regressions"):promote(candidate,baseline,regressed,tmp_path/"registry","reviewer")
    with pytest.raises(ResearchError,match="frozen dataset"):promote(candidate,baseline,{**baseline,"dataset_hash":"changed"},tmp_path/"registry","reviewer")


def test_promoted_overlay_is_versioned_rollbackable_and_consumed(study,tmp_path):
    from ssresearch.evolution import promote,rollback,active_guidance
    report={"suite":"frozen","dataset_hash":"same","cases":[{"id":"a","passed":True}]}
    registry=tmp_path/"registry"
    a=promote({"id":"recovery-a","proposed_guidance":"Inspect inputs"},report,report,registry,"reviewer")
    b=promote({"id":"recovery-b","proposed_guidance":"Check evidence"},report,report,registry,"reviewer")
    assert active_guidance(registry)["version"]==b["version"]
    rollback(registry,a["version"])
    run=Run(study[1],study[0],registry);run.execute(until="question")
    assert run.artifacts()["question"]["_context"]["overlay_version"]==a["version"]
    run.close()


def test_dream_aggregates_only_failures(study,tmp_path):
    from ssresearch.evolution import dream
    run=Run(study[1],study[0])
    with run.transaction():run.event("stage_failed","qualitative",error_type="ResearchError")
    run.close()
    report=dream([study[1]],tmp_path/"candidate.json")
    assert report["candidates"][0]["occurrences"]==1
    assert not report["automatic_activation"]
