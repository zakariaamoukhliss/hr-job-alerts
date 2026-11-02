# Phase 0 spike plan (revision 2)

**Status: revised after your answers (Morocco-wide, broad HR family, Railway host, all three sources accepted). Waiting for your approval. No search or request has been made to any job board, and no production code exists.**

The spike produces findings only, in `docs/spike.md`. Probe scripts are throwaway, live in `spike/`, and nothing imports them.

## What changed from revision 1

| Before | Now | Effect on the spike |
|---|---|---|
| Casablanca | Morocco-wide | `distance` experiments dropped. Volume is much higher, so queries can exceed one page, LinkedIn's pagination skip becomes reachable, and 30-day figures may hit a result cap (reported as "at least N"). Casablanca share is still reported, so you can see what the v2 rescope would cut. |
| Recruiter / TA, adjacent titles open | Whole HR family, all contracts, all employers | Many more search terms and a title-precision check per term. Volume is reported per family. |
| Host open | Railway (cron, shared datacenter IP) | A final step (S12) measures Railway's real egress IP. |
| Rekrute / Indeed / LinkedIn terms open | Accepted by you for all three | No probe waits on a terms decision any more. S0 still reads robots.txt and reports what it says. |

## What I need from you before I start

1. **A go on this plan** (or edits).
2. **Network access.** These domains must be allowed in the environment's network policy: `www.rekrute.com`, `ma.indeed.com`, `apis.indeed.com`, `www.linkedin.com`. If one is denied, the probe stops and names it. I will not work around it. (Environment menu in the session title bar, then Edit, then Network access, then Allowed domains.)
3. Not blocking: the new repo (it holds the results), your Railway plan, the Telegram bot.

## Where it runs, and what that means

I can only run from the cloud sandbox, a datacenter IP. Railway is also a shared datacenter IP, so the sandbox is a fair preview of Railway, though not proof: reputation differs between IP ranges and a Railway redeploy can change the egress IP. S12 closes that gap by running the same probe on Railway itself. Volume and overlap do not depend on the IP.

## Ground rules

- **Sequential, polite, capped.** One request at a time. Delays: Rekrute 4 to 6 s, Indeed 4 s between queries, LinkedIn 10 s between queries (JobSpy adds 3 to 7 s between its own pages).
- **Stop rules.** First 401, 403, 429 or a challenge page on a source: stop that source at once, record the status and the signature, no retry, no bypass, no proxy, no cookie or header tricks. A block is a finding, not an obstacle.
- **robots.txt first (S0).** I read it for each host and quote the lines that touch the paths we use.
- **No detail pages.** Indeed `/viewjob` is disallowed in robots.txt; LinkedIn runs with `linkedin_fetch_description=False`; Rekrute reads listing cards only.
- **Honest user agent on Rekrute** (an identified tool name, not a browser string and not an AI-bot name). If Rekrute rejects it, I stop and ask. JobSpy keeps its own headers for Indeed and LinkedIn.
- **Privacy.** Probes keep only allowlisted fields (id, site, title, company, location parts, date, URL). `description` and `emails` are dropped on arrival. Raw responses stay in the scratchpad and are not committed.
- **No LLM, no pipeline code.**

## Draft title families (the spike tests and corrects these)

| Family | Example titles (FR / EN) |
|---|---|
| Core recruiter and TA | recruteur, recruteuse, chargé(e) de recrutement, responsable recrutement, talent acquisition (specialist, partner, manager), recruiter, technical recruiter |
| Sourcing | sourceur, sourcer, talent sourcer |
| Recruitment support | assistant(e) recrutement, coordinateur recrutement, recruitment coordinator, recruitment assistant |
| HR business partner | HRBP, business partner RH, HR business partner |
| HR generalist and admin | généraliste RH, chargé(e) RH, assistant(e) RH, gestionnaire RH, administration du personnel, HR generalist, HR assistant |
| Payroll and benefits | gestionnaire de paie, responsable paie, payroll, rémunération, C&B |
| Training | chargé(e) de formation, responsable formation, L&D |
| HR management | DRH, directeur des ressources humaines, responsable RH, HR manager, head of HR |
| Other HR | employer branding, relations sociales, talent management, people and culture |

## The searches

