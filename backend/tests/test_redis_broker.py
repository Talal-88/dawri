"""Redis pub/sub delivers every event to every subscribed worker."""

import asyncio
import contextlib
import os

import pytest
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.realtime.broker import RedisBroker
from app.realtime.events import BranchEvent

pytestmark = pytest.mark.integration


@pytest.fixture
async def redis() -> Redis:
    client: Redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        await client.ping()
    except RedisError:
        await client.aclose()
        if os.environ.get("REQUIRE_DB") == "1":
            raise
        pytest.skip("Redis is not reachable")
    return client


async def test_two_workers_receive_every_event(redis: Redis) -> None:
    received: dict[str, list[BranchEvent]] = {"worker_1": [], "worker_2": []}
    events = [BranchEvent(branch_id=900 + i, service_ids=[i], reason="join") for i in range(10)]
    all_received = asyncio.Event()
    tasks = []
    for name in received:
        worker = RedisBroker(redis)
        ready = asyncio.Event()

        async def handler(event: BranchEvent, name: str = name) -> None:
            received[name].append(event)
            if all(len(r) == len(events) for r in received.values()):
                all_received.set()

        tasks.append(asyncio.create_task(worker.listen(handler, ready)))
        await asyncio.wait_for(ready.wait(), 5)

    try:
        for event in events:
            await RedisBroker(redis).publish(event)
        await asyncio.wait_for(all_received.wait(), 5)
    finally:
        for task in tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        await redis.aclose()

    assert received["worker_1"] == events
    assert received["worker_2"] == events


async def test_bad_messages_are_ignored(redis: Redis) -> None:
    received: list[BranchEvent] = []
    ready = asyncio.Event()
    got_one = asyncio.Event()

    async def handler(event: BranchEvent) -> None:
        received.append(event)
        got_one.set()

    task = asyncio.create_task(RedisBroker(redis).listen(handler, ready))
    try:
        await asyncio.wait_for(ready.wait(), 5)
        await redis.publish("branch:1", "not json")
        good = BranchEvent(branch_id=1, reason="join")
        await RedisBroker(redis).publish(good)
        await asyncio.wait_for(got_one.wait(), 5)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await redis.aclose()

    assert received == [good]
