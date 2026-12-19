from collections import defaultdict
from fastapi import WebSocket


class ConnectionManager:
    """Manages live WebSocket channels for customer sessions and operator consoles."""

    def __init__(self) -> None:
        self.customer_sockets: dict[str, set[WebSocket]] = defaultdict(set)
        self.operator_sockets: set[WebSocket] = set()

    async def connect_customer(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.customer_sockets[session_id].add(websocket)

    def disconnect_customer(self, session_id: str, websocket: WebSocket) -> None:
        sockets = self.customer_sockets.get(session_id)
        if sockets:
            sockets.discard(websocket)
            if not sockets:
                self.customer_sockets.pop(session_id, None)

    async def connect_operator(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.operator_sockets.add(websocket)

    def disconnect_operator(self, websocket: WebSocket) -> None:
        self.operator_sockets.discard(websocket)

    async def send_to_customer(self, session_id: str, payload: dict) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.customer_sockets.get(session_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_customer(session_id, ws)

    async def broadcast_operator(self, payload: dict) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.operator_sockets):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_operator(ws)


ws_manager = ConnectionManager()
