import json
import os
import re
import time
import urllib.error
import urllib.request

PROVIDERS = [
    # Groq retired llama-3.3-70b-versatile on 16 Aug 2026; these are its documented replacements. Override with GROQ_MODEL.
    ("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "GROQ_MODEL", ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]),
    ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_MODEL", ["meta-llama/llama-3.3-70b-instruct:free"]),
]


def chat(messages, json_mode=False, temperature=0.1):
    """Ask the first provider/model that works (Groq, then OpenRouter). Both speak the OpenAI chat format. Returns text."""
    errors = []
    for key_env, url, model_env, defaults in PROVIDERS:
        key = os.environ.get(key_env)
        if not key:
            continue
        models = [os.environ[model_env]] if os.environ.get(model_env) else defaults
        for model in models:
            extras = {"reasoning_effort": "low"} if "gpt-oss" in model else {}  # keeps replies fast
            for attempt in range(3):
                body = {"model": model, "messages": messages, "temperature": temperature, **extras}
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                req = urllib.request.Request(
                    url,
                    json.dumps(body).encode(),
                    {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "au-assistant/1.0"},
                )
                try:
                    with urllib.request.urlopen(req, timeout=40) as r:
                        return json.load(r)["choices"][0]["message"]["content"]
                except urllib.error.HTTPError as e:
                    errors.append(f"{key_env} {model} {e.code}")
                    if e.code == 429 and attempt == 0:
                        time.sleep(3)
                        continue
                    if e.code == 400 and extras:  # model rejected the optional setting: retry without it
                        extras = {}
                        continue
                    break  # 404 etc.: try the next model
                except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
                    errors.append(f"{key_env} {model} {type(e).__name__}")
                    break
    raise RuntimeError("no model available: " + ", ".join(errors or ["set GROQ_API_KEY or OPENROUTER_API_KEY"]))


def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group()) if m else None
    except ValueError:
        return None
