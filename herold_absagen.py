#!/usr/bin/env python3
"""Find explicit cancellation notices on approved event pages and submit review candidates."""
import concurrent.futures
import http.client
import json
import os
import re
import socket
import ipaddress
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from herold_http import read_json_retry, TransientReadError

SUPABASE_URL = "https://xsrcdvtavnftwkndcfsr.supabase.co"
PUBLISHABLE_KEY = "sb_publishable_YeEqizrxcYL2mRZQai9HUw__Z8GlkPD"
AUDIENCE = "rabenruf-cancellation-monitor"
ENDPOINT = SUPABASE_URL + "/functions/v1/herold-cancellation-monitor"
CANCEL_PATTERNS = [
    r"abgesagt", r"findet\s+nicht\s+statt", r"entfällt", r"fällt\s+aus",
    r"annulé(?:e|s|es)?", r"annulation", r"n['’]aura\s+pas\s+lieu",
    r"annullat[oaie]", r"cancellat[oaie]", r"non\s+si\s+svolgerà",
    r"non\s+avrà\s+luogo", r"cancelled", r"canceled", r"will\s+not\s+take\s+place",
]
CANCEL_RE = re.compile("|".join("(?:" + p + ")" for p in CANCEL_PATTERNS), re.I)

def normalized(value):
    value = unicodedata.normalize("NFKD", str(value or "")).casefold()
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()

def read_json(url, headers):
    request = urllib.request.Request(url, headers=headers)
    return read_json_retry(request, label="Herold cancellation API")

def html_text(html):
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    except ImportError:
        return re.sub(r"<[^>]+>", " ", html)

def scan_event(row, failures=None):
    event = row.get("event") or {}
    if not isinstance(event, dict) or event.get("status") == "cancelled":
        return None
    end = str(event.get("end") or event.get("start") or "")
    if not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", end):
        return None
    try:
        if date.fromisoformat(end) < date.today():
            return None
    except ValueError:
        return None
    url = str(event.get("website") or event.get("source") or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    if parsed.hostname.casefold() in ("localhost", "localhost.localdomain"):
        return None
    try:
        address = ipaddress.ip_address(parsed.hostname)
        if not address.is_global:
            return None
    except ValueError:
        pass
    if any(host in parsed.netloc.casefold() for host in ("facebook.com", "instagram.com", "tiktok.com")):
        return None
    try:
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (compatible; Rabenruf-Herold/1.0; event updates)",
            "Accept": "text/html,application/xhtml+xml",
        })
        with urllib.request.urlopen(request, timeout=15) as response:
            if response.status != 200 or "html" not in response.headers.get("Content-Type", "").casefold():
                return None
            body = response.read(1_500_000).decode("utf-8", errors="replace")
        text = html_text(body)
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, ValueError) as error:
        if failures is not None:
            failures.append((str(row.get("event_id") or ""), type(error).__name__))
        return None
    title_tokens = [token for token in normalized(event.get("name")).split() if len(token) > 2]
    city_tokens = [token for token in normalized(event.get("city")).split() if len(token) > 2]
    if not title_tokens:
        return None
    match = CANCEL_RE.search(text)
    if not match:
        return None
    excerpt = text[max(0, match.start()-500):min(len(text), match.end()+500)]
    evidence_text = normalized(excerpt)
    event_year = str(event.get("start") or "")[:4]
    if not re.fullmatch(r"20[0-9]{2}", event_year) or event_year not in evidence_text:
        return None
    if not all(token in evidence_text for token in title_tokens):
        return None
    if city_tokens and not any(token in evidence_text for token in city_tokens):
        return None
    return {
        "event_id": str(row.get("event_id") or event.get("id") or ""),
        "source_url": url,
        "evidence": re.sub(r"\s+", " ", excerpt).strip()[:700],
        "detected_at": datetime.now(timezone.utc).isoformat(),
    }

def scan_rows(rows):
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        detections = [result for result in pool.map(lambda row: scan_event(row, failures), rows) if result]
    return detections, failures


def main():
    headers = {"apikey": PUBLISHABLE_KEY, "Authorization": "Bearer " + PUBLISHABLE_KEY}
    query = urllib.parse.urlencode({
        "select": "event_id,event,status", "status": "eq.approved",
        "order": "event_id.asc", "limit": "2000",
    })
    rows = []
    for offset in range(0, 5000, 1000):
        page_query = query + "&offset=" + str(offset)
        try:
            page = read_json(SUPABASE_URL + "/rest/v1/herold_decisions?" + page_query, headers)
        except TransientReadError as error:
            print(f"::warning::{error}; cancellation review skipped, no proposals submitted.")
            return
        if not isinstance(page, list):
            raise ValueError("Approved-event response is not a list.")
        rows.extend(page)
        if len(page) < 1000:
            break
    detections, failures = scan_rows(rows)
    print("Cancellation source fetch failures:", len(failures))
    if failures:
        print("::warning::Some cancellation sources were unreachable; no conclusion for those events.")
        for event_id, reason in sorted(failures):
            print("Source skipped:", event_id, reason)
    print("Explicit cancellation candidates:", len(detections))
    if not detections:
        return
    token_url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL")
    token_secret = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not token_url or not token_secret:
        raise RuntimeError("GitHub Actions OIDC token is unavailable.")
    separator = "&" if "?" in token_url else "?"
    token_url += separator + urllib.parse.urlencode({"audience": AUDIENCE})
    token_request = urllib.request.Request(token_url, headers={"Authorization": "bearer " + token_secret})
    oidc = read_json(token_url, token_request.headers)
    token = oidc.get("value")
    if not token:
        raise RuntimeError("GitHub Actions did not return an OIDC token.")
    payload = json.dumps({"detections": detections}).encode()
    request = urllib.request.Request(ENDPOINT, data=payload, method="POST", headers={
        "apikey": PUBLISHABLE_KEY, "Authorization": "Bearer " + token,
        "Content-Type": "application/json",
    })
    created = skipped = 0
    for start in range(0, len(detections), 100):
        chunk_request = urllib.request.Request(
            ENDPOINT,
            data=json.dumps({"detections": detections[start:start+100]}).encode(),
            method="POST",
            headers={
                "apikey": PUBLISHABLE_KEY, "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(chunk_request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
        created += int(result.get("created", 0))
        skipped += int(result.get("skipped", 0))
    print("Herold cancellation proposals:", created, "created;", skipped, "already handled.")

if __name__ == "__main__":
    main()
