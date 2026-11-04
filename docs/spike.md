# Phase 0 spike: findings

Run on 2026-11-02 (a Monday), about 12:10 to 12:16 UTC, from the cloud sandbox (a datacenter IP), `TZ=Africa/Casablanca`, JobSpy 1.1.82, honest delays. Raw allowlisted results are in `spike/results/sandbox-2026-11-02/` (no descriptions, no emails, no phone numbers: checked by grep). Probe code is in `spike/` and is throwaway.

**The spike is not finished.** Indeed is measured, from the sandbox and (partly) from Railway. LinkedIn is refused from both: a 429 on the third request from the sandbox, and a 429 on the **first** request from Railway. Rekrute has not run: its robots.txt names Claude's agents, and you have no machine, so it runs as a Railway service you control (section 10). Everything below says which of these it rests on.

## 1. What ran

| Source | Queries | Requests (cap) | Outcome |
|---|---|---|---|
| Indeed via JobSpy | 16 | 34 (60) | All HTTP 200. No block, no error, stop rule never triggered. |
| LinkedIn via JobSpy | 1 of 10 planned | 3 (30) | Requests 1 and 2 returned 200; request 3 returned **429**. Stopped. 17 rows from that one query. |
| LinkedIn from Railway (S12) | 1 of 10 planned | 1 (30) | The **first** request returned 429. 0 rows. Stopped. |
| Indeed from Railway (S12) | 4 of 16 seen | 10 seen (60) | HTTP 200 on every request in the pasted log, which ends after the 300-row `S1_720h` query. The rest of that log has not reached me. |
| LinkedIn via a hosted scraper (S13, Apify) | 14 runs | 101 jobs, $0.10 | **Works.** No block on any run, every run SUCCEEDED, 9 to 70 s each. See section 12. |
| Rekrute from Railway (your service) | 1 | 1 (40) | **HTTP 403** on the first request (14-byte body), with the honest user agent. Stop rule fired. 0 cards. |

## 2. Volume (Morocco-wide, HR titles)

"HR title" means the title passes the draft family rules in `spike/common.py`. "Server-side window" means the `hours_old` filter the poller will actually use.

**Indeed, server-side windows for `ressources humaines`:**

| Window | Rows | HR title |
|---|---|---|
| 24 h | 5 | 5 |
| 7 days | 74 | 49 |
| 30 days | at least 300 (capped, 3 pages) | at least 230 |

**Indeed, unique HR-title postings over all 16 queries, by `date_posted`** (30-day figures are lower bounds: three queries hit their result cap):

| Family | 30 d | 7 d | about per day |
|---|---|---|---|
| core recruiter / TA | 51 | 15 | 2.1 |
| HR generalist / admin | 116 | 23 | 3.3 |
| payroll / benefits | 36 | 13 | 1.9 |
| HR management (DRH, HR manager) | 35 | 7 | 1.0 |
| other HR | 49 | 13 | 1.9 |
| training | 6 | 3 | 0.4 |
| recruitment support, sourcing, HRBP | 2 | 0 | under 0.1 |
| **all** | **295** | **74** | **about 10** |

**LinkedIn:** one window only (24 h, `ressources humaines`): 17 rows, 8 of them HR-title. That is already more than Indeed's 5 for the same window, so LinkedIn is likely a bigger source for fresh postings, but one window on one Monday is not a volume estimate.

**Rekrute:** not measured.

**Expected alerts, honestly:** Indeed alone is about 10 new HR postings a day across all families, about 2 of them core recruiter roles. LinkedIn adds a similar or larger number, so before cross-source dedupe expect roughly 15 to 25 a day for the broad scope and 2 to 5 for core recruiter titles. This is one Monday snapshot with capped queries. Indeed's real 30-day total is above what I could count.

**Proposal for your decision (provisional):** push core recruiter, recruitment support, sourcing, HRBP and HR management individually (about 3 to 5 a day), and send generalist/admin, payroll, training and other HR as a digest (about 8 to 12 a day). Revisit once LinkedIn and Rekrute volumes exist.

