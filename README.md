# hr-job-alerts

Personal tool. It watches LinkedIn and Indeed for HR and recruiting jobs in Morocco and sends each new posting to Telegram, within minutes of the board listing it. Rekrute comes later. Company-level data only: no recruiter names, emails or job descriptions are ever stored.

Why a tool and not LinkedIn's own alerts: those arrive hours late. Why a hosted scraper: LinkedIn refuses datacenter IPs (Railway included), so LinkedIn is read through an Apify actor that uses residential proxies. See `docs/spike.md` for the evidence and `docs/decisions.md` for every decision.

**Honest delay:** a new posting reaches your phone after the polling interval (10 minutes by default) plus the board's own lag before it shows up in search plus a few seconds of fetching. Minutes, not seconds.

**Two sources, read differently.** LinkedIn goes through an Apify actor (residential proxies; about $0.001 per job, spend-guarded). Indeed goes through the pinned JobSpy library directly from Railway: no account, no proxy, no cost. For Indeed there are no search keywords: each poll asks for *every* Moroccan posting of the last 2 hours (about 100 to 140 at peak, one or two requests) and the title rules in `config/search.yaml` decide what is an HR job. On the same 24 hours this found everything the keyword queries found plus an HR title they missed, with fewer requests (`docs/decisions.md`).

## How it works

Railway runs `hr-job-alerts tick` every 5 minutes. For each enabled source, LinkedIn first, `tick` decides what is due, in Casablanca time. Each source has its own schedule (`config/schedule.yaml`, `per_source`):

| Poll | When | LinkedIn | Indeed |
|---|---|---|---|
| seed | first run of a source only | Everything of the last 24 h marked as already known. Silent. | Everything of the last 48 h marked as known. Silent. A short message says Indeed is now polled. |
| fast | every 10 min, 07:00 to 22:00, Mon to Sat | Three queries, newest first, window 30 min | One keyword-free sweep, window 2 h |
| audit | every 6 h | Same queries over 8 h | Same sweep over 24 h |

After any gap (night, outage) the window grows to cover it. Anything an audit finds that the fast polls missed is a "late catch" (see `status`): it is how you tell whether the fast window is too short. A source that crashes or is blocked never stops the other.

Each poll keeps only Moroccan postings whose title matches an HR family (`config/search.yaml`), stores them in SQLite, and sends each never-seen one to Telegram once. A posting is never alerted twice, whatever the overlap between windows or re-runs.

Failures are loud: a failing source, a block (401, 403 or 429 stops Indeed for that run, no retry), an empty answer where Indeed always has dozens of postings, a spend limit, or an audit that returns nothing at all alerts through the same Telegram chat, throttled. LinkedIn spend is guarded: the Apify Free plan stops at $5 a month, so polling slows at $4.00 and stops at $4.50. Indeed costs nothing.

**Be gentle with Indeed.** Normal operation is one or two requests every 10 minutes. When I fired about 17 requests in 30 seconds while measuring, Indeed answered HTTP 200 but silently cut the results short (a third of the rows missing). Do not run big sweeps back to back.

## Commands

```bash
hr-job-alerts status                       # per source: last polls, counts; spend; what the tool believes the local time is
hr-job-alerts poll --dry-run               # every enabled source: fetch and filter, write nothing, send nothing
hr-job-alerts poll --source indeed --dry-run   # just one source
hr-job-alerts poll --kind audit            # run one poll now
hr-job-alerts seed                         # silent first run of every source not seeded yet (tick does this by itself)
hr-job-alerts seed --source indeed         # seed one source again
hr-job-alerts notify-test       # one message to Telegram
hr-job-alerts telegram-chat-id  # find your chat id (send the bot /start first)
hr-job-alerts release-held      # send alerts held by the storm guard
hr-job-alerts serve             # always-on loop (fallback if a cron service cannot mount a volume)
```

## Configuration (`config/`)

`search.yaml` the queries (LinkedIn's three, and Indeed's own under `source_queries`), the country rule, the hire-ad exclusions and the HR title families. `schedule.yaml` active hours, intervals, windows, budget thresholds, failure-alert throttling, and `per_source` overrides (Indeed's). `sources.yaml` the Apify actor and the Indeed settings. To switch a source off, set `enabled: false` there. `notify.yaml` Telegram pacing and the storm guard.

## Secrets

Three variables, set in Railway (and in `.env` for local runs; `.env` is never committed). Never paste them into chat or an issue.

| Variable | What |
|---|---|
| `APIFY_TOKEN` | Apify API token (LinkedIn only; Indeed needs no secret) |
| `TELEGRAM_BOT_TOKEN` | from BotFather |
| `TELEGRAM_CHAT_ID` | from `hr-job-alerts telegram-chat-id` |

If a token is ever exposed, revoke it at once (Telegram: BotFather, `/revoke`; Apify: Settings, Integrations) and set the new one.

## Deploying on Railway

1. New service from this repository, branch `main`. Railway builds the `Dockerfile` at the root (it installs the `indeed` extra, i.e. `python-jobspy==1.1.82`).
2. Variables: the three above.
3. Add a **volume mounted at `/data`**. The database and snapshots live there. The container refuses to run without it, because without it every run would start empty and never alert.
4. Settings, Cron Schedule: `*/5 * * * *`.
5. If Railway will not attach a volume to a cron service: remove the cron schedule and set the start command to `hr-job-alerts serve`. That runs the same logic as an always-on service.
6. Deploy. Within a minute the logs print one line per source and Telegram gets one "hr-job-alerts is running" message. On a deployment that already runs LinkedIn, the first tick after adding Indeed seeds it silently (`indeed seed: status=ok ...` in the log) and sends one "Indeed is now polled too" message.

Railway schedules are UTC and approximate; the app does its own scheduling. The time zone comes from the pinned `tzdata` package, never from a hard-coded offset: Morocco's offset changed in 2026 (UTC+0 permanently from 2026-09-20 per tzdata 2026e/2026f), and `status` shows what the tool believes.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,indeed]"
pytest
```

Tests use saved real records (`tests/fixtures`, no emails, no descriptions) and fake network pieces; nothing in the suite touches the network. Without the `indeed` extra the Indeed fetch tests are skipped (the parser tests still run); the Indeed tests that drive the real JobSpy scraper need it. `spike/` holds the throwaway Phase 0 probes and their saved results.
