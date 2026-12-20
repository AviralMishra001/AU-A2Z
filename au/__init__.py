"""AU Bank discovery assistant: crawl, extract, chunk, index, search."""
import os
from pathlib import Path


def _load_env():
    """Read KEY=value lines from .env in the project folder, so nobody has to set variables by hand."""
    f = Path(__file__).resolve().parent.parent / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            v = v.strip().strip("\"'")
            if v:
                os.environ.setdefault(k.strip(), v)


_load_env()
os.environ.setdefault("AU_MIN_SCORE", "-2.48")  # off-topic cut-off, calibrated on the shipped index
