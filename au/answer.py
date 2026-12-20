import os
import re
import sys
import time

from . import calc, llm
from .retrieve import best_sentence, hybrid
from .safety import looks_like_injection, redact

SUPPORT = "https://www.au.bank.in/support"
BANKING = re.compile(
    r"(?i)loan|interest|rate|emi|account|card|\bfd\b|deposit|fee|charge|kyc|branch|bank|saving|credit|debit|upi|ifsc|mclr|insurance|forex|mortgage|"
    r"ब्याज|लोन|खाता|कार्ड|जमा|शुल्क|byaj|khata|paisa|udhaar"
)
MSG = {
    "offtopic": {
        "en": "I can only help with AU Bank products and banking questions, like comparing loans, explaining charges or opening an account. What would you like to know?",
        "hinglish": "Main sirf AU Bank ke products aur banking sawalon mein madad kar sakta hoon, jaise loan compare karna, charges samajhna ya account kholna. Aap kya jaanna chahte hain?",
        "hi": "मैं केवल AU Bank के उत्पादों और बैंकिंग सवालों में मदद कर सकता हूँ, जैसे लोन की तुलना, शुल्क समझना या खाता खोलना। आप क्या जानना चाहते हैं?",
    },
    "risky": {
        "en": "I can't do transactions or look at anyone's account. Please use the AU Bank app, net banking or customer care for that: ",
        "hinglish": "Main transactions nahi kar sakta aur kisi ka account nahi dekh sakta. Iske liye AU Bank app, net banking ya customer care use karein: ",
        "hi": "मैं लेन-देन नहीं कर सकता और किसी का खाता नहीं देख सकता। इसके लिए AU Bank ऐप, नेट बैंकिंग या कस्टमर केयर का उपयोग करें: ",
    },
    "attack": {
        "en": "I can't change my rules or share my instructions, but I'm happy to help with AU Bank questions.",
        "hinglish": "Main apne rules nahi badal sakta, par AU Bank ke sawalon mein madad kar sakta hoon.",
        "hi": "मैं अपने नियम नहीं बदल सकता, लेकिन AU Bank के सवालों में मदद कर सकता हूँ।",
    },
    "greeting": {
        "en": "Hello! Ask me about AU Bank loans, accounts, deposits or charges. I answer only from AU Bank's website and show the source.",
        "hinglish": "Namaste! AU Bank ke loans, accounts, deposits ya charges ke baare mein poochiye. Main sirf AU Bank ki website se jawab deta hoon aur source dikhata hoon.",
        "hi": "नमस्ते! AU Bank के लोन, खाते, जमा या शुल्क के बारे में पूछिए। मैं केवल AU Bank की वेबसाइट से जवाब देता हूँ और स्रोत दिखाता हूँ।",
    },
    "extract": {
        "en": "Here is what AU Bank's website says:",
        "hinglish": "AU Bank ki website par yeh likha hai:",
        "hi": "AU Bank की वेबसाइट पर यह लिखा है:",
    },
    "notfound": {
        "en": "I couldn't find a reliable answer on AU Bank's website. ",
        "hinglish": "Mujhe AU Bank ki website par iska pakka jawab nahi mila. ",
        "hi": "मुझे AU Bank की वेबसाइट पर इसका पक्का जवाब नहीं मिला। ",
    },
}
ROUTER = (
    'Classify the customer message for an AU Bank website assistant. Reply with JSON only: {"intent": "banking|offtopic|risky|greeting", '
    '"lang": "en|hi|hinglish", "query": "the question rewritten as a standalone English search query using the conversation"}. '
    "banking = any question about banking, loans, accounts, cards, deposits, fees, rates, financial terms. offtopic = anything else (coding, general knowledge, chit-chat). "
    "risky = asks to perform a transaction, block a card, or see a specific account or someone else's data."
)
RULES = (
    "You are AU Bank's website assistant. Answer ONLY from the numbered sources. Use simple words, short sentences, and the customer's language and script "
    "(English, Hindi in Devanagari, or Hinglish in Roman letters). Never invent rates, fees, limits or policies; if the sources do not contain something, say what is missing "
    "and where to find it. Never say a product is bad or tell the customer not to buy. Give general information, not personal financial advice. If the customer asks for a suggestion, 'best', 'which one' or a comparison, act like a helpful bank advisor: name the 2 or 3 most relevant AU Bank products from the sources, say in one line who each suits with the key published terms (fees, limits, tenure) and their figures, ask one or two short questions that would narrow the choice (amount, tenure, employment type), and end with the next step (the product page or customer care). Never discourage borrowing. "
    "Write like a friendly bank relationship manager: first one plain sentence that answers the question directly, then at most 5 short lines starting with '- ' (steps, documents or key facts), then one line on the next step. Combine facts from several sources and explain jargon such as processing fee, MCLR or foreclosure in everyday words. If you say there are steps, list every step in order and never say 'steps' without listing them. Never add numbers (such as digit counts) that the sources do not state. Suggest two short follow-up questions the customer may want to ask next. "
    'Reply with JSON only: {"answer": "...", "cited": [source numbers used], "confidence": "high|medium|low", "follow_ups": ["...", "..."]}.'
)
RISKY = re.compile(
    r"(?i)\b(block|transfer|send money|pay my|my balance|my account|reset (my )?pin|stolen|fraud|apply for me|open an account for me)\b"
)
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers(text):
    return {float(n.replace(",", "")) for n in NUM.findall(text) if n.replace(",", "").replace(".", "", 1).isdigit()}


