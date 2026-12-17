"""Text clustering in plain Python: TF-IDF vectors, agglomerative clustering and the silhouette score.

Task logs are short and repetitive, so average-linkage agglomerative clustering on cosine similarity
works better than k-means here: it needs no number of clusters, and it is deterministic. The
silhouette score reports how clean the groups are: for each task, how much closer it is to its own
group than to the nearest other group (from -1 to 1).
"""

from __future__ import annotations

import math
import random
import re
from collections import Counter

STOPWORDS = set("""a an and are as at be by for from has have in into is it its of on or the their to was were
with about after before up out via per this that these those our my your his her them they we i me""".split())

_TOKEN = re.compile(r"[a-z][a-z0-9']+")

Vector = dict[str, float]


def stem(word: str) -> str:
    word = word.replace("'s", "").strip("'")
    for suf in ("ing", "ies", "ied", "ed", "es", "s"):
        if len(word) > 4 and word.endswith(suf):
            return word[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
    return word


def tokenize(text: str, remove: list[str] | None = None) -> list[str]:
    t = text.lower()
    for phrase in remove or []:
        t = t.replace(phrase, " ")
    return [stem(w) for w in _TOKEN.findall(t) if w not in STOPWORDS and len(w) > 2]


def tfidf(docs: list[list[str]], min_df: int = 2, max_df_ratio: float = 0.5) -> tuple[list[Vector], dict[str, float]]:
    n = len(docs)
    df = Counter(t for d in docs for t in set(d))
    vocab = {t for t, c in df.items() if c >= min_df and c <= max_df_ratio * n}
    idf = {t: math.log((1 + n) / (1 + df[t])) + 1 for t in vocab}
    vectors = []
    for d in docs:
        tf = Counter(t for t in d if t in vocab)
        v = {t: c * idf[t] for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vectors.append({t: x / norm for t, x in v.items()})
    return vectors, idf


def dot(a: Vector, b: Vector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def _centroid(vs: list[Vector]) -> Vector:
    c: Vector = {}
    for v in vs:
        for t, x in v.items():
            c[t] = c.get(t, 0.0) + x
    norm = math.sqrt(sum(x * x for x in c.values())) or 1.0
    return {t: x / norm for t, x in c.items()}


def cluster_patterns(vectors: list[Vector], threshold: float = 0.2, max_patterns: int = 250) -> list[int]:
    """Average-linkage agglomerative clustering on cosine similarity.

    Identical vectors (the same task written the same way) are grouped first, so the work grows with
    the number of distinct patterns, not tasks. Groups keep merging while their average similarity is
    at least `threshold`. Past `max_patterns` distinct patterns, the rarest ones join the nearest group.
    """
    groups: dict[tuple, list[int]] = {}
    for i, v in enumerate(vectors):
        groups.setdefault(tuple(sorted(v.items())), []).append(i)
    keys = sorted(groups, key=lambda k: -len(groups[k]))
    main, rare = keys[:max_patterns], keys[max_patterns:]
    reps = [vectors[groups[k][0]] for k in main]
    weights = [len(groups[k]) for k in main]
    n = len(main)
    sim = [[dot(a, b) for b in reps] for a in reps]
    members = {i: [i] for i in range(n)}
    size = {i: weights[i] for i in range(n)}
    while len(members) > 1:
        best, pair = -1.0, None
        ids = list(members)
        for x in range(len(ids)):
            row = sim[ids[x]]
            for y in range(x + 1, len(ids)):
                if row[ids[y]] > best:
                    best, pair = row[ids[y]], (ids[x], ids[y])
        if best < threshold or pair is None:
            break
        a, b = pair
        for c in members:
            if c not in (a, b):  # Lance-Williams update for average linkage
                s = (size[a] * sim[a][c] + size[b] * sim[b][c]) / (size[a] + size[b])
                sim[a][c] = sim[c][a] = s
        members[a] += members.pop(b)
        size[a] += size.pop(b)
    labels = [0] * len(vectors)
    centroids = {}
    for cid, (root, ms) in enumerate(members.items()):
        for m in ms:
            for i in groups[main[m]]:
                labels[i] = cid
        centroids[cid] = _centroid([reps[m] for m in ms])
    for k in rare:
        v = vectors[groups[k][0]]
        cid = max(centroids, key=lambda c: dot(v, centroids[c]))
        for i in groups[k]:
            labels[i] = cid
    return labels


def silhouette(vectors: list[Vector], labels: list[int], sample: int = 400, seed: int = 0) -> float:
    """Mean silhouette with cosine distance: from -1 to 1, higher means cleaner groups."""
    idx = list(range(len(vectors)))
    if len(idx) > sample:
        idx = sorted(random.Random(seed).sample(idx, sample))
    lab = [labels[i] for i in idx]
    clusters = sorted(set(lab))
    if len(clusters) < 2:
        return 0.0
    vs = [vectors[i] for i in idx]
    total = 0.0
    for i, vi in enumerate(vs):
        sums = {c: 0.0 for c in clusters}
        counts = {c: 0 for c in clusters}
        for j, vj in enumerate(vs):
            if i != j:
                sums[lab[j]] += 1 - dot(vi, vj)
                counts[lab[j]] += 1
        own = lab[i]
        if counts[own] == 0:
            continue
        a = sums[own] / counts[own]
        others = [sums[c] / counts[c] for c in clusters if c != own and counts[c]]
        if not others:
            continue
        b = min(others)
        total += (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return round(total / len(vs), 3)


def medoid(vectors: list[Vector]) -> int:
    """Index of the member most similar to the rest: the most typical task in a group."""
    c = _centroid(vectors)
    return max(range(len(vectors)), key=lambda i: dot(vectors[i], c))


def top_terms(vectors: list[Vector], n: int = 5) -> list[str]:
    c = _centroid(vectors)
    return [t for t, _ in sorted(c.items(), key=lambda x: -x[1])[:n]]
