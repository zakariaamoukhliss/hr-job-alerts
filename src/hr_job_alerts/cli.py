"""Command line. `tick` is what the Railway cron runs every 5 minutes; the rest is for operating and testing."""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import timedelta
from zoneinfo import ZoneInfo

from . import schedule
from .config import Settings, load_dotenv, load_settings, secret
from .lock import Locked, file_lock
from .notify.telegram import NotifyError, TelegramNotifier, format_posting
from .pipeline.deliver import deliver_pending
from .pipeline.poll import Services, run_poll, run_seed, run_ticks
from .sources.apify import ApifyClient, ApifyError
from .sources.indeed import IndeedJobSpySource
from .sources.linkedin import LinkedInApifySource
from .storage import db
from .timeutil import parse_iso, utcnow
from .titles import TitleRules

log = logging.getLogger("hr_job_alerts")


class ConfigError(RuntimeError):
    pass


SOURCES = ("linkedin", "indeed")   # polling order: LinkedIn first, so its alerts never wait for another source


def build_services(settings: Settings, *, need_apify: bool = True, only: list[str] | None = None) -> list[Services]:
    """One Services per enabled source, sharing the database, notifier and title rules. `only` narrows the list."""
    names = [n for n in SOURCES if settings.source_enabled(n) and (only is None or n in only)]
    if not names:
        raise ConfigError("no source to run: " + ("none is enabled in config/sources.yaml" if only is None else f"{', '.join(only)} is not enabled"))
    token = secret("APIFY_TOKEN")
    if need_apify and "linkedin" in names and not token:
        raise ConfigError("APIFY_TOKEN is not set (Railway variable or .env). It is never read from the repository.")
    apify = ApifyClient(token) if token else None
    notifier = None
    tg, chat = secret("TELEGRAM_BOT_TOKEN"), secret("TELEGRAM_CHAT_ID")
    if tg and chat:
        notifier = TelegramNotifier(tg, chat, disable_preview=bool(settings.notify.telegram.disable_link_preview))
    else:
        log.warning("Telegram is not configured (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID): alerts stay pending")
    con, titles = db.connect(settings.db_path), TitleRules.from_settings(settings.search)
    out = []
    for n in names:
        if n == "linkedin":
            source = LinkedInApifySource(settings.sources.linkedin, apify, float(settings.schedule.budget.price_per_job_usd))
        else:
            source = IndeedJobSpySource(settings.sources.indeed)
        # Only LinkedIn is metered: handing Indeed the Apify client would put it under a spend guard it does not need.
        out.append(Services(settings=settings, con=con, source=source, titles=titles, notifier=notifier,
                            apify=apify if n == "linkedin" else None))
    return out


