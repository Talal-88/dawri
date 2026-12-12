"""Event brokers. Production uses Redis pub/sub so every backend worker receives every event.

See docs/adr/0002-redis-pubsub-for-websocket-fanout.md.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.logging import get_logger
from app.core.redis import redis_client
from app.realtime.events import CHANNEL_PATTERN, BranchEvent, CalledInfo

logger = get_logger(__name__)

EventHandler = Callable[[BranchEvent], Awaitable[None]]

MAX_BACKOFF_SECONDS = 30.0


class Broker(Protocol):
    async def publish(self, event: BranchEvent) -> None: ...


class RedisBroker:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def publish(self, event: BranchEvent) -> None:
        await self.redis.publish(event.channel, event.model_dump_json())

    async def listen(self, handler: EventHandler, ready: asyncio.Event | None = None) -> None:
        """Forward every branch event to `handler`, reconnecting with backoff if Redis fails."""
        backoff = 1.0
        while True:
            pubsub = self.redis.pubsub(ignore_subscribe_messages=True)
            try:
                await pubsub.psubscribe(CHANNEL_PATTERN)
                logger.info("realtime_subscribed", pattern=CHANNEL_PATTERN)
                if ready is not None:
                    ready.set()
                backoff = 1.0
                async for message in pubsub.listen():
                    if message.get("type") != "pmessage":
                        continue
                    await self._handle(handler, message["data"])
            except RedisError as exc:
                logger.warning("realtime_subscriber_error", error=str(exc), retry_in=backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)
            finally:
                await pubsub.aclose()

    @staticmethod
    async def _handle(handler: EventHandler, raw: str | bytes) -> None:
        try:
            event = BranchEvent.model_validate_json(raw)
        except ValidationError:
            logger.warning("realtime_bad_event", raw=str(raw)[:200])
            return
        try:
            await handler(event)
        except Exception:
            logger.exception("realtime_dispatch_failed", branch_id=event.branch_id)


class LocalBroker:
    """Delivers events straight to a handler in the same process (single worker, tests)."""

    def __init__(self, handler: EventHandler) -> None:
        self.handler = handler

    async def publish(self, event: BranchEvent) -> None:
        await self.handler(event)


class RecordingBroker:
    """Keeps published events in a list. Used by tests that do not need sockets."""

    def __init__(self) -> None:
        self.events: list[BranchEvent] = []

    async def publish(self, event: BranchEvent) -> None:
        self.events.append(event)


_broker: Broker = RedisBroker(redis_client)

# Handlers run only on the worker that published the event (for example Web Push), so their
# side effects happen once. They run in the background after the request.
_local_listeners: list[EventHandler] = []
_background: set[asyncio.Task[None]] = set()


def add_local_listener(handler: EventHandler) -> None:
    _local_listeners.append(handler)


def remove_local_listener(handler: EventHandler) -> None:
    if handler in _local_listeners:
        _local_listeners.remove(handler)


async def drain_local_listeners() -> None:
    """Wait for background listener runs (used at shutdown and in tests)."""
    while _background:
        await asyncio.gather(*list(_background), return_exceptions=True)


def _run_local_listeners(event: BranchEvent) -> None:
    for handler in _local_listeners:
        task = asyncio.create_task(_safe(handler, event))
        _background.add(task)
        task.add_done_callback(_background.discard)


async def _safe(handler: EventHandler, event: BranchEvent) -> None:
    try:
        await handler(event)
    except Exception as exc:  # noqa: BLE001
        logger.warning("local_listener_failed", branch_id=event.branch_id, error=str(exc))


def get_broker() -> Broker:
    return _broker


def set_broker(broker: Broker) -> Broker:
    """Replace the broker and return the previous one."""
    global _broker
    previous, _broker = _broker, broker
    return previous


async def publish(
    branch_id: int,
    service_ids: set[int] | list[int],
    reason: str,
    called: CalledInfo | None = None,
) -> None:
    """Publish a queue change. Never raises: real-time updates must not break a request."""
    event = BranchEvent(
        branch_id=branch_id, service_ids=sorted(set(service_ids)), reason=reason, called=called
    )
    try:
        await _broker.publish(event)
    except Exception as exc:  # noqa: BLE001
        logger.warning("realtime_publish_failed", branch_id=branch_id, error=str(exc))
    _run_local_listeners(event)
