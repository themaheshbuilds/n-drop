# UiPath Maestro Automation Setup for N DROP

Use **UiPath Maestro** to orchestrate daily personalized news into **N DROP** at **8:00 AM IST** without GitHub Actions.

## Maestro Process Flow (BPMN)

1. **Start Event — Scheduled Trigger**
   - Schedule: Daily at **8:00 AM IST** (`30 2 * * *` UTC).

2. **Service / API Task 1 — Fetch Existing Entries (Deduplication)**
   - Method: `GET`
   - URL: `https://n-drop.vercel.app/api/entries`
   - Save `entries` titles/links so the agent skips anything already published.

3. **Service / API Task 2 — Fetch Fresh News Candidates**
   - Either call RSS feeds via **HTTP Request** / **Integration Service** or run `scripts/daily_news.py` in a Python / Coded Agent step.
   - Recommended feeds:
     - `https://huggingface.co/blog/feed.xml`
     - `https://simonwillison.net/atom/everything/`
     - `https://hnrss.org/frontpage?count=12`
     - `https://techcrunch.com/category/artificial-intelligence/feed/`
     - `https://techcrunch.com/category/startups/feed/`
     - `https://feeds.bbci.co.uk/news/business/rss.xml`
     - `https://feeds.bbci.co.uk/news/world/rss.xml`
     - `https://www.sciencedaily.com/rss/top/science.xml`

4. **Agent Task — Personalize & Rewrite (UiPath Autonomous Agent)**
   - Give the Maestro Agent these exact instructions:
     ```text
     Pick 5 to 6 of today's most interesting stories covering AI & Machine Learning, Programming & Software Development, Tech Startups & Business, and World & Science Breakthroughs. Skip anything already in the existing entries list.

     Return ONLY a valid JSON array. Each object must include:
     - "title": sharp headline (max 80 chars)
     - "topic": "World" | "Technology" | "Business" | "General"
     - "subtopic": when topic is "Technology", one of "AI Tools", "Newly Released AI Tools", or "Other News"
     - "description": 1 compelling sentence (14-24 words) that hooks the reader
     - "details": 3 paragraphs separated by \n\n:
       Paragraph 1: What happened in clear, everyday language.
       Paragraph 2: How it works and why it matters in the real world.
       Paragraph 3: Must start with "STUDY SPARK: " and give a concrete 10-minute concept, mini project idea, or question that motivates studying today.
     - "link": exact source URL
     ```

5. **Service / API Task 3 — Publish to N DROP**
   - Method: `POST`
   - URL: `https://n-drop.vercel.app/api/entries`
   - Header: `Content-Type: application/json`
   - Body: directly pass the Agent's JSON array (`[ {...}, {...} ]`) or `{ "items": [ ... ] }`. (`app.py` auto-generates `id`, `date`, and `createdAt` if omitted.)

---

## Alternative: Single-Step Script Inside UiPath
If you run a Python step / Coded Agent in UiPath with `GEMINI_API_KEY` set in UiPath Assets/Environment, you can execute `scripts/daily_news.py` directly—it fetches the feeds, deduplicates against `N DROP`, generates the multi-paragraph + `STUDY SPARK:` stories, and posts them in one step.
