import os
import re

_reranker = None


def get_reranker():
    """Small English cross-encoder (the router rewrites questions into English). AU_RERANK=off disables it."""
    global _reranker
    if os.environ.get("AU_RERANK", "on") == "off":
        return None
    if _reranker is None:
        from sentence_transformers import CrossEncoder

        _reranker = CrossEncoder(os.environ.get("AU_RERANKER", "cross-encoder/ms-marco-MiniLM-L-6-v2"))
    return _reranker


def best_sentence(text, query, width=300):
    """The part of a chunk that matches the question best, for display."""
    words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2}
    parts = re.split(r"(?<=[.!?|])\s+|\n+", text)
    scored = sorted(parts, key=lambda p: -len(words & set(re.findall(r"\w+", p.lower()))))
    return (scored[0] if scored else text)[:width]


def hybrid(store, embedder, query, k=8, reranker=None, per_url=2, return_score=False):
    """Keyword + vector search fused with RRF, optionally reranked, with at most `per_url` chunks per page so several products show up."""
    score = {}
    for ranking in (store.keyword(query, 40), store.vector(embedder.query(query), 40)):
        for rank, cid in enumerate(ranking):
            score[cid] = score.get(cid, 0) + 1 / (60 + rank)
    cand = store.chunk_rows(sorted(score, key=score.get, reverse=True)[:30])
    top = None
    if reranker is not None and cand:
        scores = reranker.predict([(query, f"{r['heading']}. {r['text']}") for r in cand])
        top = float(max(scores))
        cand = [r for _, r in sorted(zip(scores, cand, strict=True), key=lambda x: -x[0])]
    out, seen = [], {}
    for r in cand:
        if seen.get(r["url"], 0) >= per_url:
            continue
        seen[r["url"]] = seen.get(r["url"], 0) + 1
        out.append(r)
        if len(out) == k:
            break
    return (out, top) if return_score else out
