<div align="center">

<img src="static/icons/n-drop-banner.png" alt="N DROP Editorial Banner" width="100%" />

# 📰 N DROP
### *Daily News & Briefing Archive — Zero Bloat, Editorial Focus*

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&pause=1000&color=F85E34&center=true&vcenter=true&width=700&lines=Editorial+Monument-Inspired+Daily+News+Archive;3-Track+Automated+Curation+with+NVIDIA+NIM;Live+OG+Image+Previews+with+Zero+DB+Bloat;Nonce+CSP%2C+SSRF+Defense+%26+Supabase+RLS+Hardened" alt="N DROP Typing Banner" />
</a>

<br/><br/>

[![GitHub Repo](https://img.shields.io/badge/GitHub-n--drop-020202?style=for-the-badge&logo=github)](https://github.com/themaheshbuilds/n-drop)
[![Live App](https://img.shields.io/badge/Live_Demo-Vercel-760000?style=for-the-badge&logo=vercel&logoColor=white)](https://n-drop.vercel.app)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Flask](https://img.shields.io/badge/Flask-3.x-020202?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](https://supabase.com)
[![NVIDIA NIM](https://img.shields.io/badge/AI-NVIDIA_NIM-76B900?style=for-the-badge&logo=nvidia&logoColor=white)](https://build.nvidia.com)
[![PWA Ready](https://img.shields.io/badge/PWA-Installable-F85E34?style=for-the-badge&logo=pwa&logoColor=white)](#-key-features)

<br/>

[Overview](#-overview) • [Features](#-key-features) • [Tech Stack](#%EF%B8%8F-technology-stack) • [Architecture](#%EF%B8%8F-system-architecture) • [Curation Tracks](#-automated-3-track-curation) • [Security](#-security-hardening) • [Database](#%EF%B8%8F-database-er-model) • [Quick Start](#-quick-start-guide) • [Deployment](#-deployment-guide-vercel--supabase--cron-joborg)

---

</div>

## 📌 Overview

**N DROP** is a distraction-free, daily automated news and briefing web application built for fast, editorial reading without popups, clickbait clutter, or endless feeds.

Powered by **Flask**, **Supabase** (online PostgreSQL), **SQLite** (`ndrop.db` locally), **NVIDIA NIM**, **Vercel**, and **cron-job.org**, N DROP runs three independent multi-feed curation pipelines (`AI & Tech`, `World/Business/General`, and `Movies`), deduplicates overlapping coverage across outlets, resolves source article preview images dynamically without bloating the database, and enforces strict web security controls.

> [!TIP]
> ### ⚡ Design Philosophy
> *"Zero-bloat, editorial-first engineering: deep maroon (`#760000`), coral-orange (`#f85e34`), warm cream (`#eee3d1`), and obsidian (`#020202`) — fast to scan, clean to read, and locked down at every layer."*

---

## ✨ Key Features

<div align="center">

| Feature | Description | Engine |
| :--- | :--- | :---: |
| 📰 **Curated `ALL` & `TOP` Views** | Homepage `ALL` displays only `TOP`-tagged stories (`priority >= 85`); `TOP` highlights the `#1` story of each day | Priority Ranking |
| 🗂️ **Topic & Tech Sub-Tabs** | Filter cleanly across `WORLD`, `TECHNOLOGY` (`AI Tools`, `Newly Released AI Tools`, `Other News`), `BUSINESS`, `MOVIES` (Telugu -> Hollywood -> Hindi), and `GENERAL` | Dynamic Feed UI |
| 🖼️ **Zero-DB Preview Images** | Lazily resolves `og:image` / `twitter:image` from live article URLs with `12h` edge caching — zero images stored in DB | SSRF-Safe Proxy |
| 📖 **Structured Story Pages** | Crisp summary, multi-paragraph breakdown, red **`IMPORTANT POINTS`** dot callout box, and `IST` timestamps | Jinja + Markdownless Parser |
| 🤖 **3-Track Auto-Curation** | Independent scheduled batches across `24` AI/Tech feeds, `10` World/General feeds, and `8` Cinema feeds | NVIDIA NIM + RSS |
| 🛡️ **Security-Hardened Core** | Per-request Nonce CSP, DNS/NAT64 SSRF defense, rate-limited gate verification, constant-time tokens & Supabase RLS | Flask Security Layer |
| ➕ **Hidden Manual Publisher** | Unlisted `/add` studio supporting multi-row form batching and JSON import behind server-verified `ADD_SECRET` | `/api/gate/verify` |
| 📱 **Installable PWA & Transitions** | Cinema curtain page transitions, mobile-first layout, Streamline sharp icons, and Service Worker caching (`ndrop-shell-v6`) | Vanilla JS + PWA |

</div>

---

## 🛠️ Technology Stack

<div align="center">

### **Backend, AI Curation & Alerting**
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-020202?style=for-the-badge&logo=flask&logoColor=white)
![NVIDIA NIM](https://img.shields.io/badge/NVIDIA_NIM-76B900?style=for-the-badge&logo=nvidia&logoColor=white)
![Gmail SMTP](https://img.shields.io/badge/Gmail_SMTP-EA4335?style=for-the-badge&logo=gmail&logoColor=white)
![Resend](https://img.shields.io/badge/Resend_API-020202?style=for-the-badge&logo=resend&logoColor=white)

### **Frontend & Editorial Design System**
![JavaScript](https://img.shields.io/badge/JavaScript_ES6%2B-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)
![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=for-the-badge&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-760000?style=for-the-badge&logo=css3&logoColor=white)
![PWA](https://img.shields.io/badge/PWA_Service_Worker-F85E34?style=for-the-badge&logo=pwa&logoColor=white)

### **Databases, Deployment & Workflow**
![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-316192?style=for-the-badge&logo=postgresql&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Vercel](https://img.shields.io/badge/Vercel-020202?style=for-the-badge&logo=vercel&logoColor=white)
![cron-job.org](https://img.shields.io/badge/cron--job.org-F85E34?style=for-the-badge&logo=clockify&logoColor=white)
![Google Antigravity](https://img.shields.io/badge/Built_in-Google_Antigravity-4285F4?style=for-the-badge&logo=google&logoColor=white)

</div>

---

## 🏗️ System Architecture

```mermaid
graph TD
    Client["Browser / Installable PWA"] -->|"HTTPS + Nonce CSP"| App["Flask Application (app.py)"]
    Cron["cron-job.org Staggered Jobs"] -->|"CRON_SECRET Auth"| CronRoutes["Cron Tracks (/api/cron/*)"]
    AddPage["Manual Publisher (/add)"] -->|"X-Ndrop-Gate Header"| WriteAPI["Write APIs (/api/entries, /api/gate/verify)"]

    subgraph Core Backend & AI Engine
        App --> WriteAPI
        App --> Proxy["SSRF-Hardened Preview Proxy (/api/preview-image)"]
        CronRoutes --> Curator["News Curator Engine (news_curator.py)"]
        Curator -->|"Nemotron 3.5 Lightning 30B A3B"| NIM["NVIDIA NIM Inference API"]
        Curator -->|"Success / Failure Alerts"| Mailer["Gmail SMTP (465) + Resend Fallback"]
    end

    subgraph Storage & Network
        App -->|"Production (service_role + RLS)"| Supabase[("Supabase PostgreSQL")]
        App -.->|"Local Development Fallback"| SQLite[("Local SQLite (ndrop.db)")]
        Proxy -->|"DNS + NAT64 + Hop Check"| Web["Public News Publishers"]
    end
```

---

## 🤖 Automated 3-Track Curation

N DROP splits news collection into three isolated cron tracks so each domain stays focused and avoids single-key rate limits:

| Track | Endpoint | API Key Env Var | Scope & Feed Pool |
| :--- | :--- | :--- | :--- |
| 🤖 **AI & Tech** | `/api/cron/daily-news` | `NVIDIA_NIM_API_KEY` | `24` AI labs, dev tools & India-tech feeds (`Technology`) |
| 🌍 **World & General** | `/api/cron/daily-news-other` | `NVIDIA_NIM_API_KEY_OTHER` | `10` World, Politics, Business & Science feeds |
| 🎬 **Movies & Cinema** | `/api/cron/daily-news-movies` | `NVIDIA_NIM_API_KEY_MOVIES` | `8` Cinema feeds prioritized Telugu -> Hollywood -> Hindi |
| 🧹 **Dedupe Cleanup** | `/api/cron/dedupe` | `CRON_SECRET` | Removes past exact/near-duplicate rows (`?dry_run=1` supported) |

- **Deduplication Engine:** Normalizes publisher URLs (`utm_*` stripped), runs title token-overlap checks against stored entries, and injects `already_covered_titles` into the LLM curation prompt.
- **Timeout & Rate-Limit Resilience:** Uses `nvidia/nemotron-3.5-lightning-30b-a3b` over SSE streaming (`stream=True`, `14s` idle chunk timeout, `24s` request budget) with compact `id`-mapped candidate pools across all three API tracks (`Technology`, `Movies`, `Other`) and `Retry-After` handling on HTTP `429`.
- **Email Notifications:** Dispatches success and failure reports via Gmail SMTP (`smtp.gmail.com:465`, falling back to Resend) to `ADMIN_EMAIL`.

---

## 🔐 Security Hardening

| Defense Layer | Mechanism Implemented | Target Protected |
| :--- | :--- | :--- |
| **Content Security Policy** | Per-request random nonce (`script-src 'self' 'nonce-{nonce}'`), `object-src 'none'`, `frame-ancestors 'none'` | All HTML templates |
| **XSS & DOM Safety** | `http:` / `https:` URL scheme validation (`sanitize_public_link` + `safeExternalUrl`), zero `insertAdjacentHTML` sinks | Story links & preview URLs |
| **SSRF Defense** | Pre-flight DNS lookup blocking private, loopback, link-local (`169.254.169.254`), site-local & IPv4-mapped IPv6 IPs, NAT64 `64:ff9b::/96` embedded IPv4 validation, port `80`/`443` lock, and `_SafeRedirectHandler` (`<= 3` hops) | `/api/preview-image` |
| **Write & Cron Auth** | Server-side gate `/api/gate/verify`, `X-Ndrop-Gate` + `CRON_SECRET` checks using `hmac.compare_digest`, non-admin ID overwrite prevention | `/api/entries`, `/api/schedule`, `/api/cron/*` |
| **Abuse & DoS Controls** | Per-IP sliding-window rate limits (`15/300s` auth, `20/60s` writes, `60/60s` previews), `25`-item batch cap, `512 KB` request limit (`HTTP 413`), sanitized error JSON | All API routes |
| **Database Lockdown** | Row Level Security enabled with `anon` and `authenticated` privileges revoked in `supabase_schema.sql` | Supabase PostgreSQL tables |

---

## 🗄️ Database ER Model

```mermaid
erDiagram
    ENTRIES {
        text id PK
        text title
        text topic "World | Technology | Business | Movies | General"
        text subtopic "AI Tools | Newly Released AI Tools | Other News"
        integer priority "Default 50; >= 85 shown on ALL"
        text description
        text details "Story body + IMPORTANT POINTS"
        text link "Sanitized http/https source URL"
        text date "YYYY-MM-DD (IST)"
        text slot "Morning | Evening | Daily"
        bigint created_at "Epoch milliseconds"
    }

    SCHEDULE {
        text date PK "YYYY-MM-DD"
        boolean morning
        boolean evening
    }
```

---

## 📡 API Endpoints

<div align="center">

| Route | Methods | Auth | Purpose |
| :--- | :---: | :---: | :--- |
| `/` • `/about` • `/add` • `/entry/<id>` | `GET` | Public | Monument editorial views, About grid, hidden publisher & story detail page |
| `/api/entries` | `GET` | Public | Fetch sorted entries and daily schedule (`?limit=`) |
| `/api/preview-image` | `GET` | Public | Resolve external `og:image` / `twitter:image` via SSRF-hardened proxy |
| `/api/gate/verify` | `POST` | Public (Rate-limited) | Verify manual publisher passphrase (`ADD_SECRET` / local fallback) |
| `/api/entries` | `POST` | `CRON_SECRET` / `X-Ndrop-Gate` | Insert up to `25` sanitized entries per request |
| `/api/entries/<entry_id>` | `DELETE` | `CRON_SECRET` / `X-Ndrop-Gate` | Remove archived entries older than `90` days |
| `/api/schedule` | `POST` | `CRON_SECRET` / `X-Ndrop-Gate` | Toggle daily `Morning` / `Evening` briefing slot flags |
| `/api/cron/daily-news*` • `/api/cron/dedupe` | `GET`, `POST` | `CRON_SECRET` | Trigger automated NIM curation tracks or deduplication cleanup |

</div>

---

## 📁 Repository Structure

```gcode
n-drop/
├── 📄 app.py                     # Flask app, CSP/security middleware, SSRF proxy & APIs
├── 📄 news_curator.py            # Parallel RSS collector, NIM client, deduper & SMTP mailer
├── 📄 supabase_schema.sql        # Postgres tables (entries, schedule) & RLS lockdown SQL
├── 📄 vercel.json                # Vercel Python routing & cron configuration
├── 📄 requirements.txt           # Python dependencies (Flask, gunicorn)
├── 📄 .env.example               # Local environment variable template
│
├── 📁 scripts/
│   └── 📄 daily_news.py          # Standalone CLI runner for local batch curation
│
├── 📁 templates/
│   ├── 📄 index.html             # Front page feed & topic navigation shell
│   ├── 📄 detail.html            # Single story reader with IMPORTANT POINTS callout
│   ├── 📄 add.html               # Hidden manual batch & JSON publisher (/add)
│   └── 📄 about.html             # 3x2 animated developer profile (/about)
│
└── 📁 static/
    ├── 📄 app.js                 # Feed renderer, live preview loader & /api/gate client
    ├── 📄 about-fx.js            # Cinema curtain transitions, card tilt & focus modal
    ├── 📄 styles.css             # Monument visual system (#760000 / #f85e34 / #eee3d1 / #020202)
    ├── 📄 sw.js                  # PWA Service Worker (ndrop-shell-v6)
    ├── 📄 manifest.webmanifest   # Web app manifest
    └── 📁 icons/                 # N DROP banner, emblem & Streamline sharp SVGs
```

---

## 🚀 Quick Start Guide

> [!IMPORTANT]
> Requires **Python 3.10+** installed locally. SQLite (`ndrop.db`) is created automatically when Supabase env vars are not set.

### 1. Clone & Install Dependencies
```bash
git clone https://github.com/themaheshbuilds/n-drop.git
cd n-drop
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` (already git-ignored):
```ini
NVIDIA_NIM_API_KEY=nvapi-your-key-here
NVIDIA_NIM_API_KEY_OTHER=nvapi-your-second-key-here
NVIDIA_NIM_API_KEY_MOVIES=nvapi-your-movies-key-here

CRON_SECRET=your-strong-cron-secret
ADD_SECRET=your-strong-publisher-key

ADMIN_EMAIL=you@gmail.com
SMTP_EMAIL=you@gmail.com
SMTP_PASSWORD=your-gmail-app-password
```

### 3. Run Local Server
```bash
python app.py
```
Open **`http://127.0.0.1:5000`**.

---

## 🌐 Deployment Guide (Vercel + Supabase + `cron-job.org`)

1. **Database & RLS Setup:** Run [`supabase_schema.sql`](supabase_schema.sql) in your Supabase **SQL Editor** to create `public.entries` and `public.schedule`, enable Row Level Security, and revoke `anon` / `authenticated` REST access.
2. **Environment Variables (Vercel -> Settings -> Environment Variables):**
   - `SUPABASE_URL`, `SUPABASE_KEY` *(must be your Supabase **`service_role` / secret** key, never the public `anon` key)*
   - `NVIDIA_NIM_API_KEY`, `NVIDIA_NIM_API_KEY_OTHER`, `NVIDIA_NIM_API_KEY_MOVIES`
   - `CRON_SECRET`, `ADD_SECRET` *(recommended for securing cron endpoints and `/add`)*
   - `ADMIN_EMAIL`, `SMTP_EMAIL`, `SMTP_PASSWORD` *(optional `RESEND_API_KEY`)*
3. **Scheduled Curation (`cron-job.org`):** Configure staggered `GET` jobs (`30s` timeout) targeting:
   - `https://n-drop.vercel.app/api/cron/daily-news?secret=YOUR_CRON_SECRET`
   - `https://n-drop.vercel.app/api/cron/daily-news-other?secret=YOUR_CRON_SECRET`
   - `https://n-drop.vercel.app/api/cron/daily-news-movies?secret=YOUR_CRON_SECRET`

---

<div align="center">

### 📬 Connect & Author
*Architected & Engineered by **Mahesh Vilasagaram***

[![GitHub](https://img.shields.io/badge/GitHub-themaheshbuilds-020202?style=for-the-badge&logo=github)](https://github.com/themaheshbuilds)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-760000?style=for-the-badge&logo=linkedin)](https://www.linkedin.com/in/mahesh-vilasagaram)
[![Email](https://img.shields.io/badge/Email-Contact_Author-F85E34?style=for-the-badge&logo=gmail&logoColor=white)](mailto:vilasagarammahesh90@gmail.com)

<br/>

<sub>© 2026 **N DROP** • Built with Google Antigravity, Flask, Supabase & NVIDIA NIM</sub>

</div>
