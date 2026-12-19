"""Local CLI runner for N DROP's NVIDIA NIM news curator (supports paced multi-batch runs)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from news_curator import (  # noqa: E402
    RateLimitError,
    get_setting,
    ist_today_iso,
    resolve_nim_api_key,
    run_curation_batch,
)


def fetch_existing_entries(api_url: str) -> list[dict]:
    req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("entries", [])


def post_entries(api_url: str, items: list[dict], cron_secret: str = "", gate_secret: str = "") -> int:
    headers = {"Content-Type": "application/json"}
    if cron_secret:
        headers["Authorization"] = f"Bearer {cron_secret}"
    elif gate_secret:
        headers["X-Ndrop-Gate"] = gate_secret
    req = urllib.request.Request(
        api_url,
        data=json.dumps({"items": items}).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        if resp.status not in (200, 201):
            raise RuntimeError(f"N DROP API returned HTTP {resp.status}")
    return len(items)


def main() -> None:
    parser = argparse.ArgumentParser(description="Curate and push daily news to N DROP using NVIDIA NIM.")
    parser.add_argument("--batch", type=int, default=5, help="Stories per NVIDIA NIM batch (default: 5)")
    parser.add_argument("--cap", type=int, default=30, help="Daily story cap (default: 30)")
    parser.add_argument("--batches", type=int, default=1, help="Number of paced batches to run (default: 1)")
    parser.add_argument("--wait", type=int, default=300, help="Seconds to wait between batches (default: 300)")
    args = parser.parse_args()

    api_key = resolve_nim_api_key(ROOT_DIR)
    if not api_key:
        raise SystemExit("NVIDIA_NIM_API_KEY environment variable or .env entry is required.")

    api_url = get_setting("N_DROP_API_URL", ROOT_DIR, "https://n-drop.vercel.app/api/entries")
    model = get_setting("NVIDIA_NIM_MODEL", ROOT_DIR) or None
    cron_secret = get_setting("CRON_SECRET", ROOT_DIR)
    gate_secret = get_setting("ADD_SECRET", ROOT_DIR) or "gemini"

    total_added = 0
    for step in range(max(1, args.batches)):
        existing = fetch_existing_entries(api_url)
        result = None
        for attempt in range(2):
            try:
                result = run_curation_batch(
                    existing_entries=existing,
                    api_key=api_key,
                    batch_size=args.batch,
                    daily_cap=args.cap,
                    target_date=ist_today_iso(),
                    model=model,
                )
                break
            except RateLimitError as exc:
                cooldown = max(exc.retry_after or args.wait, args.wait)
                if attempt == 0:
                    print(f"Batch {step + 1}: NVIDIA NIM rate limit hit; waiting {cooldown}s before retrying...")
                    time.sleep(cooldown)
                else:
                    print(f"Batch {step + 1}: skipped after second rate limit ({exc}).")
        if result is None:
            continue
        items = result.get("items") or []
        if not items:
            print(f"Batch {step + 1}: {result['status']} (today={result['today_count']}/{args.cap}).")
            break
        posted = post_entries(api_url, items, cron_secret=cron_secret, gate_secret=gate_secret)
        total_added += posted
        print(
            f"Batch {step + 1}: added {posted} stories via {result.get('model')} "
            f"(today={result['today_count'] + posted}/{args.cap})."
        )
        if step + 1 < args.batches and args.wait > 0:
            print(f"Waiting {args.wait}s before next batch...")
            time.sleep(args.wait)

    print(f"Done. Total added this run: {total_added}.")


if __name__ == "__main__":
    main()
