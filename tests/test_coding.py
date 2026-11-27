from copy import deepcopy
import json
from pathlib import Path
import pytest
from ssresearch.coding import suggest, apply_mapping, align_codebook, load_codes
from ssresearch.cli import main
from ssresearch.safety import file_hash


def rows():
    return [{"seg_id":"a","initial_codes":[{"code":"公开 披露","evidence_span":"保留原句","definition":"公开信息"}]},
            {"seg_id":"b","initial_codes":[{"code":"公开披露","evidence_span":"另一段原句"},{"code":"公开披露"}]}]


def test_suggestions_do_not_modify_and_are_not_applied():
    source=rows();before=deepcopy(source)
    result=suggest(source)
    assert source==before
    assert result["suggestions"][0]["suggested_label"]=="公开披露"
    assert result["status"]=="review_required"
    assert "mapping" not in result


def test_reviewed_mapping_retains_labels_evidence_and_chain():
    source=rows();before=deepcopy(source)
    result,changes=apply_mapping(source,{"公开 披露":"公开披露","公开披露":"信息公开"})
    assert source==before
    assert result[0]["initial_codes"][0]["original_code"]=="公开 披露"
    assert result[0]["initial_codes"][0]["evidence_span"]=="保留原句"
    assert result[0]["initial_codes"][0]["code"]=="信息公开"
    assert len(changes)==3


@pytest.mark.parametrize("mapping",[{"missing":"x"},{"公开披露":""},{"公开披露":"公开 披露","公开 披露":"公开披露"}])
def test_invalid_mapping_refused(mapping):
    with pytest.raises(ValueError):apply_mapping(rows(),mapping)


def test_duplicate_segments_refused(tmp_path):
    source=tmp_path/"codes.json"
    source.write_text(json.dumps(rows()+[rows()[0]]))
    with pytest.raises(ValueError,match="unique"):load_codes(source)


def test_align_requires_every_entry_and_preserves_metadata():
    book={"entries":[{"code":"a","positive_examples":["evidence"],"definition":"old"},{"code":"b"}],"custom_version":"v1"}
    edits=[{"old_code":"a","code":"renamed","second_order_theme":"theme","aggregate_dimension":"dimension"},{"old_code":"b","code":"b","second_order_theme":"theme","aggregate_dimension":"dimension"}]
    before=deepcopy(book)
    result=align_codebook(book,edits)
    assert book==before
    assert result["entries"][0]["positive_examples"]==["evidence"]
    assert result["custom_version"]=="v1"
    assert result["second_order_themes"]=={"theme":["renamed","b"]}
    assert result["aggregate_dimensions"]=={"dimension":["theme"]}
    with pytest.raises(ValueError,match="every"):align_codebook(book,edits[:1])
    edits[1]["code"]="renamed"
    with pytest.raises(ValueError,match="unique"):align_codebook(book,edits)


def test_cli_rejects_stale_decisions_and_protects_existing_outputs(tmp_path):
    source=tmp_path/"source.json";source.write_text(json.dumps(rows()))
    mapping=tmp_path/"mapping.json";mapping.write_text(json.dumps({"input_sha256":"wrong","mapping":{"公开 披露":"公开披露"}}))
    output=tmp_path/"output"
    args=["coding","apply","--input",str(source),"--mapping",str(mapping),"--output",str(output),"--reviewer","test"]
    assert main(args)==2 and not output.exists()
    mapping.write_text(json.dumps({"input_sha256":file_hash(source),"mapping":{"公开 披露":"公开披露"}}))
    before=source.read_bytes()
    assert main(args)==0 and source.read_bytes()==before
    audit=json.loads((output/"audit.json").read_text())
    assert audit["reviewer"]=="test" and len(audit["changes"])==1
    assert main(args)==2


def test_synthetic_cli_suggest_and_align(tmp_path):
    base=Path(__file__).parents[1]/"examples/coding"
    assert main(["coding","suggest","--input",str(base/"open_codes.jsonl"),"--output",str(tmp_path/"suggest.json")])==0
    assert main(["coding","align","--codebook",str(base/"codebook.json"),"--edits",str(base/"alignment.json"),"--output",str(tmp_path/"aligned"),"--reviewer","synthetic"] )==0
    assert json.loads((tmp_path/"aligned/codebook.json").read_text())["aggregate_dimensions"]=={"治理机制":["透明度实践","质量控制"]}
