import os
from pathlib import Path

SITEMAP = os.environ.get("AU_SITEMAP", "https://www.au.bank.in/sitemap-index.xml")
DATA = os.environ.get("AU_DATA", str(Path(__file__).resolve().parent.parent / "data"))
UA = "Mozilla/5.0 (compatible; student-research/1.0; AI Discovery Challenge)"
DELAY = float(os.environ.get("AU_DELAY", "0.7"))  # seconds between requests
MIN_TEXT = 400  # fewer characters than this = a thin page
EMBED_MODEL = os.environ.get("EMBED_MODEL", "intfloat/multilingual-e5-small")  # "fake" for tests
# sections in the order they are crawled; anything not listed comes last
PRIORITY = [
    "interest-rates",
    "interest-rate",
    "personal-banking",
    "business-banking",
    "premium-banking",
    "apply-now",
    "investment",
    "support",
    "faq",
    "about-us",
    "offer",
    "research",
    "investors",
    "campaign",
    "blogs",
]
