"""In-memory stand-ins for external services used in tests."""

import asyncio
from typing import Any

from fastapi import WebSocketDisconnect
from redis.exceptions import ConnectionError as RedisConnectionError


class FakeRedis:
    """The few Redis commands the app uses, kept in a dict. Expiry uses a fake clock."""

    def __init__(self, *, broken: bool = False) -> None:
        self.values: dict[str, int] = {}
        self.expires_at: dict[str, float] = {}
        self.broken = broken
        self.now = 0.0  # a float clock starting at 0 keeps whole-second TTLs exact

    def _check(self) -> None:
        if self.broken:
            raise RedisConnectionError("redis is down")
        for key, deadline in list(self.expires_at.items()):
            if self.now >= deadline:
                self.values.pop(key, None)
                self.expires_at.pop(key, None)

    def advance(self, seconds: float) -> None:
        self.now += seconds

    async def ping(self) -> bool:
        self._check()
        return True

    async def incr(self, key: str) -> int:
        self._check()
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    async def expire(self, key: str, seconds: int) -> bool:
        self._check()
        self.expires_at[key] = self.now + seconds
        return True

    async def ttl(self, key: str) -> int:
        self._check()
        if key not in self.expires_at:
            return -1
        return max(int(self.expires_at[key] - self.now), 0)


class FakeWebSocket:
    """Enough of starlette's WebSocket to drive the endpoints and the connection manager."""

    def __init__(self, incoming: list[str] | None = None, *, fail_sends: bool = False) -> None:
        self.sent: list[dict[str, Any]] = []
        self.incoming: asyncio.Queue[str | None] = asyncio.Queue()
        for text in incoming or []:
            self.incoming.put_nowait(text)
        self.accepted = False
        self.close_code: int | None = None
        self.fail_sends = fail_sends
        self._sent_event = asyncio.Event()

    async def wait_for_messages(self, count: int) -> None:
        """Wait (up to 5 seconds) until at least `count` messages were sent.

        Fails at once if the server closed the socket, showing the close code.
        """
        async with asyncio.timeout(5):
            while len(self.sent) < count:
                assert self.close_code is None, f"socket closed with {self.close_code}"
                self._sent_event.clear()
                await self._sent_event.wait()

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code: int = 1000) -> None:
        self.close_code = code
        self.incoming.put_nowait(None)
        self._sent_event.set()

    async def send_json(self, data: dict[str, Any]) -> None:
        if self.fail_sends:
            raise RuntimeError("socket closed")
        self.sent.append(data)
        self._sent_event.set()

    async def receive_text(self) -> str:
        text = await self.incoming.get()
        if text is None:
            raise WebSocketDisconnect(code=self.close_code or 1000)
        return text

    def disconnect(self) -> None:
        self.incoming.put_nowait(None)

    def types(self) -> list[str]:
        return [message["type"] for message in self.sent]
