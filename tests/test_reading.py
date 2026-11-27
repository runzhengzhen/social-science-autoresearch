import json
from pathlib import Path
from unittest.mock import patch

import pytest

from ssresearch.reading import import_reading,inspect_reading,search_reading
from ssresearch.safety import ResearchError


def fixture(root):
    for folder,key in [('paper_analysis','points'),('foreign_policy_analysis','knowledge'),('science_knowledge_analysis','knowledge')]:
        d=root/folder/'knowledge_bases';d.mkdir(parents=True)
        (d/'paper.json').write_text(json.dumps({'paper':folder,key:['已有知识点一','已有知识点二']},ensure_ascii=False))
    # If imported/executed this script would fail; inspection must only parse it.
    (root/'read_books.py').write_text('raise RuntimeError("Do not execute legacy scripts")\ndef process_page(): pass\n')


def test_preserves_all_local_layouts_and_versions(tmp_path):
    root=tmp_path/'legacy';root.mkdir();fixture(root)
    report=inspect_reading(root)
    assert report['knowledge_files']==3 and report['knowledge_points']==6
    assert report['layouts']=={'knowledge':2,'points':1}
    assert report['scripts'][0]['functions']==['process_page']


def test_import_is_local_and_preserves_source_bytes(tmp_path):
    root=tmp_path/'legacy';root.mkdir();fixture(root)
    before={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}
    with patch('ssresearch.providers.urlopen') as network:
        report=import_reading(root,tmp_path/'import',question='已有阅读材料包含哪些研究议题？',batch_size=2)
        network.assert_not_called()
    assert report['documents']==3 and len(report['batches'])==2
    assert before=={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}
    assert all('kind' in s for s in json.loads((tmp_path/'import/spec-001.json').read_text())['sources'])


def test_existing_generated_cache_is_not_promoted_to_verified_paper(tmp_path):
    from ssresearch.harness import Run
    root=tmp_path/'legacy';root.mkdir();fixture(root)
    output=tmp_path/'import';import_reading(root,output,question='已有阅读材料包含哪些研究议题？')
    run=Run(tmp_path/'run',output/'spec-001.json');run.execute(until='literature')
    for source in run.artifacts()['literature']['sources']:
        assert source['verification']=='legacy_model_generated_cache_not_original_evidence'
        assert source['original_pdf_pages']=='unknown'
    assert all(c['page_locator']=='imported_text_page_not_original_pdf' for c in run.artifacts()['literature']['chunks'])
    run.execute()
    run.approve_design('test-reviewer')
    run.execute()
    draft=run.export().read_text()
    assert '模型生成的阅读缓存' in draft
    assert 'p 定位到导入文本页码' in draft
    assert '原论文页码和论述支持情况列入逐条复核事项' in draft
    assert run.artifacts()['write']['status']=='draft_needs_review'
    run.close()


def test_import_never_overwrites_legacy_or_existing_output(tmp_path):
    root=tmp_path/'legacy';root.mkdir();fixture(root)
    with pytest.raises(ResearchError,match='separate'):import_reading(root,root/'new',question='已有阅读材料包含哪些研究议题？')
    output=tmp_path/'out';output.mkdir();(output/'keep.txt').write_text('preserve')
    with pytest.raises(ResearchError,match='empty'):import_reading(root,output,question='已有阅读材料包含哪些研究议题？')
    assert (output/'keep.txt').read_text()=='preserve'


def test_unrecognized_cache_is_reported_and_never_fabricated(tmp_path):
    root=tmp_path/'legacy';root.mkdir();fixture(root)
    (root/'paper_analysis/knowledge_bases/bad.json').write_text('{"unknown": ["text"]}')
    report=inspect_reading(root)
    assert report['knowledge_files']==3
    assert report['unsupported_json_files']==['paper_analysis/knowledge_bases/bad.json']


def test_literal_search_returns_cache_provenance_without_network(tmp_path):
    root=tmp_path/'legacy';root.mkdir();fixture(root)
    with patch('ssresearch.providers.urlopen') as network:
        report=search_reading(root,'已有知识点一',limit=2)
        network.assert_not_called()
    assert report['total_matches']==3 and len(report['matches'])==2
    assert all(m['point_number']==1 and m['original_pdf_page']=='unknown' for m in report['matches'])
    assert search_reading(root,'不存在的词')['matches']==[]
    with pytest.raises(ResearchError):search_reading(root,' ')


def test_invalid_legacy_python_and_symlinked_cache_are_not_executed_or_followed(tmp_path):
    root=tmp_path/'legacy';root.mkdir();fixture(root)
    (root/'broken.py').write_text('def incomplete(')
    external=tmp_path/'outside'/'knowledge_bases';external.mkdir(parents=True)
    (external/'private.json').write_text(json.dumps({'knowledge':['outside']}))
    (root/'link').symlink_to(external.parent,target_is_directory=True)
    report=inspect_reading(root)
    assert report['knowledge_files']==3
    assert report['script_issues']==[{'path':'broken.py','reason':'SyntaxError'}]
