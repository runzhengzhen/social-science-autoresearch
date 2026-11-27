from __future__ import annotations

from collections import Counter
import csv
import math
from pathlib import Path
import random
import statistics

from .safety import ResearchError


def numeric_summary(path: Path, columns: list[str], seed=42) -> dict:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if len(set(columns)) != len(columns) or not columns:
            raise ResearchError("Declare unique numeric columns")
        if not set(columns).issubset(reader.fieldnames or []):
            raise ResearchError("Requested numeric columns are absent")
        rows = []
        for row in reader:
            rows.append(row)
            if len(rows) > 100_000:
                raise ResearchError("CSV exceeds 100,000 rows")
    result = {}
    for name in columns:
        values, missing = [], 0
        for row in rows:
            raw = row.get(name, "")
            if raw is None or not raw.strip():
                missing += 1
                continue
            try:
                number = float(raw)
            except ValueError as e:
                raise ResearchError(f"Non-numeric value in declared numeric column {name}") from e
            if not math.isfinite(number):
                raise ResearchError("Non-finite numeric value")
            values.append(number)
        ci = None
        if len(values) >= 2:
            rng = random.Random(seed)
            # Bounded resampling: at most one million sampled values per column.
            resamples = min(1000, max(10, 1_000_000 // len(values)))
            means = sorted(statistics.mean(rng.choices(values, k=len(values))) for _ in range(resamples))
            ci = [means[int(.025*(resamples-1))], means[int(.975*(resamples-1))]]
        result[name] = {"n":len(values), "missing":missing, "mean":statistics.mean(values) if values else None, "sd":statistics.stdev(values) if len(values)>1 else None, "median":statistics.median(values) if values else None, "bootstrap_mean_ci95":ci}
    return {"rows":len(rows), "columns":result, "seed":seed, "assumptions":["Descriptive statistics; no causal identification", "Bootstrap assumes independent, representative observations; invalid for unmodeled clustered samples"], "status":"computed"}


def qualitative_code(chunks: list[dict], codebook: dict[str, list[str]]) -> dict:
    if not isinstance(codebook, dict) or not all(isinstance(k, str) and isinstance(v, list) and v and all(isinstance(w, str) and w for w in v) for k,v in codebook.items()):
        raise ResearchError("Codebook maps labels to nonempty keyword lists")
    codes, unmatched = [], []
    for chunk in chunks:
        initial = []
        for label, keywords in codebook.items():
            hits = [word for word in keywords if word.casefold() in chunk["text"].casefold()]
            if hits:
                initial.append({"code":label, "matched_terms":hits})
        codes.append({"chunk_id":chunk["id"], "source_id":chunk["source_id"], "initial_codes":initial, "review_status":"needs_human_review"})
        if not initial:
            unmatched.append(chunk["id"])
    counts = Counter(c["code"] for row in codes for c in row["initial_codes"])
    from .gtflow_saturation import saturation_suite
    return {"codes":codes, "counts":dict(counts), "uncoded_chunks":unmatched, "code_novelty":saturation_suite(codes), "novelty_provenance":"GTFlow MIT diagnostic; not proof of theoretical saturation", "method":"deductive keyword-assisted coding", "limitations":["No autonomous grounded theory claim", "Keyword matching does not establish conceptual validity or theoretical saturation"]}


def agreement(left: list[str], right: list[str]) -> dict:
    if not left or len(left) != len(right):
        raise ResearchError("Two coders must annotate the same nonempty units")
    n = len(left)
    observed = sum(a==b for a,b in zip(left,right)) / n
    a, b = Counter(left), Counter(right)
    expected = sum(a[k]*b[k] for k in a.keys()|b.keys()) / n**2
    return {"n":n, "agreement":observed, "cohen_kappa":(observed-expected)/(1-expected) if expected<1 else None, "unit":"one categorical label per shared coding unit"}
