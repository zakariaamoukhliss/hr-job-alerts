# Decisions log

Every non-obvious decision goes here. Status values:

- **User**: decided by the user.
- **Carried**: carried over from job-radar.
- **Verified**: a fact checked in this project (source read or measured), not a choice.
- **Proposed**: my proposal. The Phase 0 spike challenges it with data and the user approves it.
- **OPEN**: needs the user. Nothing that depends on it gets built until it is answered.

## Scope and process (from the user's brief)

| Date | Status | Decision | Why |
|---|---|---|---|
| 2026-11-02 | User | New, separate project: a small frequent poller with push alerts for Recruiter / Talent Acquisition jobs in Casablanca. Not the weekly Excel sweep. | Different product from job-radar. Reuse what worked, not the codebase. |
| 2026-11-02 | User | Roles: Recruiter / TA, FR + EN titles. Adjacent titles undecided. **Superseded the same day: the HR family is now broad (see "Answers").** | The user wanted to be asked, not to have it guessed. |
| 2026-11-02 | User | Place: Casablanca, any work mode. No remote or hybrid detection, no worldwide or remote-only searches. **Superseded the same day: Morocco-wide for v1 (see "Answers").** The no-remote-classification and no-worldwide rules still stand. | Dropped by the user. Removes a whole classification problem. |
| 2026-11-02 | User | At least 5 polls a day. The exact schedule is fixed once the host is known. | The host decides IP risk and whether a clock is reliable. |
| 2026-11-02 | User | Alert as soon as a never-seen posting appears. Docs and messages say latency = polling interval + board lag, with no minute-level promise. | Boards lag and give date-only dates. |
| 2026-11-02 | User | Sources: Rekrute, Indeed (MA), LinkedIn guest endpoint. Emploi.ma and Dreamjob only if a spike shows value. | All three worked in job-radar. The other two were Cloudflare-blocked from a datacenter IP and never tested from a home IP. |
| 2026-11-02 | User | Phase gates 0 to 3, stop for approval at each. No production code before the Phase 0 spike is approved. | Same working mode as job-radar. |
| 2026-11-02 | User | Pin `python-jobspy==1.1.82`. | JobSpy scrapes private endpoints that change; an unpinned upgrade can break a source silently. |
| 2026-11-02 | User | The job-radar basis for accepting terms risk ("exercises only") does not carry over. A fresh decision is required before the Rekrute source is built. | The user's statement. Answered the same day: see "Answers". |

## Answers to the open questions (user, 2026-11-02)

