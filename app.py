import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import sqlite3
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from flask import Flask, jsonify, render_template, request, send_from_directory
from markupsafe import Markup

BASE_DIR = Path(__file__).resolve().parent

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024  # 512 KB cap against oversized payload DoS

_RATE_LIMIT_BUCKETS: dict[str, list[float]] = {}
_ENTRY_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,120}$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _safe_eq(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def _client_ip() -> str:
    if os.environ.get("VERCEL"):
        real_ip = (request.headers.get("X-Real-Ip") or "").strip()
        if real_ip:
            return real_ip
        fwd = (request.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        if fwd:
            return fwd
    return request.remote_addr or "unknown"


def _check_rate_limit(bucket_prefix: str, max_hits: int, window_sec: float) -> bool:
    """Simple sliding-window per-IP rate limiter returning True when allowed."""
    now = time.monotonic()
    key = f"{bucket_prefix}:{_client_ip()}"
    cutoff = now - window_sec
    hits = [ts for ts in _RATE_LIMIT_BUCKETS.get(key, ()) if ts > cutoff]
    if len(hits) >= max_hits:
        _RATE_LIMIT_BUCKETS[key] = hits
        return False
    hits.append(now)
    _RATE_LIMIT_BUCKETS[key] = hits
    # Keep dictionary bounded across long-lived processes.
    if len(_RATE_LIMIT_BUCKETS) > 1000:
        stale = [k for k, v in _RATE_LIMIT_BUCKETS.items() if not v or v[-1] <= cutoff]
        for k in stale:
            _RATE_LIMIT_BUCKETS.pop(k, None)
    return True


def resolve_db_file() -> Path:
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return Path(tempfile.gettempdir()) / "ndrop.db"
    if os.access(BASE_DIR, os.W_OK):
        return BASE_DIR / "ndrop.db"
    return Path(tempfile.gettempdir()) / "ndrop.db"


DB_FILE = resolve_db_file()


def load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv()


def first_env(*names: str) -> str:
    for name in names:
        val = os.environ.get(name, "").strip()
        if val:
            return val
    return ""


SUPABASE_URL = first_env("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL").rstrip("/")
SUPABASE_KEY = first_env(
    "SUPABASE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_SECRET_KEY",
    "SUPABASE_ANON_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
    "NEXT_PUBLIC_SUPABASE_ANON_KEY",
    "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
)


def use_supabase() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _compute_asset_version() -> str:
    h = hashlib.sha256()
    for rel in ("static/styles.css", "static/app.js", "static/about-fx.js", "static/icons/n-drop-banner.png"):
        p = BASE_DIR / rel
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()[:10]


ASSET_VERSION = _compute_asset_version()


def _safe_inline_json(data) -> Markup:
    raw = json.dumps(data, separators=(",", ":"))
    escaped = raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return Markup(escaped)


@app.context_processor
def inject_security_context():
    return {"asset_v": ASSET_VERSION}


@app.after_request
def apply_security_and_cache_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://use.typekit.net https://p.typekit.net; "
        "font-src 'self' https://use.typekit.net https://p.typekit.net data:; "
        "img-src 'self' https: data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(), payment=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if request.is_secure or os.environ.get("VERCEL"):
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    path = request.path
    if path == "/api/preview-image":
        return response

    if request.method == "GET" and response.status_code == 200:
        if path.startswith("/static/"):
            response.headers["Cache-Control"] = "public, max-age=604800, stale-while-revalidate=86400"
            response.headers["CDN-Cache-Control"] = "public, s-maxage=2592000, stale-while-revalidate=86400"
            response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=2592000, stale-while-revalidate=86400"
            return response
        if path in ("/manifest.webmanifest", "/favicon.ico"):
            response.headers["Cache-Control"] = "public, max-age=86400"
            response.headers["CDN-Cache-Control"] = "public, s-maxage=604800"
            response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=604800"
            return response
        if path == "/sw.js":
            response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
            response.headers["CDN-Cache-Control"] = "public, s-maxage=60, must-revalidate"
            response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=60, must-revalidate"
            return response
        if path == "/about":
            response.headers["Cache-Control"] = "public, max-age=120, stale-while-revalidate=86400"
            response.headers["CDN-Cache-Control"] = "public, s-maxage=3600, stale-while-revalidate=86400"
            response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=3600, stale-while-revalidate=86400"
            return response
        if path.startswith("/entry/"):
            response.headers["Cache-Control"] = "public, max-age=30, stale-while-revalidate=3600"
            response.headers["CDN-Cache-Control"] = "public, s-maxage=300, stale-while-revalidate=3600"
            response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=300, stale-while-revalidate=3600"
            return response
        if path == "/" or (path == "/api/entries" and request.args.get("fresh") != "1"):
            response.headers["Cache-Control"] = "public, max-age=15, stale-while-revalidate=300"
            response.headers["CDN-Cache-Control"] = "public, s-maxage=60, stale-while-revalidate=300"
            response.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=60, stale-while-revalidate=300"
            return response

    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["CDN-Cache-Control"] = "no-store"
    response.headers["Vercel-CDN-Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response


def today_iso() -> str:
    from datetime import datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist).date().isoformat()


def is_older_than_3_months(iso_date: str) -> bool:
    try:
        entry_date = datetime.strptime(iso_date, "%Y-%m-%d").date()
        return (date.today() - entry_date).days >= 90
    except Exception:
        return False


class SupabaseError(RuntimeError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def supabase_request(method: str, path: str, body=None, prefer: str = "return=representation"):
    url = f"{SUPABASE_URL}/rest/v1/{path}"
    headers = {
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
        "Prefer": prefer,
    }
    # Legacy Supabase JWT keys require Authorization Bearer; sb_publishable_/sb_secret_ keys must use apikey only.
    if SUPABASE_KEY.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {SUPABASE_KEY}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else []
    except urllib.error.HTTPError as err:
        err_body = err.read().decode("utf-8", errors="replace")
        raise SupabaseError(err.code, f"Supabase HTTP {err.code}: {err_body}") from err


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS entries (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            topic TEXT NOT NULL DEFAULT 'General',
            subtopic TEXT NOT NULL DEFAULT '',
            priority INTEGER NOT NULL DEFAULT 50,
            description TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '',
            link TEXT NOT NULL DEFAULT '',
            date TEXT NOT NULL,
            slot TEXT NOT NULL DEFAULT 'Morning',
            created_at INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(entries)").fetchall()}
    if "subtopic" not in cols:
        conn.execute("ALTER TABLE entries ADD COLUMN subtopic TEXT NOT NULL DEFAULT ''")
    if "priority" not in cols:
        conn.execute("ALTER TABLE entries ADD COLUMN priority INTEGER NOT NULL DEFAULT 50")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schedule (
            date TEXT PRIMARY KEY,
            morning INTEGER NOT NULL DEFAULT 0,
            evening INTEGER NOT NULL DEFAULT 0
        )
        """
    )


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def get_col(row, key: str, default=""):
    if isinstance(row, dict):
        val = row.get(key)
        return default if val is None else val
    try:
        val = row[key]
    except IndexError:
        return default
    return default if val is None else val


VALID_TOPICS = ("World", "Technology", "Business", "Movies", "General")
TECH_SUBTOPICS = ("AI Tools", "Newly Released AI Tools", "Other News")
SUBTOPIC_LOOKUP = {s.lower(): s for s in TECH_SUBTOPICS}
TOPIC_LOOKUP = {t.lower(): t for t in VALID_TOPICS}


def normalize_topic_and_subtopic(raw_topic: str, raw_subtopic: str) -> tuple[str, str]:
    t = (raw_topic or "").strip()
    s = (raw_subtopic or "").strip()
    t_lower = t.lower()
    s_lower = s.lower()

    # Allow passing a Technology subtopic directly as "topic" in JSON
    if t_lower in SUBTOPIC_LOOKUP:
        return "Technology", SUBTOPIC_LOOKUP[t_lower]

    topic = TOPIC_LOOKUP.get(t_lower, "General")
    if topic == "Technology":
        return topic, SUBTOPIC_LOOKUP.get(s_lower, "Other News")
    return topic, ""


def safe_priority(value, default: int = 50) -> int:
    try:
        parsed = int(float(value))
    except (TypeError, ValueError):
        parsed = default
    return max(1, min(100, parsed))


def sanitize_public_link(raw_url: str) -> str:
    val = (raw_url or "").strip()
    if not val or len(val) > 1000:
        return ""
    try:
        parsed = urllib.parse.urlsplit(val)
    except Exception:
        return ""
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return val


def sanitize_entry_id(raw_id: str) -> str | None:
    val = (raw_id or "").strip()
    if not _ENTRY_ID_RE.fullmatch(val):
        return None
    return val


def row_to_entry(r) -> dict:
    topic, subtopic = normalize_topic_and_subtopic(
        get_col(r, "topic", "General") or "General",
        get_col(r, "subtopic", ""),
    )
    return {
        "id": get_col(r, "id"),
        "title": get_col(r, "title"),
        "topic": topic,
        "subtopic": subtopic,
        "priority": safe_priority(get_col(r, "priority", 50), 50),
        "description": get_col(r, "description", ""),
        "details": get_col(r, "details", ""),
        "link": sanitize_public_link(get_col(r, "link", "")),
        "date": get_col(r, "date"),
        "slot": get_col(r, "slot", "Morning") or "Morning",
        "createdAt": get_col(r, "created_at", 0) or 0,
    }


def fetch_supabase_entries(light_columns: bool = False):
    cols = "id,title,topic,subtopic,priority,link,date,created_at" if light_columns else "*"
    try:
        return supabase_request(
            "GET",
            f"entries?select={cols}&order=date.desc,priority.desc,created_at.desc",
        )
    except SupabaseError as exc:
        if exc.status_code == 400 and "priority" in str(exc).lower():
            fallback_cols = "id,title,topic,subtopic,link,date,created_at" if light_columns else "*"
            return supabase_request(
                "GET", f"entries?select={fallback_cols}&order=date.desc,created_at.desc"
            )
        raise


def fetch_entries_and_schedule(include_schedule: bool = True, light_columns: bool = False):
    today = today_iso()
    if use_supabase():
        if include_schedule:
            with ThreadPoolExecutor(max_workers=2) as pool:
                fut_entries = pool.submit(fetch_supabase_entries, light_columns)
                fut_sched = pool.submit(
                    supabase_request, "GET", f"schedule?date=eq.{urllib.parse.quote(today)}&select=*"
                )
                rows = fut_entries.result()
                sched_rows = fut_sched.result()
        else:
            rows = fetch_supabase_entries(light_columns)
            sched_rows = []
        entries = [row_to_entry(r) for r in rows]
        entries.sort(
            key=lambda e: (e.get("date") or "", int(e.get("priority") or 50), int(e.get("createdAt") or 0)),
            reverse=True,
        )
        if sched_rows:
            s = sched_rows[0]
            schedule = {
                "date": today,
                "Morning": bool(s.get("morning")),
                "Evening": bool(s.get("evening")),
            }
        else:
            schedule = {"date": today, "Morning": False, "Evening": False}
        return entries, schedule

    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, title, topic, subtopic, priority, description, details, link, date, slot, created_at "
            "FROM entries ORDER BY date DESC, priority DESC, created_at DESC"
        ).fetchall()
        entries = [row_to_entry(r) for r in rows]
        if include_schedule:
            sched_row = conn.execute(
                "SELECT morning, evening FROM schedule WHERE date = ?", (today,)
            ).fetchone()
            schedule = {
                "date": today,
                "Morning": bool(sched_row["morning"]) if sched_row else False,
                "Evening": bool(sched_row["evening"]) if sched_row else False,
            }
        else:
            schedule = {"date": today, "Morning": False, "Evening": False}
    return entries, schedule


def fetch_single_entry(entry_id: str):
    if use_supabase():
        rows = supabase_request(
            "GET", f"entries?id=eq.{urllib.parse.quote(entry_id)}&select=*"
        )
        return row_to_entry(rows[0]) if rows else None

    with get_db() as conn:
        r = conn.execute(
            "SELECT id, title, topic, subtopic, priority, description, details, link, date, slot, created_at "
            "FROM entries WHERE id = ?",
            (entry_id,),
        ).fetchone()
    return row_to_entry(r) if r else None


@app.route("/manifest.webmanifest")
def manifest():
    return send_from_directory(
        str(BASE_DIR / "static"),
        "manifest.webmanifest",
        mimetype="application/manifest+json",
    )


@app.route("/sw.js")
def service_worker():
    resp = send_from_directory(
        str(BASE_DIR / "static"),
        "sw.js",
        mimetype="application/javascript",
    )
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        str(BASE_DIR / "static" / "icons"),
        "app-icon-192.png",
        mimetype="image/png",
    )


@app.route("/")
def index():
    try:
        entries, _ = fetch_entries_and_schedule(include_schedule=False)
        initial_json = _safe_inline_json(entries)
        has_initial = bool(entries)
    except Exception as exc:
        print(f"SSR index fetch failed: {exc}", flush=True)
        initial_json = Markup("[]")
        has_initial = False
    return render_template("index.html", initial_entries_json=initial_json, has_initial=has_initial)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/add")
def add_page():
    return render_template("add.html")


@app.route("/entry/<entry_id>")
def entry_detail(entry_id: str):
    clean_id = sanitize_entry_id(entry_id)
    if not clean_id:
        return render_template("detail.html", entry=None, formatted_date="", formatted_created=""), 404
    try:
        entry = fetch_single_entry(clean_id)
    except Exception:
        entry = None
    if entry is None:
        return render_template("detail.html", entry=None, formatted_date="", formatted_created=""), 404

    try:
        parsed_date = datetime.strptime(entry["date"], "%Y-%m-%d")
        formatted_date = parsed_date.strftime("%b %d, %Y")
    except Exception:
        formatted_date = entry["date"]

    created_ms = entry["createdAt"] or 0
    if created_ms:
        try:
            from datetime import timedelta, timezone

            ist = timezone(timedelta(hours=5, minutes=30))
            formatted_created = datetime.fromtimestamp(created_ms / 1000, tz=ist).strftime("%b %d, %Y · %I:%M %p IST")
        except Exception:
            formatted_created = ""
    else:
        formatted_created = ""

    raw_details = (entry.get("details") or "").strip()
    detail_paragraphs = []
    important_points = []
    study_spark = ""

    if raw_details:
        # Match IMPORTANT POINTS / KEY POINTS / HIGHLIGHTS anywhere (with optional markdown, colon, or blank lines).
        points_match = re.search(
            r"(?:^|\n|\s)(?:\*{1,2}|#{1,4}\s*)?(?:IMPORTANT\s+POINTS|KEY\s+POINTS|HIGHLIGHTS)\s*(?:\*{1,2})?\s*[:\-]?\s*(?:\*{1,2})?\s*(?:\n+|\s+)(.+)$",
            raw_details,
            flags=re.IGNORECASE | re.DOTALL,
        )
        story_body = raw_details
        if points_match:
            story_body = raw_details[: points_match.start()].strip()
            points_raw = points_match.group(1).strip()
            # If inline "- p1 - p2" was returned on one line, split cleanly on " - " as well.
            candidate_lines = points_raw.splitlines() if "\n" in points_raw else re.split(r"\s+[-•]\s+", points_raw)
            for raw_line in candidate_lines:
                cleaned = re.sub(
                    r"^(?:[-*•]\s*|\d+[.)]\s*|point\s*\d+\s*[:.)\-]\s*)",
                    "",
                    raw_line.strip(),
                    flags=re.IGNORECASE,
                ).strip()
                if cleaned:
                    important_points.append(cleaned)

        blocks = [
            p.strip()
            for p in (story_body.split("\n\n") if "\n\n" in story_body else story_body.splitlines())
            if p.strip()
        ]
        for block in blocks:
            upper = block.upper()
            matched_spark_prefix = next(
                (pfx for pfx in ("STUDY SPARK:", "WHY STUDY THIS:", "LEARN TODAY:") if upper.startswith(pfx)),
                None,
            )
            if matched_spark_prefix:
                study_spark = block[len(matched_spark_prefix):].strip()
            else:
                detail_paragraphs.append(block)

    return render_template(
        "detail.html",
        entry=entry,
        formatted_date=formatted_date,
        formatted_created=formatted_created,
        detail_paragraphs=detail_paragraphs,
        important_points=important_points,
        study_spark=study_spark,
    )


_NAT64_WELL_KNOWN_NET = ipaddress.IPv6Network("64:ff9b::/96")


def _is_ip_public(ip_obj) -> bool:
    if getattr(ip_obj, "ipv4_mapped", None):
        ip_obj = ip_obj.ipv4_mapped
    elif isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj in _NAT64_WELL_KNOWN_NET:
        embedded_v4 = ipaddress.IPv4Address(int(ip_obj) & 0xFFFFFFFF)
        return _is_ip_public(embedded_v4)
    return not (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or getattr(ip_obj, "is_site_local", False)
    )


def _is_safe_public_url(raw_url: str, resolve_dns: bool = True) -> bool:
    try:
        parsed = urllib.parse.urlsplit((raw_url or "").strip())
    except Exception:
        return False
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return False
    if parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "ip6-localhost") or host.endswith((".local", ".internal", ".localhost")):
        return False
    if parsed.port is not None and parsed.port not in (80, 443):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return _is_ip_public(ip)
    except ValueError:
        pass
    if not resolve_dns:
        return True
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return False
    if not infos:
        return False
    for info in infos:
        addr = info[4][0]
        try:
            if not _is_ip_public(ipaddress.ip_address(addr)):
                return False
        except ValueError:
            return False
    return True


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        if not _is_safe_public_url(resolved, resolve_dns=True):
            raise urllib.error.HTTPError(resolved, 403, "Blocked unsafe redirect target", headers, fp)
        count = getattr(req, "_nd_redirects", 0) + 1
        if count > 3:
            raise urllib.error.HTTPError(resolved, 403, "Too many redirects", headers, fp)
        next_req = super().redirect_request(req, fp, code, msg, headers, resolved)
        if next_req is not None:
            next_req._nd_redirects = count
        return next_req


_SAFE_URL_OPENER = urllib.request.build_opener(_SafeRedirectHandler())


def _extract_meta_image(html_snippet: str, base_url: str) -> str | None:
    import html as html_lib

    patterns = (
        r'<meta[^>]+(?:property|name)=["\'](?:og:image:secure_url|og:image|twitter:image:src|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image:secure_url|og:image|twitter:image:src|twitter:image)["\']',
        r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)["\']',
    )
    for pat in patterns:
        match = re.search(pat, html_snippet, flags=re.IGNORECASE)
        if match:
            candidate = html_lib.unescape(match.group(1).strip())
            resolved = urllib.parse.urljoin(base_url, candidate)
            if _is_safe_public_url(resolved, resolve_dns=False):
                return resolved
    return None


@app.route("/api/preview-image", methods=["GET"])
def preview_image():
    if not _check_rate_limit("preview_image", max_hits=60, window_sec=60):
        return jsonify({"image": None, "error": "Rate limit exceeded"}), 429

    target_url = (request.args.get("url") or "").strip()
    if not _is_safe_public_url(target_url, resolve_dns=True):
        return jsonify({"image": None}), 400

    image_url = None
    try:
        req = urllib.request.Request(
            target_url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; N-DROP-Preview/1.0; +https://n-drop.vercel.app)",
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            },
        )
        with _SAFE_URL_OPENER.open(req, timeout=3.5) as resp:
            final_url = resp.geturl() or target_url
            if not _is_safe_public_url(final_url, resolve_dns=True):
                return jsonify({"image": None}), 400
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype.startswith("image/"):
                image_url = final_url
            elif "html" in ctype or not ctype:
                raw = resp.read(65536).decode("utf-8", errors="replace")
                image_url = _extract_meta_image(raw, final_url)
    except Exception:
        image_url = None

    resp = jsonify({"image": image_url})
    resp.headers["Cache-Control"] = "public, max-age=43200, s-maxage=43200"
    resp.headers["CDN-Cache-Control"] = "public, s-maxage=43200"
    resp.headers["Vercel-CDN-Cache-Control"] = "public, s-maxage=43200"
    return resp


@app.route("/api/entries", methods=["GET"])
def get_entries():
    try:
        entries, schedule = fetch_entries_and_schedule()
        return jsonify({
            "entries": entries,
            "schedule": schedule,
            "storage": "supabase" if use_supabase() else "sqlite",
        })
    except Exception as exc:
        print(f"GET /api/entries failed: {exc}", flush=True)
        return jsonify({"error": "Failed to load entries.", "entries": [], "schedule": {"date": today_iso(), "Morning": False, "Evening": False}}), 502


def safe_int_ts(val, fallback: int) -> int:
    if val is None or val == "":
        return fallback
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return fallback


def parse_incoming_payload():
    payload = request.get_json(force=True, silent=True)
    if payload is None:
        raw = request.get_data(as_text=True).strip()
        if raw:
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
            try:
                payload = json.loads(raw)
            except Exception:
                payload = None
    if isinstance(payload, str):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", payload.strip(), flags=re.IGNORECASE).strip()
        try:
            payload = json.loads(cleaned)
        except Exception:
            payload = None
    return payload


def build_entry_rows(items: list, now_ms: int | None = None, allow_custom_ids: bool = True) -> list[dict]:
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    rows_to_insert = []
    for idx, item in enumerate(items[:25]):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("name") or item.get("headline") or "").strip()[:180]
        if not title:
            continue
        topic, subtopic = normalize_topic_and_subtopic(
            str(item.get("topic") or item.get("category") or "General"),
            str(item.get("subtopic") or item.get("sub_topic") or ""),
        )
        raw_id = str(item.get("id") or "").strip() if allow_custom_ids else ""
        clean_id = sanitize_entry_id(raw_id) if raw_id else None
        entry_id = clean_id or f"entry-{ts}-{idx}-{secrets.token_hex(4)}"

        raw_date = str(item.get("date") or today_iso()).strip()
        entry_date = raw_date if _ISO_DATE_RE.fullmatch(raw_date) else today_iso()

        rows_to_insert.append(
            {
                "id": entry_id,
                "title": title,
                "topic": topic,
                "subtopic": subtopic,
                "priority": safe_priority(item.get("priority"), 50),
                "description": str(item.get("description") or item.get("summary") or "").strip()[:600],
                "details": str(item.get("details") or item.get("notes") or "").strip()[:8000],
                "link": sanitize_public_link(str(item.get("link") or item.get("url") or "")),
                "date": entry_date,
                "slot": (str(item.get("slot") or "Daily").strip() or "Daily")[:40],
                "created_at": safe_int_ts(item.get("createdAt") or item.get("created_at"), ts + idx),
            }
        )
    return rows_to_insert


def save_entry_rows(rows_to_insert: list[dict]) -> None:
    if use_supabase():
        try:
            supabase_request(
                "POST",
                "entries?on_conflict=id",
                rows_to_insert,
                prefer="resolution=merge-duplicates,return=representation",
            )
        except SupabaseError as exc:
            if exc.status_code in (400, 404) and "priority" in str(exc).lower():
                legacy_rows = [{k: v for k, v in row.items() if k != "priority"} for row in rows_to_insert]
                supabase_request(
                    "POST",
                    "entries?on_conflict=id",
                    legacy_rows,
                    prefer="resolution=merge-duplicates,return=representation",
                )
            else:
                raise
        return

    sqlite_rows = [
        (
            r["id"],
            r["title"],
            r["topic"],
            r["subtopic"],
            r["priority"],
            r["description"],
            r["details"],
            r["link"],
            r["date"],
            r["slot"],
            r["created_at"],
        )
        for r in rows_to_insert
    ]
    with get_db() as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO entries
            (id, title, topic, subtopic, priority, description, details, link, date, slot, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sqlite_rows,
        )


def _clamp_query_int(raw_val, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(raw_val)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _is_cron_authorized() -> bool:
    from news_curator import get_setting

    expected = get_setting("CRON_SECRET", BASE_DIR)
    if not expected:
        return True
    auth_header = (request.headers.get("Authorization") or "").strip()
    if _safe_eq(auth_header, f"Bearer {expected}"):
        return True
    header_secret = (request.headers.get("X-Cron-Secret") or "").strip()
    if _safe_eq(header_secret, expected):
        return True
    query_secret = (request.args.get("secret") or "").strip()
    return _safe_eq(query_secret, expected)


def _is_write_authorized() -> tuple[bool, bool]:
    """Return (is_authorized, is_admin_token) using constant-time secret verification."""
    from news_curator import get_setting

    cron_secret = get_setting("CRON_SECRET", BASE_DIR)
    auth_header = (request.headers.get("Authorization") or "").strip()
    cron_hdr = (request.headers.get("X-Cron-Secret") or "").strip()
    if cron_secret and (_safe_eq(auth_header, f"Bearer {cron_secret}") or _safe_eq(cron_hdr, cron_secret)):
        return True, True

    gate_header = (request.headers.get("X-Ndrop-Gate") or "").strip()
    add_secret = get_setting("ADD_SECRET", BASE_DIR)
    if add_secret:
        if _safe_eq(gate_header, add_secret):
            return True, True
        return False, False

    if gate_header and _safe_eq(gate_header.lower(), "gemini"):
        return True, False
    return False, False


def _handle_cron_track(track: str):
    if not _is_cron_authorized():
        return jsonify({"error": "Unauthorized"}), 401

    from news_curator import (
        DEFAULT_NIM_MODEL,
        RateLimitError,
        TRACK_NIM_MODELS,
        _redact_secrets,
        build_cron_email_content,
        get_setting,
        resolve_nim_api_key_for_track,
        run_curation_batch,
        send_alert_email,
    )

    raw_track = (track or "ai").strip().lower()
    if raw_track == "other":
        norm_track = "other"
        track_label = "World & General"
        key_label = "NVIDIA_NIM_API_KEY_OTHER"
        default_batch_env = "OTHER_NEWS_BATCH_SIZE"
        default_cap_env = "OTHER_DAILY_NEWS_CAP"
    elif raw_track == "movies":
        norm_track = "movies"
        track_label = "Movies & Film"
        key_label = "NVIDIA_NIM_API_KEY_MOVIES"
        default_batch_env = "MOVIES_NEWS_BATCH_SIZE"
        default_cap_env = "MOVIES_DAILY_NEWS_CAP"
    else:
        norm_track = "ai"
        track_label = "AI & Tech"
        key_label = "NVIDIA_NIM_API_KEY"
        default_batch_env = "NEWS_BATCH_SIZE"
        default_cap_env = "DAILY_NEWS_CAP"

    dry_run = (request.args.get("dry_run") or "").strip().lower() in ("1", "true", "yes")

    def notify_failure(reason: str, details: str, model_used: str | None = None) -> tuple[bool, str]:
        if dry_run:
            return False, "dry_run"
        subject, text_body, html_body = build_cron_email_content(
            is_success=False,
            track_label=track_label,
            norm_track=norm_track,
            model=model_used,
            reason=reason,
            details=details,
        )
        ok, transport = send_alert_email(
            subject=subject,
            body=text_body,
            base_dir=BASE_DIR,
            html_body=html_body,
        )
        if not ok:
            print(f"Alert email failed ({transport})", flush=True)
        return ok, transport

    nim_api_key = resolve_nim_api_key_for_track(norm_track, BASE_DIR)
    if not nim_api_key:
        err_msg = f"{key_label} environment variable is not set."
        emailed, email_status = notify_failure("missing_api_key", err_msg)
        return jsonify({"error": err_msg, "reason": "missing_api_key", "alert_emailed": emailed, "email_transport": email_status}), 500

    default_batch_val = 2 if norm_track == "movies" else 3
    batch_size = _clamp_query_int(
        request.args.get("batch") or get_setting(default_batch_env, BASE_DIR),
        default=default_batch_val,
        minimum=1,
        maximum=10,
    )
    raw_cap = (request.args.get("cap") or get_setting(default_cap_env, BASE_DIR) or "").strip()
    daily_cap = _clamp_query_int(raw_cap, default=0, minimum=0, maximum=500) if raw_cap else None
    if daily_cap is not None and daily_cap <= 0:
        daily_cap = None
    model = (
        request.args.get("model")
        or get_setting("NVIDIA_NIM_MODEL", BASE_DIR)
        or TRACK_NIM_MODELS.get(norm_track, DEFAULT_NIM_MODEL)
    ).strip()

    try:
        existing_entries, _ = fetch_entries_and_schedule(include_schedule=False, light_columns=True)
        result = run_curation_batch(
            existing_entries=existing_entries,
            api_key=nim_api_key,
            batch_size=batch_size,
            daily_cap=daily_cap,
            target_date=today_iso(),
            model=model,
            track=norm_track,
        )

        items = result.get("items") or []
        saved_count = 0
        if items and not dry_run:
            rows = build_entry_rows(items)
            if rows:
                save_entry_rows(rows)
                saved_count = len(rows)

        new_today_count = result["today_count"] + saved_count
        raw_status = result["status"]
        is_idle_exhaustion = raw_status in ("no_unique_items", "no_new_candidates")
        # Being caught up (already posted stories today, or Movies finding no fresh cinema news) is not a failure.
        should_alert = (
            not dry_run
            and is_idle_exhaustion
            and new_today_count == 0
            and norm_track != "movies"
        )
        if dry_run:
            final_status = "dry_run"
        elif saved_count:
            final_status = "added"
        elif is_idle_exhaustion and not should_alert:
            final_status = "up_to_date"
        else:
            final_status = raw_status

        emailed = False
        email_transport = "skipped"
        if should_alert:
            emailed, email_transport = notify_failure(
                final_status,
                f"today_count={new_today_count}/{daily_cap or 'unlimited'}, candidates={result.get('candidate_count', 0)}",
                model_used=model,
            )
        elif not dry_run and saved_count > 0:
            subject, text_body, html_body = build_cron_email_content(
                is_success=True,
                track_label=track_label,
                norm_track=norm_track,
                model=result.get("model"),
                added=saved_count,
                today_count=new_today_count,
                items=items,
            )
            ok, transport = send_alert_email(
                subject=subject,
                body=text_body,
                base_dir=BASE_DIR,
                html_body=html_body,
            )
            if not ok:
                print(f"Success email failed ({transport})", flush=True)
            emailed = ok
            email_transport = transport

        return jsonify(
            {
                "status": final_status,
                "track": norm_track,
                "date": result["date"],
                "added": saved_count if not dry_run else len(items),
                "today_count": new_today_count,
                "daily_cap": daily_cap,
                "remaining": max(0, daily_cap - new_today_count) if daily_cap is not None else None,
                "model": result.get("model"),
                "candidate_count": result.get("candidate_count", 0),
                "feed_errors_count": len(result.get("feed_errors") or []),
                "emailed": emailed,
                "alert_emailed": emailed,
                "email_transport": email_transport,
                "items": [
                    {
                        "id": it["id"],
                        "title": it["title"],
                        "topic": it["topic"],
                        "subtopic": it["subtopic"],
                        "priority": it["priority"],
                        "link": it["link"],
                    }
                    for it in items
                ],
            }
        )
    except RateLimitError as exc:
        retry_after = exc.retry_after or 300
        emailed, email_transport = notify_failure("rate_limited", str(exc), model_used=model)
        resp = jsonify(
            {
                "status": "rate_limited",
                "reason": "rate_limited",
                "track": norm_track,
                "error": "Upstream AI provider rate limited. Retry later.",
                "retry_after": retry_after,
                "added": 0,
                "alert_emailed": emailed,
                "email_transport": email_transport,
            }
        )
        resp.status_code = 429
        resp.headers["Retry-After"] = str(retry_after)
        return resp
    except SupabaseError as exc:
        print(f"Cron Supabase failed ({norm_track}): {exc}", flush=True)
        emailed, email_transport = notify_failure("supabase_error", str(exc), model_used=model)
        return jsonify(
            {
                "error": "Database request failed.",
                "reason": "supabase_error",
                "track": norm_track,
                "alert_emailed": emailed,
                "email_transport": email_transport,
            }
        ), 502
    except Exception as exc:
        err_str = f"{type(exc).__name__}: {exc}"
        err_lower = err_str.lower()
        if "timed out" in err_lower or "timeout" in err_lower:
            reason = "nim_timeout"
        elif "invalid json" in err_lower or "json array" in err_lower:
            reason = "nim_invalid_json"
        elif "http 401" in err_lower or "http 403" in err_lower or "unauthorized" in err_lower:
            reason = "nim_auth_error"
        elif "http 404" in err_lower or "http 410" in err_lower:
            reason = "nim_model_error"
        elif "http 500" in err_lower or "http 502" in err_lower or "http 503" in err_lower:
            reason = "nim_upstream_error"
        else:
            reason = "unexpected_error"
        safe_err = _redact_secrets(err_str)
        print(f"GET /api/cron/daily-news ({norm_track}) failed ({reason}): {safe_err}", flush=True)
        emailed, email_transport = notify_failure(reason, safe_err, model_used=model)
        return jsonify(
            {
                "error": f"Cron execution failed ({reason}).",
                "reason": reason,
                "detail": safe_err[:240],
                "track": norm_track,
                "alert_emailed": emailed,
                "email_transport": email_transport,
            }
        ), 502


@app.route("/api/cron/daily-news", methods=["GET", "POST"])
def cron_daily_news():
    return _handle_cron_track(request.args.get("track") or "ai")


@app.route("/api/cron/daily-news-other", methods=["GET", "POST"])
def cron_daily_news_other():
    return _handle_cron_track("other")


@app.route("/api/cron/daily-news-movies", methods=["GET", "POST"])
def cron_daily_news_movies():
    return _handle_cron_track("movies")


@app.route("/api/cron/dedupe", methods=["GET", "POST"])
def cron_dedupe_entries():
    if not _is_cron_authorized():
        return jsonify({"error": "Unauthorized"}), 401

    dry_run = (request.args.get("dry_run") or "").strip().lower() in ("1", "true", "yes")
    try:
        from news_curator import find_duplicate_entries

        entries, _ = fetch_entries_and_schedule()
        dupes = find_duplicate_entries(entries)
        dupe_ids = [d["id"] for d in dupes if d.get("id")]

        if dupe_ids and not dry_run:
            if use_supabase():
                for start in range(0, len(dupe_ids), 40):
                    chunk = dupe_ids[start : start + 40]
                    quoted = ",".join(urllib.parse.quote(eid, safe="") for eid in chunk)
                    supabase_request("DELETE", f"entries?id=in.({quoted})")
            else:
                placeholders = ",".join("?" for _ in dupe_ids)
                with get_db() as conn:
                    conn.execute(f"DELETE FROM entries WHERE id IN ({placeholders})", dupe_ids)

        return jsonify(
            {
                "status": "dry_run" if dry_run else "cleaned",
                "total_before": len(entries),
                "removed": len(dupe_ids) if not dry_run else 0,
                "duplicates_found": len(dupe_ids),
                "remaining_total": len(entries) - (len(dupe_ids) if not dry_run else 0),
                "duplicates": [
                    {"id": d.get("id"), "priority": d.get("priority"), "title": d.get("title")}
                    for d in dupes
                ],
            }
        )
    except SupabaseError as exc:
        print(f"Cron dedupe Supabase failed: {exc}", flush=True)
        return jsonify({"error": "Database request failed."}), 502
    except Exception as exc:
        print(f"Cron dedupe failed: {exc}", flush=True)
        return jsonify({"error": "Deduplication failed."}), 502


@app.route("/api/gate/verify", methods=["POST"])
def verify_gate():
    if not _check_rate_limit("gate_verify", max_hits=15, window_sec=300):
        return jsonify({"ok": False, "error": "Too many attempts. Try again later."}), 429

    from news_curator import get_setting

    payload = request.get_json(silent=True) or {}
    candidate = str(payload.get("key") or "").strip()
    add_secret = get_setting("ADD_SECRET", BASE_DIR)
    if add_secret:
        ok = _safe_eq(candidate, add_secret)
    else:
        ok = _safe_eq(candidate.lower(), "gemini")
    return jsonify({"ok": ok}), (200 if ok else 401)


@app.route("/api/entries", methods=["POST"])
def add_entries():
    if not _check_rate_limit("write_entries", max_hits=20, window_sec=60):
        return jsonify({"error": "Too many requests."}), 429

    authorized, is_admin = _is_write_authorized()
    if not authorized:
        return jsonify({"error": "Unauthorized"}), 401

    payload = parse_incoming_payload()
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = payload.get("items") if isinstance(payload.get("items"), list) else [payload]
    else:
        items = []
    if not items:
        return jsonify({"error": "No items provided"}), 400
    if len(items) > 25:
        return jsonify({"error": "Maximum 25 items per request."}), 400

    # Non-admin callers cannot supply arbitrary IDs to overwrite existing stories.
    rows_to_insert = build_entry_rows(items, allow_custom_ids=is_admin)
    if not rows_to_insert:
        return jsonify({"error": "Each item requires a title."}), 400

    try:
        save_entry_rows(rows_to_insert)
        entries, _ = fetch_entries_and_schedule()
        return jsonify({"entries": entries}), 201
    except SupabaseError as exc:
        print(f"Supabase POST /api/entries failed: {exc}", flush=True)
        return jsonify({"error": "Database save failed."}), 502
    except Exception as exc:
        print(f"POST /api/entries failed: {exc}", flush=True)
        return jsonify({"error": "Failed to save entries."}), 502


@app.route("/api/entries/<entry_id>", methods=["DELETE"])
def delete_entry(entry_id: str):
    if not _check_rate_limit("delete_entry", max_hits=20, window_sec=60):
        return jsonify({"error": "Too many requests."}), 429

    authorized, _ = _is_write_authorized()
    if not authorized:
        return jsonify({"error": "Unauthorized"}), 401

    clean_id = sanitize_entry_id(entry_id)
    if not clean_id:
        return jsonify({"error": "Invalid entry ID."}), 400

    try:
        target = fetch_single_entry(clean_id)
        if target and not is_older_than_3_months(target.get("date", "")):
            return jsonify({"error": "Entries from the past 3 months cannot be deleted."}), 403

        if use_supabase():
            supabase_request("DELETE", f"entries?id=eq.{urllib.parse.quote(clean_id)}")
        else:
            with get_db() as conn:
                conn.execute("DELETE FROM entries WHERE id = ?", (clean_id,))

        entries, _ = fetch_entries_and_schedule()
        return jsonify({"entries": entries})
    except Exception as exc:
        print(f"DELETE /api/entries/{clean_id} failed: {exc}", flush=True)
        return jsonify({"error": "Failed to delete entry."}), 502


@app.route("/api/schedule", methods=["POST"])
def update_schedule():
    authorized, _ = _is_write_authorized()
    if not authorized:
        return jsonify({"error": "Unauthorized"}), 401

    payload = request.get_json(silent=True) or {}
    slot = payload.get("slot")
    if slot not in ("Morning", "Evening"):
        return jsonify({"error": "Invalid slot"}), 400

    today = today_iso()
    try:
        if use_supabase():
            _, sched = fetch_entries_and_schedule()
            sched[slot] = not bool(sched.get(slot, False))
            supabase_request(
                "POST",
                "schedule?on_conflict=date",
                [{"date": today, "morning": sched["Morning"], "evening": sched["Evening"]}],
            )
            return jsonify({"schedule": sched})

        with get_db() as conn:
            row = conn.execute(
                "SELECT morning, evening FROM schedule WHERE date = ?", (today,)
            ).fetchone()
            morning = bool(row["morning"]) if row else False
            evening = bool(row["evening"]) if row else False

            if slot == "Morning":
                morning = not morning
            else:
                evening = not evening

            conn.execute(
                """
                INSERT INTO schedule (date, morning, evening)
                VALUES (?, ?, ?)
                ON CONFLICT(date) DO UPDATE SET
                    morning = excluded.morning,
                    evening = excluded.evening
                """,
                (today, int(morning), int(evening)),
            )

        return jsonify({"schedule": {"date": today, "Morning": morning, "Evening": evening}})
    except Exception as exc:
        print(f"POST /api/schedule failed: {exc}", flush=True)
        return jsonify({"error": "Failed to update schedule."}), 502


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
