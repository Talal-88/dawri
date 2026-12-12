"""Real-time latency probe: time from "call next" to the update on customers' ticket pages.

1. `--connections` customers join the queue over HTTP and each opens its ticket WebSocket,
   exactly like the ticket page does.
2. A staff member opens a counter and calls the next customer `--calls` times.
3. For every call, each open socket's first `ticket.updated` after the request was sent is one
   latency sample. After each call the customer is served and completed, and the probe waits
   until the sockets are quiet before the next call, so updates are never mixed up.

The clock is time.perf_counter() in this one process, so client and timing share a clock. The
probe runs on the same machine as the stack; samples include the HTTP request, the database
commit, Redis pub/sub, the fan-out and the network hop through nginx.

    uv run python -m dawri_load.ws_latency --connections 1000 --json results/ws-1000.json
"""

import argparse
import asyncio
import contextlib
import json
import random
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from dawri_load.stats import percentile

API = "/api/v1"


@dataclass
class Socket:
    ticket_id: int
    connection: ClientConnection | None = None
    updates: list[float] = field(default_factory=list)  # perf_counter() of each ticket.updated
    closed: bool = False


def latency_samples(
    t0: float, baselines: dict[int, int], sockets: list[Socket]
) -> tuple[list[float], int]:
    """Milliseconds from t0 to each socket's first update after its baseline, and the misses."""
    samples: list[float] = []
    missed = 0
    for sock in sockets:
        before = baselines[sock.ticket_id]
        if len(sock.updates) > before:
            samples.append((sock.updates[before] - t0) * 1000)
        else:
            missed += 1
    return samples, missed


def all_updated(sockets: list[Socket], baselines: dict[int, int]) -> bool:
    """Every socket got an update after its baseline (or is closed and never will)."""
    return all(len(s.updates) > baselines[s.ticket_id] or s.closed for s in sockets)


async def read_messages(sock: Socket, connection: ClientConnection) -> None:
    """Record every ticket update and answer the server's heartbeat."""
    try:
        async for raw in connection:
            received = time.perf_counter()
            message = json.loads(raw)
            if message.get("type") == "ticket.updated":
                sock.updates.append(received)
            elif message.get("type") == "ping":
                await connection.send(json.dumps({"type": "pong"}))
    except WebSocketException:
        pass
    finally:
        sock.closed = True


async def wait_until(condition: Callable[[], bool], seconds: float, step: float = 0.005) -> bool:
    """Poll `condition` until it is true (True) or `seconds` pass (False)."""
    deadline = time.perf_counter() + seconds
    while not condition():
        if time.perf_counter() > deadline:
            return False
        await asyncio.sleep(step)
    return True


async def wait_quiet(sockets: list[Socket], quiet: float, seconds: float) -> None:
    """Wait until no socket received an update for `quiet` seconds (at most `seconds`)."""
    deadline = time.perf_counter() + seconds
    seen = sum(len(s.updates) for s in sockets)
    last_change = time.perf_counter()
    while time.perf_counter() < deadline:
        await asyncio.sleep(0.05)
        total = sum(len(s.updates) for s in sockets)
        if total != seen:
            seen, last_change = total, time.perf_counter()
        elif time.perf_counter() - last_change >= quiet:
            return


async def staff_login(
    http: httpx.AsyncClient, email: str, password: str
) -> tuple[dict[str, str], dict[str, Any]]:
    """Log in, start working at the counter with the most services and return it."""
    response = await http.post(f"{API}/auth/login", json={"email": email, "password": password})
    response.raise_for_status()
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    branch = (await http.get(f"{API}/staff/branch", headers=headers)).json()
    counter: dict[str, Any] = max(branch["counters"], key=lambda c: len(c["services"]))
    started = await http.post(
        f"{API}/staff/sessions", json={"counter_id": counter["id"]}, headers=headers
    )
    if started.status_code not in (201, 409):
        started.raise_for_status()
    return headers, counter


async def join_customers(
    http: httpx.AsyncClient, slug: str, service_ids: list[int], count: int
) -> list[tuple[int, str]]:
    limit = asyncio.Semaphore(50)

    async def join_one() -> tuple[int, str]:
        async with limit:
            response = await http.post(
                f"{API}/branches/{slug}/tickets", json={"service_id": random.choice(service_ids)}
            )
            response.raise_for_status()
            body = response.json()
            return body["ticket"]["id"], body["token"]

    return await asyncio.gather(*(join_one() for _ in range(count)))


