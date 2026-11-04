"""The Indeed source: the pure parser on saved real records, and the network path against a fake session.
Nothing here touches the network. The fetch tests drive the REAL pinned JobSpy scraper (so the contract with
python-jobspy==1.1.82 is exercised) over a canned GraphQL response; they are skipped if the `indeed` extra is missing."""
import threading
import time
from datetime import date
from types import SimpleNamespace

import pytest

from hr_job_alerts.pipeline.poll import Services, run_poll, select
from hr_job_alerts.sources.base import FetchPlan, Query, SourceError
from hr_job_alerts.sources.indeed import ALLOWED, REGIONS, IndeedJobSpySource, RecordingSession, _allow, _location
from hr_job_alerts.storage import db
from tests.conftest import FakeNotifier, make_services

CFG = SimpleNamespace(country="morocco", request_delay_seconds=0, run_timeout_seconds=30, fail_on_empty=True)
SWEEP = Query("sweep", None)


# ---------------------------------------------------------------------------------------------------- the pure parser
def test_parse_saved_real_records(indeed_records):
    got = IndeedJobSpySource.parse(indeed_records)
    assert len(got) == len(indeed_records) == len({p.source_job_id for p in got})
    for p in got:
        assert p.source == "indeed" and p.source_job_id.startswith("in-")
        assert p.url == f"https://ma.indeed.com/viewjob?jk={p.source_job_id[3:]}"
        assert set(p.raw) == set(ALLOWED), "the snapshot record is exactly the allowlist"
    assert any(p.company is None for p in got), "employers that are not shown stay None (about 1 in 4 on Indeed)"


def test_the_printed_6_MA_problem_is_gone(indeed_records):
    """Indeed prints a missing city as '6, MA'. We build 'Region, Morocco' from the structured fields instead."""
    locs = {p.location for p in IndeedJobSpySource.parse(indeed_records)}
    assert "Casablanca, Casablanca-Settat, Morocco" in locs
    assert not any(l and (l.startswith("6,") or l.endswith(", MA") or l == "MA") for l in locs)
    assert _location({"city": None, "admin1": "6", "country": "MA"}) == "Casablanca-Settat, Morocco"
    assert _location({"city": "Agadir", "admin1": "9", "country": "MA"}) == "Agadir, Souss-Massa, Morocco"
    assert _location({"city": None, "admin1": None, "country": "MA"}) == "Morocco"
    assert _location({"city": None, "admin1": None, "country": None}) is None
    assert _location({"city": "Remote", "admin1": None, "country": "MA"}) == "Remote, Morocco", "shown as the source says it"


def test_region_numbers_are_the_twelve_iso_regions():
    assert sorted(REGIONS, key=int) == [str(i) for i in range(1, 13)]


def test_every_real_record_passes_the_country_filter_and_the_city_is_never_a_number_or_remote(settings, titles, indeed_records):
    svc = SimpleNamespace(settings=settings, titles=titles)
    postings = IndeedJobSpySource.parse(indeed_records)
    rows, dropped_country, _ = select(postings, svc)
    assert dropped_country == 0
    assert rows and all(r.city is None or (not r.city.isdigit() and r.city.lower() != "remote") for r in rows)
    by_title = {r.title: r for r in rows}
    assert any(r.city == "Casablanca" for r in rows)
    assert any(r.city is None and r.location == "Casablanca-Settat, Morocco" for r in rows), "region only: no city, region kept"


def test_the_hire_ads_in_the_real_sample_are_not_alerted_but_real_hr_roles_are(settings, titles, indeed_records):
    svc = SimpleNamespace(settings=settings, titles=titles)
    rows, _, _ = select(IndeedJobSpySource.parse(indeed_records), svc)
    kept = {r.title for r in rows}
    assert "Chargé de recrutement" in kept and "Assistante RH" in kept and "RESPONSABLE RESSOURCES HUMAINES" in kept
    assert not any(t.lower().startswith(("recrutement", "offre de recrutement")) and "rh" not in t.lower() for t in kept)
    assert not any("téléconseillers" in t.lower() for t in kept)


def test_parse_skips_unusable_records_and_repeats():
    ok = {"id": "in-1", "title": "RH", "job_url": "https://ma.indeed.com/viewjob?jk=1"}
    got = IndeedJobSpySource.parse([ok, ok, {**ok, "id": None}, {**ok, "id": "in-2", "title": "  "}, {**ok, "id": "in-3", "job_url": None}])
    assert [p.source_job_id for p in got] == ["in-1"]


