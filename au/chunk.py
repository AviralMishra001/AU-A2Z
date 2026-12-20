import re


def _blocks(md):
    blocks, cur, tab = [], [], []
    for line in md.split("\n"):
        if line.startswith("|"):
            if cur:
                blocks.append("\n".join(cur))
                cur = []
            tab.append(line)
            continue
        if tab:
            blocks.append("\n".join(tab))
            tab = []
        if line.startswith("#"):
            if cur:
                blocks.append("\n".join(cur))
                cur = []
            blocks.append(line)
        elif not line.strip():
            if cur:
                blocks.append("\n".join(cur))
                cur = []
        else:
            cur.append(line)
    if cur:
        blocks.append("\n".join(cur))
    if tab:
        blocks.append("\n".join(tab))
    return blocks


def _split_table(block, limit):
    lines = block.split("\n")
    head, rows = lines[:2], lines[2:]
    parts, cur = [], list(head)
    for r in rows:
        if len("\n".join(cur + [r])) > limit and len(cur) > 2:
            parts.append("\n".join(cur))
            cur = list(head)
        cur.append(r)
    parts.append("\n".join(cur))
    return parts


def _split_text(block, limit):
    parts, cur = [], ""
    for s in re.split(r"(?<=[.!?])\s+", block):
        if cur and len(cur) + len(s) + 1 > limit:
            parts.append(cur)
            cur = ""
        cur = (cur + " " + s).strip()
    return parts + ([cur] if cur else [])


def chunk_markdown(md, max_chars=1200):
    """[(heading, text)]: sections kept together, tables never cut mid-row, long tables repeat their header."""
    heading, out, buf = "", [], ""

    def flush():
        nonlocal buf
        if buf.strip():
            out.append((heading, buf.strip()))
        buf = ""

    for b in _blocks(md):
        if b.startswith("#"):
            flush()
            heading = b.lstrip("# ").strip()
            continue
        pieces = [b] if len(b) <= max_chars else _split_table(b, max_chars) if b.startswith("|") else _split_text(b, max_chars)
        for p in pieces:
            if buf and len(buf) + len(p) + 2 > max_chars:
                flush()
            buf = (buf + "\n\n" + p).strip()
    flush()
    return out
