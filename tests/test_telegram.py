import requests
import pytest

from hr_job_alerts.notify.telegram import MAX_CHARS, NotifyError, TelegramNotifier, format_batch, format_posting

TOKEN = "123456789:AAH_secret_token_value"
ROW = {"source": "linkedin", "family": "core_recruiter", "title": "Chargé <b>& co</b>", "company": "Acme & Fils",
       "location": "Casablanca, Morocco", "url": "https://ma.linkedin.com/jobs/view/1"}


class Resp:
    def __init__(self, status, data=None):
        self.status_code, self._d = status, data or {}

    def json(self):
        return self._d


class Session:
    def __init__(self, *responses):
        self.responses, self.posts = list(responses), []

    def post(self, url, json=None, timeout=None):
        self.posts.append((url, json))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_message_escapes_html_and_shows_family_company_location_and_link():
    m = format_posting(ROW, "Recruiter / TA")
    assert "&lt;b&gt;&amp; co&lt;/b&gt;" in m and "Acme &amp; Fils" in m and "Recruiter / TA" in m and ROW["url"] in m
    assert m.startswith("🆕 <b>LinkedIn</b>")


def test_missing_company_is_stated_plainly():
    assert "(company not shown)" in format_posting({**ROW, "company": None}, "x")


def test_send_posts_html_with_preview_disabled():
    s = Session(Resp(200))
    TelegramNotifier(TOKEN, "42", session=s, sleep=lambda x: None).send("hi")
    url, body = s.posts[0]
    assert url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert body == {"chat_id": "42", "text": "hi", "parse_mode": "HTML", "disable_web_page_preview": True}


def test_rate_limit_is_waited_out_then_retried():
    slept = []
    s = Session(Resp(429, {"parameters": {"retry_after": 3}}), Resp(200))
    TelegramNotifier(TOKEN, "42", session=s, sleep=slept.append).send("hi")
    assert slept == [3.0] and len(s.posts) == 2


def test_network_error_never_leaks_the_token():
    err = requests.ConnectionError(f"HTTPSConnectionPool: Max retries exceeded with url: /bot{TOKEN}/sendMessage")
    s = Session(err, err, err)
    with pytest.raises(NotifyError) as e:
        TelegramNotifier(TOKEN, "42", session=s, sleep=lambda x: None).send("hi")
    assert TOKEN not in str(e.value) and "ConnectionError" in str(e.value) and e.value.__cause__ is None


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_client_errors_are_permanent(status):
    s = Session(Resp(status, {"description": "Forbidden: bot was blocked by the user"}))
    with pytest.raises(NotifyError) as e:
        TelegramNotifier(TOKEN, "42", session=s, sleep=lambda x: None).send("hi")
    assert e.value.permanent and "blocked" in str(e.value) and TOKEN not in str(e.value)


def test_server_errors_are_retried_and_then_not_permanent():
    s = Session(Resp(500), Resp(500), Resp(500))
    with pytest.raises(NotifyError) as e:
        TelegramNotifier(TOKEN, "42", session=s, sleep=lambda x: None).send("hi")
    assert not e.value.permanent and len(s.posts) == 3


def test_batch_splits_under_the_size_limit_and_counts_every_posting():
    rows = [{**ROW, "title": f"Poste numéro {i} " + "x" * 80, "url": f"https://ma.linkedin.com/jobs/view/{i}"} for i in range(100)]
    msgs = format_batch(rows, {"core_recruiter": "Recruiter / TA"})
    assert len(msgs) > 1 and all(len(m) <= MAX_CHARS for m, _ in msgs) and sum(n for _, n in msgs) == 100