# ---------------------------------------------------------------------------------------------------- privacy
def test_allow_reads_only_the_allowlist_from_a_real_jobspy_post():
    """JobSpy's JobPost carries the description and the e-mails found in it. None of that may get past _allow()."""
    model = pytest.importorskip("jobspy.model")
    post = model.JobPost(
        id="in-abc123", title="Chargé de recrutement", company_name="Acme", job_url="https://ma.indeed.com/viewjob?jk=abc123",
        location=model.Location(city="Casablanca", state="6", country="MA"), date_posted=date(2026, 11, 4),
        description="Contact Jean Dupont, jean.dupont@example.com, +212 600 000 000", emails=["jean.dupont@example.com"],
        company_description="about us", compensation=None)
    rec = _allow(post)
    assert set(rec) == set(ALLOWED)
    assert rec == {"id": "in-abc123", "title": "Chargé de recrutement", "company": "Acme", "city": "Casablanca", "admin1": "6",
                   "country": "MA", "date_posted": "2026-11-04", "job_url": "https://ma.indeed.com/viewjob?jk=abc123"}
    blob = repr(rec)
    assert "jean" not in blob.lower() and "example.com" not in blob and "+212" not in blob and "about us" not in blob


# ---------------------------------------------------------------------------------------------------- a canned JobSpy session
class FakeResponse:
    def __init__(self, payload=None, status=200):
        self.status_code, self._payload, self.ok = status, payload, 200 <= status < 400

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, headers=None, json=None, timeout=None, verify=None):
        self.calls.append({"url": url, "query": json["query"], "timeout": timeout})
        r = self.responses.pop(0) if self.responses else FakeResponse(status=500)
        if isinstance(r, Exception):
            raise r
        return r


def gql_job(key, title, company="Acme", city="Casablanca", admin1="6"):
    """One result in the shape of Indeed's GraphQL answer (the fields JobSpy 1.1.82 reads), with a description that
    carries personal data on purpose."""
    return {"job": {
        "source": {"name": "x"}, "key": key, "title": title, "datePublished": 1762210000000, "dateOnIndeed": 1762210000000,
        "description": {"html": "<p>Contactez Jean Dupont: jean.dupont@example.com ou +212 600 000 000</p>"},
        "location": {"countryName": "Morocco", "countryCode": "MA", "admin1Code": admin1, "city": city, "postalCode": None,
                     "streetAddress": None, "formatted": {"short": city, "long": f"{city}, Morocco"}},
        "compensation": {"estimated": None, "baseSalary": None, "currencyCode": "MAD"}, "attributes": [],
        "employer": {"relativeCompanyPageUrl": "/cmp/acme", "name": company, "dossier": None}, "recruit": None}}


def page(*jobs, cursor=None):
    return FakeResponse({"data": {"jobSearch": {"pageInfo": {"nextCursor": cursor}, "results": list(jobs)}}})


@pytest.fixture
def jobspy():
    pytest.importorskip("jobspy")


def source_with(*sessions, cfg=CFG):
    """A source whose every query gets the next canned session; the real JobSpy Indeed scraper does the rest."""
    from jobspy.indeed import Indeed
    queue = list(sessions)

    def factory():
        scraper = Indeed()
        scraper.session = queue.pop(0)
        return scraper
    return IndeedJobSpySource(cfg, scraper_factory=factory, sleep=lambda s: None)


def test_one_poll_is_one_request_when_everything_fits_on_one_page(jobspy):
    s = FakeSession(page(gql_job("aaa", "Chargé de recrutement"), gql_job("bbb", "Assistante RH", company=None, city=None)))
    src = source_with(s)
    got = src.fetch(FetchPlan([SWEEP], 7200, 3))
    assert len(s.calls) == 1, "JobSpy would repeat page 1 after the last page; the session answers that locally"
    assert [p.source_job_id for p in got] == ["in-aaa", "in-bbb"]
    assert got[0].location == "Casablanca, Casablanca-Settat, Morocco" and got[1].company is None and got[1].location == "Casablanca-Settat, Morocco"
    assert src.last_runs[0]["requests"] == 1 and src.last_runs[0]["http"] == [200] and src.last_runs[0]["cost_usd"] == 0


def test_the_request_asks_for_the_window_in_whole_hours_and_pages_in_hundreds(jobspy):
    for window_s, hours in ((1800, 1), (3600, 1), (7200, 2), (7201, 3), (172800, 48)):
        s = FakeSession(page())
        source_with(s, cfg=SimpleNamespace(**{**vars(CFG), "fail_on_empty": False})).fetch(FetchPlan([SWEEP], window_s, 3))
        assert f'start: "{hours}h"' in s.calls[0]["query"], (window_s, hours)
    assert "limit: 100" in s.calls[0]["query"] and s.calls[0]["timeout"] == 10
    assert "what:" not in s.calls[0]["query"], "a keyword-free sweep sends no search term"
    s = FakeSession(page())
    source_with(s, cfg=SimpleNamespace(**{**vars(CFG), "fail_on_empty": False})).fetch(FetchPlan([Query("k", '"recruteur" OR "recruiter"')], 7200, 3))
    assert 'what: "\\"recruteur\\" OR \\"recruiter\\""' in s.calls[0]["query"]
    assert "location:" not in s.calls[0]["query"], "no location is ever sent: the MA header scopes the search to Morocco"


