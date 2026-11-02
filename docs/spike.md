# Phase 0 spike: findings

Run on 2026-11-02 (a Monday), about 12:10 to 12:16 UTC, from the cloud sandbox (a datacenter IP), `TZ=Africa/Casablanca`, JobSpy 1.1.82, honest delays. Raw allowlisted results are in `spike/results/sandbox-2026-11-02/` (no descriptions, no emails, no phone numbers: checked by grep). Probe code is in `spike/` and is throwaway.

**The spike is not finished.** Indeed is fully measured. LinkedIn stopped at the first 429 after two good requests, as the stop rule requires. Rekrute has not run: its robots.txt names Claude's agents, so you run that probe (instructions at the end). Everything below says which of these it rests on.

## 1. What ran

| Source | Queries | Requests (cap) | Outcome |
|---|---|---|---|
| Indeed via JobSpy | 16 | 34 (60) | All HTTP 200. No block, no error, stop rule never triggered. |
| LinkedIn via JobSpy | 1 of 10 planned | 3 (30) | Requests 1 and 2 returned 200; request 3 returned **429**. Stopped. 17 rows from that one query. |
| Rekrute | 0 | 0 (40) | Not run by Claude. Probe is ready for you. |
| Railway egress (S12) | 0 | 0 | Not run. Needs you to deploy once. |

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

Not measured. See the end for the probe. The saved job-radar page confirms the card structure and that cards link to filter IDs (`sectorId`, `positionId`), but contains no HR filter and no sort control.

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
- **This is a lower bound.** The IP is a datacenter IP and may already be flagged. job-radar was not rate-limited from a sandbox on 2026-09-30. Railway is the same class of IP, so whether LinkedIn works there is open. S12 decides it.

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

1. **Phase 1 starts with Indeed.** It is the only source proven from this IP. LinkedIn and Rekrute follow once measured.
2. **LinkedIn is conditional on S12.** If Railway is also blocked, options are running only the LinkedIn poll from a home machine, or dropping LinkedIn from v1.
3. **Replace JobSpy for LinkedIn with a small direct fetch** (explicit `start` steps of 10, stop on a short page, no retry on 429, narrow windows). Subject to S12.
4. **Indeed poll = one OR query over 48 h plus a keyword-free canary.** No `location` parameter.
5. **The 30-day seed must be sliced** (for example 7-day slices): a single 30-day Morocco-wide window exceeds the 300-row cap.
6. **The adapter reads JobSpy's logs.** A 429 line marks the poll degraded while keeping the rows.

## 10. What I need from you to finish the spike

**A. Run the Rekrute probe** (I do not fetch `/offres.html`; see decisions.md):

```bash
pip install requests beautifulsoup4
python spike/probe_rekrute.py
```

It writes `spike/results/rekrute.json` (about 25 to 40 requests, 5 s apart, stops at the first 401/403/429). Commit and push that file to this repo, or send it to me.

**B. Run the Indeed and LinkedIn probes on Railway (S12)**, the real egress IP, with the same code. This is a throwaway one-shot service:

1. In Railway, add a new service from this repo (`zakariaamoukhliss/hr-job-alerts`, branch `main`).
2. Set the variable `RAILWAY_DOCKERFILE_PATH` to `spike/Dockerfile`, and deploy.
3. Open the deploy logs. LinkedIn runs first, then Indeed. Each query prints one line such as `[linkedin] S6_24h_ressources_humaines: 17 rows, 3 requests, statuses=['200', '200', '429']`. Copy those lines, and the `SUMMARY` block at the end, and send them to me. No file is needed.
4. Delete the service when done. It idles for an hour and then exits; it does not restart.

LinkedIn tells us whether Railway is usable for it. The Dockerfile build has not been tested here (no Docker in this sandbox), so tell me if the build fails and I will fix it. Then I update this file and stop for your Phase 1 approval.

## 11. Caveats

- Datacenter IP, one Monday around midday UTC, one run. Volumes are a single sample, and three Indeed queries hit their caps.
- `date_posted` buckets understate recency for relisted postings, as shown in section 8.
- Title families are a draft; the sample titles per family are in `spike/results/sandbox-2026-11-02/analysis.md`.
- Everything about LinkedIn volume, overlap and the canary is untested because of the 429.
