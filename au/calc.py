import re


def emi(principal, annual_pct, months):
    r = annual_pct / 1200
    return principal / months if r == 0 else principal * r * (1 + r) ** months / ((1 + r) ** months - 1)


def inr(x):
    s = str(int(round(x)))
    if len(s) <= 3:
        return "₹" + s
    head, tail, parts = s[:-3], s[-3:], []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join(([head] if head else []) + parts + [tail])


UNIT = {"crore": 1e7, "cr": 1e7, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "k": 1e3, "thousand": 1e3}
AMOUNT = re.compile(r"(?i)(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(crore|cr|lakhs?|lacs?|k|thousand)\b|(?:₹|rs\.?|inr)\s*(\d[\d,]*)")
TENURE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s*(years?|yrs?|saal|sal|months?|mahine|mahina)\b")
RATE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent|pratishat)")


def parse_request(text):
    """Pull amount, tenure and rates out of a message. None unless there is an amount, a tenure and at least one rate."""
    a, t, rates = AMOUNT.search(text), TENURE.search(text), [float(x) for x in RATE.findall(text)]
    if not (a and t and rates):
        return None
    amount = float(a.group(1)) * UNIT[a.group(2).lower()] if a.group(1) else float(a.group(3).replace(",", ""))
    months = round(float(t.group(1)) * (12 if t.group(2).lower().startswith(("y", "s")) else 1))
    return {"amount": amount, "months": months, "rates": rates[:3]}


def comparison(req):
    """Markdown table and a one-line summary, worked out by code."""
    P, n, rates = req["amount"], req["months"], req["rates"]
    cols = []
    for r in rates:
        e = emi(P, r, n)
        cols.append((r, e, e * n - P, e * n))
    head = "| | " + " | ".join(f"{r:g}%" for r, *_ in cols) + " |\n|---|" + "---|" * len(cols)
    rows = [
        f"| {lab} | " + " | ".join(inr(c[i]) for c in cols) + " |"
        for lab, i in (("Monthly EMI", 1), ("Total interest", 2), ("Total paid", 3))
    ]
    note = ""
    if len(cols) >= 2:
        lo, hi = min(cols, key=lambda c: c[2]), max(cols, key=lambda c: c[2])
        note = f"At {lo[0]:g}% you pay {inr(hi[2] - lo[2])} less interest than at {hi[0]:g}%."
    return f"For {inr(P)} over {n} months:\n\n{head}\n" + "\n".join(rows) + (f"\n\n{note}" if note else ""), cols
