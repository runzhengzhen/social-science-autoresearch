"""Compare frozen topic runs with explicit topic and document alignment."""
from __future__ import annotations

from collections import Counter
import math
from .topic_metrics import rbo


def finite_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def cosine(left, right):
    if not isinstance(left, (list, tuple)) or not isinstance(right, (list, tuple)) or not left or len(left) != len(right) or any(not finite_number(x) for x in [*left, *right]):
        raise ValueError("Centroids need matching nonempty finite vectors")
    left_scale, right_scale = max(map(abs, left)), max(map(abs, right))
    if not left_scale or not right_scale:
        return 0.0
    a, b = [x/left_scale for x in left], [x/right_scale for x in right]
    value = math.fsum(x*y for x,y in zip(a,b)) / (math.hypot(*a) * math.hypot(*b))
    return max(-1.0, min(1.0, value))


def maximum_assignment(scores):
    """Rectangular Hungarian assignment, deterministic O(n^2*m), n <= m."""
    if not scores or not scores[0]:
        return []
    width = len(scores[0])
    if any(len(row) != width or any(not math.isfinite(v) for v in row) for row in scores):
        raise ValueError("Assignment matrix must be rectangular and finite")
    if len(scores) > width:
        return sorted((j, i) for i, j in maximum_assignment([list(row) for row in zip(*scores)]))
    n, m = len(scores), width
    u, v, p, way = [0.]*(n+1), [0.]*(m+1), [0]*(m+1), [0]*(m+1)
    for i in range(1, n+1):
        p[0] = i
        j0 = 0
        minimum, used = [math.inf]*(m+1), [False]*(m+1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], math.inf, 0
            for j in range(1, m+1):
                if used[j]:
                    continue
                current = -scores[i0-1][j-1] - u[i0] - v[j]
                if current < minimum[j]:
                    minimum[j], way[j] = current, j0
                if minimum[j] < delta:
                    delta, j1 = minimum[j], j
            for j in range(m+1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minimum[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    return sorted((p[j]-1, j-1) for j in range(1, m+1) if p[j])


def assignment_metrics(left, right):
    if not left or len(left) != len(right):
        raise ValueError("Assignments require matching nonempty document sets")
    a, b, joint = Counter(left), Counter(right), Counter(zip(left, right))
    n = len(left)
    choose2 = lambda k: k*(k-1)/2
    total = choose2(n)
    observed = sum(choose2(k) for k in joint.values())
    sum_a, sum_b = sum(map(choose2,a.values())), sum(map(choose2,b.values()))
    expected = sum_a*sum_b/total if total else 0
    denominator = (sum_a+sum_b)/2 - expected
    ari = (observed-expected)/denominator if denominator else 1.0
    entropy = lambda counts: -sum(k/n*math.log(k/n) for k in counts)
    mi = sum(k/n*math.log(k*n/(a[x]*b[y])) for (x,y),k in joint.items())
    h = (entropy(a.values())+entropy(b.values()))/2
    return {"ari": ari, "nmi": mi/h if h else 1.0, "nmi_normalization": "arithmetic"}


def validate_run(run):
    if not isinstance(run, dict):
        raise ValueError("A topic run must be an object")
    topics = run.get("topics")
    if not isinstance(topics, list) or not topics or any(not isinstance(t, dict) for t in topics):
        raise ValueError("Each run needs a nonempty topics array")
    ids = [t.get("id") for t in topics]
    if any(not isinstance(i,str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Topic IDs must be unique nonempty strings")
    for topic in topics:
        rbo(topic.get("terms", []), topic.get("terms", []))
        cosine(topic.get("centroid", []), topic.get("centroid", []))
    docs = run.get("document_ids")
    if docs is not None:
        if not isinstance(docs,list) or not docs or any(not isinstance(d,str) or not d for d in docs) or len(set(docs)) != len(docs):
            raise ValueError("Document IDs must be unique nonempty strings")
        if "probabilities" in run:
            matrix = run["probabilities"]
            if not isinstance(matrix, list) or len(matrix) != len(docs) or any(not isinstance(row, list) or len(row) != len(topics) or any(not finite_number(x) or x<0 for x in row) or not 0 < sum(row) < math.inf for row in matrix):
                raise ValueError("Probabilities require a nonnegative nonzero row per document and column per topic")
        if "labels" in run and (not isinstance(run["labels"], list) or len(run["labels"]) != len(docs) or any(type(x) not in (str,int) for x in run["labels"])):
            raise ValueError("Labels require one string/integer per document")
    elif "labels" in run or "probabilities" in run:
        raise ValueError("Document IDs are required with labels or probabilities")


def compare_runs(left, right, weights=None):
    validate_run(left); validate_run(right)
    weights = {"rbo": .35, "jaccard": .15, "centroid": .5} if weights is None else weights
    if not isinstance(weights, dict) or set(weights) != {"rbo", "jaccard", "centroid"} or any(not finite_number(v) or v<0 for v in weights.values()) or not 0 < sum(weights.values()) < math.inf:
        raise ValueError("Use nonnegative finite rbo/jaccard/centroid weights with positive sum")
    total_weight = sum(weights.values())
    weights = {k:v/total_weight for k,v in weights.items()}
    values, components = [], {}
    for i,a in enumerate(left["topics"]):
        row = []
        for j,b in enumerate(right["topics"]):
            union = set(a["terms"]) | set(b["terms"])
            scores = {"rbo": rbo(a["terms"],b["terms"]),
                      "jaccard": len(set(a["terms"]) & set(b["terms"]))/len(union) if union else 0.,
                      "centroid": cosine(a["centroid"],b["centroid"])}
            score = sum(scores[k]*weights[k] for k in weights)
            components[i,j] = {**scores,"combined":score}
            row.append(score)
        values.append(row)
    pairs = maximum_assignment(values)
    matches = [{"left_topic": left["topics"][i]["id"], "right_topic": right["topics"][j]["id"], **components[i,j]} for i,j in pairs]
    result = {"matches":matches,"weights":weights,"mean_similarity":sum(m["combined"] for m in matches)/len(matches),
              "coverage":len(matches)/max(len(left["topics"]),len(right["topics"])),"matching":"maximum_weight_one_to_one"}
    if "document_ids" in left or "document_ids" in right:
        if set(left.get("document_ids",[])) != set(right.get("document_ids",[])):
            raise ValueError("Run document sets must match exactly")
        order = {d:i for i,d in enumerate(right["document_ids"])}
        right_order = [order[d] for d in left["document_ids"]]
        result["documents_compared"] = len(right_order)
        if "labels" in left and "labels" in right:
            result["assignments"] = assignment_metrics(left["labels"],[right["labels"][j] for j in right_order])
        if "probabilities" in left and "probabilities" in right:
            cosines, divergences, mass_l, mass_r = [],[],[],[]
            for n,j in enumerate(right_order):
                lrow,rrow = left["probabilities"][n],right["probabilities"][j]
                a,b = [lrow[i] for i,_ in pairs],[rrow[k] for _,k in pairs]
                mass_l.append(sum(a)/sum(lrow));mass_r.append(sum(b)/sum(rrow))
                if not sum(a) or not sum(b):
                    continue
                a,b = [v/sum(a) for v in a],[v/sum(b) for v in b]
                middle = [(x+y)/2 for x,y in zip(a,b)]
                kl = lambda p: sum(x*math.log2(x/m) for x,m in zip(p,middle) if x)
                cosines.append(cosine(a,b));divergences.append((kl(a)+kl(b))/2)
            result["distributions"] = {"cosine":sum(cosines)/len(cosines) if cosines else None,
                "js_divergence_bits":sum(divergences)/len(divergences) if divergences else None,
                "documents_scored":len(cosines),"zero_matched_mass_documents":len(right_order)-len(cosines),
                "mean_retained_mass_left":sum(mass_l)/len(mass_l),"mean_retained_mass_right":sum(mass_r)/len(mass_r)}
    return result
