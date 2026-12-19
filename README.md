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

## Built-in Daily Automation (Vercel + NVIDIA NIM)

N DROP includes a built-in curation endpoint at `GET /api/cron/daily-news` backed by **NVIDIA NIM** (`poolside/laguna-xs-2.1` by default, with active fallbacks) and 28 RSS/Atom tech, AI, India tech, startup, business, world, and science feeds.

1. Set these Environment Variables in Vercel (**Settings -> Environment Variables**):
   - `NVIDIA_NIM_API_KEY`: your NVIDIA NIM `nvapi-...` key
   - `CRON_SECRET` *(optional)*: bearer token sent automatically by Vercel Cron or external schedulers
   - `NVIDIA_NIM_MODEL` *(optional)*: defaults to `poolside/laguna-xs-2.1`
2. If your Supabase `entries` table already existed earlier, run:
   ```sql
   alter table public.entries add column if not exists priority integer not null default 50;
   ```
3. **Scheduling:**
   - `vercel.json` configures Vercel's built-in once-daily fallback cron (`30 2 * * *`, 08:00 IST — Vercel Hobby plans allow 1 cron/day).
   - Each call adds a small prioritized batch (default `5` items, up to `30`/day via `?batch=5&cap=30`) so high-priority news stays pinned at the top of that day without hitting free-tier burst limits.
   - To add a small batch **every hour**, create a free hourly cron on [cron-job.org](https://cron-job.org/) targeting `https://n-drop.vercel.app/api/cron/daily-news` (with header `Authorization: Bearer <CRON_SECRET>` if set).

## Optional Local Paced Runner

Run multiple 5-minute paced batches from any terminal with:
```bash
python scripts/daily_news.py --batch 5 --batches 6 --wait 300 --cap 30
```
