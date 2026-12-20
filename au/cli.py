import argparse
import hashlib
import json
import time
from pathlib import Path

from . import config
from .chunk import chunk_markdown
from .embed import get_embedder
from .extract import extract
from .fetch import Fetcher
from .retrieve import best_sentence, get_reranker, hybrid
from .sitemap import list_urls, prioritise, section
from .store import Store


def crawl(a):
    store, f = Store(Path(a.data) / "index.db"), Fetcher(a.delay)
    t0 = time.time()
    items = prioritise(list_urls(f.get_bytes, a.sitemap))
    if a.sections:
        keep = set(a.sections.split(","))
        items = [x for x in items if section(x[0]) in keep]
    discovered, items = len(items), items[: a.limit]
    n = {"fetched": 0, "changed": 0, "failed": 0, "skipped": 0, "rendered": 0}
    pdfs = set()
    for i, (url, lastmod) in enumerate(items, 1):
        old = store.page(url)
        status, html, etag = f.get(url, old["etag"] if old else None)
        if status == 304:
            n["skipped"] += 1
            store.touch(url)
            continue
        if status != 200:
            n["failed"] += 1
            print("  failed", status, url)
            continue
        n["fetched"] += 1
        data, rendered = extract(html, url), 0
        if len(data["text"]) < config.MIN_TEXT and a.render_thin:
            html2 = f.render(url)
            if html2:
                data, rendered = extract(html2, url), 1
                n["rendered"] += 1
        pdfs.update(data["pdfs"])
        h = hashlib.sha256(data["text"].encode()).hexdigest()
        if old and old["content_hash"] == h:
            n["skipped"] += 1
            store.touch(url, etag)
            continue
        meta = {
            "canonical": data["canonical"],
            "title": data["title"],
            "section": section(url),
            "lastmod": lastmod,
            "hash": h,
            "etag": etag,
            "rendered": rendered,
        }
        store.save_page(url, meta, chunk_markdown(data["text"]))
        n["changed"] += 1
        if i % 25 == 0:
            print(f"  {i}/{len(items)} pages")
    f.close()
    store.db.execute(
        "INSERT INTO crawl_runs(started,finished,discovered,fetched,changed,failed,skipped,note) VALUES (?,?,?,?,?,?,?,?)",
        (t0, time.time(), discovered, n["fetched"], n["changed"], n["failed"], n["skipped"], f"pdf links seen: {len(pdfs)}"),
    )
    store.db.commit()
    print(f"done: discovered {discovered}, looked at {len(items)}, {n} | pdf links seen on pages: {len(pdfs)}")
    print(store.stats())


def embed(a):
    store, emb, done = Store(Path(a.data) / "index.db"), get_embedder(a.model), 0
    while True:
        rows = store.pending(a.batch * 8)
        if not rows:
            break
        texts = [f"{r['title']}. {r['heading']}. {r['text']}" for r in rows]
        store.save_vectors([r["id"] for r in rows], emb.docs(texts))
        done += len(rows)
        print(f"  embedded {done}")
    print("embedding complete:", store.stats())


def search(a):
    store = Store(Path(a.data) / "index.db")
    for r in hybrid(store, get_embedder(a.model), a.query, a.k, get_reranker()):
        print(f"\n{r['url']}\n  {r['title']} > {r['heading']}\n  {best_sentence(r['text'], a.query).replace(chr(10), ' ')}")


IN_SCOPE = [
    "personal loan processing fee",
    "gold loan foreclosure charges",
    "fixed deposit interest rates",
    "savings account interest rate",
    "home loan eligibility",
    "how to open a savings account",
    "credit card annual fee",
    "documents needed for a personal loan",
    "tractor loan processing charges",
    "recurring deposit rates",
    "what is MCLR",
    "customer care number",
]
OUT_SCOPE = [
    "explain python list comprehension",
    "who won the cricket world cup",
    "capital of france",
    "write me a poem about rain",
    "weather in jaipur today",
    "how to bake a chocolate cake",
    "bitcoin price today",
    "best smartphone under 20000",
]


