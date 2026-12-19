![N DROP](static/icons/n-drop-banner.png)

# N DROP

**Daily News & Briefing Archive — Zero Bloat, Editorial Focus**

A fast, distraction-free daily news web app built with **Flask**, **Supabase** (online), **SQLite** (`ndrop.db` locally), **Vercel**, **NVIDIA NIM**, and **cron-job.org**, crafted in **Google Antigravity**.

---

## Key Features

- **Editorial Monument-Inspired UI:** Deep maroon (`#760000`), coral-orange (`#f85e34`), warm cream (`#eee3d1`), and obsidian (`#020202`) palette with cinema curtain page transitions and zero emoji clutter.
- **Curated Homepage & Topic Tabs:**
  - `ALL`: Shows only `TOP`-tagged stories (`priority >= 85`) by default for a clean daily front page.
  - `TOP`: Highlights the single highest-priority story of each day.
  - `WORLD`, `TECHNOLOGY` (`AI Tools`, `Newly Released AI Tools`, `Other News`), `BUSINESS`, `MOVIES` (Telugu -> Hollywood -> Hindi priority), and `GENERAL`.
  - Live search across all stories, `SHOW MORE` progressive past-day loading, bottom-right card dates, and top-right story dates.
- **Live Online Preview Images (Zero DB Storage):** `/api/preview-image` lazily resolves `og:image` / `twitter:image` from source articles with `12`-hour CDN caching — nothing stored in SQLite or Supabase.
- **Story Detail Pages:** Crisp summaries, multi-paragraph breakdowns, and a dark-red **`IMPORTANT POINTS`** callout box with coral bullet dots, plus `IST` logged timestamps.
- **Hidden Manual Publisher (`/add`):** Unlisted from the main screen and server-verified via `/api/gate/verify` (`ADD_SECRET` env var, or `gemini` fallback locally), supporting both form batch entry and JSON paste.
- **Hardened Security Posture:** Nonce-based Content Security Policy (`CSP`), SSRF DNS + redirect IP validation on `/api/preview-image`, `http`/`https`-only link sanitization against XSS, rate-limited write/preview/auth endpoints, constant-time secret verification (`CRON_SECRET`, `ADD_SECRET`), `512 KB` payload cap, and Supabase RLS lockdown.
- **Animated About Me (`/about`):** Equal-height 3x2 editorial card grid with Streamline sharp icons, pointer spotlight tilt, and tap-to-focus modal.

---

## Automated 3-Track Curation (NVIDIA NIM + `cron-job.org`)

| Track | Endpoint | API Key Env Var | Scope |
|---|---|---|---|
| **AI & Tech** | `/api/cron/daily-news` | `NVIDIA_NIM_API_KEY` | `24` AI/tech/India-tech feeds (`Technology`) |
| **World & General** | `/api/cron/daily-news-other` | `NVIDIA_NIM_API_KEY_OTHER` | `10` World, Politics, Business & Science feeds |
| **Movies** | `/api/cron/daily-news-movies` | `NVIDIA_NIM_API_KEY_MOVIES` | `8` Telugu, Hollywood & Hindi cinema feeds |
| **Dedupe Cleanup** | `/api/cron/dedupe` | `CRON_SECRET` | Removes past exact/near-duplicate rows (`?dry_run=1` supported) |

- **Deduplication:** Cross-outlet URL normalization, title token-overlap checks, and prompt-level `already_covered_titles` prevent duplicate coverage across batches and tracks.
- **Rate-Limit & Timeout Safety:** Uses `nvidia/nemotron-3.5-lightning-30b-a3b` (`15s` timeout) with `poolside/laguna-xs-2.1` (`12s` fallback) and `Retry-After` handling (`HTTP 429`).
- **Email Alerts (Success & Failure):** Sends Gmail SMTP (`smtp.gmail.com:465`) notifications (with Resend fallback) to `ADMIN_EMAIL` when batches succeed or fail.

---

## Local Setup (SQLite)

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` (already git-ignored) and fill in your keys (`NVIDIA_NIM_API_KEY`, `NVIDIA_NIM_API_KEY_OTHER`, `NVIDIA_NIM_API_KEY_MOVIES`, `ADMIN_EMAIL`, `SMTP_EMAIL`, `SMTP_PASSWORD`).
3. Run the server (creates `ndrop.db` automatically):
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000`.

---

## Online Deployment (Vercel + Supabase + `cron-job.org`)

1. Run `supabase_schema.sql` in your Supabase **SQL Editor** (creates tables and enables **Row Level Security** revoking anonymous direct PostgREST access).
2. Add these Environment Variables in **Vercel -> Settings -> Environment Variables**:
   - `SUPABASE_URL`, `SUPABASE_KEY` *(use your **service_role / secret** key, not the public anon key, so the server bypasses RLS while public callers stay locked out)*
   - `NVIDIA_NIM_API_KEY`, `NVIDIA_NIM_API_KEY_OTHER`, `NVIDIA_NIM_API_KEY_MOVIES`
   - `CRON_SECRET`, `ADD_SECRET` *(strongly recommended for cron + `/add` publisher authentication)*
   - `ADMIN_EMAIL`, `SMTP_EMAIL`, `SMTP_PASSWORD` *(optional `RESEND_API_KEY`)*
3. Set up staggered `GET` jobs on `cron-job.org` (timeout `30s`) targeting:
   - `https://n-drop.vercel.app/api/cron/daily-news?secret=YOUR_CRON_SECRET`
   - `https://n-drop.vercel.app/api/cron/daily-news-other?secret=YOUR_CRON_SECRET`
   - `https://n-drop.vercel.app/api/cron/daily-news-movies?secret=YOUR_CRON_SECRET`
