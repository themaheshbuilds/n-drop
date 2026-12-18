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

## Daily Personalized News Automation (8:00 AM IST)

`.github/workflows/daily-news.yml` runs `scripts/daily_news.py` every day at **8:00 AM IST** (`02:30 UTC`), pulling fresh feeds across AI & Machine Learning, Programming, Startups/Business, and World/Science, rewriting them into multi-paragraph plain-English stories with a **Study Spark**, and posting them automatically to N DROP.

1. Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey).
2. In your GitHub repo -> **Settings -> Secrets and variables -> Actions**, add a new **Repository secret**:
   - Name: `GEMINI_API_KEY`
   - Value: your Google AI Studio key
3. *(Optional)* To run it immediately without waiting for 8:00 AM IST, open **Actions -> Daily Personalized News -> Run workflow**.
