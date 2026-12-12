import asyncio

from dawri_load.ws_latency import Socket, latency_samples, wait_quiet, wait_until


def test_latency_is_the_first_update_after_the_call() -> None:
    sockets = [Socket(1, updates=[0.5, 10.020, 10.5]), Socket(2, updates=[0.4]), Socket(3)]
    baselines = {1: 1, 2: 1, 3: 0}
    samples, missed = latency_samples(10.0, baselines, sockets)
    assert [round(s, 3) for s in samples] == [20.0]  # socket 1: 10.020 - 10.0 seconds
    assert missed == 2


def test_wait_until_reports_a_timeout() -> None:
    assert asyncio.run(wait_until(lambda: True, seconds=0.1))
    assert not asyncio.run(wait_until(lambda: False, seconds=0.05))


def test_wait_quiet_returns_once_nothing_arrives() -> None:
    sockets = [Socket(1, updates=[1.0])]

    async def scenario() -> float:
        loop = asyncio.get_running_loop()
        started = loop.time()
        await wait_quiet(sockets, quiet=0.1, seconds=5)
        return loop.time() - started

    assert asyncio.run(scenario()) < 1
