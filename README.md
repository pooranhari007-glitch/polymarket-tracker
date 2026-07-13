# Polymarket Price Tracker

24/7 historical price collector for Polymarket prediction markets.

## Quick install (Ubuntu)

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

Open http://localhost:8000

## Features

- Add market by URL or Market ID
- Track multiple markets simultaneously
- Background collector (runs without browser)
- Interactive charts with zoom/hover
- CSV export
- Yes/No, Team A/B, multi-outcome support
