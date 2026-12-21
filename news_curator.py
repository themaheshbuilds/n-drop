"""Shared RSS/Atom collector and NVIDIA NIM news curator for N DROP."""

from __future__ import annotations

import email.utils
import html
import json
import os
import re
import smtplib
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))

NVIDIA_NIM_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_NIM_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
TRACK_NIM_MODELS = {
    "ai": DEFAULT_NIM_MODEL,
    "movies": DEFAULT_NIM_MODEL,
    "other": DEFAULT_NIM_MODEL,
}
FALLBACK_NIM_MODELS = (DEFAULT_NIM_MODEL,)


class RateLimitError(RuntimeError):
    """Raised when NVIDIA NIM rate-limits requests across all retry/fallback attempts."""

    def __init__(self, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.retry_after = retry_after

VALID_TOPICS = ("World", "Technology", "Business", "Movies", "General")
TECH_SUBTOPICS = ("AI Tools", "Newly Released AI Tools", "Other News")
TOPIC_LOOKUP = {t.lower(): t for t in VALID_TOPICS}
SUBTOPIC_LOOKUP = {s.lower(): s for s in TECH_SUBTOPICS}

# (hint_topic, hint_subtopic, feed_url, source_weight)
RSS_FEEDS: list[tuple[str, str, str, int]] = [
    ("Technology", "Newly Released AI Tools", "https://openai.com/news/rss.xml", 18),
    ("Technology", "Newly Released AI Tools", "https://deepmind.google/blog/rss.xml", 18),
    ("Technology", "Newly Released AI Tools", "https://blog.google/innovation-and-ai/technology/ai/rss/", 16),
    ("Technology", "Other News", "https://research.google/blog/rss/", 14),
    ("Technology", "Newly Released AI Tools", "https://mistral.ai/news/rss", 17),
    ("Technology", "Other News", "https://blogs.nvidia.com/feed/", 14),
    ("Technology", "AI Tools", "https://aws.amazon.com/blogs/machine-learning/feed/", 12),
    ("Technology", "Other News", "https://blog.cloudflare.com/rss/", 13),
    ("Technology", "Other News", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", 12),
    ("Technology", "Other News", "https://arstechnica.com/ai/feed/", 13),
    ("Technology", "Other News", "https://www.wired.com/feed/tag/ai/latest/rss", 11),
    ("Technology", "Other News", "https://www.technologyreview.com/topic/artificial-intelligence/feed", 13),
    ("Technology", "Other News", "https://news.mit.edu/rss/topic/artificial-intelligence2", 12),
    ("Technology", "Newly Released AI Tools", "https://the-decoder.com/feed/", 13),
    ("Technology", "AI Tools", "https://www.marktechpost.com/feed/", 12),
    ("Technology", "Other News", "https://rss.arxiv.org/rss/cs.AI", 11),
    ("Technology", "Other News", "https://bair.berkeley.edu/blog/feed.xml", 12),
    ("Technology", "AI Tools", "https://magazine.sebastianraschka.com/feed", 15),
    ("Technology", "Other News", "https://indianexpress.com/section/technology/feed/", 14),
    ("Technology", "Other News", "https://www.thehindu.com/sci-tech/technology/feeder/default.rss", 14),
    ("Technology", "AI Tools", "https://huggingface.co/blog/feed.xml", 17),
    ("Technology", "AI Tools", "https://simonwillison.net/atom/everything/", 16),
    ("Technology", "Other News", "https://hnrss.org/frontpage?count=12", 13),
    ("Technology", "Newly Released AI Tools", "https://techcrunch.com/category/artificial-intelligence/feed/", 13),
    ("Business", "", "https://techcrunch.com/category/startups/feed/", 10),
    ("Business", "", "https://feeds.bbci.co.uk/news/business/rss.xml", 8),
    ("World", "", "https://feeds.bbci.co.uk/news/world/rss.xml", 8),
    ("General", "", "https://www.sciencedaily.com/rss/top/science.xml", 9),
]

AI_RSS_FEEDS: list[tuple[str, str, str, int]] = [
    item for item in RSS_FEEDS if item[0] == "Technology"
]

OTHER_RSS_FEEDS: list[tuple[str, str, str, int]] = [
    ("World", "", "https://www.thehindu.com/news/national/feeder/default.rss", 16),
    ("World", "", "https://indianexpress.com/section/india/feed/", 15),
    ("World", "", "https://feeds.bbci.co.uk/news/world/rss.xml", 15),
    ("World", "", "https://feeds.bbci.co.uk/news/politics/rss.xml", 13),
    ("World", "", "https://www.aljazeera.com/xml/rss/all.xml", 13),
    ("Business", "", "https://www.thehindu.com/business/feeder/default.rss", 14),
    ("Business", "", "https://feeds.bbci.co.uk/news/business/rss.xml", 14),
    ("Business", "", "https://techcrunch.com/category/startups/feed/", 12),
    ("General", "", "https://www.sciencedaily.com/rss/top/science.xml", 14),
    ("General", "", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml", 13),
]

MOVIES_RSS_FEEDS: list[tuple[str, str, str, int]] = [
    ("Movies", "", "https://indianexpress.com/section/entertainment/telugu/feed/", 22),
    ("Movies", "", "https://www.thehindu.com/entertainment/movies/feeder/default.rss", 18),
    ("Movies", "", "https://variety.com/v/film/feed/", 16),
    ("Movies", "", "https://deadline.com/category/film/feed/", 15),
    ("Movies", "", "https://www.hollywoodreporter.com/c/movies/feed/", 15),
    ("Movies", "", "https://collider.com/feed/", 14),
    ("Movies", "", "https://indianexpress.com/section/entertainment/feed/", 11),
    ("Movies", "", "https://www.bollywoodhungama.com/rss/news.xml", 9),
]

MOVIES_INTERESTS = (
    "College student in Hyderabad, India. Strict film industry priority order: "
    "1) HIGHEST PRIORITY: Telugu cinema / Tollywood (major releases, trailers, box office, pan-India Telugu films, director/actor updates); "
    "2) SECOND PRIORITY: Hollywood / global films (big theatrical releases, trailers, studios, streaming premieres); "
    "3) THIRD PRIORITY: Hindi / Bollywood cinema (only major releases or notable updates). "
    "Skip petty celebrity gossip, paparazzi rumours, and clickbait."
)

MOVIES_SYSTEM_PROMPT = """You are a sharp friend giving the top daily MOVIES & FILM INDUSTRY updates with strict regional priority: Telugu cinema first, then Hollywood, then Hindi.
Given a pool of candidate headlines not yet added today, pick the {batch_size} HIGHEST-SIGNAL, NON-DUPLICATE movie stories remaining and rank each strictly using the priority order below.

Reader focus: {interests}

Tone & writing rules:
- Write mostly in crisp, simple English (85-90%), with light Telangana/Andhra Tenglish sprinkled in naturally just for vibe (10-15%, strictly in English letters — e.g. 'simple ga cheppalante', 'real-world scene', 'baga hyped'). NEVER use Telugu script.
- Direct facts only. No hype, no fluff, no emojis, no intro/outro.

Output format rules (STRICT):
Return ONLY a valid JSON object matching this exact schema (no markdown fences, no commentary):
{{
  "items": [
    {{
      "id": integer (EXACT candidate 'id' number copied from the input object),
      "title": "Short, punchy English headline (max 82 chars, NO emojis, NO person's personal name)",
      "topic": "Movies",
      "subtopic": "",
      "priority": integer from 1 to 100 (90-100 = Telugu cinema / Tollywood major news; 78-89 = Hollywood / global major film news; 55-77 = Hindi / Bollywood or minor industry updates),
      "description": "1-2 crisp lines — mostly English with a light Tenglish punch, covering what happened and why it matters.",
      "details": "1 short paragraph (2-3 crisp sentences) explaining the movie update in simple English (85-90%) with light Tenglish (10-15%). Do NOT include IMPORTANT POINTS inside this string.",
      "points": ["Short key point 1", "Short key point 2", "Short key point 3"]
    }}
  ]
}}

Strict rules:
- Return up to {batch_size} items inside "items", sorted from highest priority to lowest priority.
- ALWAYS use topic "Movies" and subtopic "".
- "points" MUST contain 2 to 3 short, direct bullet takeaway strings (no leading '-' or 'Point 1').
- Prefer breadth across distinct movies/stories (do not pick 2 articles covering the exact same film event).
- Skip any item based only on X/Twitter, Instagram, or social-media rumours/fan posts.
- ONLY state facts (release dates, cast, directors, OTT platforms, box-office numbers) explicitly present in the candidate title/summary. Never guess or invent missing details.
- Keep details concise — no extensive background or long essays.
- NEVER use emojis anywhere.
- NEVER use Telugu Unicode script; Tenglish must use English letters only.
- ALWAYS include exact integer "id" from the candidate list.
- NEVER mention Mahesh or any personal reader name inside any field.
"""

OTHER_INTERESTS = (
    "College student in Hyderabad, India who wants crisp daily non-AI general awareness: "
    "major Indian national news & policy, global geopolitics & world news, business/economy/markets/startups, "
    "and big science/space/environment stories. "
    "Skip AI model/tool launches (covered separately), crime blotter trivia, gold-rate daily tickers, "
    "live blog stubs, gossip, hype, and duplicate headlines."
)

OTHER_SYSTEM_PROMPT = """You are a sharp friend giving the top daily NON-AI news updates (World, Politics, Business, Economy, Science).
Given a pool of candidate headlines not yet added today, pick the {batch_size} HIGHEST-SIGNAL, NON-DUPLICATE stories remaining and rank each by real-world importance for today.

Reader focus: {interests}

Tone & writing rules:
- Write mostly in crisp, simple English (85-90%), with light Telangana/Andhra Tenglish sprinkled in naturally just for vibe (10-15%, strictly in English letters — e.g. 'simple ga cheppalante', 'real-world scene', 'baga useful'). NEVER use Telugu script.
- Direct facts only. No hype, no fluff, no emojis, no intro/outro, no robotic corporate tone.

Output format rules (STRICT):
Return ONLY a valid JSON object matching this exact schema (no markdown fences, no commentary):
{{
  "items": [
    {{
      "id": integer (EXACT candidate 'id' number copied from the input object),
      "title": "Short, punchy English headline (max 82 chars, NO emojis, NO person's personal name)",
      "topic": "World" | "Business" | "General",
      "subtopic": "",
      "priority": integer from 1 to 100 (90-100 = biggest India/world/economy headline of the day; 75-89 = major policy/business/science story; 55-74 = solid general awareness story),
      "description": "1-2 crisp lines — mostly English with a light Tenglish punch, covering what happened and why it matters.",
      "details": "1-2 short, easy-to-understand paragraphs explaining what happened and why it matters in crisp English (85-90%) with light natural Tenglish (10-15%). Do NOT include IMPORTANT POINTS inside this string.",
      "points": ["Short key point 1", "Short key point 2", "Short key point 3"]
    }}
  ]
}}

Strict rules:
- Return up to {batch_size} items inside "items", sorted from highest priority to lowest priority.
- ONLY use topic "World", "Business", or "General" (NEVER "Technology").
- "points" MUST contain 2 to 3 short, direct bullet takeaway strings (no leading '-' or 'Point 1').
- Prefer breadth across distinct major stories (do not pick 2 articles covering the exact same event).
- NEVER use emojis anywhere.
- NEVER use Telugu Unicode script; Tenglish must use English letters only.
- ALWAYS include exact integer "id" from the candidate list.
- NEVER mention Mahesh or any personal reader name inside any field.
"""

DEFAULT_INTERESTS = (
    "2nd-year B.Tech CSE student & builder in Telangana, India, passionate about lightweight open-weight LLMs, "
    "local model fine-tuning, agentic automation workflows, coding tools, and SWE internship prep. "
    "Core CS focus: Machine Learning (ML), DBMS, Computer Organization & Architecture (COA), and DSA. "
    "Highest priority: major AI model launches, newly released AI tools, open-weight small/efficient LLMs, "
    "AI agents, developer/automation tooling, coding workflows, and India tech policy/ecosystem updates. "
    "Secondary priority: startups, cybersecurity, hardware/chips, and 1-2 major World/Science stories worth knowing. "
    "Skip hype, clickbait, duplicate headlines, minor corporate PR, and unconfirmed teasers."
)

SYSTEM_PROMPT = """You are a tech-savvy friend giving the top AI and tech news updates.
Given a pool of candidate headlines not yet added today, pick the {batch_size} HIGHEST-SIGNAL, NON-DUPLICATE stories remaining and rank each by real-world importance for today.

Reader focus: {interests}

Tone & writing rules:
- Write mostly in crisp, simple English (85-90%), with light Telangana/Andhra Tenglish sprinkled in naturally just for vibe (10-15%, strictly in English letters — e.g. 'simple ga cheppalante', 'real-world scene', 'baga useful'). NEVER use Telugu script.
- Direct facts only. No hype, no fluff, no emojis, no intro/outro, no robotic corporate tone.

Output format rules (STRICT):
Return ONLY a valid JSON object matching this exact schema (no markdown fences, no commentary):
{{
  "items": [
    {{
      "id": integer (EXACT candidate 'id' number copied from the input object),
      "title": "Short, punchy English headline (max 82 chars, NO emojis, NO person's personal name)",
      "topic": "World" | "Technology" | "Business" | "General",
      "subtopic": "AI Tools" | "Newly Released AI Tools" | "Other News" (REQUIRED when topic is "Technology"; "" otherwise),
      "priority": integer from 1 to 100 (90-100 = biggest breaking AI model/tool/India milestone of the day; 75-89 = strong dev/open-weight/research release; 55-74 = useful engineering/startup/world story),
      "description": "1-2 crisp lines — mostly English with a light Tenglish punch, covering what happened and why it matters.",
      "details": "1-2 short, easy-to-understand paragraphs explaining what happened and why it matters in crisp English (85-90%) with light natural Tenglish (10-15%). Do NOT include IMPORTANT POINTS or STUDY SPARK inside this string.",
      "points": ["Short key point 1", "Short key point 2", "Short key point 3"]
    }}
  ]
}}

Strict rules:
- Return up to {batch_size} items inside "items", sorted from highest priority to lowest priority.
- "points" MUST contain 2 to 3 short, direct bullet takeaway strings (no leading '-' or 'Point 1').
- Prefer breadth across major stories (do not pick 2 articles covering the exact same event).
- NEVER use emojis anywhere.
- NEVER use Telugu Unicode script; Tenglish must use English letters only.
- ALWAYS include exact integer "id" from the candidate list.
- NEVER mention Mahesh or any personal reader name inside any field.
"""

_TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
}

_FORBIDDEN_NAME_RE = re.compile(r"\b(?:vilasagaram|mahesh)\b", re.IGNORECASE)
_TELUGU_SCRIPT_RE = re.compile(r"[\u0c00-\u0c7f]+")
_EMOJI_RE = re.compile(
    "["
    "\U0001f300-\U0001faff"
    "\U00002600-\U000027bf"
    "\U0000fe00-\U0000fe0f"
    "\U0001f1e0-\U0001f1ff"
    "]+",
    flags=re.UNICODE,
)


def ist_today_iso(now: datetime | None = None) -> str:
    current = now or datetime.now(IST)
    return current.astimezone(IST).date().isoformat()


def load_local_env(base_dir: Path | None = None) -> dict[str, str]:
    """Read key=value settings from local .env / .env.local files when not on Vercel."""
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return {}
    root = base_dir or Path(__file__).resolve().parent
    values: dict[str, str] = {}
    for filename in (".env", ".env.local"):
        env_path = root / filename
        if not env_path.is_file():
            continue
        try:
            content = env_path.read_text(encoding="utf-8")
        except OSError:
            continue
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1]
            if key:
                values[key] = val
    return values


def get_setting(name: str, base_dir: Path | None = None, default: str = "") -> str:
    """Resolve an env setting from os.environ first, falling back to local .env files."""
    if name in os.environ:
        return (os.environ.get(name) or "").strip()
    local_val = load_local_env(base_dir).get(name)
    if local_val is not None:
        return local_val.strip()
    return default


def resolve_nim_api_key(base_dir: Path | None = None) -> str:
    """Return primary NVIDIA NIM API key from os.environ or local .env files."""
    for key_name in ("NVIDIA_NIM_API_KEY", "NVIDIA_API_KEY"):
        if key_name in os.environ:
            val = (os.environ.get(key_name) or "").strip()
            if val:
                return val
            if key_name == "NVIDIA_NIM_API_KEY":
                continue
    if "NVIDIA_NIM_API_KEY" in os.environ and not (os.environ.get("NVIDIA_NIM_API_KEY") or "").strip():
        if "NVIDIA_API_KEY" in os.environ:
            return ""
    local_env = load_local_env(base_dir)
    return (local_env.get("NVIDIA_NIM_API_KEY") or local_env.get("NVIDIA_API_KEY") or "").strip()


def resolve_nim_api_key_for_track(track: str = "ai", base_dir: Path | None = None) -> str:
    """Return the track-specific NVIDIA NIM API key."""
    norm = (track or "ai").strip().lower()
    if norm == "other":
        return get_setting("NVIDIA_NIM_API_KEY_OTHER", base_dir)
    if norm == "movies":
        return get_setting("NVIDIA_NIM_API_KEY_MOVIES", base_dir)
    return resolve_nim_api_key(base_dir)


def strip_html(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text or "")
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def sanitize_text(text: str) -> str:
    cleaned = _EMOJI_RE.sub("", text or "")
    cleaned = _TELUGU_SCRIPT_RE.sub("", cleaned)
    cleaned = _FORBIDDEN_NAME_RE.sub("the builder", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def sanitize_multiline(text: str) -> str:
    paragraphs = [sanitize_text(p) for p in re.split(r"\n{2,}", text or "") if p.strip()]
    return "\n\n".join(paragraphs)


def normalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlsplit(raw)
        query_pairs = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
            if k.lower() not in _TRACKING_QUERY_PARAMS
        ]
        clean_path = parsed.path.rstrip("/") or "/"
        normalized = urllib.parse.urlunsplit(
            (
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                clean_path,
                urllib.parse.urlencode(query_pairs),
                "",
            )
        )
        return normalized.lower()
    except Exception:
        return raw.lower().rstrip("/")


def normalize_title_key(title: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    return cleaned


_TITLE_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "from", "that", "this", "its", "are", "was", "were",
        "has", "have", "had", "will", "can", "into", "over", "after", "before", "under",
        "now", "new", "out", "all", "more", "than", "about", "just", "your", "how", "why",
        "what", "when", "where", "who", "says", "said", "amid", "even", "they", "their",
        "not", "but", "you", "our", "via", "per", "also", "been", "being", "use", "using",
        "launch", "launches", "launched", "release", "releases", "released", "debut",
        "debuts", "introduces", "announces", "announced", "reveals", "unveils", "rolls",
        "report", "reports", "tool", "tools", "model", "models", "news", "tech", "company",
    }
)


