"""Polymarket Gamma + CLOB API helpers (public, no auth)."""

import json
import re
from typing import Any
from urllib.parse import urlparse

import httpx

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"


def parse_input(value: str) -> str:
    """Extract market id or slug from URL or raw input."""
    value = value.strip()
    if value.isdigit():
        return value
    # slug from URL path
    if "polymarket.com" in value:
        path = urlparse(value).path.strip("/").split("/")
        if path:
            return path[-1]
    return value


async def fetch_market_by_id(market_id: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(f"{GAMMA}/markets/{market_id}")
        if r.status_code == 404:
            raise ValueError(f"Market not found: {market_id}")
        r.raise_for_status()
        return _normalize_market(r.json())


async def fetch_market_by_slug(slug: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(f"{GAMMA}/markets", params={"slug": slug, "limit": 1})
        r.raise_for_status()
        data = r.json()
        if not data:
            raise ValueError(f"No market found for slug: {slug}")
        return _normalize_market(data[0])


async def resolve_market_input(raw: str) -> dict[str, Any]:
    """Resolve URL, slug, or numeric market ID."""
    key = parse_input(raw)
    if key.isdigit():
        return await fetch_market_by_id(key)
    return await fetch_market_by_slug(key)


def _normalize_market(m: dict[str, Any]) -> dict[str, Any]:
    outcomes = json.loads(m.get("outcomes") or "[]")
    token_ids = json.loads(m.get("clobTokenIds") or "[]")
    prices_raw = json.loads(m.get("outcomePrices") or "[]")

    if not outcomes or not token_ids:
        raise ValueError("Market has no tradeable outcomes")

    if len(outcomes) != len(token_ids):
        raise ValueError("Outcome/token mismatch on Polymarket data")

    market_type = "binary" if len(outcomes) == 2 else "multi"

    # Build initial price map from gamma (fallback if CLOB fails)
    prices = {}
    for i, name in enumerate(outcomes):
        try:
            prices[name] = float(prices_raw[i]) if i < len(prices_raw) else 0.0
        except (TypeError, ValueError):
            prices[name] = 0.0

    slug = m.get("slug") or ""
    url = f"https://polymarket.com/event/{slug}" if slug else None

    return {
        "polymarket_id": str(m["id"]),
        "title": m.get("question") or m.get("title") or slug,
        "slug": slug,
        "url": url,
        "market_type": market_type,
        "outcomes": outcomes,
        "token_ids": token_ids,
        "initial_prices": prices,
    }


async def fetch_live_prices(outcomes: list[str], token_ids: list[str]) -> dict[str, float]:
    """Fetch midpoint prices from CLOB for each outcome token."""
    prices: dict[str, float] = {}
    async with httpx.AsyncClient(timeout=15) as client:
        for name, token_id in zip(outcomes, token_ids):
            try:
                r = await client.get(f"{CLOB}/midpoint", params={"token_id": token_id})
                if r.status_code == 200:
                    mid = r.json().get("mid")
                    prices[name] = float(mid) if mid is not None else 0.0
                else:
                    prices[name] = 0.0
            except Exception:
                prices[name] = 0.0
    return prices
