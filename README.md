---
title: AU Assistant
sdk: gradio
app_file: app.py
preload_from_hub:
- intfloat/multilingual-e5-small
- cross-encoder/ms-marco-MiniLM-L-6-v2
---

---
title: AU Assistant
sdk: docker
app_port: 7860
---

# AU Assistant (AU Bank AI Discovery Challenge)

Chat assistant that answers only from AU Bank's website, in English, Hindi and Hinglish, shows its sources, and checks every number against them. EMI comparisons are computed by code, not by the model.

## Quick start (judges)
1. Install Python 3.11+ and make sure you have internet (the first start downloads two small language models, about 3 minutes).
2. Copy `.env.example` to `.env` and paste a free Groq key after `GROQ_API_KEY=` (create one at console.groq.com). Without a key the app still runs, but answers are plain snippets from the website instead of written replies.
3. Windows: double-click `run.bat`. Mac/Linux: `bash run.sh`. The browser opens at http://localhost:8000.

The crawled index (`data/index.db`) is included, so nothing needs to be crawled.

## Rebuild the index from scratch (optional)
```bash
pip install -r requirements.txt
python -m au crawl --limit 300     # polite crawler, 0.7 s delay
python -m au embed
python -m au calibrate             # then set AU_MIN_SCORE in .env if it suggests a different value
python -m au eval
```

## Offline test (no internet, no key)
`EMBED_MODEL=fake AU_RERANK=off pytest -q`

## Settings
`AU_DATA` (index folder), `AU_MIN_SCORE` (relevance cut-off), `AU_RERANK=off`, `AU_ORIGINS` (CORS), `EMBED_MODEL`.

## Endpoints
`/` demo page and chat widget, `/v1/chat`, `/v1/quick` (search-bar answer, no model call), `/v1/metrics` (latency), `/healthz`.

## Safety
OTP, CVV, card, PAN, Aadhaar, account and mobile numbers are redacted before any model sees them. Prompt-injection and transaction requests are refused with a pointer to customer care. Answers with figures not found in the cited sources are rejected.
