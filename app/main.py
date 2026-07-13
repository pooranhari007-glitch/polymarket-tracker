import csv
import io
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import collector, database as db
from app.config import POLL_INTERVAL
from app.polymarket import resolve_market_input

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    collector.start()
    yield
    collector.stop()


app = FastAPI(title="Polymarket Price Tracker", lifespan=lifespan)


class AddMarketBody(BaseModel):
    input: str


class TrackingBody(BaseModel):
    tracking: bool


@app.get("/", response_class=HTMLResponse)
async def index():
    return (STATIC_DIR / "index.html").read_text()


@app.get("/api/dashboard")
async def dashboard():
    stats = db.dashboard_stats()
    stats["poll_interval_seconds"] = POLL_INTERVAL
    stats["markets"] = db.list_markets()
    return stats


@app.get("/api/markets")
async def list_markets():
    return db.list_markets()


@app.post("/api/markets")
async def add_market(body: AddMarketBody):
    try:
        resolved = await resolve_market_input(body.input)
    except Exception as e:
        raise HTTPException(400, f"Could not resolve market: {e}")

    existing = [m for m in db.list_markets() if m["polymarket_id"] == resolved["polymarket_id"]]
    if existing:
        raise HTTPException(409, "Market already tracked")

    market = db.add_market(resolved)
    if resolved.get("initial_prices"):
        db.insert_price(market["id"], resolved["initial_prices"])
    return market


@app.patch("/api/markets/{market_id}/tracking")
async def set_tracking(market_id: int, body: TrackingBody):
    m = db.set_tracking(market_id, body.tracking)
    if not m:
        raise HTTPException(404, "Market not found")
    return m


@app.delete("/api/markets/{market_id}")
async def remove_market(market_id: int):
    if not db.delete_market(market_id):
        raise HTTPException(404, "Market not found")
    return {"ok": True}


@app.get("/api/markets/{market_id}/history")
async def history(market_id: int):
    m = db.get_market(market_id)
    if not m:
        raise HTTPException(404, "Market not found")
    records = db.get_price_history(market_id)
    return {"market": m, "records": records}


@app.get("/api/markets/{market_id}/export")
async def export_csv(market_id: int):
    m = db.get_market(market_id)
    if not m:
        raise HTTPException(404, "Market not found")
    records = db.get_price_history(market_id, limit=100000)
    outcomes = m["outcomes"]

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["timestamp", *outcomes])
    for r in records:
        row = [r["recorded_at"]]
        for o in outcomes:
            row.append(r["prices"].get(o, ""))
        writer.writerow(row)

    output.seek(0)
    filename = f"polymarket_{m['polymarket_id']}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