All Morocco-wide (Indeed: `country_indeed=morocco`, with and without `location="Morocco"`; LinkedIn: `location="Morocco"`; Rekrute: the HR filter, Morocco kept by the title's country). About 27 queries and at most 130 requests, about 20 to 25 minutes.

| # | Source | Search | What it answers |
|---|---|---|---|
| S0 | all | `robots.txt` of the 3 hosts | Allowed paths, any crawl-delay. |
| S1 | Indeed | `ressources humaines`, windows 24 h / 168 h / 720 h (720 h with `results_wanted` 300), and the 24 h window again without `location` | Broad volume and city mix. Whether server-side windows match bucketing by date. Whether a window result exceeds the cap, which makes the relevance sort matter. Whether omitting `location` returns the same Morocco-wide set. |
| S2 | Indeed | Core terms at 720 h: `recruteur`, `recruiter`, `talent acquisition`, `chargé de recrutement` | Core volume. Precision per term (share of rows whose title passes the family rules). |
| S3 | Indeed | Adjacent terms at 168 h: `assistant RH`, `gestionnaire de paie`, `chargé de formation`, `sourcer`, `HR business partner` | Per-family volume and precision. |
| S4 | Indeed | One OR-combined query of all the above at 168 h | Does one query match the union of the single terms? This decides the number of requests per poll. |
| S5 | Indeed | Canary candidates: no keyword, 24 h (20 rows); the core OR query, 168 h | Which canary never comes back empty on a normal day. |
| S6 | LinkedIn | `ressources humaines`, 24 h / 168 h / 720 h, `results_wanted` 50 | Volume, real page size (10 or 25), the pagination skip (I log every outgoing `start` and status), whether Morocco-wide returns other countries. |
| S7 | LinkedIn | Core terms at 168 h: `recruteur`, `recruiter`, `talent acquisition` | Core volume, overlap with S6. |
| S8 | LinkedIn | Adjacent terms at 168 h: `assistant RH`, `HR`, `sourcer` | Per-family volume and precision. |
| S9 | LinkedIn | Canary candidate: no keyword, 24 h | Whether a keyword-free query is stable enough to detect a block. |
| S10 | Rekrute | One listing page, to read the filter UI | HR / recruiting `sectorId` and `positionId`, any country or region filter, the sort options. |
| S11 | Rekrute | HR-filtered listing, walking pages until the `published` date is older than 30 days (cap 30 pages), plus one other `o=` value | Volume at three windows, the Morocco share (other countries are listed too), whether `o=1` sorts by date (then pages 1 and 2 per poll are enough). |
| S12 | Railway | The same probe, deployed to Railway once (you deploy, I give the steps), only if the sandbox results are acceptable | Railway's real egress IP against LinkedIn, Indeed and Rekrute. Also tests whether a cron service can mount a volume. |

Hard caps per source: Indeed 60 requests, LinkedIn 30, Rekrute 40.

## How your questions are answered

1. **Volume.** Unique postings after the title and Morocco filters, per source, at 24 h / 7 d / 30 d (30 d may be "at least N" where a cap is hit), per family, with the Casablanca share. Output includes expected alerts per day and a push-or-digest proposal per family.
2. **Overlap.** On the 30-day union across sources, company key + token similarity + city (the job-radar rule, as a probe). The matched pairs are listed by company and title so you can judge them. Same-source twins (same company and title, different ID) size the repost policy.
3. **City and country reliability.** Per source: share with a Morocco country signal, a clean city, an empty city or region only (Indeed's "6, MA"), or a foreign country. This sets the v1 country rule and the ready-made v2 Casablanca rule.
4. **Rekrute.** The HR filter IDs, the sort order, whether a country or region filter shortens the crawl.
5. **Block behaviour.** Every status code, latency and response size, plus JobSpy's own log lines at `verbose=2` (the only place Indeed's status shows up). The exact shape of an empty or blocked response as the adapter would see it, so the canary logic can be written against facts.
6. **Poll budget.** Requests per poll and polls per day from measured costs, plus a proposed schedule in `Africa/Casablanca` time, and the Railway cost it implies at Railway's list prices.

## Design questions the spike must settle

| Question | Verdict will say |
|---|---|
| Does a 7-day window fit in one or two pages per source, Morocco-wide? | Single wide window per poll (the poll doubles as the canary), or 24 to 48 h windows split by term plus a daily canary. |
| Does one OR query match the union of single terms on Indeed and LinkedIn? | One search per poll or several, which is the main driver of request count. |
| Which canary is stable? | Same role search over 7 days, or a broad keyword-free query once a day. |
| Is Indeed's `hours_old` honoured at hour granularity, and does the "2 requests per search" reading hold? | The window rule and the request budget. |
| Is LinkedIn's pagination skip a problem at Morocco-wide volumes? | Keep JobSpy for LinkedIn, or write a small direct fetch for it. |
| What do block signatures look like per source? | The failure-alert classifier. |
| How precise is title-only matching for each family? | Whether the rules are enough or a cheap second check is needed. |
| How common are reposts and same-source twins? | Whether the 30-day silent-repost policy is worth its complexity. |

## Output

`docs/spike.md`: method and caveats, the volume table, overlap with the matched pairs, country and city reliability, Rekrute IDs and sort, block behaviour, the proposed poll budget and schedule, a verdict per design question, and the decisions I propose to log. Then I stop for your approval; Phase 1 does not start on its own.
