# hr-job-alerts: working rules

Personal job-search tool for one user. It polls job boards several times a day for HR and recruiting postings in Morocco and pushes a Telegram alert for each posting it has never seen. A small, frequent poller: no Excel, no weekly sweep. It descends from job-radar (`zakariaamoukhliss/jobscrapper`, package `jobradar`): copy small clean pieces from it, never the whole thing.

## Scope (decided, v1 deliberately broad; the user rescopes after the first pass)
- Roles: the HR family, FR + EN titles. Core: Recruiter / Talent Acquisition. Also accepted: sourcer, recruitment assistant or coordinator, and every HR-adjacent role (HR business partner, generalist, admin, payroll, training, HR management, ...). Each alert carries the family it matched, so core recruiter roles are distinguishable at a glance.
- Place: Morocco-wide. Postings outside Morocco are dropped (Rekrute lists other countries). The city is recorded on every posting when known, so narrowing to Casablanca in v2 is a config change. No remote or hybrid detection or classification. No worldwide or remote-only searches.
- Employers and contracts: all. No staffing-agency filtering or tagging; all contract types, internships included.
- Cadence: at least 5 polls a day. Exact schedule set after the spike.
- Alerts: Telegram, as soon as a never-seen posting appears. Every HR-title posting is pushed individually (user: whatever gets more results faster), no digest. Latency = polling interval + the board's own lag. Never promise minute-level alerts, in docs or in messages.
- Sources: LinkedIn is the most important one (user: without it the tool is useless, because LinkedIn's own push alerts arrive hours late), then Indeed and Rekrute. LinkedIn's guest endpoint is refused from datacenter IPs, so LinkedIn is read through a hosted scraper (Apify actor `practicaltools/linkedin-jobs`, residential proxies on its side), which S13 showed works ($0.001 per job). Plan B is an own-IP device. Phase 1 builds LinkedIn first. The user accepted the terms risk for all three as a personal tool (decisions.md). Emploi.ma and Dreamjob stay optional, only if a spike shows value.
- Host: Railway (user's account, Pro plan). Confirmed for Indeed from Railway's egress IP. LinkedIn's guest endpoint refused Railway on the first request (and the sandbox on the third), so LinkedIn goes through the hosted actor and is called from Railway (docs/spike.md section 12).

## Principles
1. **Company level only.** Never store, log or send recruiter names, emails, phone numbers or other personal data. JobSpy's `emails` field is dropped in the adapter. Job descriptions are free text that routinely carries recruiter contact details, so they are not persisted either (DB or snapshot). Adapters keep an allowlist of fields, not a denylist (see decisions.md).
2. **Sources are plug-ins.** `fetch()` does the network and fills `last_raw`; `parse(records)` is a pure classmethod so it can be replayed and tested.
3. **Raw snapshot per run** (after the personal-data strip), so parsers can be fixed without re-scraping. Prune after about 14 days.
4. **Failures are loud, redefined.** Zero NEW postings is normal and never an error. What must alert: a source that is blocked, erroring or silently returning nothing. JobSpy swallows HTTP errors and returns an empty result, so "blocked" and "quiet" look identical; a wider canary search (for example a 7-day window) tells them apart. Failure alerts go through the same Telegram channel as job alerts, throttled so they don't spam. A dead poller also looks like a quiet day: Phase 3 needs a heartbeat (proposal in decisions.md).
5. **Idempotent.** The same posting is never notified twice: not on re-runs, not on overlapping polls (a lock prevents them), not when the same job is listed on two sites. "New" is decided by our own `first_seen` in the DB, never by `date_posted` (date-only on both JobSpy sources).
6. **Config, not code.** Search terms, title rules and families, country, schedule, sources and throttles live in `config/*.yaml`.

## Guardrails
- Secrets (Telegram token and chat id, `APIFY_TOKEN`, anything else) in `.env` locally and in Railway variables, never committed, never pasted in chat. `.env.example` lists the names.
- Respect robots.txt and terms by default. A source whose robots.txt disallows our access runs only under a per-source override that the user has logged in decisions.md with the exact robots lines. Overrides on record: Indeed (apis host) and LinkedIn (guest endpoint). Claude does not fetch Rekrute's `/offres.html` itself, because that robots.txt names Claude's agents; the user runs Rekrute probes.
- Rate-limit with delays and retries, and stay small. On 401/403/429, stop that source for the run; do not hammer.
- Store only what is needed.
- Spend: Apify spend stays under about $4.50 a month (the Free plan stops hard at $5; the user's total budget is $10). A per-run charge cap on every call, a month-to-date check each cycle, and slow-down then stop-and-alert thresholds (decisions.md).
- Pin `python-jobspy==1.1.82`. Changing the pin needs a row in decisions.md.
- `--seed` fills the DB silently, with no alerts. It is also how a source added later is introduced, so a new source never floods the phone with old postings.
- Anonymous employers ("confidentiel", no company) are never merged across sources.
- Railway cron schedules are UTC and only approximate. The app, not the cron expression, decides whether a poll is due, using the schedule in config interpreted in `Africa/Casablanca`. Never hard-code an offset: Morocco's changed in 2026 (tzdata 2026e/2026f: UTC+0 permanently from 2026-09-20), so only the pinned `tzdata` package is used and the container's system tz database is ignored.
- Telegram's bot token sits in the request URL. No error message or log line may ever include a requests exception text or a URL for it; only the exception class name and Telegram's own description.
- Log every non-obvious decision in `docs/decisions.md` (Date | Status | Decision | Why).
- Sandbox lesson: the old cloud sandbox blocked the job domains until its network policy was changed. If a domain is denied, tell the user which domain to allow; do not work around it.

## Phase gates (stop for user approval at each)
0 Spike (findings only, in `docs/spike.md`; throwaway probes live in `spike/`, nothing imports them, no pipeline code) -> 1 Skeleton, SQLite, one source, the Telegram notifier, silent seeding -> 2 The other two sources and cross-source dedupe -> 3 Scheduling on the chosen host, health checks, runbook.

**Current: Phase 1 is built, tested (95 tests) and DEPLOYED on Railway (2026-11-04): root Dockerfile, volume at /data, cron `*/5 * * * *` (a cron service does accept a volume, so `serve` is not needed). Telegram is connected (chat id set by the user, `notify-test` sent). First live run 09:31 UTC: silent seed ok, 23 items, 10 HR postings in Morocco marked known, about $0.05. Observed live (decisions.md, last Phase 1 rows): the hello message, 27 fast polls 09:41 to 14:00 UTC all `ok`, real alerts for new postings (user confirmed the 11:30 and 11:50 ones), and a one-off 15-day replay (95 postings, sent from the sandbox, not Railway) that arrived as designed. The first audit ran at 15:30 UTC (`status=ok items=14 matched=6 new=2`): LinkedIn returns jobs, so the empty fast polls at 13:20 to 14:00 were a lull, not a block. NOT yet observed: `status` on Railway. Watch items: Apify spend rate (about $0.06 per 4 h of fast polls, which if sustained is above the $4.50 stop; recompute after a full day), title rules widened on the branch (95 → 107 matched on the 15-day sample, 123 tests, new family `hr_systems`; merged to `main` at cfa2d80 and live on Railway: redeployed between 14:06 and 14:30 UTC, and the 15:30 audit alerted two postings only the widened rules accept, so OPEN 24 is closed; OPEN 25 (catch-up audit after a rules change) and OPEN 26 (a sales job at a recruitment firm got through) were deferred: the user decided on 2026-11-04 to keep all titles as they are and to review the titles after a few days of live data). NEXT: the user keeps watching and pastes Railway log lines (never tokens; Claude cannot see Railway), then approves or rejects the Phase 1 gate (OPEN 23). Phase 2 = Indeed, cross-source dedupe, Rekrute decision. Stop for approval at the Phase 1 gate.**

## Layout
`config/` (search, sources, schedule, notify yaml) · `src/hr_job_alerts/` (`cli.py`, `config.py`, `titles.py`, `location.py`, `schedule.py`, `budget.py`, `health.py`, `lock.py`, `snapshots.py`, `sources/` (`base`, `apify`, `linkedin`), `storage/db.py`, `pipeline/` (`poll`, `deliver`), `notify/telegram.py`) · `tests/` (fixtures are saved real records, no emails, no descriptions) · `data/` (gitignored locally; on Railway the SQLite file and snapshots live on a volume at /data) · `docs/` · `spike/` (throwaway Phase 0 probes and saved results) · `Dockerfile`, `README.md`

## Reuse from job-radar
Take shape and small pieces from: `sources/_jobspy.py` (adapter, `_split_location`), `sources/base.py` (Source, SourceError), `sources/rekrute.py` (card parser, retry on 429/5xx), `retry.py`, `storage/db.py` (idempotent upsert, runs table), `pipeline/dedupe.py` (company key + token similarity), `docs/sources.md` (recon notes). Do not carry over: Excel output, LLM labelling, IT scoring, weekly orchestration, the new/open/missing/closed lifecycle.

## Dev notes
- Setup, commands and Railway steps are in `README.md`. Tests: `pytest` (nothing in the suite touches the network).
- Sources implement `fetch(plan)` (network, fills `last_raw`, raises `SourceError` carrying any partial results) and a pure `parse(records)`.
