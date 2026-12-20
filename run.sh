#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
[ -d venv ] || python3 -m venv venv
source venv/bin/activate
pip install -q -r requirements.txt
(sleep 6; (xdg-open http://localhost:8000 || open http://localhost:8000) >/dev/null 2>&1) &
uvicorn au.api:app --port 8000