def _title_tokens(title: str) -> frozenset[str]:
    norm = normalize_title_key(title)
    if not norm:
        return frozenset()
    return frozenset(
        tok for tok in norm.split() if len(tok) >= 3 and tok not in _TITLE_STOPWORDS
    )


def _is_near_duplicate(tokens: frozenset[str], seen_token_sets: list[frozenset[str]]) -> bool:
    if len(tokens) < 3:
        return False
    for other in seen_token_sets:
        if len(other) < 3:
            continue
        overlap = len(tokens & other)
        if overlap < 3:
            continue
        min_len = min(len(tokens), len(other))
        union_len = len(tokens | other)
        if overlap >= 4 and (overlap / min_len) >= 0.60:
            return True
        if union_len > 0 and (overlap / union_len) >= 0.50:
            return True
    return False


def normalize_topic_subtopic(raw_topic: str, raw_subtopic: str) -> tuple[str, str]:
    t = (raw_topic or "").strip()
    s = (raw_subtopic or "").strip()
    if t.lower() in SUBTOPIC_LOOKUP:
        return "Technology", SUBTOPIC_LOOKUP[t.lower()]
    topic = TOPIC_LOOKUP.get(t.lower(), "General")
    if topic == "Technology":
        return topic, SUBTOPIC_LOOKUP.get(s.lower(), "Other News")
    return topic, ""


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in elem:
        if _local_tag(child.tag) in wanted:
            text = "".join(child.itertext()).strip()
            if text:
                return text
    return ""


