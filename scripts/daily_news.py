import html
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

RSS_FEEDS = [
    ("Technology", "https://huggingface.co/blog/feed.xml"),
    ("Technology", "https://simonwillison.net/atom/everything/"),
    ("Technology", "https://hnrss.org/frontpage?count=12"),
    ("Technology", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("Business", "https://techcrunch.com/category/startups/feed/"),
    ("Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("General", "https://www.sciencedaily.com/rss/top/science.xml"),
]

DEFAULT_INTERESTS = (
    "2nd-year B.Tech CSE student & Google Student Ambassador (GSA 2026) in Telangana, India, "
    "using a Windows laptop with NVIDIA RTX 2050 (4GB VRAM) and Android 16. "
    "Building an offline Hyderabadi-style local LLM (fine-tuning small open-source models on RTX 2050), "
    "ASTRA (SIH), N Drop, short-form 4K tech reels, and UiPath RPA / Studio Web / Agentic Automation; "
    "studying ML, DBMS, COA, and DSA for Season 2027 SWE internships. "
    "Highest priority: AI models, newly released AI tools, AI agents, small/efficient open-weight LLMs, "
    "dev & automation tools, coding workflows, India tech updates. "
    "Secondary: startups, cybersecurity, chips/hardware, and 1-2 major World/Science stories. "
    "Skip hype, clickbait, PR, and unconfirmed teasers."
)

SYSTEM_PROMPT = """You are a smart friend explaining today's news over chai to a CS student & builder.
Pick 6 to 8 of today's genuinely high-signal stories from the candidate feed list and rewrite them so the reader feels compelled to read and excited to study or build.

Reader profile & interests: {interests}

Strict JSON output rules:
Return ONLY a valid JSON array (no markdown fences). Each item must match:
{{
  "title": "Sharp, curiosity-sparking headline (max 80 chars, NO person's name)",
  "topic": "World" | "Technology" | "Business" | "General",
  "subtopic": "AI Tools" | "Newly Released AI Tools" | "Other News" (REQUIRED when topic is "Technology"; omit or "" for other topics),
  "description": "1 engaging hook sentence (14-24 words) with light Tenglish allowed; NO person's name.",
  "details": "Three distinct paragraphs separated by \\n\\n. Paragraph 1: What happened in clear simple English (85-90%) with natural light Tenglish (10-15% in English script only, e.g. 'simple ga cheppalante', 'real-world scene', 'baga useful' — NEVER Telugu script). Paragraph 2: How it works under the hood + one solid everyday analogy or real-life example, why it matters for builders on modest hardware (like 4GB VRAM). Paragraph 3: Must begin with 'STUDY SPARK: ' and suggest one quick 10-minute CS concept (ML/DBMS/COA/DSA), mini Python/automation experiment, or sharp question.",
  "link": "Exact source URL from the candidate item"
}}

Style rules:
- NEVER mention the reader's name anywhere in titles, descriptions, or details.
- Never use Telugu script; keep Tenglish strictly in English letters.
- Direct, honest, zero fluff, zero fake motivation, zero corporate/robotic tone.
- Never invent URLs; copy the exact link from the candidate item.
"""


def strip_html(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text or "")
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def fetch_url(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "N-DROP-Daily-News/1.0 (+https://n-drop.vercel.app)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_feed(default_topic: str, url: str, limit: int = 6) -> list[dict]:
    raw = fetch_url(url)
    root = ET.fromstring(raw)
    items: list[dict] = []

    # RSS 2.0
    for item in root.findall(".//item")[:limit]:
        title = strip_html(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        summary = strip_html(item.findtext("description") or "")[:360]
        if title and link:
            items.append({"hint_topic": default_topic, "title": title, "link": link, "summary": summary})

    if items:
        return items

    # Atom
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in root.findall(".//atom:entry", ns)[:limit]:
        title = strip_html(entry.findtext("atom:title", default="", namespaces=ns))
        link_el = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
        link = (link_el.get("href") if link_el is not None else "") or ""
        summary = strip_html(
            entry.findtext("atom:summary", default="", namespaces=ns)
            or entry.findtext("atom:content", default="", namespaces=ns)
        )[:360]
        if title and link:
            items.append({"hint_topic": default_topic, "title": title, "link": link.strip(), "summary": summary})

    return items


def fetch_existing_keys(api_url: str) -> tuple[set[str], set[str]]:
    req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    existing = data.get("entries", [])
    titles = {e.get("title", "").strip().lower() for e in existing if e.get("title")}
    links = {e.get("link", "").strip().lower() for e in existing if e.get("link")}
    return titles, links


def call_gemini(api_key: str, model: str, candidates: list[dict], interests: str) -> list[dict]:
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    prompt_text = SYSTEM_PROMPT.format(interests=interests)
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": f"{prompt_text}\n\nCandidate feed items:\n{json.dumps(candidates, ensure_ascii=False)}"
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.65,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini HTTP {err.code}: {body}") from err

    parts = result.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    parsed = json.loads(text)
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        return parsed["items"]
    if not isinstance(parsed, list):
        raise ValueError("Gemini output was not a JSON array.")
    return parsed


def post_entries(api_url: str, items: list[dict]) -> int:
    req = urllib.request.Request(
        api_url,
        data=json.dumps({"items": items}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status not in (200, 201):
            raise RuntimeError(f"N DROP API returned HTTP {resp.status}")
    return len(items)


def main() -> None:
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        raise SystemExit("GEMINI_API_KEY environment variable is required.")

    api_url = os.environ.get("N_DROP_API_URL", "https://n-drop.vercel.app/api/entries").strip()
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    interests = os.environ.get("PERSONAL_INTERESTS", DEFAULT_INTERESTS).strip()

    existing_titles, existing_links = fetch_existing_keys(api_url)

    candidates: list[dict] = []
    seen_links = set(existing_links)
    for topic, feed_url in RSS_FEEDS:
        try:
            for item in parse_feed(topic, feed_url, limit=5):
                link_key = item["link"].lower()
                title_key = item["title"].lower()
                if link_key in seen_links or title_key in existing_titles:
                    continue
                seen_links.add(link_key)
                candidates.append(item)
        except Exception as exc:
            print(f"Skipping feed {feed_url}: {exc}")

    if not candidates:
        print("No new candidate items found.")
        return

    curated = call_gemini(gemini_key, model, candidates[:32], interests)
    today_ist = datetime.now(IST).date().isoformat()
    now_ms = int(time.time() * 1000)

    to_post: list[dict] = []
    for idx, entry in enumerate(curated):
        title = str(entry.get("title") or "").strip()
        link = str(entry.get("link") or "").strip()
        if not title or title.lower() in existing_titles or (link and link.lower() in existing_links):
            continue
        to_post.append(
            {
                "id": f"auto-{now_ms}-{idx}",
                "title": title,
                "topic": str(entry.get("topic") or "General").strip(),
                "subtopic": str(entry.get("subtopic") or "").strip(),
                "description": str(entry.get("description") or "").strip(),
                "details": str(entry.get("details") or "").strip(),
                "link": link,
                "date": today_ist,
                "slot": "Daily",
                "createdAt": now_ms + idx,
            }
        )

    if not to_post:
        print("All curated entries already exist in N DROP.")
        return

    posted = post_entries(api_url, to_post)
    print(f"Added {posted} personalized stories for {today_ist}.")


if __name__ == "__main__":
    main()
