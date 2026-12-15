"""Per-device async locks.

Configuration pushes (and, on Day 6, reconciliation) for one device must not
run at the same time, otherwise two version numbers could race.
"""
import asyncio

_locks: dict[int, asyncio.Lock] = {}


def device_lock(device_pk: int) -> asyncio.Lock:
    return _locks.setdefault(device_pk, asyncio.Lock())
