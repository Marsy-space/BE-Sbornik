import json
from fastapi import WebSocket
from typing import Dict, List

class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[int, dict] = {}
        # Для чата поддержки: {user_id: socket}
        # Для чата рецепта: {recipe_id: [socket1, socket2, ...]}
        self.recipe_rooms: Dict[int, List[WebSocket]] = {}

    # --- Чат поддержки ---
    async def connect(self, websocket: WebSocket, user_id: int, role: str):
        await websocket.accept()
        self.active_connections[user_id] = {"socket": websocket, "role": role}

    def disconnect(self, user_id: int, websocket: WebSocket = None):
        if user_id in self.active_connections:
            if websocket is None or self.active_connections[user_id].get("socket") is websocket:
                del self.active_connections[user_id]

    async def broadcast_announcement(self, sender_id: int, message: str, sender_role: str = None):
        role = sender_role or self.active_connections.get(sender_id, {}).get("role")
        if role not in ["admin", "moderator"]:
            return
        for uid, conn in list(self.active_connections.items()):
            try:
                await conn["socket"].send_text(f"[РАССЫЛКА ОТ АДМИНА]: {message}")
            except Exception:
                pass

    async def broadcast_announcement(self, sender_id: int, message: str):
        if self.active_connections.get(sender_id, {}).get("role") not in ["admin", "moderator"]:
            return
        for uid, conn in list(self.active_connections.items()):
            try:
                await conn["socket"].send_text(f"[РАССЫЛКА ОТ АДМИНА]: {message}")
            except Exception:
                pass

    # --- Чат рецепта ---
    async def connect_to_recipe(self, websocket: WebSocket, recipe_id: int):
        await websocket.accept()
        if recipe_id not in self.recipe_rooms:
            self.recipe_rooms[recipe_id] = []
        self.recipe_rooms[recipe_id].append(websocket)

    def disconnect_from_recipe(self, recipe_id: int, websocket: WebSocket):
        if recipe_id in self.recipe_rooms:
            if websocket in self.recipe_rooms[recipe_id]:
                self.recipe_rooms[recipe_id].remove(websocket)
            if not self.recipe_rooms[recipe_id]:
                del self.recipe_rooms[recipe_id]

    async def broadcast_to_recipe(self, recipe_id: int, payload: dict):
        if recipe_id not in self.recipe_rooms:
            return
        message_json = json.dumps(payload, ensure_ascii=False)
        dead_sockets = []
        for ws in list(self.recipe_rooms[recipe_id]):
            try:
                await ws.send_text(message_json)
            except Exception:
                dead_sockets.append(ws)
        for ws in dead_sockets:
            self.disconnect_from_recipe(recipe_id, ws)

manager = ConnectionManager()