def _parse_pub_timestamp(raw_date: str) -> float:
    val = (raw_date or "").strip()
    if not val:
        return 0.0
    try:
        dt = email.utils.parsedate_to_datetime(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    try:
        iso_val = val[:-1] + "+00:00" if val.endswith("Z") else val
        dt = datetime.fromisoformat(iso_val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return 0.0


def fetch_url(url: str, timeout: float = 3.0) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "N-DROP-NewsCurator/2.0 (+https://n-drop.vercel.app)",
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_feed(
    hint_topic: str,
    hint_subtopic: str,
    url: str,
    source_weight: int = 10,
    limit: int = 4,
) -> list[dict]:
    raw = fetch_url(url)
    root = ET.fromstring(raw)
    items: list[dict] = []

    item_nodes = [
        el
        for el in root.iter()
        if _local_tag(el.tag) in ("item", "entry")
    ]

    for node in item_nodes[: limit * 2]:
        tag_type = _local_tag(node.tag)
        title = sanitize_text(strip_html(_child_text(node, "title")))
        if not title:
            continue

        link = ""
        if tag_type == "entry":
            for child in node:
                if _local_tag(child.tag) == "link":
                    rel = (child.get("rel") or "alternate").lower()
                    href = (child.get("href") or "").strip()
                    if href and (rel == "alternate" or not link):
                        link = href
                        if rel == "alternate":
                            break
        if not link:
            link = _child_text(node, "link", "id").strip()

        # Unwrap Bing News RSS apiclick redirect to direct publisher URL when present.
        if "bing.com/news/apiclick.aspx" in link.lower():
            qs_url = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query).get("url")
            if qs_url and qs_url[0].startswith(("http://", "https://")):
                link = qs_url[0].strip()

        if not link.startswith(("http://", "https://")):
            continue

        summary_raw = _child_text(node, "description", "summary", "content", "encoded")
        summary = sanitize_text(strip_html(summary_raw))[:150]
        pub_raw = _child_text(node, "pubDate", "published", "updated", "date")
        pub_ts = _parse_pub_timestamp(pub_raw)

        items.append(
            {
                "hint_topic": hint_topic,
                "hint_subtopic": hint_subtopic,
                "source_weight": source_weight,
                "pub_ts": pub_ts,
                "title": title,
                "link": link,
                "summary": summary,
            }
        )
        if len(items) >= limit:
            break

    return items


def collect_candidates(
    existing_entries: list[dict],
    feeds: list[tuple[str, str, str, int]] | None = None,
    per_feed_limit: int = 2,
    max_candidates: int = 12,
) -> tuple[list[dict], list[dict]]:
    """Fetch feeds in parallel, deduplicate against existing entries, and pre-rank candidates."""
    feed_list = feeds or RSS_FEEDS
    seen_links = {
        normalize_url(e.get("link", ""))
        for e in existing_entries
        if e.get("link")
    }
    seen_titles = {
        normalize_title_key(e.get("title", ""))
        for e in existing_entries
        if e.get("title")
    }
    seen_links.discard("")
    seen_titles.discard("")

    fetched_batches: list[list[dict]] = []
    errors: list[dict] = []

    with ThreadPoolExecutor(max_workers=24) as pool:
        future_map = {
            pool.submit(parse_feed, t, sub, url, weight, per_feed_limit): url
            for t, sub, url, weight in feed_list
        }
        for future in as_completed(future_map):
            feed_url = future_map[future]
            try:
                rows = future.result()
                if rows:
                    fetched_batches.append(rows)
            except Exception as exc:
                errors.append({"feed": feed_url, "error": str(exc)})

    now_ts = time.time()
    seen_token_sets = [
        toks for e in existing_entries
        if (toks := _title_tokens(e.get("title", "")))
    ]

    # Score first so the highest-priority primary source wins when two outlets cover the same story.
    scored_items: list[dict] = []
    for batch in fetched_batches:
        for item in batch:
            norm_link = normalize_url(item["link"])
            norm_title = normalize_title_key(item["title"])
            if not norm_link or not norm_title:
                continue
            age_hours = max(0.0, (now_ts - item["pub_ts"]) / 3600.0) if item["pub_ts"] > 0 else 18.0
            if age_hours > 96.0:
                continue
            recency_bonus = max(0.0, 24.0 - age_hours) * 0.6
            item["pre_score"] = round(item["source_weight"] + recency_bonus, 2)
            scored_items.append(item)

    scored_items.sort(key=lambda x: (x.get("pre_score", 0.0), x.get("pub_ts", 0.0)), reverse=True)

    deduped: list[dict] = []
    for item in scored_items:
        norm_link = normalize_url(item["link"])
        norm_title = normalize_title_key(item["title"])
        toks = _title_tokens(item["title"])
        if norm_link in seen_links or norm_title in seen_titles or _is_near_duplicate(toks, seen_token_sets):
            continue
        seen_links.add(norm_link)
        seen_titles.add(norm_title)
        if toks:
            seen_token_sets.append(toks)
        deduped.append(item)
        if len(deduped) >= max_candidates:
            break

    return deduped, errors


_NIM_ITEMS_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "ndrop_news_batch",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "title": {"type": "string"},
                            "topic": {"type": "string"},
                            "subtopic": {"type": "string"},
                            "priority": {"type": "integer"},
                            "description": {"type": "string"},
                            "details": {"type": "string"},
                            "points": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                        "required": [
                            "id",
                            "title",
                            "topic",
                            "subtopic",
                            "priority",
                            "description",
                            "details",
                            "points",
                        ],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["items"],
            "additionalProperties": False,
        },
    },
}


