import json
import re
from urllib.parse import urljoin, urlparse

import trafilatura

CANON = re.compile(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', re.I)
LD = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I)
PDF = re.compile(r'href=["\']([^"\']+\.pdf[^"\']*)', re.I)


def faq_text(html):
    """Questions and answers published as FAQ data (JSON-LD), which often holds fees and terms."""
    out = []
    for blob in LD.findall(html):
        try:
            data = json.loads(blob)
        except ValueError:
            continue
        for node in data if isinstance(data, list) else [data]:
            if not isinstance(node, dict):
                continue
            for ent in node.get("mainEntity") or []:
                q, a = ent.get("name"), (ent.get("acceptedAnswer") or {}).get("text")
                if q and a:
                    out.append(f"Q: {q}\nA: {re.sub(r'<[^>]+>', ' ', a)}")
    return "\n\n".join(out)


def extract(html, url):
    text = trafilatura.extract(html, include_tables=True, include_comments=False, output_format="markdown") or ""
    meta = trafilatura.extract_metadata(html)
    faq = faq_text(html)
    if faq:
        text = (text + "\n\n## Frequently asked questions\n\n" + faq).strip()
    base = urlparse(url).netloc
    pdfs = sorted({u for u in (urljoin(url, h) for h in PDF.findall(html)) if urlparse(u).netloc == base})
    m = CANON.search(html)
    return {"title": meta.title if meta and meta.title else "", "text": text, "canonical": m.group(1) if m else url, "pdfs": pdfs}
