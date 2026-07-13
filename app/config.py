import os
from pathlib import Path

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL_SECONDS", "5"))
DATABASE_PATH = os.getenv("DATABASE_PATH", "./data/polymarket.db")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