def _repair_orphan_details_points(cleaned_json: str) -> str:
    """Repair common LLM JSON mistakes (orphan IMPORTANT POINTS string before ',' or '}', trailing commas)."""
    repaired = re.sub(
        r'("details"\s*:\s*"(?:[^"\\]|\\.)*")\s*,\s*"((?:IMPORTANT|KEY)\s+POINTS:[^"\\]*(?:\\.[^"\\]*)*)"(?=\s*[,}])',
        lambda m: f'{m.group(1)[:-1]}\\n\\n{m.group(2)}"',
        cleaned_json,
        flags=re.IGNORECASE,
    )
    # Remove trailing commas before } or ] (common minor JSON error).
    repaired = re.sub(r",(\s*[}\]])", r"\1", repaired)
    return repaired


def _strip_model_wrappers(raw_text: str) -> str:
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", raw_text or "", flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    if cleaned.startswith("[") or cleaned.startswith("{"):
        return cleaned
    arr_start = cleaned.find("[")
    arr_end = cleaned.rfind("]")
    if arr_start != -1 and arr_end > arr_start:
        return cleaned[arr_start : arr_end + 1]
    obj_start = cleaned.find("{")
    obj_end = cleaned.rfind("}")
    if obj_start != -1 and obj_end > obj_start:
        return cleaned[obj_start : obj_end + 1]
    return cleaned


def _read_nim_response_text(resp, deadline_monotonic: float) -> str:
    """Read either SSE streaming chunks or a standard JSON completion response from NIM."""
    ctype = (resp.headers.get("Content-Type") or "").lower() if getattr(resp, "headers", None) else ""
    chunks: list[str] = []
    raw_lines: list[str] = []
    saw_sse = "text/event-stream" in ctype
    for raw_line in resp:
        if time.monotonic() > deadline_monotonic:
            raise TimeoutError("NVIDIA NIM stream timed out before completion.")
        line = raw_line.decode("utf-8", errors="replace").strip()
        if not line:
            continue
        if line.startswith("data:"):
            saw_sse = True
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                evt = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            delta = (evt.get("choices") or [{}])[0].get("delta", {})
            piece = delta.get("content")
            if piece:
                chunks.append(piece)
        elif not saw_sse:
            raw_lines.append(line)
            if sum(len(x) for x in raw_lines) > 262144:
                break
    if saw_sse:
        return "".join(chunks)
    raw_json = "\n".join(raw_lines)
    if raw_json:
        parsed_raw = json.loads(raw_json)
        return (
            parsed_raw.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
    return ""


def call_nvidia_nim(
    api_key: str,
    candidates: list[dict],
    batch_size: int = 5,
    model: str | None = None,
    interests: str = DEFAULT_INTERESTS,
    endpoint: str | None = None,
    already_covered_titles: list[str] | None = None,
    system_prompt: str | None = None,
) -> tuple[list[dict], str]:
    """Curate and priority-score top remaining candidates via NVIDIA NIM."""
    target_endpoint = (
        endpoint
        or os.environ.get("NVIDIA_NIM_ENDPOINT")
        or NVIDIA_NIM_ENDPOINT
    ).strip()

    preferred_model = (model or get_setting("NVIDIA_NIM_MODEL") or DEFAULT_NIM_MODEL).strip()
    models_to_try = [preferred_model] + [m for m in FALLBACK_NIM_MODELS if m != preferred_model]
    attempts = models_to_try if len(models_to_try) > 1 else [preferred_model, preferred_model]

    compact_candidates = [
        {
            "id": idx + 1,
            "topic": c["hint_topic"],
            "subtopic": c["hint_subtopic"],
            "score": c.get("pre_score", c.get("source_weight", 10)),
            "title": c["title"],
            "summary": (c.get("summary") or "")[:120],
        }
        for idx, c in enumerate(candidates)
    ]

    covered_block = ""
    if already_covered_titles:
        trimmed = [t.strip() for t in already_covered_titles if t and t.strip()][:30]
        if trimmed:
            covered_block = (
                "Already published today (SKIP any candidate covering these same events, even from a different site):\n"
                + "\n".join(f"- {t}" for t in trimmed)
                + "\n\n"
            )

    prompt_template = system_prompt or SYSTEM_PROMPT
    system_msg = prompt_template.format(batch_size=batch_size, interests=interests)
    user_msg = (
        f"{covered_block}"
        f"Pick up to {batch_size} highest-priority remaining stories by integer 'id' "
        f"and rank them by priority (1-100). Write direct facts in crisp English (85-90%) with light "
        f"Telangana/Andhra Tenglish (10-15%, English letters only). Put the narrative summary in 'details' "
        f"and put 2-3 concise bullet takeaways in the 'points' array (NO 'STUDY SPARK'). "
        f"Return JSON object with key 'items':\n"
        f"{json.dumps(compact_candidates, ensure_ascii=False)}"
    )

    last_error: Exception | None = None
    saw_rate_limit = False
    max_retry_after: int | None = None
    total_slept = 0.0
    call_started = time.monotonic()
    response_format_mode = "json_schema"

    for idx_model, candidate_model in enumerate(attempts):
        elapsed_total = time.monotonic() - call_started
        if idx_model > 0 and elapsed_total >= 14.0:
            break
        remaining_budget = max(8.0, 24.0 - elapsed_total)
        # With SSE streaming active, socket read timeout catches idle stalls without dropping slow multi-token bursts.
        req_timeout = int(min(14.0, remaining_budget)) if idx_model == 0 else int(min(10.0, remaining_budget))

        payload = {
            "model": candidate_model,
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.25 if idx_model == 0 else 0.1,
            "top_p": 0.9,
            "max_tokens": min(1200, max(500, batch_size * 300)),
            "stream": True,
        }
        if response_format_mode == "json_schema":
            payload["response_format"] = _NIM_ITEMS_RESPONSE_FORMAT
        elif response_format_mode == "json_object":
            payload["response_format"] = {"type": "json_object"}
        if any(tag in candidate_model.lower() for tag in ("qwen", "nemotron", "glm", "minimax")):
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        req = urllib.request.Request(
            target_endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream, application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                content = _read_nim_response_text(resp, call_started + 24.0)
        except urllib.error.HTTPError as err:
            err_body = err.read().decode("utf-8", errors="replace")
            last_error = RuntimeError(f"NVIDIA NIM HTTP {err.code} ({candidate_model}): {err_body}")
            if err.code == 429:
                saw_rate_limit = True
                raw_retry = (err.headers.get("Retry-After") or "").strip() if err.headers else ""
                try:
                    retry_sec = max(1, int(float(raw_retry)))
                except (TypeError, ValueError):
                    retry_sec = 2
                max_retry_after = max(max_retry_after or 0, retry_sec)
                if idx_model + 1 < len(attempts) and total_slept < 3.0:
                    pause = min(float(retry_sec), 1.5, 3.0 - total_slept)
                    if pause > 0:
                        time.sleep(pause)
                        total_slept += pause
                continue
            if err.code in (400, 422) and response_format_mode == "json_schema":
                response_format_mode = "json_object"
                continue
            if err.code in (400, 404, 410, 422, 500, 502, 503):
                continue
            raise last_error from err
        except Exception as exc:
            last_error = RuntimeError(f"NVIDIA NIM error ({candidate_model}): {exc}")
            continue

        cleaned = _repair_orphan_details_points(_strip_model_wrappers(content))
        parsed = None
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            # Salvage valid JSON objects when an item string hits a trailing cut or inner quote.
            salvaged: list[dict] = []
            decoder = json.JSONDecoder()
            pos = 0
            while pos < len(cleaned):
                brace = cleaned.find("{", pos)
                if brace == -1:
                    break
                try:
                    obj, end_idx = decoder.raw_decode(cleaned, brace)
                    if isinstance(obj, dict) and (obj.get("id") is not None or obj.get("title") or obj.get("link")):
                        salvaged.append(obj)
                    pos = end_idx
                except json.JSONDecodeError:
                    pos = brace + 1
            if salvaged:
                return salvaged, candidate_model
            last_error = ValueError(f"NVIDIA NIM model {candidate_model} returned invalid JSON: {exc}")
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
            return parsed["items"], candidate_model
        if isinstance(parsed, list):
            return parsed, candidate_model
        last_error = ValueError(f"NVIDIA NIM model {candidate_model} did not return a JSON array.")

    if saw_rate_limit:
        raise RateLimitError(
            str(last_error or "NVIDIA NIM rate limit reached (HTTP 429)."),
            retry_after=max_retry_after or 300,
        )
    raise last_error or RuntimeError(f"NVIDIA NIM request failed for {preferred_model}.")


def normalize_curated_entries(
    raw_items: list[dict],
    candidates: list[dict],
    existing_entries: list[dict],
    target_date: str,
    now_ms: int | None = None,
    allow_shared_source_url: bool = False,
) -> list[dict]:
    """Validate curated entries, enforce exact candidate URLs, dedupe, and sort by priority."""
    ts_base = now_ms if now_ms is not None else int(time.time() * 1000)
    by_id = {idx + 1: c for idx, c in enumerate(candidates)}
    by_norm_link = {normalize_url(c["link"]): c for c in candidates if c.get("link")}
    by_norm_title = {normalize_title_key(c["title"]): c for c in candidates if c.get("title")}

    existing_links = {normalize_url(e.get("link", "")) for e in existing_entries if e.get("link")}
    existing_titles = {normalize_title_key(e.get("title", "")) for e in existing_entries if e.get("title")}
    existing_token_sets = [
        toks for e in existing_entries
        if (toks := _title_tokens(e.get("title", "")))
    ]

    cleaned_items: list[dict] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue

        raw_id = item.get("id")
        try:
            parsed_id = int(raw_id) if raw_id is not None and str(raw_id).strip() != "" else None
        except (TypeError, ValueError):
            parsed_id = None
        raw_link = str(item.get("link") or item.get("url") or "").strip()
        raw_title = sanitize_text(str(item.get("title") or item.get("name") or "").strip())
        matched_candidate = (
            by_id.get(parsed_id)
            or by_norm_link.get(normalize_url(raw_link))
            or by_norm_title.get(normalize_title_key(raw_title))
        )
        if not matched_candidate and allow_shared_source_url and raw_link:
            norm_raw = normalize_url(raw_link)
            matched_candidate = next(
                (c for c in candidates if norm_raw in normalize_url(c["link"]) or normalize_url(c["link"]) in norm_raw),
                None,
            )
        if not matched_candidate:
            # Reject invented URLs that were not in the fetched candidate pool.
            continue

        final_link = matched_candidate["link"]
        final_title = (raw_title or matched_candidate["title"])[:96].strip()
        if allow_shared_source_url and re.search(
            r"\b(?:ott\s+releases|movie\s+releases|this\s+week|weekend\s+watchlist|movies\s+releasing|movies\s+to\s+watch|releases\s+to\s+stream|fresh\s+releases)\b",
            final_title,
            flags=re.IGNORECASE,
        ):
            continue
        norm_link = normalize_url(final_link)
        norm_title = normalize_title_key(final_title)
        cand_norm_title = normalize_title_key(matched_candidate["title"])
        final_tokens = _title_tokens(final_title)
        cand_tokens = _title_tokens(matched_candidate["title"])

        if (
            not final_title
            or norm_title in existing_titles
            or _is_near_duplicate(final_tokens, existing_token_sets)
            or (
                not allow_shared_source_url
                and (
                    norm_link in existing_links
                    or cand_norm_title in existing_titles
                    or _is_near_duplicate(cand_tokens, existing_token_sets)
                )
            )
        ):
            continue

        existing_links.add(norm_link)
        existing_titles.add(norm_title)
        if not allow_shared_source_url and cand_norm_title:
            existing_titles.add(cand_norm_title)
        if final_tokens:
            existing_token_sets.append(final_tokens)
        if not allow_shared_source_url and cand_tokens and cand_tokens != final_tokens:
            existing_token_sets.append(cand_tokens)

        topic, subtopic = normalize_topic_subtopic(
            str(item.get("topic") or matched_candidate.get("hint_topic") or "General"),
            str(item.get("subtopic") or matched_candidate.get("hint_subtopic") or ""),
        )

        try:
            priority = int(float(item.get("priority", 50)))
        except (TypeError, ValueError):
            priority = 50
        priority = max(1, min(100, priority))

        description = sanitize_text(str(item.get("description") or matched_candidate.get("summary") or ""))
        details = sanitize_multiline(str(item.get("details") or ""))
        raw_points = item.get("points")
        if isinstance(raw_points, list) and not re.search(
            r"(?:IMPORTANT|KEY)\s+POINTS|HIGHLIGHTS", details, flags=re.IGNORECASE
        ):
            clean_points = []
            for rp in raw_points:
                cleaned_pt = re.sub(
                    r"^(?:[-*•]\s*|\d+[.)]\s*|point\s*\d+\s*[:.)\-]\s*)+",
                    "",
                    sanitize_text(str(rp or "")),
                    flags=re.IGNORECASE,
                ).strip()
                if cleaned_pt:
                    clean_points.append(cleaned_pt)
            if clean_points:
                bullets = "\n".join(f"- {pt}" for pt in clean_points[:3])
                details = f"{details}\n\nIMPORTANT POINTS:\n{bullets}" if details else f"IMPORTANT POINTS:\n{bullets}"

        cleaned_items.append(
            {
                "id": f"nim-{ts_base}-{idx}",
                "title": final_title,
                "topic": topic,
                "subtopic": subtopic,
                "priority": priority,
                "description": description,
                "details": details,
                "link": final_link,
                "date": target_date,
                "slot": "Daily",
                "createdAt": ts_base + idx,
            }
        )

    cleaned_items.sort(key=lambda e: (-e["priority"], -e["createdAt"]))
    return cleaned_items


def find_duplicate_entries(entries: list[dict]) -> list[dict]:
    """Return lower-priority/duplicate entries matching by URL, normalized title, or near-duplicate tokens."""
    ordered = sorted(
        entries,
        key=lambda e: (-int(e.get("priority") or 50), -int(e.get("createdAt") or 0)),
    )
    seen_links: set[str] = set()
    seen_titles: set[str] = set()
    seen_tokens: list[frozenset[str]] = []
    dupes: list[dict] = []

    for e in ordered:
        nl = normalize_url(e.get("link", ""))
        nt = normalize_title_key(e.get("title", ""))
        toks = _title_tokens(e.get("title", ""))
        if (
            (nl and nl in seen_links)
            or (nt and nt in seen_titles)
            or _is_near_duplicate(toks, seen_tokens)
        ):
            dupes.append(e)
        else:
            if nl:
                seen_links.add(nl)
            if nt:
                seen_titles.add(nt)
            if toks:
                seen_tokens.append(toks)
    return dupes


def _redact_secrets(text: str) -> str:
    cleaned = text or ""
    cleaned = re.sub(r"nvapi-[A-Za-z0-9_-]{8,}", "nvapi-[REDACTED]", cleaned)
    cleaned = re.sub(r"sb_secret_[A-Za-z0-9_-]{8,}", "sb_secret_[REDACTED]", cleaned)
    cleaned = re.sub(r"\bre_[A-Za-z0-9_-]{8,}", "re_[REDACTED]", cleaned)
    cleaned = re.sub(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[JWT_REDACTED]", cleaned)
    cleaned = re.sub(r"(Bearer\s+)[A-Za-z0-9._-]+", r"\1[REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned


def format_ist_now(now: datetime | None = None) -> str:
    current = (now or datetime.now(IST)).astimezone(IST)
    return current.strftime("%b %d, %Y · %I:%M %p IST")


def build_cron_email_content(
    *,
    is_success: bool,
    track_label: str,
    norm_track: str,
    model: str | None = None,
    added: int = 0,
    today_count: int = 0,
    items: list[dict] | None = None,
    reason: str = "",
    details: str = "",
) -> tuple[str, str, str]:
    """Return (subject, plain_text_body, html_body) with Monument styling and escaped values."""
    timestamp_ist = format_ist_now()
    safe_details = _redact_secrets(details or "").strip()
    model_str = model or DEFAULT_NIM_MODEL
    story_list = items or []

    if is_success:
        noun = "story" if added == 1 else "stories"
        subject = f"[N DROP] {track_label}: added {added} {noun} ({ist_today_iso()})"
        plain_lines = [
            "N DROP Hourly Curation Report — SUCCEEDED",
            "",
            f"Track:       {track_label} ({norm_track})",
            f"Time (IST):  {timestamp_ist}",
            f"Model:       {model_str}",
            f"Added:       {added} (Today total for track: {today_count})",
            "",
        ]
        if story_list:
            plain_lines.append("Published Stories:")
            for it in story_list:
                plain_lines.append(f"- [{it.get('priority', 50)}] {it.get('topic', '')}: {it.get('title', '')}")
                plain_lines.append(f"  https://n-drop.vercel.app/entry/{it.get('id', '')}")
        plain_lines.extend(["", "Open N DROP: https://n-drop.vercel.app"])
        text_body = "\n".join(plain_lines)

        rows_html = []
        for it in story_list:
            entry_url = f"https://n-drop.vercel.app/entry/{urllib.parse.quote(str(it.get('id', '')))}"
            rows_html.append(
                "<tr>"
                "<td style='padding:12px 14px;border-bottom:1px solid #d5cab8;'>"
                f"<div style='font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#760000;'>"
                f"TOP PRIORITY {int(it.get('priority') or 50)} · {html.escape(str(it.get('topic') or ''))}"
                "</div>"
                f"<div style='margin-top:4px;font-size:15px;font-weight:700;color:#020202;line-height:1.35;'>"
                f"<a href='{entry_url}' style='color:#020202;text-decoration:none;'>{html.escape(str(it.get('title') or ''))}</a>"
                "</div>"
                f"<div style='margin-top:6px;'>"
                f"<a href='{entry_url}' style='font-size:11px;font-weight:700;letter-spacing:0.08em;color:#f85e34;text-decoration:none;'>READ STORY &rarr;</a>"
                "</div>"
                "</td>"
                "</tr>"
            )
        items_block = (
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' "
            "style='margin-top:16px;background:#ffffff;border:1px solid #020202;'>"
            + "".join(rows_html)
            + "</table>"
            if rows_html
            else ""
        )
        badge_bg = "#760000"
        status_label = f"SUCCEEDED · +{added} {noun.upper()}"
        extra_block = items_block
    else:
        subject = f"[N DROP ALERT] {track_label} cron failed ({reason})"
        text_body = (
            "N DROP Hourly Curation Report — FAILED\n\n"
            f"Track:       {track_label} ({norm_track})\n"
            f"Time (IST):  {timestamp_ist}\n"
            f"Model:       {model_str}\n"
            f"Reason:      {reason}\n"
            f"Details:     {safe_details or 'No additional details.'}\n\n"
            "Open N DROP: https://n-drop.vercel.app\n"
        )
        badge_bg = "#b91c1c"
        status_label = f"FAILED · {reason.upper()}"
        extra_block = (
            "<div style='margin-top:16px;padding:14px;background:#ffffff;border:1px solid #020202;'>"
            "<div style='font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#760000;'>"
            "DIAGNOSTIC DETAILS"
            "</div>"
            "<pre style='margin:8px 0 0;white-space:pre-wrap;word-break:break-word;font-family:Consolas,Monaco,monospace;font-size:12px;line-height:1.45;color:#020202;'>"
            f"{html.escape(safe_details or 'No additional details.')}"
            "</pre>"
            "</div>"
        )

    html_body = (
        "<!DOCTYPE html><html><body style='margin:0;padding:24px 12px;background:#e6dccb;font-family:Arial,Helvetica,sans-serif;color:#020202;'>"
        "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='max-width:600px;margin:0 auto;border:2px solid #020202;background:#eee3d1;'>"
        "<tr><td style='height:5px;background:#f85e34;font-size:0;line-height:0;'>&nbsp;</td></tr>"
        "<tr><td style='padding:20px 22px;background:#760000;color:#eee3d1;'>"
        "<div style='font-size:11px;font-weight:700;letter-spacing:0.16em;text-transform:uppercase;color:#f85e34;'>AUTOMATED CRON MONITOR</div>"
        "<div style='margin-top:4px;font-size:24px;font-weight:800;letter-spacing:0.04em;'>N DROP</div>"
        "</td></tr>"
        "<tr><td style='padding:20px 22px;'>"
        f"<span style='display:inline-block;padding:5px 10px;background:{badge_bg};color:#eee3d1;font-size:11px;font-weight:700;letter-spacing:0.1em;text-transform:uppercase;'>{html.escape(status_label)}</span>"
        "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='margin-top:14px;border-top:1px solid #b8ab96;'>"
        f"<tr><td style='padding:8px 0;font-size:12px;color:#5a4f42;width:120px;border-bottom:1px solid #d5cab8;'>TRACK</td><td style='padding:8px 0;font-size:13px;font-weight:700;border-bottom:1px solid #d5cab8;'>{html.escape(track_label)} ({html.escape(norm_track)})</td></tr>"
        f"<tr><td style='padding:8px 0;font-size:12px;color:#5a4f42;border-bottom:1px solid #d5cab8;'>TIME (IST)</td><td style='padding:8px 0;font-size:13px;font-weight:700;border-bottom:1px solid #d5cab8;'>{html.escape(timestamp_ist)}</td></tr>"
        f"<tr><td style='padding:8px 0;font-size:12px;color:#5a4f42;border-bottom:1px solid #d5cab8;'>MODEL</td><td style='padding:8px 0;font-size:13px;font-family:Consolas,monospace;border-bottom:1px solid #d5cab8;'>{html.escape(model_str)}</td></tr>"
        + (
            f"<tr><td style='padding:8px 0;font-size:12px;color:#5a4f42;border-bottom:1px solid #d5cab8;'>TODAY TOTAL</td><td style='padding:8px 0;font-size:13px;font-weight:700;border-bottom:1px solid #d5cab8;'>{today_count} stories in track</td></tr>"
            if is_success
            else ""
        )
        + "</table>"
        + extra_block
        + "<div style='margin-top:20px;'>"
        "<a href='https://n-drop.vercel.app' style='display:inline-block;padding:10px 18px;background:#020202;color:#eee3d1;font-size:12px;font-weight:700;letter-spacing:0.1em;text-transform:uppercase;text-decoration:none;border:1px solid #020202;'>OPEN N DROP FEED &rarr;</a>"
        "</div>"
        "</td></tr>"
        "</table></body></html>"
    )
    return subject, text_body, html_body


def send_alert_email(
    subject: str,
    body: str,
    base_dir: Path | None = None,
    html_body: str | None = None,
) -> tuple[bool, str]:
    """Send an alert email via Gmail SMTP SSL with Resend fallback. Never raises."""
    to_email = get_setting("ADMIN_EMAIL", base_dir) or get_setting("SMTP_EMAIL", base_dir)
    if not to_email:
        return False, "No ADMIN_EMAIL or SMTP_EMAIL configured"

    resend_key = get_setting("RESEND_API_KEY", base_dir)
    from_email = get_setting("SMTP_EMAIL", base_dir) or "onboarding@resend.dev"

    # Try SMTP first when both SMTP_EMAIL and SMTP_PASSWORD are set (works for any recipient without domain verification).
    smtp_email = get_setting("SMTP_EMAIL", base_dir)
    smtp_password = get_setting("SMTP_PASSWORD", base_dir)
    smtp_err = ""
    if smtp_email and smtp_password:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"N DROP Alerts <{smtp_email}>"
            msg["To"] = to_email
            msg.set_content(body)
            if html_body:
                msg.add_alternative(html_body, subtype="html")
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=6) as server:
                server.login(smtp_email, smtp_password)
                server.send_message(msg)
            return True, "smtp"
        except Exception as exc:
            smtp_err = _redact_secrets(str(exc))
            if not resend_key:
                return False, f"smtp_error: {smtp_err}"

    if resend_key:
        try:
            payload = {
                "from": from_email if "resend.dev" in from_email else "N DROP Alerts <onboarding@resend.dev>",
                "to": [to_email],
                "subject": subject,
                "text": body,
            }
            if html_body:
                payload["html"] = html_body
            req = urllib.request.Request(
                "https://api.resend.com/emails",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {resend_key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                if resp.status in (200, 201):
                    return True, "resend"
        except Exception as exc:
            resend_err = _redact_secrets(str(exc))
            return False, f"smtp_error={smtp_err}; resend_error={resend_err}" if smtp_err else f"resend_error={resend_err}"

    return False, f"smtp_error={smtp_err}" if smtp_err else "No working email transport configured"


def _fetch_article_meta_summary(url: str, timeout: float = 1.8) -> str:
    """Quickly fetch first 24KB of an article to extract verified og:description/description meta text."""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; N-DROP-Movies/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and ctype:
                return ""
            snippet = resp.read(196608).decode("utf-8", errors="replace")
    except Exception:
        return ""

    # Strip header/nav/footer/aside noise so only real article body paragraphs remain.
    clean_html = re.sub(
        r"<(?:script|style|noscript|header|nav|footer|aside)[^>]*>[\s\S]*?</(?:script|style|noscript|header|nav|footer|aside)>",
        " ",
        snippet,
        flags=re.IGNORECASE,
    )
    blocks = re.findall(r"<(?:p|h2|h3)[^>]*>([\s\S]*?)</(?:p|h2|h3)>", clean_html, flags=re.IGNORECASE)
    para_texts = []
    for blk in blocks:
        cleaned = sanitize_text(strip_html(blk))
        if len(cleaned) >= 55:
            para_texts.append(cleaned)
        if sum(len(x) for x in para_texts) >= 1100:
            break
    if para_texts:
        return " ".join(para_texts)[:380]
    for pat in (
        r'<meta[^>]+(?:property|name)=["\'](?:og:description|twitter:description|description)["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:description|twitter:description|description)["\']',
    ):
        match = re.search(pat, snippet, flags=re.IGNORECASE)
        if match:
            cleaned = sanitize_text(strip_html(match.group(1)))
            if len(cleaned) >= 40:
                return cleaned[:360]
    return ""


def _enrich_top_candidates(candidates: list[dict], max_items: int = 8) -> None:
    """Enrich top candidate summaries in parallel using fast web meta descriptions."""
    targets = candidates[:max_items]
    if not targets:
        return
    with ThreadPoolExecutor(max_workers=8) as pool:
        future_map = {pool.submit(_fetch_article_meta_summary, c["link"]): c for c in targets}
        for future in as_completed(future_map):
            cand = future_map[future]
            try:
                meta_desc = future.result()
                if meta_desc and len(meta_desc) > len(cand.get("summary") or ""):
                    cand["summary"] = meta_desc
            except Exception:
                pass


def run_curation_batch(
    existing_entries: list[dict],
    api_key: str,
    batch_size: int = 5,
    daily_cap: int | None = None,
    target_date: str | None = None,
    model: str | None = None,
    interests: str | None = None,
    endpoint: str | None = None,
    track: str = "ai",
) -> dict:
    """Execute one incremental batch curation cycle for N DROP ('ai', 'other', 'movies', or 'movies_releases' track)."""
    raw_track = (track or "ai").strip().lower()
    norm_track = raw_track if raw_track in ("other", "movies") else "ai"
    day_iso = target_date or ist_today_iso()

    if norm_track == "other":
        today_count = sum(
            1 for e in existing_entries if e.get("date") == day_iso and e.get("topic") not in ("Technology", "Movies")
        )
        feed_list = OTHER_RSS_FEEDS
        track_interests = (interests or os.environ.get("OTHER_INTERESTS") or OTHER_INTERESTS).strip()
        track_prompt = OTHER_SYSTEM_PROMPT
    elif norm_track == "movies":
        today_count = sum(
            1 for e in existing_entries if e.get("date") == day_iso and e.get("topic") == "Movies"
        )
        feed_list = MOVIES_RSS_FEEDS
        track_interests = (interests or os.environ.get("MOVIES_INTERESTS") or MOVIES_INTERESTS).strip()
        track_prompt = MOVIES_SYSTEM_PROMPT
    else:
        today_count = sum(
            1 for e in existing_entries if e.get("date") == day_iso and e.get("topic") == "Technology"
        )
        feed_list = AI_RSS_FEEDS
        track_interests = (interests or os.environ.get("PERSONAL_INTERESTS") or DEFAULT_INTERESTS).strip()
        track_prompt = SYSTEM_PROMPT

    effective_cap = daily_cap if (daily_cap is not None and daily_cap > 0) else None
    remaining_quota = max(0, effective_cap - today_count) if effective_cap is not None else None

    if remaining_quota is not None and remaining_quota <= 0:
        return {
            "status": "cap_reached",
            "track": norm_track,
            "date": day_iso,
            "today_count": today_count,
            "daily_cap": effective_cap,
            "added": 0,
            "items": [],
            "model": None,
            "feed_errors": [],
        }

    cap_bound = remaining_quota if remaining_quota is not None else batch_size
    effective_batch = max(1, min(batch_size, cap_bound, 10))
    candidate_limit = max(6, min(10, effective_batch * 3))
    candidates, feed_errors = collect_candidates(
        existing_entries, feeds=feed_list, max_candidates=candidate_limit
    )

    if not candidates:
        return {
            "status": "no_new_candidates",
            "track": norm_track,
            "date": day_iso,
            "today_count": today_count,
            "daily_cap": effective_cap,
            "added": 0,
            "items": [],
            "model": None,
            "feed_errors": feed_errors,
        }

    if norm_track == "movies":
        _enrich_top_candidates(candidates, max_items=min(4, len(candidates)))

    already_today = [
        str(e.get("title") or "").strip()
        for e in existing_entries
        if e.get("date") == day_iso and e.get("title")
    ]
    selected_model = (
        model
        or get_setting("NVIDIA_NIM_MODEL")
        or TRACK_NIM_MODELS.get(norm_track, DEFAULT_NIM_MODEL)
    ).strip()
    raw_curated, used_model = call_nvidia_nim(
        api_key=api_key,
        candidates=candidates,
        batch_size=effective_batch,
        model=selected_model,
        interests=track_interests,
        endpoint=endpoint,
        already_covered_titles=already_today,
        system_prompt=track_prompt,
    )
    items_to_save = normalize_curated_entries(
        raw_curated,
        candidates=candidates,
        existing_entries=existing_entries,
        target_date=day_iso,
    )[:effective_batch]
    if norm_track == "other":
        for it in items_to_save:
            if it.get("topic") in ("Technology", "Movies"):
                it["topic"] = "World"
                it["subtopic"] = ""
    elif norm_track == "movies":
        for it in items_to_save:
            it["topic"] = "Movies"
            it["subtopic"] = ""

    return {
        "status": "ready" if items_to_save else "no_unique_items",
        "track": norm_track,
        "date": day_iso,
        "today_count": today_count,
        "daily_cap": effective_cap,
        "candidate_count": len(candidates),
        "added": len(items_to_save),
        "items": items_to_save,
        "model": used_model,
        "feed_errors": feed_errors,
    }