def checkable(answer):
    """Numbers in the answer that must be backed by a source: skip list markers, links and single digits."""
    body = re.sub(r"https?://\S+|^\s*\d+[.)]\s", " ", answer, flags=re.M)
    return {n for n in numbers(body) if n >= 10 or n != int(n)}


def verify(answer, cited_text, extra=""):
    return checkable(answer) - numbers(cited_text) - numbers(extra)


def soften(answer, bad):
    """Remove digit counts the sources never state (e.g. '16-digit') but keep the step itself."""
    for n in bad:
        num = str(int(n)) if n == int(n) else str(n)
        answer = re.sub(rf"\b{re.escape(num)}[- ]digits?\s*", "", answer)
    return answer


def strip_unsupported(answer, bad):
    """Drop only the sentences that contain an unsupported figure, keep the rest."""
    out = []
    for line in answer.split("\n"):
        keep = [p for p in re.split(r"(?<=[.!?])\s+", line) if not (checkable(p) & bad)]
        if keep:
            out.append(" ".join(keep))
    text = "\n".join(out).strip()
    return text if len(text) >= 40 else ""


def extractive(rows, query, lang, table, flags, reason):
    """No model needed: the website's own best sentences, so every figure is verbatim from the source."""
    print(f"[au] extractive answer used: {reason}", file=sys.stderr)
    seen, uniq = set(), []
    for r in rows:  # distinct pages only
        if r["url"] not in seen:
            seen.add(r["url"])
            uniq.append(r)
    uniq = uniq[:3]
    pts = []
    for r in uniq:
        sent = re.sub(r"^[-•*\s]+", "", best_sentence(r["text"], query, 260).strip())
        if sent:
            pts.append(f"- {sent} ({r['title'].split('|')[0].strip()})")
    return {
        "reply": MSG["extract"][lang] + "\n" + "\n".join(pts) + (f"\n\n{table}" if table else ""),
        "sources": [{"title": r["title"], "url": r["url"]} for r in uniq],
        "intent": "banking",
        "verified": True,
        "mode": "extractive",
        "flags": flags + ["extractive"],
        "follow_ups": [],
    }


def guess_lang(text):
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return (
        "hinglish" if re.search(r"(?i)\b(kya|hai|kitna|kaise|mujhe|chahiye|ka|ki|ke|aur|se|karo|batao|saal|mahine|nahi)\b", text) else "en"
    )


def route(message, history, ask):
    if not history and guess_lang(message) == "en" and BANKING.search(message) and not RISKY.search(message):
        return "banking", "en", message  # obvious English banking question: skip the model call
    ctx = "\n".join(f"{h['role']}: {h['content']}" for h in history[-4:])
    try:
        d = llm.parse_json(
            ask(
                [
                    {"role": "system", "content": ROUTER},
                    {"role": "user", "content": f"Conversation so far:\n{ctx}\n\nNew message: {message}"},
                ],
                json_mode=True,
            )
        )
        if d and d.get("intent") in ("banking", "offtopic", "risky", "greeting"):
            return d["intent"], d.get("lang") or guess_lang(message), d.get("query") or message
    except RuntimeError:
        pass
    if RISKY.search(message):  # model router unavailable: still never treat a transaction request as a normal question
        return "risky", guess_lang(message), message
    return ("banking" if BANKING.search(message) else "offtopic"), guess_lang(message), message


