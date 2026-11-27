"""Build a deterministic, allowlisted source zip after privacy checks."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

from check_release import allowed, candidates, scan


def build(root: Path, output: Path, deny_terms=()):
    root=root.resolve();output=output.resolve()
    report=scan(root,deny_terms)
    if report['status']!='passed':raise ValueError(json.dumps(report,ensure_ascii=False))
    version=re.search(r'^version = "([^"]+)"',(root/'pyproject.toml').read_text(),re.M).group(1)
    prefix='social-science-autoresearch-'+version
    output.mkdir(parents=True,exist_ok=True)
    target=output/(prefix+'-source.zip')
    rows=[]
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for path in sorted(candidates(root)):
            relative=path.relative_to(root)
            if not allowed(relative):continue
            data=path.read_bytes();entry=zipfile.ZipInfo(prefix+'/'+str(relative),(2026,1,1,0,0,0))
            entry.compress_type=zipfile.ZIP_DEFLATED
            entry.external_attr=(0o100755 if path.suffix=='.command' else 0o100644)<<16
            archive.writestr(entry,data)
            rows.append({'path':str(relative),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
        manifest={'version':version,'files':rows,'privacy_scan':report,'private_data_included':False,'git_history_included':False}
        entry=zipfile.ZipInfo(prefix+'/RELEASE-MANIFEST.json',(2026,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED;entry.external_attr=0o100644<<16
        archive.writestr(entry,json.dumps(manifest,ensure_ascii=False,indent=2))
    with zipfile.ZipFile(target) as archive:
        if archive.testzip():raise ValueError('Archive CRC check failed')
        for row in rows:
            if hashlib.sha256(archive.read(prefix+'/'+row['path'])).hexdigest()!=row['sha256']:raise ValueError('Manifest mismatch')
    result={'file':target.name,'version':version,'files':len(rows)+1,'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'crc':'passed'}
    (output/'release-verification.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--denylist',type=Path)
    args=parser.parse_args()
    terms=args.denylist.read_text().splitlines() if args.denylist else []
    print(json.dumps(build(args.root,args.output,terms),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