def test_paging_follows_the_cursor_and_stops_at_the_last_page(jobspy):
    first = [gql_job(f"{i:03x}", "Assistante RH") for i in range(100)]
    s = FakeSession(page(*first, cursor="NEXT"), page(gql_job("fff", "Chargé de recrutement")))
    got = source_with(s).fetch(FetchPlan([SWEEP], 3600, 3))
    assert len(got) == 101 and len(s.calls) == 2 and 'cursor: "NEXT"' in s.calls[1]["query"]


def test_the_page_ceiling_bounds_a_huge_window(jobspy):
    pages = [page(*[gql_job(f"{p}{i:03x}", "RH") for i in range(100)], cursor=f"C{p}") for p in range(5)]
    s = FakeSession(*pages)
    got = source_with(s).fetch(FetchPlan([SWEEP], 3600, 2))   # ceiling: 2 pages = 200 rows
    assert len(got) == 200 and len(s.calls) == 2


def test_hitting_the_page_ceiling_is_flagged_and_an_ordinary_answer_is_not(jobspy, caplog):
    full = [gql_job(f"{i:03x}", "RH") for i in range(100)]
    src = source_with(FakeSession(page(*full, cursor="MORE")))
    with caplog.at_level("WARNING"):
        src.fetch(FetchPlan([SWEEP], 3600, 1))
    assert src.last_runs[0]["capped"] is True and "page ceiling reached" in caplog.text
    src = source_with(FakeSession(page(gql_job("aaa", "RH"))))
    src.fetch(FetchPlan([SWEEP], 3600, 1))
    assert "capped" not in src.last_runs[0]


def test_nothing_personal_survives_the_fetch(jobspy):
    src = source_with(FakeSession(page(gql_job("aaa", "Chargé de recrutement"))))
    got = src.fetch(FetchPlan([SWEEP], 7200, 1))
    blob = repr(src.last_raw) + repr(got)
    assert "Dupont" not in blob and "jean.dupont" not in blob and "+212" not in blob and "description" not in blob.lower()
    assert all(set(r) == set(ALLOWED) for r in src.last_raw)


# ---------------------------------------------------------------------------------------------------- failures are loud
def test_a_block_is_reported_with_its_status_and_stops_the_run(jobspy):
    blocked = FakeSession(FakeResponse({"errors": ["x"]}, status=429))
    never = FakeSession(page(gql_job("zzz", "RH")))
    src = source_with(page_session(gql_job("aaa", "Assistante RH")), blocked, never)
    with pytest.raises(SourceError) as e:
        src.fetch(FetchPlan([Query("a", "RH"), Query("b", "HR"), Query("c", "paie")], 7200, 1))
    assert "HTTP 429" in str(e.value) and "not run because Indeed was stopped: c" in str(e.value)
    assert [p.source_job_id for p in e.value.partial] == ["in-aaa"], "rows from the query that worked are kept"
    assert never.calls == [] and src.last_runs[1]["blocked"] is True


def page_session(*jobs):
    return FakeSession(page(*jobs))


def test_a_server_error_fails_that_query_but_the_next_one_still_runs(jobspy):
    src = source_with(FakeSession(FakeResponse(status=503)), page_session(gql_job("aaa", "Assistante RH")))
    with pytest.raises(SourceError) as e:
        src.fetch(FetchPlan([Query("a", "RH"), Query("b", "HR")], 7200, 1))
    assert "HTTP 503" in str(e.value) and [p.source_job_id for p in e.value.partial] == ["in-aaa"]
    assert src.last_runs[0]["blocked"] is False


def test_a_changed_api_answer_is_a_failed_query_not_a_crash(jobspy):
    for bad in (FakeResponse({"errors": [{"message": "x"}], "data": None}), FakeResponse(None), FakeResponse({"data": {}}),
                ConnectionError("reset")):
        src = source_with(FakeSession(bad))
        with pytest.raises(SourceError) as e:
            src.fetch(FetchPlan([SWEEP], 7200, 1))
        assert "Indeed" in str(e.value)


