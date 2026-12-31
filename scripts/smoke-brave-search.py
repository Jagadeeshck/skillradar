#!/usr/bin/env python3
"""Manual smoke test for the Brave provider. Makes ONE request and costs one query of your quota.

Run it yourself with your own key (never paste the key into chat):
    BRAVE_SEARCH_API_KEY=... python3 scripts/smoke-brave-search.py
Prints the HTTP status and the result domains only. Nothing is stored. Tests never call Brave.
"""
import os
import sys
from urllib.parse import urlsplit

import httpx

key = os.environ.get("BRAVE_SEARCH_API_KEY", "")
if not key:
    sys.exit("Set BRAVE_SEARCH_API_KEY in your shell first.")
response = httpx.get(
    "https://api.search.brave.com/res/v1/web/search",
    params={"q": "backend engineer jobs careers", "count": 5, "text_decorations": "false"},
    headers={"X-Subscription-Token": key, "Accept": "application/json", "User-Agent": "SkillRadar-ingest/1.0"},
    timeout=5.0,
)
print("HTTP", response.status_code)
if response.status_code == 200:
    for row in (response.json().get("web") or {}).get("results", []):
        print(" ", urlsplit(row.get("url", "")).hostname)
sys.exit(0 if response.status_code == 200 else 1)
