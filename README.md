# hr-job-alerts

Personal tool. It watches LinkedIn for HR and recruiting jobs in Morocco and sends each new posting to Telegram, within minutes of LinkedIn listing it. Indeed and Rekrute come later. Company-level data only: no recruiter names, emails or job descriptions are ever stored.

Why a tool and not LinkedIn's own alerts: those arrive hours late. Why a hosted scraper: LinkedIn refuses datacenter IPs (Railway included), so LinkedIn is read through an Apify actor that uses residential proxies. See `docs/spike.md` for the evidence and `docs/decisions.md` for every decision.

**Honest delay:** a new posting reaches your phone after the polling interval (10 minutes by default) plus LinkedIn's own lag before it shows up in search plus about 15 seconds of scraping. Minutes, not seconds.

## How it works

Railway runs `hr-job-alerts tick` every 5 minutes. `tick` decides what is due, in Casablanca time:

| Poll | When | What it does |
|---|---|---|
| seed | first run only | Marks everything currently listed as already known. Silent. |
| fast | every 10 min, 07:00 to 22:00, Mon to Sat | Three queries, newest first, window 30 min (widened automatically after a gap). |
| audit | every 6 h | Same queries over 8 h. Anything it finds that the fast poll missed is a "late catch" (see `status`). |

Each poll keeps only Moroccan postings whose title matches an HR family (`config/search.yaml`), stores them in SQLite, and sends each never-seen one to Telegram once. A posting is never alerted twice, whatever the overlap between windows or re-runs.

Failures are loud: a failing source, a spend limit, or an audit that returns nothing at all alerts through the same Telegram chat, throttled. Spend is guarded: the Apify Free plan stops at $5 a month, so polling slows at $4.00 and stops at $4.50.

## Commands

```bash
hr-job-alerts status            # last polls, counts, spend, what the tool believes the local time is
hr-job-alerts poll --dry-run    # fetch and filter, write nothing, send nothing
hr-job-alerts poll --kind audit # run one poll now
hr-job-alerts seed              # silent first run (tick does this by itself)
hr-job-alerts notify-test       # one message to Telegram
hr-job-alerts telegram-chat-id  # find your chat id (send the bot /start first)
hr-job-alerts release-held      # send alerts held by the storm guard
hr-job-alerts serve             # always-on loop (fallback if a cron service cannot mount a volume)
```

## Configuration (`config/`)

`search.yaml` the queries, the country rule and the HR title families. `schedule.yaml` active hours, intervals, windows, budget thresholds, failure-alert throttling. `sources.yaml` the Apify actor. `notify.yaml` Telegram pacing and the storm guard.

## Secrets

Three variables, set in Railway (and in `.env` for local runs; `.env` is never committed). Never paste them into chat or an issue.

| Variable | What |
|---|---|
| `APIFY_TOKEN` | Apify API token |
| `TELEGRAM_BOT_TOKEN` | from BotFather |
| `TELEGRAM_CHAT_ID` | from `hr-job-alerts telegram-chat-id` |

If a token is ever exposed, revoke it at once (Telegram: BotFather, `/revoke`; Apify: Settings, Integrations) and set the new one.

## Deploying on Railway

1. New service from this repository, branch `main`. Railway builds the `Dockerfile` at the root.
2. Variables: the three above.
3. Add a **volume mounted at `/data`**. The database and snapshots live there. The container refuses to run without it, because without it every run would start empty and never alert.
4. Settings, Cron Schedule: `*/5 * * * *`.
5. If Railway will not attach a volume to a cron service: remove the cron schedule and set the start command to `hr-job-alerts serve`. That runs the same logic as an always-on service.
6. Deploy. Within a minute the logs print the tick result and Telegram gets one "hr-job-alerts is running" message.

Railway schedules are UTC and approximate; the app does its own scheduling. The time zone comes from the pinned `tzdata` package, never from a hard-coded offset: Morocco's offset changed in 2026 (UTC+0 permanently from 2026-09-20 per tzdata 2026e/2026f), and `status` shows what the tool believes.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Tests use saved real records (`tests/fixtures`, no emails, no descriptions) and fake network pieces; nothing in the suite touches the network. `spike/` holds the throwaway Phase 0 probes and their saved results.