def test_an_empty_keyword_free_answer_is_a_failure_but_an_empty_keyword_answer_is_not(jobspy):
    with pytest.raises(SourceError) as e:
        source_with(FakeSession(page())).fetch(FetchPlan([SWEEP], 7200, 1))
    assert "no postings at all for a 2 h window" in str(e.value)
    assert source_with(FakeSession(page())).fetch(FetchPlan([Query("k", "recruteur")], 7200, 1)) == [], "quiet is normal with keywords"
    off = SimpleNamespace(**{**vars(CFG), "fail_on_empty": False})
    assert source_with(FakeSession(page()), cfg=off).fetch(FetchPlan([SWEEP], 7200, 1)) == []


def test_a_hung_call_cannot_hold_up_the_run(jobspy):
    release = threading.Event()

    class Hung:
        session = FakeSession()

        def scrape(self, inp):
            release.wait(10)

    src = IndeedJobSpySource(SimpleNamespace(**{**vars(CFG), "run_timeout_seconds": 0.3}), scraper_factory=Hung, sleep=lambda s: None)
    t0 = time.monotonic()
    with pytest.raises(SourceError) as e:
        src.fetch(FetchPlan([SWEEP], 7200, 1))
    release.set()
    assert time.monotonic() - t0 < 3 and "timed out" in str(e.value)


def test_a_missing_jobspy_install_says_how_to_fix_it(monkeypatch):
    import builtins
    real = builtins.__import__

    def no_jobspy(name, *a, **k):
        if name.startswith("jobspy"):
            raise ImportError("no module")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_jobspy)
    with pytest.raises(SourceError) as e:
        IndeedJobSpySource(CFG, sleep=lambda s: None).fetch(FetchPlan([SWEEP], 3600, 1))
    assert "pip install '.[indeed]'" in str(e.value)


# ---------------------------------------------------------------------------------------------------- the recording session
class Inner:
    def __init__(self, *responses):
        self.responses, self.calls, self.cookies = list(responses), 0, "jar"

    def post(self, *a, **k):
        self.calls += 1
        return self.responses.pop(0)


def test_recording_session_answers_the_repeat_request_locally_only_after_a_last_page():
    inner = Inner(page(cursor="X"), page(), page(cursor="Y"))
    rec = RecordingSession(inner)
    assert rec.post().ok and rec.post().ok and inner.calls == 2     # page 1 has a next cursor, page 2 is the last: both real
    local = rec.post()                                              # the repeat of page 1 that JobSpy would send: answered locally
    assert local.json()["data"]["jobSearch"]["results"] == [] and inner.calls == 2
    assert rec.post() and inner.calls == 3, "the local answer is used once; the next request is real again"
    assert rec.statuses == [200, 200, 200] and rec.cookies == "jar", "only real requests are recorded; other attributes pass through"


def test_recording_session_never_shortcuts_on_anything_unexpected():
    for odd in (FakeResponse(None), FakeResponse({"data": None}), FakeResponse({"data": {"jobSearch": {}}}), FakeResponse(status=429)):
        inner = Inner(odd, page())
        rec = RecordingSession(inner)
        rec.post()
        rec.post()
        assert inner.calls == 2, "unexpected answers leave JobSpy's own behaviour alone"


# ---------------------------------------------------------------------------------------------------- through the pipeline
def test_a_poll_through_the_pipeline_stores_and_alerts_an_indeed_posting_once(settings, con, jobspy):
    n = FakeNotifier()
    src = source_with(FakeSession(page(gql_job("aaa", "Chargé de recrutement"), gql_job("bbb", "Mécanicien"))),
                      FakeSession(page(gql_job("aaa", "Chargé de recrutement"))))
    svc = Services(settings=settings, con=con, source=src, titles=__import__("hr_job_alerts.titles", fromlist=["TitleRules"]).TitleRules.from_settings(settings.search),
                   notifier=n, clock=lambda: __import__("tests.conftest", fromlist=["MON_NOON"]).MON_NOON, sleep=lambda s: None)
    r1 = run_poll(svc, "fast", 7200, 3)
    r2 = run_poll(svc, "fast", 7200, 3)
    assert (r1.status, r1.items, r1.matched, r1.new) == ("ok", 2, 1, 1) and r2.new == 0
    assert len(n.sent) == 1 and n.sent[0].startswith("🆕 <b>Indeed</b> · Recruiter / TA") and "jk=" in n.sent[0] and "Casablanca" in n.sent[0]
    row = con.execute("SELECT * FROM postings").fetchone()
    assert row["source"] == "indeed" and row["city"] == "Casablanca" and row["notify_state"] == "sent"
    assert db.last_run(con, "indeed")["cost_usd"] == 0
