"""Errors raised by device clients (fake today, gRPC on Day 5)."""


class DeviceUnreachableError(Exception):
    """The device could not be contacted (refused, timed out, DNS, ...)."""

    def __init__(self, address: str, reason: str) -> None:
        super().__init__(f"{address}: {reason}")
        self.address = address
        self.reason = reason


class DeviceProtocolError(Exception):
    """The device was reachable but the call failed (INTERNAL, UNIMPLEMENTED, ...)."""

    def __init__(self, address: str, reason: str) -> None:
        super().__init__(f"{address}: {reason}")
        self.address = address
        self.reason = reason
