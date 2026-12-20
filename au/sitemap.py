import gzip
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

from . import config


def _unzip(data):
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data


def list_urls(get_bytes, url, seen=None, out=None):
    """(url, lastmod) for every page, following sitemap indexes."""
    seen = set() if seen is None else seen
    out = [] if out is None else out
    if url in seen or len(seen) > 100:
        return out
    seen.add(url)
    root = ET.fromstring(_unzip(get_bytes(url)))
    kind = root.tag.split("}")[-1]
    for el in root:
        loc = last = None
        for c in el:
            t = c.tag.split("}")[-1]
            if t == "loc" and c.text:
                loc = c.text.strip()
            elif t == "lastmod" and c.text:
                last = c.text.strip()
        if loc:
            list_urls(get_bytes, loc, seen, out) if kind == "sitemapindex" else out.append((loc, last))
    return out


def section(url):
    return urlparse(url).path.strip("/").split("/")[0] or "(home)"


def prioritise(items):
    rank = {s: i for i, s in enumerate(config.PRIORITY)}
    return sorted(items, key=lambda x: (rank.get(section(x[0]), 99), len(urlparse(x[0]).path)))
