"""Per-device async locks.

Configuration pushes (and, on Day 6, reconciliation) for one device must not
run at the same time, otherwise two version numbers could race.
"""
import asyncio
from weakref import WeakKeyDictionary

_locks: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[int, asyncio.Lock]] = WeakKeyDictionary()


def device_lock(device_pk: int) -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    per_loop = _locks.setdefault(loop, {})
    return per_loop.setdefault(device_pk, asyncio.Lock())
