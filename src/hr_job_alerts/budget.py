"""Spend guard for the hosted scraper. Apify's Free plan stops hard at $5 a month; the target is to stay under $4.50."""
from __future__ import annotations


def decide(spend_usd: float | None, cfg) -> str:
    """'normal' | 'slow' | 'stop'. Unknown spend (the usage call failed) never blocks polling."""
    if spend_usd is None:
        return "normal"
    if spend_usd >= float(cfg.stop_at_usd):
        return "stop"
    if spend_usd >= float(cfg.slow_at_usd):
        return "slow"
    return "normal"
