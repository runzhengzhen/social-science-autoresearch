"""Doccano entity/relation preparation; splits by document before expanding prompts."""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import random

from .safety import ResearchError, canonical, digest, file_hash, private_directory, reject_symlink_path, write_new_file


def prepare_doccano(path: Path, output: Path, seed=42) -> dict:
    reject_symlink_path(output)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ResearchError("Use a new or empty training output directory")
    if path.stat().st_size>20_000_000:
        raise ResearchError("Annotation file exceeds 20 MB")
    groups = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        text = row.get("text")
        if not isinstance(text,str) or not text:
            raise ResearchError("Each annotation requires nonempty text")
        entities = row.get("entities")
        if entities is None:
            entities = [{"id":i,"start_offset":a,"end_offset":b,"label":c} for i,(a,b,c) in enumerate(row.get("label",[]))]
        by_id, by_prompt = {},defaultdict(list)
        for entity in entities:
            a,b,label = entity.get("start_offset"),entity.get("end_offset"),entity.get("label")
            if type(a) is not int or type(b) is not int or not 0<=a<b<=len(text) or not isinstance(label,str) or not label:
                raise ResearchError("Invalid Doccano entity span")
            item={"text":text[a:b],"start":a,"end":b}
            by_prompt[label].append(item)
            if entity.get("id") in by_id:
                raise ResearchError("Duplicate Doccano entity ID")
            by_id[entity.get("id")] = item
        for relation in row.get("relations",[]):
            subject,obj = by_id.get(relation.get("from_id")),by_id.get(relation.get("to_id"))
            predicate = relation.get("type")
            if subject is None or obj is None or not isinstance(predicate,str) or not predicate:
                raise ResearchError("Invalid Doccano relation")
            by_prompt[subject["text"]+"的"+predicate].append(obj)
        for prompt,spans in by_prompt.items():
            groups[digest(text)].append({"content":text,"prompt":prompt,"result_list":spans})
        if not by_prompt:
            groups[digest(text)]  # Preserve unlabeled-document accounting.
    keys=sorted(groups)
    if len(keys)<3:
        raise ResearchError("At least three unique documents required for train/dev/test separation")
    random.Random(seed).shuffle(keys)
    n_test=max(1,int(len(keys)*.1)); n_dev=max(1,int(len(keys)*.1))
    splits={"test":keys[:n_test],"dev":keys[n_test:n_test+n_dev],"train":keys[n_test+n_dev:]}
    private_directory(output)
    manifest={"seed":seed,"source_sha256":file_hash(path),"split_unit":"sha256 of canonical JSON string of original document text", "splits":{},"warnings":["Entity/relation F1 must be evaluated separately", "Add reviewed negative prompts before production training", "Identical subject text within one document may require disambiguation"]}
    for split,ids in splits.items():
        rows=[r for key in ids for r in groups[key]]
        write_new_file(output/(split+".txt"),"".join(canonical(r)+"\n" for r in rows))
        manifest["splits"][split]={"document_hashes":ids,"documents":len(ids),"prompt_examples":len(rows)}
    write_new_file(output/"manifest.json",canonical(manifest))
    return manifest
