# n-drop

**N DROP** — A Flask web application for logging daily news and notes organized by day and topic, with optional Supabase persistence.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. (Optional) Configure Supabase by copying `.env.example` to `.env` and running `supabase_schema.sql` in your Supabase SQL Editor. Without Supabase credentials, entries are stored locally in `data.json`.
3. Run the server:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000`.
