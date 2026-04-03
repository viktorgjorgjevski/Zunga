from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import os
import sys
from collections import defaultdict
from typing import Dict, List, Optional
import uuid
import copy

# run with: uvicorn adapters.api.ws:app --reload --port 8000

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from zunga_core.state import GameState
from zunga_core.cards import Suit, Rank, Card

app = FastAPI()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATIC_DIR = os.path.join(BASE_DIR, "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR, html=True), name="static")

@app.get("/")
async def root():
    return HTMLResponse('<meta http-equiv="refresh" content="0; url=/static/index.html">', media_type="text/html")

CARD_BACK = {"suit": "BACK", "rank": "BACK"}

# ─────────────────────────── Room model ────────────────────────────

class Player:
    def __init__(self, ws: WebSocket, idx: int, token: str, name: str):
        self.ws = ws
        self.idx = idx
        self.token = token
        self.name = name


class GameRoom:
    def __init__(self):
        self.game: Optional[GameState] = None
        self.players: Dict[int, Player] = {}   # active connections  idx → Player
        self.slots: Dict[str, int] = {}         # token → idx  (persists across disconnect)
        self.names: Dict[int, str] = {}         # idx → display name
        self.connections: List[WebSocket] = []

    @property
    def player_count(self) -> int:
        return len(self.players)

    async def broadcast(self, data: dict):
        dead = []
        for ws in self.connections:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            if ws in self.connections:
                self.connections.remove(ws)

    def claim_slot(self, ws: WebSocket, token: str, name: str) -> int:
        """
        Returns player_idx on success.
        Returns -1 if room is full (4 unique tokens claimed).
        Returns -2 if token is already actively connected (duplicate tab).
        """
        if token in self.slots:
            idx = self.slots[token]
            if idx in self.players:
                return -2  # already connected
            # Reconnect to the existing slot
            display = name or self.names.get(idx, f"Player {idx}")
            self.players[idx] = Player(ws, idx, token, display)
            self.names[idx] = display
            self.connections.append(ws)
            return idx

        # New player — find first unclaimed slot
        if len(self.slots) >= 4:
            return -1
        for idx in range(4):
            if idx not in self.slots.values():
                display = name or f"Player {idx}"
                self.slots[token] = idx
                self.players[idx] = Player(ws, idx, token, display)
                self.names[idx] = display
                self.connections.append(ws)
                return idx
        return -1

    def release(self, ws: WebSocket):
        for idx, p in list(self.players.items()):
            if p.ws is ws:
                del self.players[idx]
                break
        if ws in self.connections:
            self.connections.remove(ws)

    def get_names(self) -> Dict[int, str]:
        return {i: self.names.get(i, f"Player {i}") for i in range(4)}

    def reset(self):
        """Reset the game state, keeping player slots and names."""
        dealer = (self.game.dealer_idx + 1) % 4 if self.game else 0
        self.game = GameState.new_game(dealer_idx=dealer)


rooms: Dict[str, GameRoom] = defaultdict(GameRoom)


# ─────────────────────────── State broadcast ────────────────────────────

async def send_state(room: GameRoom):
    if not room.game:
        return
    full = room.game.to_dict(reveal_hands=True)
    full["names"] = room.get_names()
    full["player_count"] = room.player_count

    for p_idx, player in room.players.items():
        try:
            state = copy.deepcopy(full)
            for i in range(4):
                if i != p_idx:
                    state["hands"][i] = [CARD_BACK] * len(state["hands"][i])
            state["you_are"] = p_idx
            await player.ws.send_json({"type": "state", "state": state})
        except Exception as e:
            print(f"Send failed for player {p_idx}: {e}")


# ─────────────────────────── WebSocket endpoint ────────────────────────────

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    room = rooms["default"]
    player_idx = None

    try:
        msg = await ws.receive_json()
        if msg.get("type") != "join":
            await ws.close(code=1008)
            return

        token = (msg.get("token") or "").strip() or str(uuid.uuid4())
        name  = (msg.get("name")  or "").strip()[:20]

        player_idx = room.claim_slot(ws, token, name)

        if player_idx == -1:
            await ws.send_json({"type": "error", "message": "Room is full (4/4)"})
            await ws.close()
            return
        if player_idx == -2:
            await ws.send_json({"type": "error", "message": "Already connected in another tab"})
            await ws.close()
            return

        print(f"Player {player_idx} ({room.names[player_idx]}) joined  [{room.player_count}/4]")

        if room.game is None:
            room.game = GameState.new_game(dealer_idx=0)

        await room.broadcast({
            "type": "joined",
            "player_idx": player_idx,
            "name": room.names[player_idx],
            "player_count": room.player_count,
            "names": room.get_names(),
        })
        await send_state(room)

        while True:
            data = await ws.receive_json()
            action = data.get("action")

            if not room.game or player_idx not in room.players:
                continue

            # ── Deal ──────────────────────────────────────────────
            if action == "deal":
                if player_idx != room.game.dealer_idx:
                    await ws.send_json({"type": "error", "message": "Only the dealer can deal"})
                    continue
                room.game.deal_half(first_half=data["first_half"])
                await send_state(room)

            # ── Play card ─────────────────────────────────────────
            elif action == "play":
                if room.game.turn_idx != player_idx:
                    await ws.send_json({"type": "error", "message": "Not your turn"})
                    continue
                try:
                    card = Card(suit=Suit(data["suit"]), rank=Rank(data["rank"]))
                    room.game.play_card(player_idx, card)
                    await send_state(room)
                except Exception as e:
                    await ws.send_json({"type": "error", "message": str(e)})

            # ── Score round ───────────────────────────────────────
            elif action == "score":
                if player_idx != room.game.dealer_idx:
                    await ws.send_json({"type": "error", "message": "Only the dealer can score the round"})
                    continue
                t0, t1 = room.game.score_round()
                await room.broadcast({"type": "scored", "team0": t0, "team1": t1})
                await send_state(room)

            # ── New game ──────────────────────────────────────────
            elif action == "new_game":
                room.reset()
                await room.broadcast({"type": "new_game"})
                await send_state(room)

    except WebSocketDisconnect:
        print(f"Player {player_idx} disconnected")
    except Exception as e:
        print(f"WS error (player {player_idx}): {e}")
    finally:
        if player_idx is not None:
            room.release(ws)
            await room.broadcast({
                "type": "left",
                "player_idx": player_idx,
                "player_count": room.player_count,
            })
            print(f"Player {player_idx} removed  [{room.player_count}/4]")