async def open_sockets(ws_base: str, tickets: list[tuple[int, str]]) -> list[Socket]:
    limit = asyncio.Semaphore(100)
    sockets = [Socket(ticket_id) for ticket_id, _ in tickets]

    async def open_one(sock: Socket, token: str) -> None:
        async with limit:
            try:
                sock.connection = await connect(
                    f"{ws_base}/ws/tickets/{sock.ticket_id}?token={token}", open_timeout=30
                )
            except (OSError, TimeoutError, WebSocketException):
                sock.closed = True

    await asyncio.gather(
        *(open_one(s, token) for s, (_, token) in zip(sockets, tickets, strict=True))
    )
    return sockets


async def run(args: argparse.Namespace) -> dict[str, Any]:
    ws_base = args.base.replace("http://", "ws://").replace("https://", "wss://")
    async with httpx.AsyncClient(base_url=args.base, timeout=30) as http:
        headers, counter = await staff_login(http, args.staff_email, args.staff_password)
        service_ids = [s["id"] for s in counter["services"]]
        tickets = await join_customers(http, args.slug, service_ids, args.connections)
        sockets = await open_sockets(ws_base, tickets)
        connected = [s for s in sockets if s.connection is not None]
        readers = [
            asyncio.create_task(read_messages(s, s.connection))
            for s in connected
            if s.connection is not None
        ]
        # Every socket gets a snapshot on connect; wait for all of them, then for silence.
        await wait_until(lambda: all(s.updates or s.closed for s in connected), seconds=60)
        await wait_quiet(connected, quiet=1.0, seconds=30)

        samples: list[float] = []
        slowest_per_call: list[float] = []
        missed = 0
        for _ in range(args.calls):
            listening = [s for s in connected if not s.closed]
            baselines = {s.ticket_id: len(s.updates) for s in listening}
            t0 = time.perf_counter()
            response = await http.post(f"{API}/staff/call-next", headers=headers)
            response.raise_for_status()
            ticket = response.json()["ticket"]
            await wait_until(partial(all_updated, listening, baselines), seconds=args.timeout)
            call_samples, call_missed = latency_samples(t0, baselines, listening)
            samples += call_samples
            missed += call_missed
            if call_samples:
                slowest_per_call.append(max(call_samples))
            if ticket is not None:
                for action in ("serve", "complete"):
                    await http.post(f"{API}/staff/tickets/{ticket['id']}/{action}", headers=headers)
            await wait_quiet(connected, quiet=0.5, seconds=30)

        still_open = sum(1 for s in connected if not s.closed)
        for sock in connected:
            if sock.connection is not None:
                await sock.connection.close()
        for reader in readers:
            reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reader

    if not samples:
        raise SystemExit("No latency samples: no socket received an update.")
    return {
        "connections_requested": args.connections,
        "connections_opened": len(connected),
        "connections_open_at_end": still_open,
        "calls": args.calls,
        "samples": len(samples),
        "missed": missed,
        "p50_ms": round(percentile(samples, 50), 1),
        "p95_ms": round(percentile(samples, 95), 1),
        "p99_ms": round(percentile(samples, 99), 1),
        "max_ms": round(max(samples), 1),
        "mean_ms": round(statistics.fmean(samples), 1),
        "slowest_socket_per_call_p50_ms": round(percentile(slowest_per_call, 50), 1),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ws_latency", description=__doc__)
    parser.add_argument("--base", default="http://localhost:8080", help="web app URL (nginx)")
    parser.add_argument("--slug", default="demo")
    parser.add_argument("--connections", type=int, default=500)
    parser.add_argument("--calls", type=int, default=20)
    parser.add_argument("--timeout", type=float, default=10.0, help="seconds to wait per call")
    parser.add_argument("--staff-email", default="staff2@dawri.test")
    parser.add_argument("--staff-password", default="DawriStaff-2026")
    parser.add_argument("--json", type=Path, help="also write the result to this JSON file")
    args = parser.parse_args(argv)

    result = asyncio.run(run(args))
    print(json.dumps(result, indent=2))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
