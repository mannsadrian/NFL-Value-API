import os
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, Query, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
import httpx

ODDS_API_KEY = os.getenv("ODDS_API_KEY")
THE_ODDS_API_BASE = "https://api.the-odds-api.com/v4"

app = FastAPI(title="NFL Value API", version="1.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

def american_to_decimal(odds:int)->float:
    return 1 + (odds/100) if odds>0 else 1 + (100/abs(odds))

def american_to_implied(odds:int)->float:
    return (100/(100+odds))/100 if odds>0 else (abs(odds)/(100+abs(odds)))

def profit_per_dollar(odds:int)->float:
    return (odds/100) if odds>0 else (100/abs(odds))

def kelly_fraction(b:float,p:float)->float:
    q = 1-p
    if b<=0: return 0.0
    k = (b*p - q)/b
    return max(0.0, min(1.0, k))

class Bet(BaseModel):
    game_id: str
    kickoff: str
    book: str
    market: str
    selection: str
    american_odds: int
    decimal_odds: float
    implied_prob: float
    modeled_hit_prob: Optional[float] = None
    ev_per_dollar: Optional[float] = None
    kelly_fraction: Optional[float] = None
    metadata: Dict[str, Any] = {}

@app.get("/health")
def health(): return {"ok": True}

async def fetch_nfl_odds(client, regions:str, markets:List[str], date:Optional[str], bookmakers:Optional[List[str]]):
    if not ODDS_API_KEY:
        raise HTTPException(500, "Missing ODDS_API_KEY")
    sport_key = "americanfootball_nfl"
    params = {
        "apiKey": ODDS_API_KEY, "regions": regions,
        "markets": ",".join(markets), "oddsFormat": "american", "dateFormat": "iso",
    }
    if date: params["date"] = date
    r = await client.get(f"{THE_ODDS_API_BASE}/sports/{sport_key}/odds", params=params, timeout=30)
    r.raise_for_status()
    data = r.json()
    if bookmakers:
        for ev in data:
            ev["bookmakers"] = [bk for bk in ev.get("bookmakers", []) if bk.get("key") in bookmakers]
    return data

def transform(events, min_american_odds:int, only_book:Optional[str]):
    bets=[]
    for ev in events:
        game_id = ev.get("id"); kickoff = ev.get("commence_time")
        home, away = ev.get("home_team"), ev.get("away_team")
        for bk in ev.get("bookmakers", []):
            if only_book and bk.get("key")!=only_book: continue
            for mk in bk.get("markets", []):
                key = mk.get("key")
                if key=="h2h":
                    for out in mk.get("outcomes", []):
                        price = int(out.get("price"))
                        if price < min_american_odds: continue
                        bets.append(Bet(
                            game_id=game_id, kickoff=kickoff, book=bk.get("key"),
                            market="h2h", selection=out.get("name"), american_odds=price,
                            decimal_odds=american_to_decimal(price),
                            implied_prob=american_to_implied(price),
                            metadata={"event": f"{home} vs {away}"}
                        ))
                if key in ("player_pass_receptions","player_receiving_yards","player_rushing_yards","player_passing_yards"):
                    for out in mk.get("outcomes", []):
                        price = int(out.get("price"))
                        if price < min_american_odds: continue
                        player = out.get("name"); side = out.get("description")
                        line = out.get("point"); side_code = "O" if side=="Over" else "U"
                        bets.append(Bet(
                            game_id=game_id, kickoff=kickoff, book=bk.get("key"), market=key,
                            selection=f"{player} {side_code}{line}", american_odds=price,
                            decimal_odds=american_to_decimal(price),
                            implied_prob=american_to_implied(price),
                            metadata={"player": player, "side": side, "line": line, "event": f"{home} vs {away}"}
                        ))
    return bets

@app.get("/odds")
async def list_bets(min_odds:int=120, regions:str="us", date:Optional[str]=None,
                    only_book:Optional[str]="fanduel", markets:str="h2h,player_pass_receptions"):
    market_list=[m.strip() for m in markets.split(",") if m.strip()]
    bookmakers=[only_book] if only_book else None
    async with httpx.AsyncClient() as client:
        events = await fetch_nfl_odds(client, regions, market_list, date, bookmakers)
    return [b.dict() for b in transform(events, min_odds, only_book)]

@app.get("/value")
async def value_bets(min_odds:int=120, regions:str="us", date:Optional[str]=None,
                     only_book:Optional[str]="fanduel", markets:str="h2h,player_pass_receptions",
                     modeled_prob:Optional[float]=None, add_edge_points:Optional[float]=None):
    market_list=[m.strip() for m in markets.split(",") if m.strip()]
    bookmakers=[only_book] if only_book else None
    async with httpx.AsyncClient() as client:
        events = await fetch_nfl_odds(client, regions, market_list, date, bookmakers)
    bets = transform(events, min_odds, only_book)
    out=[]
    for b in bets:
        if modeled_prob is not None:
            mp = max(0.0, min(1.0, float(modeled_prob)))
        elif add_edge_points is not None:
            mp = max(0.0, min(1.0, b.implied_prob + add_edge_points/100.0))
        else:
            mp = None
        row = b.dict()
        if mp is not None:
            row["modeled_hit_prob"] = mp
            bpd = profit_per_dollar(b.american_odds)
            row["ev_per_dollar"] = mp*bpd - (1-mp)*1
            row["kelly_fraction"] = kelly_fraction(bpd, mp)
        out.append(row)
    return {"bets": out}