## 3. Overlap between sources

**Not measurable yet.** The Indeed x LinkedIn comparison found 0 matched pairs, but LinkedIn contributed only 8 HR rows, and Rekrute is missing. What the data does show:

- **Anonymous employers are common on Indeed:** 92 of 295 HR rows (31%) have no company at all (156 of all 691 rows, 23%). By your rule these are never merged, so the same job on LinkedIn and Indeed will often alert twice when Indeed hides the company. This is the main dedupe limitation.
- **Same-source twins** (same company and title, different ID, company known): 6 groups, 6 extra IDs out of 295 (about 2%). Reposts are rare among named employers; they cannot be measured for the anonymous 31%.

## 4. Country and city reliability

**Indeed**
- 691 of 691 rows carry a Morocco country signal. No foreign rows. The `indeed-co: MA` country header already scopes the search.
- `location="Morocco"` (default 50-mile radius) returned the same 5 rows as no location at all. **No location parameter is needed; `distance` is irrelevant for the Morocco-wide v1.**
- Empty city ("6, MA"): 19 of 691 (3%). 6 of those 19 mention Casablanca in the description (transient flag, not stored).
- Casablanca is 308 of the 672 rows with a city (46%). **A v2 rescope to Casablanca would cut Indeed volume roughly in half.** Other cities: Rabat 82, Marrakech 60, Tanger 45, Agadir 31.

**LinkedIn (17 rows, so only indicative)**
- 11 rows have a Morocco signal, **6 have an empty location**, none are foreign. Empty-location rows cannot be confirmed as Morocco from the row; the query scope ("Morocco") is the only evidence.
- The location field mixes city, region and district labels: "Casablanca, Casablanca-Settat, Morocco", "Casablanca-Settat, Morocco" (a region, which JobSpy labels as the city), "Prefecture of Casablanca", "arrondissement de Fès-Médina". A city rule for v2 needs a region list and aliases.
- `date_posted` is `None` on all 17 rows (JobSpy does not read the date on fresh postings), so LinkedIn rows have no date at all in a 24 h window. This is why "new" must come from our own `first_seen`.

**Proposed v1 country rule:** keep rows with a Morocco token; drop rows with another country token; keep rows with no location because the query is Morocco-scoped (log the share, 35% of this LinkedIn sample).

## 5. Rekrute

**Not measured: Rekrute refused the probe.** From your Railway service, the first request to `/offres.html` returned HTTP 403 with a 14-byte body, using the honest user agent (`hr-job-alerts-spike/0.1`). The stop rule held and nothing else was sent. job-radar's recon on 2026-09-30 got HTTP 200 from a sandbox with a browser user agent, so the refusal is either the datacenter IP, the non-browser user agent, or both; I cannot tell which from one request. I did not retry with a browser user agent: that would be a way around the refusal on a site whose robots.txt names Claude's agents, and the decision is yours (see section 13). The HR filter IDs, the sort order and the volume remain unknown.

## 6. Block behaviour

**Indeed:** 34 requests, 34 HTTP 200. No block signature observed, so I cannot describe one. A search with no matches returns HTTP 200 with 0 results and JobSpy logs "found no jobs on page: 1" at INFO. A real block would be a non-200 status plus an INFO line "responded with status code", visible only at `verbose=2`.

**LinkedIn:** blocked after two good requests, about 12 seconds into the run, from a datacenter IP.

| Request | `start` | Cards | Status |
|---|---|---|---|
| 1 | 0 | 10 | 200 |
| 2 | 10 | 7 | 200 |
| 3 | 27 | none | **429** |