| Date | Status | Decision | Why / consequence |
|---|---|---|---|
| 2026-11-02 | User | Host: Railway (the user's existing account and project), "if the cost is optimal". Provisional until the checks in the Railway section below pass. | Cost is not the issue; the egress IP is. See below. |
| 2026-11-02 | User | Notification channel: Telegram. | Bot token and chat id go in `.env` and Railway variables only. |
| 2026-11-02 | User | Terms risk accepted for all three sources (Rekrute, Indeed, LinkedIn) as a personal search tool. Recorded as a fresh decision, not inherited from job-radar. | The terms themselves are unchanged: Rekrute forbids database extraction; Indeed through JobSpy uses Indeed's mobile-app GraphQL API with the app's key; LinkedIn's robots.txt and terms are not yet re-read. Spike step S0 reads all robots.txt files and reports. Behaviour stays small and polite. |
| 2026-11-02 | User | Roles: broad. Sourcer, recruitment assistant or coordinator, and all HR-adjacent roles are in for v1. Rescope after the first pass. | Alert volume will rise. Each alert carries its family, and the spike measures volume per family so the push-or-digest policy is chosen from data. |
| 2026-11-02 | User | No staffing-agency handling: no flag, no tag, no filter. All employers. | Drops the agency list and tagging I had proposed. |
| 2026-11-02 | User | Contracts: everything, internships and freelance included. Rescope after the first pass. | |
| 2026-11-02 | User | Place: Morocco-wide for v1, not Casablanca and not "Casablanca plus surroundings". Resize in v2. | Easier on city parsing: the "6, MA" problem and the `distance` setting stop mattering. Harder on volume: more pages per window, LinkedIn's pagination skip becomes reachable, more title-matching noise. The city is stored whenever known so the v2 rescope is config. |
| 2026-11-02 | User | Repo: the project moves to a new repo, created by the user (I cannot create repositories in this session). | The folder moves unchanged, then is removed from the jobscrapper session branch so job-radar stays clean. |
| 2026-11-02 | Proposed | Reading assumption: "I want all job offers" means no employer-type filtering, not "every posting on the boards". | To be confirmed by the user. |

## Rules carried over from job-radar, and what changed

| Date | Status | Decision | Why |
|---|---|---|---|
| 2026-11-02 | Carried | Principles 1 to 6 and the guardrails carry over, adapted. Changes: "failures are loud" is redefined (zero new postings is normal; blocked, erroring or silently empty sources alert); idempotency now means "never notified twice"; snapshots are pruned at about 14 days. | User brief. |
| 2026-11-02 | Proposed | Left behind on purpose: Excel output, LLM classification, IT scoring, weekly orchestration, and the new / open / missing / closed lifecycle with 2-miss closing. | An alerter needs "seen" and "notified", not a posting lifecycle. Closing logic only adds false-close risk. Title rules come first and an LLM is added only if the spike shows they are not enough (user brief). |
| 2026-11-02 | Proposed | Adapters keep an **allowlist** of fields (id, site, title, company, location parts, date_posted, job_url) instead of dropping only `emails`. Job descriptions are not persisted, in the DB or in snapshots. | Rule 1 says never store recruiter emails or personal data. Descriptions of recruiter ads carry exactly that kind of contact detail in free text, and the old adapter kept them (it dropped only the `emails` field derived from them). A new JobSpy field cannot leak through an allowlist. This is a change from job-radar: please confirm. |
| 2026-11-02 | Proposed | If a description helps decide the city (Indeed, see below), compute a derived flag transiently in `fetch()` (for example "text mentions Casablanca"), store only the flag in the snapshot, and discard the text. | Keeps `parse(records)` pure and replayable without storing free text. Only needed if the spike shows the flag is useful. |

## Where this project lives

| Date | Status | Decision | Why |
|---|---|---|---|
| 2026-11-02 | User | The project lives in its own repo, `zakariaamoukhliss/hr-job-alerts` (private), created by the user. Package name will be `hr_job_alerts`. | Separate project, separate repo. |
| 2026-11-02 | Verified | The three Phase 0 documents were first written in a `recruiter-alerts/` folder on the `jobscrapper` session branch `claude/dazzling-mayer-mme6n2` (commits `62d9e07` and `b6c230d`), so job-radar's root `CLAUDE.md` and `docs/decisions.md` were not overwritten. They were then copied here as the first commit, with the working name `recruiter-alerts` replaced by `hr-job-alerts`, and the folder was removed from that branch. | Job-radar stays clean. The earlier versions remain in those two commits. |
| 2026-11-02 | Proposed | A minimal `.gitignore` (`.env`, `data/`, virtualenvs, caches, `spike/out/`) is part of the first commit, before any code or secret exists. | The Telegram token arrives soon; the guardrail "secrets never committed" should hold from commit one. |

## Railway as host (checked 2026-11-02 against Railway's docs and forum threads)

| Date | Status | Decision / finding | Why it matters |
|---|---|---|---|
| 2026-11-02 | Verified | Cron services: schedule in UTC, at least 5 minutes between runs, the service must exit when done, a new run is skipped while the previous one is still "Active", start time can vary by a few minutes. (docs.railway.com/reference/cron-jobs) | The cron expression cannot carry the Casablanca schedule or Ramadan, so the app decides. Skip-if-active is a free second overlap guard. |
| 2026-11-02 | Verified | Prices from Railway's plan page: RAM $10 per GB-month, CPU $20 per vCPU-month, volume $0.15 per GB-month, egress $0.05 per GB. Hobby $5 a month includes $5 of usage, Free includes $1. Volume caps: 0.5 GB on Free and Trial, 5 GB on Hobby. | My estimate, assuming 6 polls a day of about 3 minutes at 0.25 GB and 0.25 vCPU: about $0.10 of compute plus $0.15 for a 1 GB volume, so roughly $0.25 a month, and under $1 even at 12 polls of 10 minutes. Covered by Hobby's included usage. Assumptions, not measurements. |
| 2026-11-02 | Verified | One volume per service, no sharing between services, so SQLite must run inside the service that mounts the volume. Railway's docs do not say whether a cron service can mount a volume. | Unconfirmed, so it is tested before anything depends on it. Fallback: an always-on service with an internal scheduler, about $1 to $1.5 a month at the same prices. Postgres is not needed and would change the storage design. |
| 2026-11-02 | Verified (forum and vendor blog, weaker) | Egress is shared datacenter IPs. A static outbound IP needs Pro ($20) and is shared, not dedicated. Users report a redeploy can move a service to a different egress IP, and some report their IP blocked by third-party services. | This is the real risk, not the cost: LinkedIn and Indeed may treat Railway like any datacenter. The sandbox is the same class of IP, so sandbox results are a fair preview and a run on Railway itself is the proof (S12). |
| 2026-11-02 | Proposed | Cron fires every 30 minutes; the app compares the config schedule (in `Africa/Casablanca`) with the last successful poll and exits at once when no poll is due. | A no-op boot costs next to nothing, and the schedule follows Ramadan's UTC+0 without a cron edit. |
| 2026-11-02 | Proposed | SQLite and snapshots live on the mounted volume, with Railway's volume backups on. If the DB is lost, re-seed silently. If the volume is not writable, set `RAILWAY_RUN_UID=0`. | A lost DB only costs a silent re-seed. Forum reports of that permission problem are not in Railway's docs. |
| 2026-11-02 | Proposed | S12: if the sandbox results are acceptable, run the same probe on Railway to measure its real egress IP. The user deploys it and I give the steps. | I cannot reach the Railway account. |

## Facts verified before the spike

Source: the JobSpy 1.1.82 wheel downloaded from PyPI and read (not run). No job-board request has been made in this project yet.

| Date | Status | Decision / finding | Why it matters |
|---|---|---|---|
| 2026-11-02 | Verified | JobSpy does not raise on a non-OK HTTP status. Indeed logs it at INFO and returns an empty list. LinkedIn logs at ERROR and returns what it has so far (possibly nothing). `verbose=0` maps to ERROR only, which hides Indeed's status line, and the old adapter used `verbose=0`. | "Blocked" and "quiet" are the same empty DataFrame. This is why a canary is needed. It is also why the adapter should run JobSpy at `verbose=2` and attach a capture handler directly to the `JobSpy:Indeed` and `JobSpy:LinkedIn` loggers (they set `propagate = False`, so a root-logger handler sees nothing) to read 401 / 403 / 429. |
| 2026-11-02 | Verified | Indeed: `sort: RELEVANCE` is hard-coded. Recency comes only from the window filter `dateOnIndeed start "<hours>h"`. | Results are not newest-first. Fine while a window returns fewer rows than `results_wanted`; the spike checks that it does. |
| 2026-11-02 | Verified | Indeed: `distance` is sent as `radius` with `radiusUnit: MILES`. The default 50 is about 80 km. | At the default, "Casablanca" pulls in Mohammedia, Settat and more. Irrelevant for the Morocco-wide v1; it matters again for the Casablanca rescope. |
| 2026-11-02 | Verified | Indeed: the GraphQL query asks for `formatted`, `postalCode` and `streetAddress`, but JobSpy keeps only `city`, `admin1Code` and `countryCode`. When `city` is empty the location prints as "6, MA". | The "6, MA" problem cannot be repaired from JobSpy's output. A Casablanca filter needs a second signal (the description text, only transiently), or the posting is treated as unknown. |
| 2026-11-02 | Verified | Indeed: the description is always requested and `emails` is derived from it. Dates come from `datetime.fromtimestamp`, in the host's local timezone, as date-only strings. | Descriptions pass through the adapter whether we want them or not, so the strip must happen there. The date shifts with the host timezone, one more reason `first_seen` decides "new". |
| 2026-11-02 | Verified | Indeed: when a search returns fewer rows than `results_wanted`, the loop requests once more (same first page, all duplicates) before stopping. | Reading only; the spike counts requests. If confirmed, an Indeed search costs about 2 requests, which sets the poll budget. |
| 2026-11-02 | Verified | LinkedIn: no sort parameter is sent, so order is LinkedIn's default, not guaranteed newest-first. `hours_old` becomes `f_TPR=r<seconds>`. Pagination does `start += len(job_list)` where `job_list` is cumulative, so from the third request on it skips results. The class says 25 per page but its log message divides by 10; the real page size is unmeasured. | Pagination is trustworthy for the first two requests only. A window must fit in about 20 rows or the design needs a direct LinkedIn fetch. The spike measures page size and the skips. |
| 2026-11-02 | Verified | `description` is `None` on LinkedIn unless `linkedin_fetch_description=True` (one extra request per job). | Keep it `False`: cheaper, less blocking, and nothing personal arrives. |
| 2026-11-02 | Carried | From job-radar's recon (2026-09-30, not re-verified): Rekrute's robots.txt disallows `/offres.html` only for named AI and Bing bots, our own user agent is not covered; its terms forbid extracting its database. Indeed's robots.txt disallows `/viewjob` and `/rc/`. | Input to OPEN 3. The spike re-reads the three robots.txt files first. |

## S0: robots.txt as read on 2026-11-02, and what the user decided

| Date | Status | Decision / finding | Why it matters |
|---|---|---|---|
| 2026-11-02 | Verified | `www.rekrute.com/robots.txt`: no `User-agent: *` group and no crawl-delay. Named groups (Bingbot, BingPreview, OAI-SearchBot, ChatGPT-User, GPTBot, Claude-SearchBot, Claude-User, ClaudeBot, PerplexityBot, MistralAI-User) get `Allow: /` plus `Disallow: /offres.html` and `/fr/offres.html`. Many SEO bots and `libwww` are blocked outright. Our own user agent is not named. | No rule applies to a custom user agent, but the file names Claude's agents on exactly the listing path we need. |
| 2026-11-02 | Verified | `ma.indeed.com/robots.txt`, group `User-agent: *`: `Allow: /`, with `/graphql`, `/job/`, `/rc/` and `/viewjob` disallowed. `apis.indeed.com/robots.txt` (the host JobSpy actually calls): `User-agent: *` then `Disallow: /`. | The JobSpy Indeed path is disallowed for generic agents on the host it uses. |
| 2026-11-02 | Verified | `www.linkedin.com/robots.txt`, group `User-agent: *`: `Disallow: /`. `/jobs-guest/` is also listed as disallowed in the named groups. The header says automated access without LinkedIn's express permission is "strictly prohibited" and points to the user agreement and crawling terms. | The guest endpoint JobSpy uses is disallowed, and LinkedIn says so explicitly. |
| 2026-11-02 | User | Override for **Indeed** (JobSpy through apis.indeed.com): probe and use it despite `Disallow: /` on that host, as a personal tool. | The user chose "probe" after seeing the exact lines above. The risk is theirs: Indeed can block the IP or change the API. |
| 2026-11-02 | User | Override for **LinkedIn** (guest endpoint through JobSpy): probe and use it despite `Disallow: /` and the "strictly prohibited" notice, as a personal tool. | Same: informed choice, risk theirs, no login and no account involved. |
| 2026-11-02 | User | **Rekrute probes are run by the user, not by Claude.** Claude writes the probe and analyses the output file. | The robots.txt names Claude's own agents on `/offres.html`, and a custom user agent does not change who is fetching. The tool in production is not Claude. |
| 2026-11-02 | Proposed | The guardrail "respect robots.txt" becomes "by default, unless the user logs a per-source override with the exact robots lines". Each override is revisited whenever a source starts blocking. | Records an informed exception instead of silently ignoring a rule. |

## Spike findings (run 2026-11-02 from the sandbox, datacenter IP; details in docs/spike.md)

| Date | Status | Decision / finding | Why it matters |
|---|---|---|---|
| 2026-11-02 | Verified | Indeed: 16 queries, 34 requests, all HTTP 200, no block. All 691 rows carry a Morocco signal. `location="Morocco"` returned the same rows as no location. | No `location` or `distance` setting is needed for the Morocco-wide v1. |
| 2026-11-02 | Verified | Indeed's `hours_old` filter follows Indeed's own listing date, not `date_posted`: a 30-day window returned rows up to 53 days old by `date_posted`, a 7-day window up to 11. A 24 h window returned rows 0 to 1 day old. | Windows are real; `date_posted` is not. `first_seen` is the only "new". |
| 2026-11-02 | Verified | Indeed costs about 2 requests per search (the second returns only duplicates) and up to 5 when a result set is slightly over one 100-row page. A keyword-free 24 h query returns a full page in 1 request. | Sets the poll budget. |
| 2026-11-02 | Verified | Indeed: one 10-term OR query found 50 of the 62 HR-title postings that 6 single-term queries found in 7 days (81%), in 3 requests instead of 10. | One OR query per poll is nearly as good as many single terms. |
| 2026-11-02 | Verified | Indeed: 92 of 295 HR-title rows (31%) have no company name. Same-source twins (company known): 6 groups of 295 (2%). | Anonymous rows are never merged (user rule), so cross-source duplicate alerts will happen for them. |
| 2026-11-02 | Verified | Indeed Morocco-wide HR volume: about 10 new HR-title postings a day across all families, about 2 a day core recruiter (one Monday snapshot, 30-day figures capped). Casablanca is 46% of the rows that have a city. | Alert volume, and what a v2 rescope to Casablanca cuts. |
| 2026-11-02 | Verified | LinkedIn through JobSpy: 429 on the 3rd request of the first query, about 12 s in, after two HTTP 200 responses, from the sandbox IP. Body is an HTML interstitial, no `Retry-After`. JobSpy logs an ERROR line and **returns the rows it already had, without raising**. | The stop rule fired. A block can hide inside a non-empty result, so the adapter must read the log. A lower bound: the IP may already be flagged. |
| 2026-11-02 | Verified | LinkedIn pages are 10 rows, not 25. JobSpy's `start` went 0, 10, 27 (cumulative count added), so offsets 17 to 26 were skipped. It also always makes one trailing request after the last page, and that request was the one refused. | A 17-row window costs 3 requests through JobSpy, 2 with a direct fetch. |
| 2026-11-02 | Verified | LinkedIn rows in a 24 h window have `date_posted` = None (17 of 17) and 6 of 17 have an empty location. Location strings mix city, region and district labels. | `first_seen` again; and a LinkedIn city rule for v2 needs a region list and aliases. |
| 2026-11-02 | Verified (source) | JobSpy's LinkedIn session retries 429 and 5xx up to 3 times with backoff inside urllib3. The probe turned it off. | In production a block would stall a cron run for minutes unless the retry is disabled. |
| 2026-11-02 | Verified | Draft title rules were wrong twice: they matched public-sector "Concours de Recrutement d'un ..." notices, and missed "Responsable ressources humaine" and "People Strategy" titles. Fixed in `spike/common.py`. Search-term precision is low because Indeed also matches descriptions (HR-title share: `recruteur` 12%, `chargé de formation` 12%, `chargé de recrutement` 44%, `ressources humaines` 7 d 66%). | The title filter is mandatory; carry the fixed rules into config. |
| 2026-11-02 | Verified | Railway (S12): LinkedIn through JobSpy returned 429 on the **first** request, 0 rows. Indeed from Railway returned HTTP 200 on every request in the (partial) log, with the same row counts as the sandbox (5 / 74 / 300). | Railway works for Indeed. LinkedIn's guest endpoint refuses both datacenter IPs tried. |
| 2026-11-02 | User | Railway plan: Pro. The user has no machine of their own. | Pro gives a static outbound IP (shared, per forum reports), a larger volume cap and $20 of included usage. There is no home-machine option, so Rekrute probing moves to Railway and LinkedIn cannot be run from a residential IP. |
| 2026-11-02 | Verified | Not measured: LinkedIn volume, overlap and canary (blocked), Rekrute (waiting for the Railway run), the rest of the Indeed Railway log. | The spike is not finished; see OPEN. |

## Proposed after the spike (to be approved with the spike)

| Date | Status | Decision | Why |
|---|---|---|---|
| 2026-11-02 | Proposed | Phase 1 builds Indeed first. Rekrute follows once measured. | Indeed is the only source proven from a datacenter IP (Railway included), and it already gives about 10 postings a day. |
| 2026-11-02 | Proposed | LinkedIn is out of v1 unless the user decides otherwise (Railway returned 429 on the first request; the sandbox on the third). Options for the user: leave it out; use LinkedIn's own job alert in the app; a paid residential proxy through JobSpy's `proxies` setting, which I do not propose to build because it works around a block on an endpoint whose robots.txt already disallows it. If LinkedIn is ever re-added, replace JobSpy's LinkedIn path with a small direct fetch (explicit `start` steps of 10, stop on a short page, no retry on 429, 24 h windows). | JobSpy's LinkedIn path skips results, wastes a trailing request and retries into a block, and the IP class is refused anyway. |
| 2026-11-02 | Proposed | The Rekrute probe runs as the one-shot Railway service (`spike/railway_entry.sh`, `PROBES` defaults to rekrute, optional `REKRUTE_FILTERS`). It serves its allowlisted result file on a generated domain for one hour, then stops. The user deploys and deletes it; Claude fetches only that result file, never rekrute.com. | The user has no machine, and the Rekrute rule (Claude does not fetch `/offres.html`) still holds. |
| 2026-11-02 | Proposed | Indeed poll: one OR query over 48 h, no `location`, plus a keyword-free 24 h canary request. | Measured cost: about 3 + 1 requests per poll, 81% recall for the OR query. |
| 2026-11-02 | Proposed | The 30-day seed is sliced, for example into 7-day windows per source. | A single 30-day Morocco-wide window exceeds the 300-row cap. |
| 2026-11-02 | Proposed | The adapter runs JobSpy at `verbose=2`, reads its log, and marks a poll degraded on a 429 or other status line while still ingesting the rows it got. | JobSpy hides blocks inside partial results. |
| 2026-11-02 | Proposed | Alerts: push core recruiter, recruitment support, sourcing, HRBP and HR management individually; send generalist/admin, payroll, training and other HR as a digest. Provisional. | About 3 to 5 pushes a day plus a digest of 8 to 12, from Indeed alone. Revisit with LinkedIn and Rekrute volumes. |
| 2026-11-02 | Proposed | Schedule (Africa/Casablanca): weekdays 08:30, 10:30, 12:30, 14:30, 16:30, 18:30; Saturday 10:30 and 15:30; Sunday none. | At least 5 polls on weekdays. A guess until `first_seen` data exists. |

## Proposed design, challenged by the spike

| Date | Status | Decision | Why |
|---|---|---|---|
| 2026-11-02 | Proposed | Each poll runs one overlapping recent window per source, widened to the time since the last successful poll, capped at 7 days, and diffs against the DB. No slot or catch-up logic. | A missed poll loses nothing. The spike tests whether a single 7-day window fits in one or two pages per source, because then one request serves both as the poll and as the canary. Morocco-wide and broad HR may not fit; the fallback is 24 to 48 h windows, split by term, with a separate daily canary. |
| 2026-11-02 | Proposed | Canary: a per-source query that should never be empty. First choice is the same role search over 7 days. If the spike shows a source returns 0 there on a normal week, use a broad query (no keyword, Casablanca, 24 h) once a day instead. Thresholds come from measured volumes. | A recruiter search may be legitimately empty on a quiet week, which would cry wolf. |
| 2026-11-02 | Proposed | Classify an empty result as blocked when captured JobSpy logs show a non-OK status, or when the canary is empty too. Quiet = empty main query with a healthy canary. | Follows from the JobSpy finding above. |
| 2026-11-02 | Proposed | Failure alerts: first one after 2 consecutive bad polls for a source, then at most one per 12 h while it stays bad, plus one recovery message. All three numbers live in config. | Loud but not spammy. Numbers are placeholders until the spike shows how often a healthy source blips. |
| 2026-11-02 | Proposed | Heartbeat: a dead poller (host asleep, cron broken) is silent, which looks like a quiet day. Send a once-a-day "alive" message, or use an external dead-man's switch. Decided in Phase 3. | The worst failure for this product is the one that produces no message at all. |
| 2026-11-02 | Proposed | Role filter: accent-insensitive title rules, FR + EN, in config, grouped by family (core recruiter and TA, sourcing, recruitment support, HR business partner, HR generalist and admin, payroll and benefits, training, HR management, other HR). A posting needs a title match in any family and a Morocco match. The matched family goes into the alert. No LLM in v1. | User brief plus "keep it broad". Indeed also matches descriptions, and words like "RH" and "recrutement" appear in many unrelated ads, so the title filter is required and the spike measures its precision per search term. |
| 2026-11-02 | Proposed | Country filter instead of a city filter: keep postings whose country is Morocco (Indeed `countryCode` MA, LinkedIn location ending in Morocco, Rekrute "(Maroc)") and drop the rest. Store the city whenever known. The exact rule for rows with no country signal comes from spike data. For the v2 Casablanca rescope, the city rule the spike finds (clean city, a second signal for empty-city Indeed rows) is kept ready as config. | Morocco-wide scope. The `distance` setting is not needed in v1. |
| 2026-11-02 | Proposed | State: SQLite, `UNIQUE(source, source_job_id)`. `notified_at` lives on the duplicate group, not on the row. | Two sites listing one job must produce one alert. |
| 2026-11-02 | Proposed | Send first, then mark `notified_at`. A crash between the two can repeat one alert, which is accepted. | "Exactly once" does not exist across a network call. A rare duplicate is cheaper than a lost alert, and a failed send leaves the row pending for the next poll. |
| 2026-11-02 | Proposed | Lock: an OS file lock (`flock`) on a lock file, not a pid file. | The OS releases it when the process dies, so a crash cannot leave a stale lock. |
| 2026-11-02 | Proposed | Seeding (`--seed`) uses a 30-day window per source (sliced into narrower windows if it exceeds a source's result cap), at least as wide as any normal window, marks rows notified, and puts them in dedupe groups. Adding a source later means seeding that source first. | A narrower seed would alert on old postings that were still open. Seeded rows must also silence their cross-source twins later. |
| 2026-11-02 | Proposed | Storm guard: more than N new postings in one poll are sent as one batched message. More than M (larger) are held with a warning. N and M in config. | After an outage, or a parser change that alters IDs, every posting looks new. |
| 2026-11-02 | Proposed | Dedupe across sources by company key + token similarity + city (reuse `pipeline/dedupe.py`). When unsure, alert; anonymous employers are never merged. Twins found in the same poll give one alert that lists every source. A twin that appears on another source after the alert is silent. | A false merge hides a job, a false split costs a glance. Anonymous merging is a user rule. |
| 2026-11-02 | Proposed | Repost policy: same source, same company, same normalised title and city, and an earlier twin that was already alerted within the last 30 days: silent, counted in `status`. Older than 30 days: alert, tagged "repost". The spike sizes the repost rate. | Boards refresh listings under new IDs, and repeating them is noise. A long gap can be a genuinely reopened role. The 30 days is a starting point for the user to change. |
| 2026-11-02 | Proposed | Notifier (Telegram): one message per job (family, title, company, city, source, link), no description. Core recruiter roles are pushed individually. Whether adjacent HR families are pushed individually or sent as a digest is decided from the spike's per-family volume. Anything above N per poll is batched. The `status` command shows the last poll per source and the count of suppressed repeats. | User brief. A broad, nationwide scope can mean tens of alerts a day; the family label lets the user tell them apart, and a digest keeps the phone usable if the volume is high. |
| 2026-11-02 | Proposed | Store timestamps in UTC. Interpret the schedule in `Africa/Casablanca` with `zoneinfo`. | Morocco moves to UTC+0 during Ramadan, so a fixed "UTC+1" would drift for a month a year. |
| 2026-11-02 | Proposed | Probe scripts live in `spike/`, written to run both here and on the user's host, and keep only allowlisted fields. They set `TZ=Africa/Casablanca`. They are throwaway and nothing imports them. | Lets the user re-run the same probes from the real host, which turns my lower bound on blocking into the real figure. |
| 2026-11-02 | Proposed | Spike footprint, revised for the broader scope: about 27 queries and at most 130 requests (caps: Indeed 60, LinkedIn 30, Rekrute 40), sequential with delays. The first 401, 403, 429 or challenge page stops that source with no retry and no bypass. No detail pages are fetched. | "Roughly 10 searches": each volume figure needs three windows, and a broad HR family needs several terms plus a precision check, so 10 search families become about 27 queries (the first plan was about 20 for Casablanca only). A block is data, not something to get around. |
| 2026-11-02 | Proposed | Rekrute requests use an honest, identified user agent, not a browser string and not an AI-bot name. If Rekrute rejects it, stop and ask the user. | job-radar used a browser string. Its robots.txt targets named AI bots and its terms are the open risk (OPEN 3), so impersonating a browser would make that worse. |
| 2026-11-02 | Proposed | Poll budget: no number yet. My first estimate (5 to 16 requests per poll) assumed Casablanca and a few terms. A broad HR term set across three sources could mean 20+ searches per poll, and Indeed costs about 2 requests per search. The spike's OR-query and per-term precision results decide how few searches are enough. | The footprint must stay small and visible; the target is a measured number, not a guess. |

## OPEN: needs the user

| # | What | Who | What it blocks |
|---|---|---|---|
| 1 | ~~Create the new repo.~~ Done: `zakariaamoukhliss/hr-job-alerts`, attached to the session and cloned. | User | Nothing. |
| 2 | ~~Allow the four domains.~~ Done: network access is Full. | User | Nothing. |
| 3 | ~~Approve the spike plan.~~ Done (go given 2026-11-02). | User | Nothing. |
| 4 | Create the Telegram bot with BotFather. Keep the token and chat id private: they go into Railway variables and `.env`, never into chat or git. | User | The Phase 1 notifier test. |
| 5 | ~~Say which Railway plan.~~ Done: Pro. | User | Nothing. |
| 6 | Confirm the reading of "all job offers" (no employer filtering). | User | The title rules. |
| 7 | Whether a Railway cron service can mount a volume. (Egress is answered: Indeed works, LinkedIn is refused.) | Tested in Phase 3 | Choosing between cron and an always-on service. |
| 8 | Push-or-digest policy per HR family. | Decided from the spike's per-family volume | Notifier behaviour in Phase 1. |
| 9 | Run the Rekrute probe on Railway: let the service redeploy from `main`, generate a domain, send me the URL (or the log lines). Steps in `docs/spike.md` section 10. | User | Rekrute volume, HR filter IDs, sort order, overlap. |
| 10 | ~~Run the Railway probe.~~ Done for LinkedIn (429 on the first request). Indeed log arrived partial; the rest is nice to have. | User | Nothing blocking. |
| 11 | Approve the spike findings and the proposals above, to start Phase 1. | User | Phase 1. |
| 12 | Decide LinkedIn: leave it out of v1 (recommended), rely on LinkedIn's own job alert in the app, or other. | User | Scope of Phase 1 and 2. |
