"""Retrieval comparison on named tasks. Uses the frozen snapshot, no downloads."""

import json
import math
import re
import sqlite3
import time
from collections import Counter, defaultdict

from crawler.nexus import Index, fold, matches

# Small development set. Expected IDs are fixed separately from the ranking.
QUERIES = {
    "OIST 实习 Fall": "oist-00ee570879acc8e3",
    "NLnet 资助": "nlnet-e4c3eba90cd9b30f",
    "开源 Google": "gsoc-41f4f8ba98405a8f",
    "CERN 机械 实习": "cern-fdef4d81d06c57e4",
    "DOE SULI": "doe-87074c05f6c2410b",
    "Kyoto 奖学金": "amgen-6588440a3498f4ba",
    "ESA climate training": "esa-148121b4c44a5c48",
    "机器人 实习 thealleninstitute": "board-thealleninstitute-5b72139f95169dde",
    "quantum applications research": "board-queracomputinginc-8bc713595f861d3e",
    "EuroHPC 量子": "ukri-73096d1ca31053a2",
    "climate modeling 实习": "board-thealleninstitute-6101cd47fe43258a",
    "天文馆 征稿": "bjp-astro-a624332918c2c4ba",
}


def tokens(text):
    return set(re.findall(r"[\w]+", fold(text)))


def main():
    index = Index.read()
    docs = {
        i.id: " ".join([i.title, i.organizer, i.kind, i.source, i.field, i.location])
        for i in index.items
    }
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE docs USING fts5(id UNINDEXED,body)")
    db.executemany("INSERT INTO docs VALUES(?,?)", docs.items())
    contexts = defaultdict(Counter)
    for text in docs.values():
        words = tokens(text)
        for word in words:
            contexts[word].update(words - {word})

    def fts(q):
        terms = " OR ".join('"' + w + '"' for w in sorted(tokens(q)))
        return [
            r[0]
            for r in db.execute(
                "SELECT id FROM docs WHERE docs MATCH ? ORDER BY rank,id LIMIT 30", (terms,)
            )
        ]

    def semantic(q):
        # Corpus-only distributional baseline with no pre-trained language model.
        terms = tokens(q)
        scores = Counter()
        for w in terms:
            for other in contexts[w]:
                scores[other] += contexts[w][other] / math.sqrt(contexts[other].total() + 1)
        vector = dict(scores.most_common(10))
        ranking = {
            k: sum(vector.get(w, 0) for w in tokens(text)) / math.sqrt(len(tokens(text)))
            for k, text in docs.items()
        }
        return [k for k in sorted(ranking, key=ranking.get, reverse=True) if ranking[k] > 0][:30]

    def expanded(q):
        return [i.id for i in index.items if matches(i, q)]

    def hybrid(q):
        scores = Counter()
        for result in [fts(q), semantic(q), expanded(q)]:
            for n, key in enumerate(result):
                scores[key] += 1 / (20 + n)
        return [k for k, v in scores.most_common(30)]

    report = {"snapshot": index.generated, "queries": len(QUERIES)}
    for name, method in [
        ("fts5", fts),
        ("expanded", expanded),
        ("context", semantic),
        ("fusion", hybrid),
    ]:
        start = time.perf_counter()
        ranks = []
        for q, target in QUERIES.items():
            hits = method(q)
            ranks.append(hits.index(target) + 1 if target in hits else None)
        report[name] = {
            "top5": sum(1 for r in ranks if r and r <= 5),
            "mean_ms": round((time.perf_counter() - start) * 1000 / len(QUERIES), 3),
            "ranks": ranks,
        }
    db.close()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
