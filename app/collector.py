"""Background price collector — runs 24/7 independent of browser."""

import asyncio
import logging

from app import database as db
from app.config import POLL_INTERVAL
from app.polymarket import fetch_live_prices

logger = logging.getLogger(__name__)

_task = None
_running = False


async def poll_once() -> None:
    markets = db.get_tracked_markets()
    if not markets:
        return
    for m in markets:
        try:
            prices = await fetch_live_prices(m["outcomes"], m["token_ids"])
            db.insert_price(m["id"], prices)
            logger.info("Recorded %s: %s", m["title"][:40], prices)
        except Exception as e:
            logger.exception("Poll error market %s", m["id"])
            db.set_market_error(m["id"], str(e))


async def _loop() -> None:
    global _running
    _running = True
    logger.info("Collector started (interval=%ss)", POLL_INTERVAL)
    while _running:
        try:
            await poll_once()
        except Exception:
            logger.exception("Collector loop error")
        await asyncio.sleep(POLL_INTERVAL)


def start() -> None:
    global _task
    if _task and not _task.done():
        return
    _task = asyncio.create_task(_loop())


def stop() -> None:
    global _running, _task
    _running = False
    if _task:
        _task.cancel()
        _task = None
