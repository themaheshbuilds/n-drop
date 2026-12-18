import json
import os
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
DATA_FILE = Path(__file__).parent / "data.json"


@app.after_request
def disable_cache(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")


def use_supabase() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def today_iso() -> str:
    return date.today().isoformat()


def is_older_than_3_months(iso_date: str) -> bool:
    try:
        entry_date = datetime.strptime(iso_date, "%Y-%m-%d").date()
        return (date.today() - entry_date).days >= 90
    except Exception:
        return False


def supabase_request(method: str, path: str, body=None):
    url = f"{SUPABASE_URL}/rest/v1/{path}"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else []


def default_data() -> dict:
    today = today_iso()
    return {
        "entries": [],
        "schedule": {"date": today, "Morning": False, "Evening": False},
    }


def load_local_data() -> dict:
    if not DATA_FILE.exists():
        data = default_data()
        save_local_data(data)
        return data
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if data.get("schedule", {}).get("date") != today_iso():
            data["schedule"] = {"date": today_iso(), "Morning": False, "Evening": False}
            save_local_data(data)
        return data
    except Exception:
        data = default_data()
        save_local_data(data)
        return data


def save_local_data(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_all_entries_and_schedule():
    if use_supabase():
        rows = supabase_request("GET", "entries?select=*&order=date.desc,created_at.desc")
        entries = [
            {
                "id": r["id"],
                "title": r["title"],
                "topic": r.get("topic", "General"),
                "description": r.get("description", ""),
                "details": r.get("details", ""),
                "link": r.get("link", ""),
                "date": r["date"],
                "slot": r.get("slot", "Morning"),
                "createdAt": r.get("created_at", 0),
            }
            for r in rows
        ]
        today = today_iso()
        sched_rows = supabase_request("GET", f"schedule?date=eq.{today}&select=*")
        if sched_rows:
            s = sched_rows[0]
            schedule = {"date": today, "Morning": bool(s.get("morning")), "Evening": bool(s.get("evening"))}
        else:
            schedule = {"date": today, "Morning": False, "Evening": False}
        return entries, schedule

    data = load_local_data()
    return data["entries"], data["schedule"]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/entry/<entry_id>")
def entry_detail(entry_id: str):
    entries, _ = get_all_entries_and_schedule()
    entry = next((e for e in entries if e.get("id") == entry_id), None)
    if entry is None:
        return render_template("detail.html", entry=None, formatted_date="", formatted_created=""), 404

    try:
        parsed_date = datetime.strptime(entry.get("date", ""), "%Y-%m-%d")
        formatted_date = parsed_date.strftime("%b %d, %Y")
    except Exception:
        formatted_date = entry.get("date", "")

    created_ms = entry.get("createdAt") or 0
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
    entries, schedule = get_all_entries_and_schedule()
    return jsonify({"entries": entries, "schedule": schedule, "storage": "supabase" if use_supabase() else "local"})


@app.route("/api/entries", methods=["POST"])
def add_entries():
    payload = request.get_json(silent=True) or {}
    items = payload.get("items", [])
    if not isinstance(items, list) or not items:
        return jsonify({"error": "No items provided"}), 400

    if use_supabase():
        rows_to_insert = []
        for item in items:
            title = (item.get("title") or "").strip()
            if not title:
                continue
            rows_to_insert.append({
                "id": item.get("id"),
                "title": title,
                "topic": item.get("topic") or "General",
                "description": (item.get("description") or "").strip(),
                "details": (item.get("details") or "").strip(),
                "link": (item.get("link") or "").strip(),
                "date": item.get("date") or today_iso(),
                "slot": item.get("slot") or "Morning",
                "created_at": item.get("createdAt") or 0,
            })
        if rows_to_insert:
            supabase_request("POST", "entries", rows_to_insert)
        entries, _ = get_all_entries_and_schedule()
        return jsonify({"entries": entries}), 201

    data = load_local_data()
    for item in items:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        data["entries"].insert(0, {
            "id": item.get("id"),
            "title": title,
            "topic": item.get("topic") or "General",
            "description": (item.get("description") or "").strip(),
            "details": (item.get("details") or "").strip(),
            "link": (item.get("link") or "").strip(),
            "date": item.get("date") or today_iso(),
            "slot": item.get("slot") or "Morning",
            "createdAt": item.get("createdAt") or 0,
        })
    save_local_data(data)
    return jsonify({"entries": data["entries"]}), 201


@app.route("/api/entries/<entry_id>", methods=["DELETE"])
def delete_entry(entry_id: str):
    entries, _ = get_all_entries_and_schedule()
    target = next((e for e in entries if e.get("id") == entry_id), None)
    if target and not is_older_than_3_months(target.get("date", "")):
        return jsonify({"error": "Entries from the past 3 months cannot be deleted."}), 403

    if use_supabase():
        supabase_request("DELETE", f"entries?id=eq.{entry_id}")
        entries, _ = get_all_entries_and_schedule()
        return jsonify({"entries": entries})

    data = load_local_data()
    data["entries"] = [e for e in data["entries"] if e.get("id") != entry_id]
    save_local_data(data)
    return jsonify({"entries": data["entries"]})


@app.route("/api/schedule", methods=["POST"])
def update_schedule():
    payload = request.get_json(silent=True) or {}
    slot = payload.get("slot")
    if slot not in ("Morning", "Evening"):
        return jsonify({"error": "Invalid slot"}), 400

    today = today_iso()
    if use_supabase():
        _, sched = get_all_entries_and_schedule()
        sched[slot] = not bool(sched.get(slot, False))
        supabase_request(
            "POST",
            "schedule?on_conflict=date",
            [{"date": today, "morning": sched["Morning"], "evening": sched["Evening"]}],
        )
        return jsonify({"schedule": sched})

    data = load_local_data()
    sched = data.get("schedule", {"date": today, "Morning": False, "Evening": False})
    sched[slot] = not bool(sched.get(slot, False))
    data["schedule"] = sched
    save_local_data(data)
    return jsonify({"schedule": sched})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
