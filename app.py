import sqlite3
from datetime import date, datetime
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
DB_FILE = Path(__file__).parent / "ndrop.db"


@app.after_request
def disable_cache(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


def today_iso() -> str:
    return date.today().isoformat()


def is_older_than_3_months(iso_date: str) -> bool:
    try:
        entry_date = datetime.strptime(iso_date, "%Y-%m-%d").date()
        return (date.today() - entry_date).days >= 90
    except Exception:
        return False


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                topic TEXT NOT NULL DEFAULT 'General',
                description TEXT NOT NULL DEFAULT '',
                details TEXT NOT NULL DEFAULT '',
                link TEXT NOT NULL DEFAULT '',
                date TEXT NOT NULL,
                slot TEXT NOT NULL DEFAULT 'Morning',
                created_at INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schedule (
                date TEXT PRIMARY KEY,
                morning INTEGER NOT NULL DEFAULT 0,
                evening INTEGER NOT NULL DEFAULT 0
            )
            """
        )


def fetch_entries_and_schedule():
    today = today_iso()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, title, topic, description, details, link, date, slot, created_at "
            "FROM entries ORDER BY date DESC, created_at DESC"
        ).fetchall()
        entries = [
            {
                "id": r["id"],
                "title": r["title"],
                "topic": r["topic"],
                "description": r["description"],
                "details": r["details"],
                "link": r["link"],
                "date": r["date"],
                "slot": r["slot"],
                "createdAt": r["created_at"],
            }
            for r in rows
        ]

        sched_row = conn.execute(
            "SELECT morning, evening FROM schedule WHERE date = ?", (today,)
        ).fetchone()
        schedule = {
            "date": today,
            "Morning": bool(sched_row["morning"]) if sched_row else False,
            "Evening": bool(sched_row["evening"]) if sched_row else False,
        }
    return entries, schedule


init_db()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/entry/<entry_id>")
def entry_detail(entry_id: str):
    with get_db() as conn:
        r = conn.execute(
            "SELECT id, title, topic, description, details, link, date, slot, created_at "
            "FROM entries WHERE id = ?",
            (entry_id,),
        ).fetchone()

    if r is None:
        return render_template("detail.html", entry=None, formatted_date="", formatted_created=""), 404

    entry = {
        "id": r["id"],
        "title": r["title"],
        "topic": r["topic"],
        "description": r["description"],
        "details": r["details"],
        "link": r["link"],
        "date": r["date"],
        "slot": r["slot"],
        "createdAt": r["created_at"],
    }

    try:
        parsed_date = datetime.strptime(entry["date"], "%Y-%m-%d")
        formatted_date = parsed_date.strftime("%b %d, %Y")
    except Exception:
        formatted_date = entry["date"]

    created_ms = entry["createdAt"] or 0
    if created_ms:
        try:
            formatted_created = datetime.fromtimestamp(created_ms / 1000).strftime("%b %d, %Y · %I:%M %p")
        except Exception:
            formatted_created = ""
    else:
        formatted_created = ""

    return render_template(
        "detail.html",
        entry=entry,
        formatted_date=formatted_date,
        formatted_created=formatted_created,
    )


@app.route("/api/entries", methods=["GET"])
def get_entries():
    entries, schedule = fetch_entries_and_schedule()
    return jsonify({"entries": entries, "schedule": schedule, "storage": "sqlite"})


@app.route("/api/entries", methods=["POST"])
def add_entries():
    payload = request.get_json(silent=True) or {}
    items = payload.get("items", [])
    if not isinstance(items, list) or not items:
        return jsonify({"error": "No items provided"}), 400

    rows_to_insert = []
    for item in items:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        rows_to_insert.append(
            (
                item.get("id"),
                title,
                item.get("topic") or "General",
                (item.get("description") or "").strip(),
                (item.get("details") or "").strip(),
                (item.get("link") or "").strip(),
                item.get("date") or today_iso(),
                item.get("slot") or "Morning",
                int(item.get("createdAt") or 0),
            )
        )

    if rows_to_insert:
        with get_db() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO entries
                (id, title, topic, description, details, link, date, slot, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows_to_insert,
            )

    entries, _ = fetch_entries_and_schedule()
    return jsonify({"entries": entries}), 201


@app.route("/api/entries/<entry_id>", methods=["DELETE"])
def delete_entry(entry_id: str):
    with get_db() as conn:
        row = conn.execute("SELECT date FROM entries WHERE id = ?", (entry_id,)).fetchone()
        if row and not is_older_than_3_months(row["date"]):
            return jsonify({"error": "Entries from the past 3 months cannot be deleted."}), 403
        conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))

    entries, _ = fetch_entries_and_schedule()
    return jsonify({"entries": entries})


@app.route("/api/schedule", methods=["POST"])
def update_schedule():
    payload = request.get_json(silent=True) or {}
    slot = payload.get("slot")
    if slot not in ("Morning", "Evening"):
        return jsonify({"error": "Invalid slot"}), 400

    today = today_iso()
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


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
