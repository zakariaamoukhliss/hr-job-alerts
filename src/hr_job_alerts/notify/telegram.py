"""Telegram notifier. The bot token lives in the request URL, so NO error message may ever include the URL or the
requests exception text: only the exception class name and Telegram's own `description` field are surfaced."""
from __future__ import annotations

import html
import logging
import time

import requests

log = logging.getLogger(__name__)
SOURCE_NAMES = {"linkedin": "LinkedIn", "indeed": "Indeed", "rekrute": "Rekrute"}
MAX_CHARS = 4000


class NotifyError(RuntimeError):
    def __init__(self, message: str, permanent: bool = False):
        super().__init__(message)
        self.permanent = permanent  # True: bad token, blocked bot, wrong chat id. Retrying will not help.


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str, *, session: requests.Session | None = None, sleep=time.sleep,
                 disable_preview: bool = True):
        self._token, self._chat = token, chat_id
        self._session, self._sleep, self._preview_off = session or requests.Session(), sleep, disable_preview

    def send(self, text: str) -> None:
        body = {"chat_id": self._chat, "text": text[:MAX_CHARS], "parse_mode": "HTML",
                "disable_web_page_preview": self._preview_off}
        url = f"https://api.telegram.org/bot{self._token}/sendMessage"
        for attempt in range(3):
            try:
                r = self._session.post(url, json=body, timeout=30)
            except requests.RequestException as e:  # str(e) contains the URL, and so the token: never use it
                err = NotifyError(f"network error: {type(e).__name__}")
                if attempt < 2:
                    self._sleep(2 * (attempt + 1))
                    continue
                raise err from None
            if r.status_code == 200:
                return
            try:
                data = r.json()
            except ValueError:
                data = {}
            desc = str(data.get("description") or "")[:200]
            if r.status_code == 429 and attempt < 2:
                self._sleep(min(float((data.get("parameters") or {}).get("retry_after") or 2), 30))
                continue
            if r.status_code >= 500 and attempt < 2:
                self._sleep(2 * (attempt + 1))
                continue
            raise NotifyError(f"Telegram HTTP {r.status_code}: {desc}", permanent=r.status_code in (400, 401, 403, 404))

    def send_plain(self, text: str) -> None:
        self.send(html.escape(text))


def discover_chat_ids(token: str, session: requests.Session | None = None) -> list[dict]:
    """Chat ids that have messaged the bot (send it /start first). Only the id and chat type are returned: no names."""
    try:
        r = (session or requests).get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30)
    except requests.RequestException as e:  # str(e) contains the URL and so the token
        raise NotifyError(f"network error: {type(e).__name__}") from None
    if r.status_code != 200:
        raise NotifyError(f"Telegram HTTP {r.status_code}: {str((r.json() or {}).get('description', ''))[:200] if r.content else ''}", permanent=True)
    seen: dict[int, dict] = {}
    for u in r.json().get("result", []):
        chat = (u.get("message") or u.get("my_chat_member") or u.get("channel_post") or {}).get("chat") or {}
        if "id" in chat:
            seen[chat["id"]] = {"id": chat["id"], "type": chat.get("type")}
    return list(seen.values())


def format_posting(row, label: str) -> str:
    e = html.escape
    where = " · ".join(x for x in (row["company"] or "(company not shown)", row["location"]) if x)
    return (f"🆕 <b>{e(SOURCE_NAMES.get(row['source'], row['source']))}</b> · {e(label)}\n"
            f"<b>{e(row['title'])}</b>\n{e(where)}\n{e(row['url'])}")


def format_batch(rows, labels: dict[str, str], max_chars: int = MAX_CHARS) -> list[tuple[str, int]]:
    """Messages for a storm of postings, one line each, split to stay under Telegram's size limit.
    Returns (message, number of postings it covers) so each message is marked sent only after it went out."""
    e = html.escape
    head = f"🆕 <b>{len(rows)} new postings</b>"
    msgs, cur, n = [], head, 0
    for r in rows:
        line = (f"\n• <b>{e(SOURCE_NAMES.get(r['source'], r['source']))}</b> · {e(labels.get(r['family'], r['family']))}: "
                f"{e(r['title'])} — {e(r['company'] or 'company not shown')}\n{e(r['url'])}")
        if n and len(cur) + len(line) > max_chars:
            msgs.append((cur, n))
            cur, n = "🆕 <b>(continued)</b>", 0
        cur += line
        n += 1
    msgs.append((cur, n))
    return msgs
