# NFL Value API (Starter)

A tiny FastAPI service that fetches NFL odds from The Odds API, computes implied probability, and (optionally) EV/Kelly. Designed to be connected to a custom GPT via Actions (OpenAPI).

## 0) Prereqs
- Python 3.10+ (3.11 recommended)
- The Odds API account + API key
- (Optional) GitHub & Render accounts

## 1) Run locally
```bash
pip install -r requirements.txt
# Windows (PowerShell):
setx ODDS_API_KEY "YOUR_KEY"
# Mac/Linux:
export ODDS_API_KEY="YOUR_KEY"

uvicorn app:app --reload --port 8000
```
Open:
- http://localhost:8000/health
- http://localhost:8000/odds?min_odds=120&only_book=fanduel
- http://localhost:8000/value?min_odds=120&only_book=fanduel&add_edge_points=5

## 2) Deploy on Render
1. Push these files to a new GitHub repo.
2. On https://render.com → New → Web Service → pick your repo.
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. Add env var `ODDS_API_KEY` in Render dashboard.
6. Deploy → copy your URL, e.g. https://nfl-value-api.onrender.com

## 3) Connect your GPT (Actions)
1. In ChatGPT → Create a GPT → Configure → Actions → Import.
2. Paste openapi.yaml and replace https://YOUR-RENDER-URL with your Render URL.
3. Save the GPT.

Ask your GPT:
- “List today’s FanDuel +120 or longer moneylines (implied %)”
- “Compute EV & Kelly for +120 or longer assuming +5 pts edge vs implied”

Notes:
- `only_book=fanduel` filters to FanDuel. Remove if needed.
- Availability of player prop markets depends on your Odds API plan.
- Later, replace the simple probability inputs with a real historical model.