def _ago(now, iso_str):
    if not iso_str:
        return "never"
    m = int((now - parse_iso(iso_str)).total_seconds() // 60)
    return f"{m} min ago" if m < 120 else f"{m // 60} h ago"


def cmd_status(services: list[Services]) -> int:
    first = services[0]
    now, con, s = first.clock(), first.con, first.settings
    local = now.astimezone(ZoneInfo(s.schedule.timezone))
    import importlib.metadata as md
    print(f"hr-job-alerts status  {now:%Y-%m-%d %H:%M} UTC / {local:%H:%M} {s.schedule.timezone} (UTC{local.utcoffset().total_seconds() / 3600:+.0f}, tzdata {md.version('tzdata')})  active now: {schedule.is_active(now, s.schedule)}")
    print(f"database: {s.db_path}")
    print(f"telegram: {'configured' if first.notifier else 'NOT configured'}   apify token: {'set' if any(v.apify for v in services) else 'NOT set'}")
    for svc in services:
        src = svc.name
        print(f"\n{src}: seeded {db.kv_get(con, f'seeded:{src}') or 'NO (the first tick will seed silently)'}")
        for kind in ("fast", "audit", "seed"):
            r = db.last_run(con, src, kinds=(kind,))
            if r:
                print(f"  last {kind}: {_ago(now, r['started'])}  status={r['status']} items={r['items']} matched={r['matched']} new={r['new_count']}"
                      f" window={r['window_s'] // 60}min" + (f"  error: {r['error'][:120]}" if r["error"] else ""))
        h = db.kv_get(con, f"health:{src}", {})
        print(f"  consecutive failures: {h.get('consecutive_failures', 0)}   empty audits in a row: {h.get('empty_audits', 0)}")
        counts = dict(con.execute("SELECT notify_state, COUNT(*) FROM postings WHERE source=? GROUP BY notify_state", (src,)).fetchall())
        late = con.execute("SELECT COUNT(*) FROM postings WHERE source=? AND late_catch=1 AND first_seen >= ?", (src, (now - timedelta(days=7)).isoformat())).fetchone()[0]
        print(f"  postings: {sum(counts.values())} total  " + "  ".join(f"{k}={v}" for k, v in sorted(counts.items())) + f"   late catches (7 d): {late}")
    b = db.kv_get(con, "budget:state", {})
    if b:
        print(f"\nApify budget: mode={b.get('mode')} spend=${(b.get('spend') or 0):.2f} (checked {_ago(now, b.get('checked_at'))})")
    for svc in services:
        if svc.apify:
            cost = con.execute("SELECT COALESCE(SUM(cost_usd),0) FROM runs WHERE source=? AND started >= ?", (svc.name, (now - timedelta(days=30)).isoformat())).fetchone()[0]
            print(f"estimated {svc.name} spend from our own runs, last 30 d: ${cost:.2f}")
    return 0


def serve(services: list[Services], settings: Settings, interval: int, *, sleep=None, max_ticks: int | None = None) -> int:
    """Always-on mode: one tick every `interval` seconds, surviving any single failure. Same lock as `tick`."""
    import time as _t
    sleep = sleep or _t.sleep
    n = 0
    while max_ticks is None or n < max_ticks:
        t0 = _t.monotonic()
        try:
            with file_lock(settings.lock_path):
                log.info("tick: %s", run_ticks(services))
        except Locked:
            log.info("another run is active; skipping this tick")
        except Exception as e:  # noqa: BLE001 - one bad tick must not kill the loop; failures are alerted by the poll itself
            log.error("tick crashed: %s: %s", type(e).__name__, e)
        n += 1
        sleep(max(1.0, interval - (_t.monotonic() - t0)))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hr-job-alerts", description="Morocco HR job alerts")
    ap.add_argument("--config-dir")
    ap.add_argument("--data-dir")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tick", help="what cron runs: for each enabled source decide what is due, run at most one poll, deliver pending alerts")
    p = sub.add_parser("poll", help="run one poll now (every enabled source, or --source)")
    p.add_argument("--source", choices=SOURCES, help="only this source (default: every enabled one)")
    p.add_argument("--kind", choices=["fast", "audit"], default="fast")
    p.add_argument("--window-minutes", type=int)
    p.add_argument("--pages", type=int)
    p.add_argument("--dry-run", action="store_true", help="fetch and filter, write nothing, send nothing")
    p.add_argument("--silent", action="store_true", help="ingest without sending alerts")
    p = sub.add_parser("seed", help="silent first run: mark everything currently listed as already known (sources not yet seeded, or --source)")
    p.add_argument("--source", choices=SOURCES, help="seed this source even if it was seeded before")
    sub.add_parser("status", help="last polls, counts, spend")
    sub.add_parser("notify-test", help="send one test message to Telegram")
    sub.add_parser("release-held", help="send postings held by the storm guard")
    sub.add_parser("prune", help="delete snapshots older than 14 days")
    p = sub.add_parser("serve", help="always-on loop that runs tick every N seconds (fallback if a cron service cannot mount the volume)")
    p.add_argument("--interval", type=int, default=300)
    sub.add_parser("telegram-chat-id", help="print the chat id(s) that have messaged the bot (send it /start first)")
    a = ap.parse_args(argv)

    load_dotenv()
    required = os.environ.get("HRJA_REQUIRE_MOUNT")
    if required and not os.path.ismount(required):
        # Without the volume the database would be empty on every run: every tick would re-seed silently and never alert.
        print(f"error: {required} is not a mounted volume, so state would be lost on every run. Attach the volume to this service.",
              file=sys.stderr)
        return 1
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stdout)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    settings = load_settings(a.config_dir, a.data_dir)
    try:
        only = [a.source] if getattr(a, "source", None) else None
        services = build_services(settings, need_apify=a.cmd in ("tick", "poll", "seed", "serve"), only=only)
        svc = services[0]  # the shared parts (database, notifier, title rules) are the same on every Services
        if a.cmd == "status":
            return cmd_status(services)
        if a.cmd == "notify-test":
            if not svc.notifier:
                raise ConfigError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must both be set")
            svc.notifier.send_plain("✅ hr-job-alerts: Telegram is connected. New HR postings will appear here.")
            print("sent")
            return 0
        if a.cmd == "telegram-chat-id":
            from .notify.telegram import discover_chat_ids
            token = secret("TELEGRAM_BOT_TOKEN")
            if not token:
                raise ConfigError("TELEGRAM_BOT_TOKEN is not set")
            ids = discover_chat_ids(token)
            print("\n".join(f"chat id {c['id']} ({c['type']})" for c in ids) or "no messages yet: open the bot in Telegram and send /start")
            return 0
        if a.cmd == "serve":
            return serve(services, settings, a.interval)
        if a.cmd == "prune":
            from . import snapshots
            print("removed", snapshots.prune(settings.snapshot_dir, utcnow()), "day folders")
            return 0
        rc = 0
        with file_lock(settings.lock_path):
            if a.cmd == "tick":
                for name, res in run_ticks(services).items():
                    print(f"{name}: {res}")
                    rc = 1 if "crashed" in res else rc
            elif a.cmd == "seed":
                targets = services if a.source else [x for x in services if not db.kv_get(x.con, f"seeded:{x.name}")]
                for x in targets:
                    r = run_seed(x)
                    print(f"{x.name} seed: {r.status}, {r.items} items, {r.matched} HR postings in Morocco marked as known" + (f"  error: {r.error}" if r.error else ""))
                if not targets:
                    print("every source is already seeded (use --source NAME to seed one again)")
            elif a.cmd == "poll":
                for x in services:
                    now = x.clock()
                    last_ok = db.last_run(x.con, x.name, statuses=("ok",))
                    w = a.window_minutes * 60 if a.window_minutes else schedule.window_for(
                        a.kind, now, parse_iso(last_ok["started"]) if last_ok else None, x.sched)
                    pages = a.pages or schedule.pages_for(w, x.sched)
                    r = run_poll(x, a.kind, w, pages, silent=a.silent, dry_run=a.dry_run)
                    print(f"{x.name} {r.kind} {'(dry run) ' if a.dry_run else ''}status={r.status} items={r.items} matched={r.matched} new={r.new}"
                          f" dropped(country={r.dropped_country}, title={r.dropped_title})" + (f"\n  error: {r.error}" if r.error else ""))
                    for title in r.new_titles:
                        print("  would alert:", title)
            elif a.cmd == "release-held":
                rows = db.held(svc.con)
                db.set_state(svc.con, [r["id"] for r in rows], "pending")
                d = deliver_pending(svc.con, svc.notifier, svc.titles, settings.notify.telegram, svc.clock(), svc.sleep)
                print(f"released {len(rows)}: sent={d.sent} batched={d.batched} error={d.error}")
        return rc
    except Locked:
        print("another run is active; exiting")
        return 0
    except (ConfigError, ApifyError, NotifyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
