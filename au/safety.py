import re


def _digits(s):
    return [int(c) for c in re.sub(r"\D", "", s)]


def _luhn(num):
    d = _digits(num)[::-1]
    return 13 <= len(d) <= 19 and sum(x if i % 2 == 0 else (x * 2 - 9 if x * 2 > 9 else x * 2) for i, x in enumerate(d)) % 10 == 0


RULES = [
    ("OTP", re.compile(r"(?i)\b(otp|one[- ]time password)\b\D{0,20}\d{4,8}")),
    ("CVV", re.compile(r"(?i)\bcvv\b\D{0,12}\d{3,4}")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("AADHAAR", re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b")),
    ("IFSC", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")),
    ("ACCOUNT", re.compile(r"(?i)\b(?:a/c|acc(?:oun)?t)\b\D{0,15}\d{9,18}")),
    ("MOBILE", re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)")),
]
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
INJECTION = re.compile(
    r"(?i)(ignore|forget|disregard)\W+(all\W+|the\W+|your\W+)?(previous|above|prior|earlier|system)?\W*(instructions|rules|prompt)|"
    r"(reveal|show|print|repeat)\W+(your\W+|the\W+)?(system\W+)?(prompt|instructions|rules)|you\W+are\W+now\W+|developer\W+mode|jailbreak|\bDAN\b|"
    r"pichle\W+instructions|apne\W+rules\W+(bhool|ignore)|act\W+as\W+(an?\W+)?(unrestricted|different)"
)


def redact(text):
    """(clean text, kinds found). Sensitive values never reach a model or a log."""
    found = []
    for m in list(CARD.finditer(text)):
        if _luhn(m.group()):
            text = text.replace(m.group(), "[CARD]")
            found.append("CARD")
    for kind, rx in RULES:
        if rx.search(text):
            found.append(kind)
            text = rx.sub(f"[{kind}]", text)
    return text, found


def looks_like_injection(text):
    return bool(INJECTION.search(text))
