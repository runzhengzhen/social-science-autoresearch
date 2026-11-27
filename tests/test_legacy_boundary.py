import ast
from pathlib import Path
import types
from unittest.mock import patch

import pytest

from ssresearch.legacy_reading import runtime
from ssresearch.safety import ResearchError


def test_network_is_never_enabled_by_a_key_alone(tmp_path, monkeypatch):
    source=tmp_path/'papers';source.mkdir()
    monkeypatch.setenv('DEEPSEEK_API_KEY','synthetic-unit-test')
    with patch.object(runtime.importlib,'import_module') as load:
        with pytest.raises(ResearchError,match='allow-network'):
            runtime.run_legacy('ai-policy',source,tmp_path/'output',model='test-model')
        load.assert_not_called()
    assert not (tmp_path/'output').exists()


def test_existing_results_and_input_ancestor_are_protected(tmp_path):
    source=tmp_path/'paper.md';source.write_text('# synthetic input')
    out=tmp_path/'output';out.mkdir();keep=out/'keep.md';keep.write_text('keep')
    with pytest.raises(ResearchError,match='fresh empty'):
        runtime.run_legacy('markdown-word',source,out)
    with pytest.raises(ResearchError,match='outside'):
        runtime.run_legacy('markdown-word',source,tmp_path)
    assert keep.read_text()=='keep'


def test_local_conversion_does_not_require_model_or_key(tmp_path):
    source=tmp_path/'paper.md';source.write_text('# synthetic input')
    def convert():
        assert runtime.legacy_input()==source
        assert runtime.legacy_model() is None
        (runtime.legacy_output()/'result.txt').write_text('converted')
    with patch.object(runtime.importlib,'import_module',return_value=types.SimpleNamespace(main=convert)):
        result=runtime.run_legacy('markdown-word',source,tmp_path/'out')
    assert result['network_enabled'] is False
    with pytest.raises(ResearchError):runtime.legacy_input()


def test_bad_endpoint_or_missing_credentials_fails_before_import(tmp_path, monkeypatch):
    source=tmp_path/'papers';source.mkdir()
    monkeypatch.delenv('DEEPSEEK_API_KEY',raising=False)
    with patch.object(runtime.importlib,'import_module') as load:
        with pytest.raises(ResearchError,match='HTTPS'):
            runtime.run_legacy('ai-policy',source,tmp_path/'out',allow_network=True,model='test',base_url='http://remote.invalid')
        with pytest.raises(ResearchError,match='DEEPSEEK_API_KEY'):
            runtime.run_legacy('ai-policy',source,tmp_path/'out',allow_network=True,model='test')
        load.assert_not_called()


def test_configuration_cannot_leak_between_runs(tmp_path, monkeypatch):
    source=tmp_path/'papers';source.mkdir()
    monkeypatch.setenv('DEEPSEEK_API_KEY','synthetic-unit-test')
    observed=[]
    def run():observed.append(runtime.legacy_output())
    with patch.object(runtime.importlib,'import_module',return_value=types.SimpleNamespace(main=run)):
        for n in (1,2):runtime.run_legacy('ai-policy',source,tmp_path/str(n),allow_network=True,model='test')
    assert observed==[tmp_path/'1',tmp_path/'2']


def test_migrated_book_setup_does_not_clear_saved_research(tmp_path):
    source=Path(runtime.__file__).with_name('read_books.py')
    tree=ast.parse(source.read_text())
    setup=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='setup_directories')
    namespace={k:tmp_path/k for k in ('PDF_DIR','KNOWLEDGE_DIR','SUMMARIES_DIR')}
    for folder in namespace.values():folder.mkdir();(folder/'keep.txt').write_text('keep')
    exec(compile(ast.Module(body=[setup],type_ignores=[]),str(source),'exec'),namespace)
    namespace['setup_directories']()
    assert all((folder/'keep.txt').read_text()=='keep' for folder in namespace.values() if isinstance(folder,Path))
