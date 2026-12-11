"""Fail a public release on private paths, credential patterns or unapproved files."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

ROOT_FILES={"LICENSE","NOTICE","README.md","THIRD_PARTY_NOTICES.md","CONTRIBUTING.md",
            "SECURITY.md","PORTFOLIO.md","pyproject.toml","MANIFEST.in","requirements-verified.txt",
            "启动演示.command",".gitignore",".gitattributes",".env.example"}
DIRECTORIES={"src","tests","docs","examples","tools","LICENSES",".github","integrations"}
SUFFIXES={".py",".md",".txt",".json",".jsonl",".csv",".yml",".yaml",".toml"}
RUNTIME_DIRS={".git",".venv","venv","__pycache__",".pytest_cache","build","dist","private","runs"}
PATTERNS={
    "private_home_path":re.compile(r"/(?:Users|home)/[A-Za-z0-9_.-]+|[A-Z]:\\{1,2}Users\\{1,2}[A-Za-z0-9_.-]+"),
    "live_token":re.compile(r"sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16}"),
    "private_key":re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "url_embedded_credentials":re.compile(r"https?://[^\s/'\"]+:[^\s/'\"]+@"),
    "literal_credential":re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[=:]\s*['\"]([a-z0-9_+/=.-]{16,})['\"]"),
    "personal_email":re.compile(r"(?<![\w.-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,200}\.[A-Za-z]{2,24}"),
}


def candidates(root: Path):
    import os
    for base,dirs,names in os.walk(root,followlinks=False):
        for name in list(dirs):
            path=Path(base)/name
            if name in RUNTIME_DIRS or name.endswith('.egg-info'):dirs.remove(name)
            elif path.is_symlink():
                yield path
                dirs.remove(name)
        for name in names:
            if name != ".git":yield Path(base)/name


def allowed(relative: Path):
    if len(relative.parts)==1:return relative.name in ROOT_FILES
    return relative.parts[0] in DIRECTORIES and relative.suffix.lower() in SUFFIXES


def inspect_text(text: str, relative: str, deny_terms=()):
    findings=[]
    for label,pattern in PATTERNS.items():
        # Third-party legal texts may legitimately contain their authors' public email addresses.
        if label=='personal_email' and (relative.startswith('LICENSES/') or '/notices/' in relative):continue
        for match in pattern.finditer(text):
            if label=='personal_email' and match.group().endswith(('@example.com','@example.org','@example.invalid')):continue
            findings.append({'path':relative,'rule':label,'line':text.count('\n',0,match.start())+1})
    lower=text.casefold()
    for term in deny_terms:
        if term.strip() and term.casefold() in lower:findings.append({'path':relative,'rule':'private_identity_denylist'})
    return findings


def scan(root: Path, deny_terms=()):
    root=root.resolve();findings=[];files=[]
    for path in sorted(candidates(root)):
        relative=path.relative_to(root)
        if path.is_symlink():findings.append({'path':str(relative),'rule':'symlink'});continue
        if not allowed(relative):findings.append({'path':str(relative),'rule':'not_in_public_allowlist'});continue
        if any(t.casefold() in str(relative).casefold() for t in deny_terms if t.strip()):
            findings.append({'path':str(relative),'rule':'private_identity_filename'})
        try:text=path.read_text(encoding='utf-8')
        except UnicodeError:
            findings.append({'path':str(relative),'rule':'binary_or_non_utf8'});continue
        findings.extend(inspect_text(text,str(relative),deny_terms))
        files.append(str(relative))
    return {'status':'passed' if not findings else 'blocked','files_scanned':len(files),'findings':findings,
            'scope':'Allowlisted release source; runtime and build outputs excluded. Pattern checks require final human review.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,nargs='?',default=Path(__file__).resolve().parents[1])
    parser.add_argument('--denylist',type=Path,help='Optional local newline-separated private identifiers; do not commit this file')
    args=parser.parse_args()
    terms=args.denylist.read_text().splitlines() if args.denylist else []
    result=scan(args.root,terms)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['status']=='passed' else 2


if __name__=='__main__':raise SystemExit(main())
