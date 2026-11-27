import importlib.util
from pathlib import Path
import sys


TOOL=Path(__file__).resolve().parents[1]/'tools/check_release.py'
spec=importlib.util.spec_from_file_location('release_check',TOOL)
checker=importlib.util.module_from_spec(spec);spec.loader.exec_module(checker)


def test_detects_private_paths_and_secret_without_echoing_value():
    private_path='/'+'Users'+'/'+'example-person'+'/project'
    credential='sk-'+('X'*30)
    findings=checker.inspect_text(private_path+'\n'+credential,'example.py')
    assert {f['rule'] for f in findings}=={'private_home_path','live_token'}
    assert all('value' not in f for f in findings)


def test_unknown_file_and_symlink_cannot_enter_release(tmp_path):
    (tmp_path/'README.md').write_text('safe')
    (tmp_path/'customer-notes.txt').write_text('private')
    (tmp_path/'external').symlink_to(tmp_path/'README.md')
    report=checker.scan(tmp_path)
    assert report['status']=='blocked'
    assert {f['rule'] for f in report['findings']}=={'not_in_public_allowlist','symlink'}


def test_optional_private_identity_list_checks_names_and_content(tmp_path):
    (tmp_path/'README.md').write_text('internal-personal-alias')
    report=checker.scan(tmp_path,['internal-personal-alias'])
    assert report['status']=='blocked'
    assert report['findings'][0]['rule']=='private_identity_denylist'


def test_third_party_notice_is_preserved_without_exposing_personal_email_elsewhere():
    email='author'+'@'+'upstream.invalid'
    assert checker.inspect_text(email,'LICENSES/upstream.txt')==[]
    assert checker.inspect_text(email,'README.md')[0]['rule']=='personal_email'


def test_release_is_repeatable_and_excludes_private_runtime_files(tmp_path):
    sys.path.insert(0,str(TOOL.parent))
    try:
        import build_release
        source=tmp_path/'source';source.mkdir()
        (source/'pyproject.toml').write_text('version = "1.0.0"\n')
        (source/'README.md').write_text('Public source')
        (source/'private').mkdir();(source/'private/notes.txt').write_text('Never distribute this')
        first=build_release.build(source,tmp_path/'dist')['sha256']
        assert first==build_release.build(source,tmp_path/'dist')['sha256']
        import zipfile
        with zipfile.ZipFile(tmp_path/'dist/social-science-autoresearch-1.0.0-source.zip') as archive:
            assert not any('private' in n for n in archive.namelist())
    finally:
        sys.path.remove(str(TOOL.parent))