- The 429 body is a 24.6 KB HTML interstitial (a `meta refresh` plus obfuscated JavaScript). There is no `Retry-After` header.
- JobSpy logs `ERROR 429 Response - Blocked by LinkedIn for too many requests` and **returns the 17 rows it already had, with no exception.** The adapter must read that log line, treat the poll as degraded, and still ingest the rows.
- JobSpy's own LinkedIn session retries 429 and 5xx up to 3 times with backoff inside urllib3. The probe disabled that to follow the stop rule. In production it would stall a cron run for minutes after a block unless it is turned off.
- **It is not only this sandbox.** From Railway (S12) the **first** request returned 429 with no rows, so LinkedIn's guest endpoint refused both datacenter IPs I could reach. job-radar was not rate-limited from a sandbox on 2026-09-30, so either LinkedIn has tightened since or these IP ranges are flagged. Railway Pro offers a static outbound IP, but it is shared with other customers, so I do not expect it to help and I have not tried it.
- **Indeed from Railway:** the same results as the sandbox on the queries I could see (5 rows for 24 h, 74 for 7 days, 300 for the capped 30-day query), all HTTP 200. Railway is usable for Indeed.

## 7. Poll budget and schedule (estimates, to be confirmed by S12 and Rekrute)

**What the requests actually cost:**
- **Indeed:** about 2 requests per search. When a result set is smaller than `results_wanted`, JobSpy re-requests the first page, gets only duplicates, and stops. Result sets slightly over one page can take 5 (the `recruteur` query: 100, 10, 100, 12, 100). Pages are 100 rows. A keyword-free 24 h query returns a full page in 1 request.
- **LinkedIn:** pages are **10 rows, not 25.** JobSpy always makes one extra trailing request because it only stops on an empty page, and that extra request is the one that hit the 429. A 17-row window costs 3 requests. JobSpy's pagination also adds the cumulative row count to `start`: the third request used `start=27` instead of 17, so results at offsets 17 to 26 were skipped. This is confirmed live, not just read from the source.
- **Rekrute:** unmeasured. The old project assumed 2 pages per poll if `o=1` sorts by date.

**Proposed poll (Indeed):** one OR query over a 48 h window (about 2 to 3 requests) plus one keyword-free 24 h canary request. Roughly 4 requests a poll.
**Proposed poll (LinkedIn), if it survives S12:** narrow 24 h windows only, no more than about 4 requests per poll, and a small direct fetch instead of JobSpy so there is no trailing request and no skipped offsets.
**Total:** at 6 polls a day, about 25 to 60 requests a day across three sources. At Railway's list prices the compute cost stays well under a dollar a month.

**Proposed schedule (Africa/Casablanca):** weekdays 08:30, 10:30, 12:30, 14:30, 16:30, 18:30; Saturday 10:30 and 15:30; Sunday none. At least 5 polls a day on weekdays, as you asked. This is a guess: Indeed gave only 5 rows for the Sunday-to-Monday 24 h window, and the real arrival times only become known once the tool records `first_seen`.

## 8. Verdicts on the design questions

| Question | Verdict |
|---|---|
| Does a 7-day window fit in one or two pages? | **Indeed: yes** (the all-terms OR query returned 105 rows in 3 requests; 24 h windows are 5 to 20 rows). **LinkedIn: no** through JobSpy: 10-row pages, the skip, and the 429. Use 24 h windows there. |
| One OR query versus the union of single terms? | **Indeed:** the 10-term OR query found 50 of the 62 HR postings the single terms found in 7 days (81% recall) in 3 requests instead of 10. Five postings appeared only in the OR query. Good enough for the poll; the daily canary and a periodic wide sweep cover the rest. **LinkedIn:** untested. |
| Which canary is stable? | **Indeed: the keyword-free 24 h query**, which returned a full 100-row page every time in 1 request. The core-terms 7-day OR query also works (41 rows) but only 9 are HR. LinkedIn: untested. |
| Is `hours_old` honoured, and is `date_posted` usable? | **The filter works on Indeed's own listing date, not on `date_posted`.** The 30-day window returned rows up to 53 days old by `date_posted`, the 7-day window rows up to 11 days old. The 24 h window returned rows 0 to 1 day old. So windows are real, `date_posted` is not, and `first_seen` is the only "new". |
| The "2 requests per search" reading | **Confirmed on Indeed.** |
| LinkedIn pagination skip | **Confirmed live** (`start` 0, 10, 27). Also the page size is 10. |
| Block signatures | **Indeed: none observed. LinkedIn: 429 with an HTML interstitial and a partial result with no exception.** |
| How precise is title-only matching? | See below. |
| Repost / twin rate | About 2% for named employers; unknown for the 31% anonymous. |

