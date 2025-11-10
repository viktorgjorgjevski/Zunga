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

# ========== GAME ROOM ==========
class Player:
    def __init__(self, ws: WebSocket, idx: int):
        self.ws = ws
        self.idx = idx
        self.id = str(uuid.uuid4())

class GameRoom:
    def __init__(self):
        self.game: Optional[GameState] = None
        self.players: Dict[int, Player] = {}
        self.connections: List[WebSocket] = []

    async def broadcast(self, data: dict):
        dead = []
        for ws in self.connections:
            try:
                await ws.send_json(data)
            except:
                dead.append(ws)
        for ws in dead:
            if ws in self.connections:
                self.connections.remove(ws)

    def add_player(self, ws: WebSocket) -> int:
        if len(self.players) >= 4:
            return -1
        idx = len(self.players)
        self.players[idx] = Player(ws, idx)
        self.connections.append(ws)
        return idx

    def remove_player(self, ws: WebSocket):
        for idx, p in list(self.players.items()):
            if p.ws == ws:
                del self.players[idx]
                break
        if ws in self.connections:
            self.connections.remove(ws)

rooms: Dict[str, GameRoom] = defaultdict(GameRoom)
CARD_BACK = {"suit": "BACK", "rank": "BACK"}

# ========== SEND STATE WITH HIDDEN HANDS ==========
async def send_state(room: GameRoom):
    if not room.game:
        return
    full = room.game.to_dict(reveal_hands=True)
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

# ========== WEBSOCKET ==========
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

        player_idx = room.add_player(ws)
        if player_idx == -1:
            await ws.send_json({"type": "error", "message": "Room full"})
            await ws.close()
            return

        print(f"Player {player_idx} joined")

        if len(room.players) == 1:
            room.game = GameState.new_game(dealer_idx=0)
            print("New game created")

        await room.broadcast({"type": "joined", "player_idx": player_idx})
        await send_state(room)

        while True:
            data = await ws.receive_json()
            print("RECEIVED:", data)
            action = data.get("action")

            if not room.game or player_idx not in room.players:
                continue

            if action == "deal":
                room.game.deal_half(first_half=data["first_half"])
                await send_state(room)

            elif action == "play":
                if room.game.turn_idx != player_idx:
                    await ws.send_json({"type": "error", "message": "Not your turn"})
                    continue

                suit_str = data["suit"]
                rank_str = data["rank"]
                try:
                    card = Card(suit=Suit(suit_str), rank=Rank(rank_str))
                    room.game.play_card(player_idx, card)
                    await send_state(room)
                except Exception as e:
                    await ws.send_json({"type": "error", "message": str(e)})

            elif action == "score":
                t0, t1 = room.game.score_round()
                await room.broadcast({"type": "scored", "team0": t0, "team1": t1})
                await send_state(room)

    except WebSocketDisconnect:
        print(f"Player {player_idx} disconnected")
    except Exception as e:
        print("WS Error:", e)
    finally:
        if player_idx is not None:
            room.remove_player(ws)
            await room.broadcast({"type": "left", "player_idx": player_idx})
            if not room.connections:
                del rooms["default"]