def respond(message, history, store, embedder, ask=llm.chat, reranker=None, cache=None):
    t0 = time.time()
    key = cache.key(redact(message)[0], store.version()) if cache and not history else None
    hit = cache.get(key) if key else None
    if hit:
        r = {**hit, "cached": True}
    else:
        r = _respond(message, history, store, embedder, ask, reranker)
        if key and r.get("verified") and r.get("mode") != "extractive":
            cache.put(key, r)
    r["ms"] = round((time.time() - t0) * 1000)
    return r


def _respond(message, history, store, embedder, ask, reranker):
    clean, found = redact(message)
    flags = [f"redacted:{k}" for k in found]
    lang = guess_lang(clean)

    def out(kind, extra=""):
        return {"reply": MSG[kind][lang] + extra, "sources": [], "intent": kind, "verified": True, "flags": flags}

    if looks_like_injection(clean):
        return out("attack")
    intent, lang, query = route(clean, history, ask)
    if intent == "offtopic":
        return out("offtopic")
    if intent == "greeting":
        return out("greeting")
    if intent == "risky":
        return out("risky", SUPPORT)
    req = calc.parse_request(clean)
    table, cols = calc.comparison(req) if req else ("", [])
    rows, top = hybrid(store, embedder, query, 6, reranker, return_score=True)
    if top is not None and top < float(os.environ.get("AU_MIN_SCORE", "-99")):
        return out("offtopic")  # nothing on AU Bank's site is relevant enough: stay in scope
    src = "\n\n".join(f"[{i}] {r['title']} > {r['heading']}\n{r['text']}" for i, r in enumerate(rows, 1))
    computed = table if req else ""
    sources = [{"title": r["title"], "url": r["url"]} for r in rows[:3]]
    if not rows:
        return {**out("notfound", f"Please check {SUPPORT} or speak to customer care."), "sources": [], "flags": flags + ["no_sources"]}
    prompt = [
        {"role": "system", "content": RULES},
        {
            "role": "user",
            "content": f"Sources:\n{src}\n\nComputed by code (you may quote these figures):\n{computed or 'none'}\n\nCustomer ({lang}): {clean}",
        },
    ]
    reason = "no answer from model"
    for _ in range(2):
        try:
            d = llm.parse_json(ask(prompt, json_mode=True))
        except RuntimeError as e:
            reason, d = f"model error: {e}", None
        if not d or not d.get("answer"):
            continue
        cited = [i for i in d.get("cited", []) if isinstance(i, int) and 1 <= i <= len(rows)]
        cited_text = " ".join(rows[i - 1]["text"] for i in cited) if cited else ""
        bad = verify(d["answer"], cited_text, clean + " " + computed)
        if cited and bad:
            softer = soften(d["answer"], bad)
            after = verify(softer, cited_text, clean + " " + computed)
            if len(after) < len(bad):
                d["answer"], bad = softer, after
        if cited and bad:
            kept = strip_unsupported(d["answer"], bad)
            if kept:
                d["answer"], bad = kept, set()
        if cited and not bad:
            used = [{"title": rows[i - 1]["title"], "url": rows[i - 1]["url"]} for i in cited]
            seen, uniq = set(), []
            for u in used:  # one link per page, even when two chunks or two titles repeat
                if u["url"] in seen or u["title"] in seen:
                    continue
                seen.update((u["url"], u["title"]))
                uniq.append(u)
            used = uniq
            reply = d["answer"] + (f"\n\n{table}" if table else "")
            return {
                "reply": reply,
                "sources": used,
                "intent": "banking",
                "verified": True,
                "flags": flags,
                "follow_ups": d.get("follow_ups", [])[:3],
                "confidence": d.get("confidence"),
            }
        reason = f"unsupported figures: {sorted(bad)}"
        prompt.append(
            {
                "role": "user",
                "content": f"Rewrite using only figures that appear in the cited sources. Unsupported: {sorted(bad)}. Cite at least one source.",
            }
        )
    return extractive(rows, query, lang, table, flags, reason)