**Title precision.** The title rules held up but the spike changed them twice. They wrongly matched public-sector competition notices ("Concours de Recrutement d'un Administrateur…"), which are not HR jobs, and missed the typo "Responsable ressources humaine" and "People Strategy" titles. Both are fixed in `spike/common.py` and must carry into the config. Precision of the search terms themselves is poor, because Indeed also matches descriptions: the HR-title share of returned rows was `recruteur` 12%, `chargé de formation` 12%, `chargé de recrutement` 44%, `talent acquisition` 45%, `assistant RH` 80%, `ressources humaines` (7 days) 66%. So the title filter is mandatory, and fetching many single terms wastes requests: the OR query (52%) does better. In the broad 7-day sample the remaining titles that failed the rules were clearly not HR, apart from a few borderline ones ("Formateur(trice) Junior").

## 9. Decisions proposed for the log (not yet logged as decided)

1. **Phase 1 starts with Indeed.** It is the only source proven from a datacenter IP, Railway included.
2. **LinkedIn is required (your decision), so solving its IP problem is the gate for Phase 1.** See section 12.
3. **For any direct LinkedIn fetch** (plan B in section 12), replace JobSpy's LinkedIn path with a small direct fetch (explicit `start` steps of 10, stop on a short page, no retry on 429, 24 h windows).
4. **Indeed poll = one OR query over 48 h plus a keyword-free canary.** No `location` parameter.
5. **The 30-day seed must be sliced** (for example 7-day slices): a single 30-day Morocco-wide window exceeds the 300-row cap.
6. **The adapter reads JobSpy's logs.** A 429 line marks the poll degraded while keeping the rows.

## 10. Rekrute probe on Railway (closed)

Run on 2026-11-02 by your Railway service: one request, HTTP 403, stopped. Nothing else is needed from that service; **delete it** so it does not sit there serving an empty result.

## 12. LinkedIn: the path to a working source

You said LinkedIn is the source that matters: its own push alerts reach you hours late, and the tool exists to see a posting within minutes. The block is the problem to solve first.

**Why it is blocked.** The 429 on Railway's first request and on the sandbox's third request is consistent with what scraper vendors report: LinkedIn refuses cloud/datacenter IP ranges, so slowing our requests down would not help. (Vendor claims, not independently tested.)

| Option | Delay after a posting appears | Cost | Main risk | View |
|---|---|---|---|---|
| **A. Hosted scraper called from Railway** (Apify `practicaltools/linkedin-jobs`, which uses residential proxies on its side) | polling interval (5 to 10 min) + run time (9 to 70 s measured) + LinkedIn's own lag (unmeasured) | about $2 to $4 a month (estimate from measured prices) | the actor is small (44 monthly users) and can break; same terms exposure as any scraping, which you accepted | **Works in test (S13). Recommended.** |
| **B. Your own device on a home connection** (old Android phone with Termux, Raspberry Pi, mini PC), polling LinkedIn directly | polling interval (5 to 10 min is possible) + indexing lag | $0 to about $50 once | needs a device and a reliable home connection and power | Best long-term fallback. You said you have no machine. |
| C. Our own scraper through a rented residential proxy | as A | a proxy subscription plus our maintenance | same as A with more work for us | Not recommended: A without the convenience. |
| D. A logged-in LinkedIn session from Railway | as A | none | can get your own account restricted, and still comes from a flagged IP | Rejected. |
| E. LinkedIn's own alerts | hours, in your experience (LinkedIn's help page lists daily or weekly) | none | too slow | Keep on as a safety net. |
| F. Hourly-refreshed job feeds | an hour or more | varies | too slow for the goal | Rejected. |

**S13 results (run 2026-11-02, from the sandbox, with your Apify token; 14 runs, 101 jobs, $0.101 of the $5 free credit).**

