# n-drop

**N DROP** — A Flask web application for logging daily news and notes organized by day and topic.

- **Local mode**: Uses a built-in SQLite database (`ndrop.db`) automatically with zero setup.
- **Online mode**: Uses **Supabase** automatically when `SUPABASE_URL` and `SUPABASE_KEY` environment variables are set.

## Local Setup (SQLite)

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the server:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000`.

## Online Deployment (Supabase)

1. Run `supabase_schema.sql` in your Supabase project's **SQL Editor**.
2. Set `SUPABASE_URL` and `SUPABASE_KEY` in your hosting environment (see `.env.example`).
3. Start with a production server (for example `gunicorn app:app`) or `python app.py`.
