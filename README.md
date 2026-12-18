![N DROP](static/icons/n-drop-banner.png)

# n-drop

**N DROP** — A Flask web application for logging and reading daily personalized news, backed by **Supabase** online and **SQLite** (`ndrop.db`) locally.

## Local Setup (SQLite)

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the server (creates `ndrop.db` automatically):
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000`.

## Online Deployment (Vercel + Supabase)

1. Run `supabase_schema.sql` in your Supabase project's **SQL Editor**.
2. Set `SUPABASE_URL` and `SUPABASE_KEY` in Vercel -> **Settings -> Environment Variables** and redeploy.

## Daily Automation with UiPath Maestro

See [UIPATH_MAESTRO_SETUP.md](UIPATH_MAESTRO_SETUP.md) for the UiPath Maestro agentic orchestration flow and `POST /api/entries` JSON format (accepts `[ ... ]`, `{ "items": [ ... ] }`, or a single `{ ... }` object, with automatic `id` and `date` generation).
