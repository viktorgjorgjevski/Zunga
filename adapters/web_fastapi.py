from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional

from fastapi.staticfiles import StaticFiles
from zunga_core.state import GameState
from zunga_core.cards import Suit, Rank, Card

app = FastAPI(title="Zunga API", version="0.1")
# activate game: uvicorn adapters.web_fastapi:app --reload


# Single in-memory game instance (simple for now)
_current_game: Optional[GameState] = None


# ---------- Pydantic models ----------

class PlayBody(BaseModel):
    player_idx: int = Field(ge=0, le=3)
    suit: str
    rank: str


# ---------- Helpers ----------

def require_game() -> GameState:
    if _current_game is None:
        raise HTTPException(status_code=400, detail="No game. Create one with POST /game")
    return _current_game


def parse_suit(s: str) -> Suit:
    s = s.strip().lower()
    for suit in Suit:
        if suit.value == s:
            return suit
    raise HTTPException(status_code=422, detail=f"Invalid suit '{s}'. Use hearts/diamonds/clubs/spades.")


def parse_rank(r: str) -> Rank:
    r = r.strip().upper()
    # Accept numeric "2".."10" and face "J","Q","K","A"
    mapping = {
        "2": Rank.TWO, "3": Rank.THREE, "4": Rank.FOUR, "5": Rank.FIVE, "6": Rank.SIX,
        "7": Rank.SEVEN, "8": Rank.EIGHT, "9": Rank.NINE, "10": Rank.TEN,
        "J": Rank.JACK, "Q": Rank.QUEEN, "K": Rank.KING, "A": Rank.ACE,
    }
    if r in mapping:
        return mapping[r]
    raise HTTPException(status_code=422, detail=f"Invalid rank '{r}'. Use 2-10,J,Q,K,A.")


# ---------- Routes ----------

@app.post("/game")
def create_game(seed: Optional[int] = Query(default=None), dealer_idx: Optional[int] = None):
    """
    Create a new game (single instance). Returns full visible state for debugging.
    """
    global _current_game
    if dealer_idx is None and _current_game:
        # 🔹 rotate dealer from last game
        dealer_idx = (_current_game.dealer_idx + 1) % 4
    elif dealer_idx is None:
        dealer_idx = 0

    _current_game = GameState.new_game(seed=seed, dealer_idx=dealer_idx)
    return {"ok": True, "state": _current_game.to_dict(reveal_hands=True)}


@app.get("/state")
def get_state(reveal_hands: bool = Query(default=True, description="Show cards in hands")):
    """
    Get current game state. Set reveal_hands=false to only return counts.
    """
    gs = require_game()
    return {"ok": True, "state": gs.to_dict(reveal_hands=reveal_hands)}


@app.post("/deal")
def deal(first_half: bool = Query(..., description="true for first half, false for second")):
    gs = require_game()
    try:
        gs.deal_half(first_half=first_half)
    except AssertionError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "state": gs.to_dict(reveal_hands=True)}


@app.post("/play")
def play(body: PlayBody):
    gs = require_game()

    # Build the exact Card object the user is trying to play
    try:
        suit = parse_suit(body.suit)
        rank = parse_rank(body.rank)
    except HTTPException:
        # bubble up validation errors cleanly
        raise

    card = Card(suit=suit, rank=rank)

    try:
        bonus = gs.play_card(player_idx=body.player_idx, card=card)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "ok": True,
        "bonus": bonus,
        "state": gs.to_dict(reveal_hands=True),
    }


@app.post("/score")
def score_round():
    gs = require_game()
    t0, t1 = gs.score_round()
    return {
        "ok": True,
        "team0": t0,
        "team1": t1,
        "state": gs.to_dict(reveal_hands=True),
    }

app.mount("/", StaticFiles(directory="adapters/static", html=True), name="static")