- **It works where JobSpy was refused.** Every run succeeded and none was blocked. The residential proxy worked on the Free plan and was not billed to us (0 GB). A run takes about 9 to 20 s, once 70 s.
- **It reads the same data.** Its first 24 h run returned the same 17 LinkedIn jobs that my blocked JobSpy query had seen 40 minutes earlier (the job IDs match).
- **Fields returned:** `jobId`, `title`, `company`, `location`, `datePosted`, `url`, `discoveredAt`, `labels`. No description (we do not ask for it), no recruiter name, no email. `datePosted` is filled in even for fresh postings, where JobSpy gave `None`.
- **Newest first:** `sortBy: "DD"` works, so one page (10 jobs) is enough for a short window.
- **Custom windows work.** The actor's own menu stops at "past hour", but its `linkedinParams` override took `f_TPR=r172800` (48 h) and returned five older jobs, including a core recruiter role (**"Talent Acquisition Advisor", Expleo Group, posted 31 October**). So a 10 to 15 minute window (`r600`, `r900`) is available. A 15-minute window returned 0 jobs at the time of the test, which is plausible but not proof that the override is exact; Phase 1 checks it against the hour window.
- **Volume on LinkedIn, Morocco, last 24 h (Monday):** 24 unique jobs across five search terms, 9 with an HR title. None of the 24 was a clear core recruiter role: the one core-looking title, "Recrutement setters professionnels", is a sales hiring ad (a false positive). The 48 h run did show one real core role, "Talent Acquisition Advisor" at Expleo Group, posted 31 October. Past hour at about 13:00 Casablanca time (UTC+0): 4 unique jobs across four terms. So core recruiter postings look rare on LinkedIn in Morocco (roughly one every few days in this sample), and most alerts will be adjacent HR roles. One day is a small sample.
- **Overlap with Indeed:** 0 of the 9 HR-title LinkedIn jobs were found on Indeed (company + title + city rule). LinkedIn is mostly different jobs from Indeed, which supports your view that you need it.
- **One OR query is not enough here:** it found 7 of the 9 HR jobs the single terms found (it missed one real HR role). Use a few focused queries per poll.
- **Cost, measured:** $0.001 per job returned, nothing else (no per-run fee, no proxy charge). 101 jobs = $0.101.

**Cost and delay at different polling speeds (estimates).** The expensive part is paying for the same job again at every poll. With the override, the window can be about twice the poll interval, so each job is charged roughly twice, or about three times counting jobs that match more than one query. At about 25 matching jobs a day that is roughly 50 to 80 charged jobs a day, **about $2 to $4 a month at any cadence from 5 to 15 minutes**. Without the override (one-hour window) the same jobs are charged 6 to 12 times at 10 to 5 minute polling, which would be $8 to $17 a month, so the override is worth using. The delay between a job appearing on LinkedIn and your alert is the poll interval (5 to 10 minutes), plus the actor's run time (typically 10 to 20 s), plus LinkedIn's own lag before a new posting appears in search. I could not measure that last part; Phase 1 will, by comparing our `first_seen` with LinkedIn's own "posted N minutes ago" text.

**Risks of this path, and how the design answers them**

| Risk | Answer |
|---|---|
| The actor is small (482 users, 44 in the last 30 days; 98.4% of 4,882 recent runs succeeded) and one maintainer can stop updating it or change its price. | Alert on a failed or empty-canary run; keep a second actor with the same input shape in config as a fallback; plan B (own device) stays on the list. |
| The Free plan hard-stops at $5 a month. LinkedIn would go silent. | A run that fails to start is a loud failure alert, and the usage API is checked so we warn at 80%. Expected spend is well under $5. If it ever grows, the Starter plan is $19. |
| It is still scraping LinkedIn, through residential proxies, against LinkedIn's robots.txt and terms. | Recorded as your decision. The vendor carries the proxy and the maintenance; the exposure is the same as any scraping of LinkedIn. |
| Running a billed API from a poller can run away. | Every call carries a per-run charge cap (`maxTotalChargeUsd`), tested here at $0.10. |