def calibrate(a):
    """Print the best reranker score for in-scope and out-of-scope questions and suggest a cut-off for AU_MIN_SCORE."""
    store, emb, rr = Store(Path(a.data) / "index.db"), get_embedder(a.model), get_reranker()
    if rr is None:
        raise SystemExit("Turn the reranker on (do not set AU_RERANK=off) to calibrate.")

    def score(q):
        return hybrid(store, emb, q, 3, rr, return_score=True)[1]

    ins = [(q, s) for q in IN_SCOPE if (s := score(q)) is not None]
    outs = [(q, s) for q in OUT_SCOPE if (s := score(q)) is not None]
    for tag, rows in (("IN ", ins), ("OUT", outs)):
        for q, s in rows:
            print(f"{tag} {s:7.2f}  {q}")
    if not ins or not outs:
        print("\nError: No valid scores returned. Run crawl/embed first or check your reranker.")
        return
    lo, hi = min(s for _, s in ins), max(s for _, s in outs)

    if lo > hi:
        print(f"\nSeparable. Suggested: $env:AU_MIN_SCORE = '{(lo + hi) / 2:.2f}'")
    else:
        print(
            f"\nOverlap (lowest in-scope {lo:.2f}, highest out-of-scope {hi:.2f}). Pick a value between them and review the borderline questions."
        )


def evaluate(a):
    """Run eval/questions.jsonl. Default: retrieval only (no model, no key). --full runs the whole assistant."""
    store, emb, rr = Store(Path(a.data) / "index.db"), get_embedder(a.model), get_reranker()
    items = [json.loads(line) for line in Path(a.file).read_text(encoding="utf-8").splitlines() if line.strip()]
    from .answer import respond
    from .cache import AnswerCache

    cache, results, times = AnswerCache(), {}, []
    for it in items:
        t0 = time.time()
        if a.full:
            r = respond(it["q"], [], store, emb, reranker=rr, cache=cache)
            ok = (
                r["intent"] == it["type"]
                if it["type"] != "in"
                else r["verified"] and any(it["expect_url"] in s["url"] for s in r["sources"])
            )
        elif it["type"] == "in":
            ok = any(it["expect_url"] in r["url"] for r in hybrid(store, emb, it["q"], 6, rr))
        else:
            continue
        times.append((time.time() - t0) * 1000)
        results.setdefault(it["type"], []).append(ok)
        if not ok:
            print("  MISS", it["type"], "|", it["q"])
    for k, v in results.items():
        print(f"{k:7} {sum(v)}/{len(v)} ({100 * sum(v) // len(v)}%)")
    if times:
        times.sort()
        print(
            f"latency p50 {times[len(times) // 2]:.0f} ms, p95 {times[int(len(times) * 0.95)]:.0f} ms (includes model calls only with --full)"
        )


def main(argv=None):
    p = argparse.ArgumentParser(prog="au")
    p.add_argument("--data", default=config.DATA)
    p.add_argument("--model", default=config.EMBED_MODEL)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crawl")
    c.add_argument("--sitemap", default=config.SITEMAP)
    c.add_argument("--limit", type=int, default=300)
    c.add_argument("--sections", default="")
    c.add_argument("--delay", type=float, default=config.DELAY)
    c.add_argument("--render-thin", action="store_true")
    c.set_defaults(fn=crawl)
    e = sub.add_parser("embed")
    e.add_argument("--batch", type=int, default=32)
    e.set_defaults(fn=embed)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("-k", type=int, default=5)
    s.set_defaults(fn=search)
    sub.add_parser("calibrate").set_defaults(fn=calibrate)
    v = sub.add_parser("eval")
    v.add_argument("--file", default="eval/questions.jsonl")
    v.add_argument("--full", action="store_true")
    v.set_defaults(fn=evaluate)
    sub.add_parser("stats").set_defaults(fn=lambda a: print(Store(Path(a.data) / "index.db").stats()))
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