**An honest limit.** Whichever path works, the delay is the polling interval plus LinkedIn's own lag plus the run time. That is minutes, not seconds. It is still far ahead of hours.

## 11. Caveats

- Datacenter IP, one Monday around midday UTC, one run. Volumes are a single sample, and three Indeed queries hit their caps.
- `date_posted` buckets understate recency for relisted postings, as shown in section 8.
- Title families are a draft; the sample titles per family are in `spike/results/sandbox-2026-11-02/analysis.md`.
- Everything about LinkedIn volume, overlap and the canary is untested because of the 429.

## 13. Conclusions and what Phase 1 would build

**Sources.** LinkedIn works through the hosted actor (S13). Indeed works from the sandbox and Railway. Rekrute was refused from Railway on the first request, so it moves to Phase 2 behind a separate decision.

**Your answers** (2026-11-02): Apify approved; poll LinkedIn as often as possible while staying under $10 a month in total; whatever gives more results faster.

**What "as often as possible" really costs.** The actor bills only for jobs it returns ($0.001 each) and nothing for a run that returns nothing, so cost depends on how long the window is compared with the polling interval, not on how often we poll. A job is returned at every poll while it is inside the window. Estimated monthly Apify cost, assuming about 30 matching jobs a day (24 seen in one sample, rounded up), 1.3 for jobs matching more than one query, 26 polling days:

| Window \ poll every | 5 min | 10 min | 15 min | 30 min |
|---|---|---|---|---|
| 15 min | $3.04 | $1.52 | $1.01 | $1.01 |
| 30 min | $6.08 | $3.04 | $2.03 | $1.01 |
| 60 min | $12.17 | $6.08 | $4.06 | $2.03 |

**The limit that matters is LinkedIn's own delay, which I could not measure.** A job posted at time T shows up in search at T plus some delay. If the window is shorter than that delay plus the polling interval, the job is filtered out before we ever see it. I do not know the delay yet, so a short window is a gamble that Phase 1 removes by measuring.

**Your budget.** Your Railway Pro plan already includes $20 of usage, so the poller adds about nothing there. Apify's Free plan stops hard at $5 a month and the next plan is $19, which is above your $10. So the practical limit is **about $4.50 a month of Apify spend**, not $10.

**Proposed Phase 1 defaults (all in config):**
1. **Fast poll** every 10 minutes during active hours (07:00 to 22:00 Casablanca time, Monday to Saturday, configurable): 3 focused queries, newest first, one page, window 30 minutes. Estimated about $3 a month.
2. **Audit sweep** every 6 hours with an 8-hour window. Anything it finds that the fast poll missed is a "late catch": it is alerted, logged with how late it was, and tells us the window is too short. Estimated about $1.4 a month.
3. **Measure the delay:** for each new job, record the age LinkedIn shows for it (from the actor's raw data) the first time we see it. After a few days this gives the real delay, and the window and interval can then be tightened, down to 5 minutes, at the same cost.
4. **Spend guard:** read Apify's month-to-date usage on each cycle. Above $4.00, slow the fast poll to every 30 minutes. At $4.50, stop LinkedIn polling and send an alert. A per-run charge cap stays on every call.
5. **Pushes:** every HR-title posting is pushed individually, with its family label, LinkedIn first. No digest. Roughly 15 to 20 pushes a day before duplicates are removed (LinkedIn about 9, Indeed about 10). Telegram's mute is the control if it is too much.

**Phase 1 scope (proposal):** package skeleton and `config/*.yaml`; SQLite with idempotent ingest and silent `--seed`; the LinkedIn source (`fetch()` and a pure `parse()`, tested on the saved S13 data); the title rules and families from the spike; the Telegram notifier; a lock; the `status` command; and a first deployment on Railway (a 5-minute cron that lets the app decide, with the SQLite volume), because the tool is useless until it runs there. Indeed follows in the same phase or right after, as you prefer. Rekrute is Phase 2.
