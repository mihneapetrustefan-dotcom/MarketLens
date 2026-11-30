"""
src/execution/adapters/submission_guard.py
----------------------------------------------------
The Phase 25.9E structural stop at the broker boundary.

WHAT IT IS
--------------
A gateway that is the real gateway for every READ -- session, heartbeat,
account, positions, open orders, contracts, quotes, reconciliation --
and that cannot write. `submit_order`, `cancel_order` and `modify_order`
raise `BrokerSubmissionForbidden` carrying a distinctive code, and every
attempt is counted.

WHY A WRAPPER AND NOT A FLAG
--------------------------------
A flag is a convention: every path that submits must remember to read
it. A wrapper is a property of the object the orchestrator holds, so a
path nobody thought of still reaches a method that raises. The loop's
pre-submission mode stops BEFORE calling it; this is the tripwire behind
that stop, and a test that trips it on purpose proves the wire is live.

It never contacts the venue on the write path, so there is nothing to
reconcile afterwards: the exception is raised before any request exists.
"""

from __future__ import annotations

from typing import Any, List

FORBIDDEN_CODE = "PHASE_25_9E_BROKER_SUBMISSION_FORBIDDEN"

#: Venue-writing methods. Anything else is delegated unchanged.
WRITE_METHODS = ("submit_order", "cancel_order", "modify_order")


class BrokerSubmissionForbidden(RuntimeError):
    """A venue write was attempted through the pre-submission gateway."""

    def __init__(self, method: str):
        super().__init__(f"{FORBIDDEN_CODE}: {method} is structurally "
                         f"disabled in Phase 25.9E pre-submission mode")
        self.code = FORBIDDEN_CODE
        self.method = method


class PreSubmissionGateway:
    """Every read of `inner`; no write, ever."""

    #: Read by the loop and by the audit: this gateway cannot submit.
    submission_forbidden = True

    def __init__(self, inner: Any):
        object.__setattr__(self, "inner", inner)
        object.__setattr__(self, "attempts", [])

    def _refuse(self, method: str):
        self.attempts.append(method)
        raise BrokerSubmissionForbidden(method)

    def submit_order(self, *args, **kwargs):
        self._refuse("submit_order")

    def cancel_order(self, *args, **kwargs):
        self._refuse("cancel_order")

    def modify_order(self, *args, **kwargs):
        self._refuse("modify_order")

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def __setattr__(self, name: str, value: Any) -> None:
        # Configuration written to the wrapper reaches the real gateway,
        # so a caller swapping a calendar is not silently ignored.
        if name in ("inner", "attempts"):
            object.__setattr__(self, name, value)
        else:
            setattr(self.inner, name, value)

    @property
    def attempted_writes(self) -> List[str]:
        return list(self.attempts)


# ======================================================================
# Phase 25.9G -- capture-only: guard the TRANSPORT as well
# ======================================================================

#: Transport methods that write to the venue. `reply` is included
#: because answering an IBKR order-confirmation question is what
#: actually places a confirmed order.
TRANSPORT_WRITE_METHODS = ("place_order", "cancel_order", "reply")

#: M02 (QB-161): the only POST endpoints a read-only transport may call
#: through its public `request()`: session upkeep and contract search. Every
#: GET is a read. Anything else -- another POST, any DELETE -- is refused.
READ_ONLY_POST_ENDPOINTS = ("/iserver/auth/status", "/tickle",
                            "/iserver/secdef/search", "/iserver/auth/ssodh/init")
#: Attributes that would hand out the raw HTTP session.
_SEALED_ATTRIBUTES = ("_session", "_ensure_session")


class ReadOnlyTransport:
    """
    Every read of an IBKR transport; no venue write, ever.

    WHY THE GATEWAY GUARD WAS NOT ENOUGH FOR CAPTURE. `PreSubmissionGateway`
    stops `submit_order`, `cancel_order` and `modify_order` at the gateway.
    But the market-data service reads snapshots through
    `gateway.transport` directly, and that object still carried
    `place_order`, `cancel_order` and `reply`. No capture code called
    them; "no code calls it" is a convention, and this phase requires a
    structure. Wrapping the transport closes the second door.
    """

    submission_forbidden = True

    def __init__(self, inner: Any):
        object.__setattr__(self, "inner", inner)
        object.__setattr__(self, "attempts", [])

    def _refuse(self, method: str):
        self.attempts.append(method)
        raise BrokerSubmissionForbidden(method)

    def place_order(self, *args, **kwargs):
        self._refuse("place_order")

    def cancel_order(self, *args, **kwargs):
        self._refuse("cancel_order")

    def reply(self, *args, **kwargs):
        self._refuse("reply")

    def request(self, method: str, endpoint: str, payload=None, params=None):
        """M02 (QB-161): the public escape hatch is allow-listed too."""
        verb = str(method).upper()
        path = str(endpoint).split("?", 1)[0]
        if verb == "GET" or (verb == "POST" and path in READ_ONLY_POST_ENDPOINTS):
            return self.inner.request(method, endpoint, payload=payload, params=params)
        self._refuse(f"request {verb} {path}")

    def __getattr__(self, name: str) -> Any:
        if name in _SEALED_ATTRIBUTES:
            self._refuse(name)
        return getattr(self.inner, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in ("inner", "attempts"):
            object.__setattr__(self, name, value)
        else:
            setattr(self.inner, name, value)


def capture_only(gateway: Any) -> PreSubmissionGateway:
    """
    A gateway that can observe the market and cannot touch it.

    The transport is wrapped first, INSIDE the gateway, so every path
    that reaches the venue -- the gateway's own methods and anything
    holding `gateway.transport` -- meets a guard.
    """
    inner_transport = getattr(gateway, "transport", None)
    if inner_transport is not None and not getattr(
            inner_transport, "submission_forbidden", False):
        gateway.transport = ReadOnlyTransport(inner_transport)
    # M02 (QB-161): the contract resolver captured the ORIGINAL transport at
    # construction; it gets the guarded one as well.
    resolver = getattr(gateway, "resolver", None)
    if resolver is not None and hasattr(resolver, "transport") and \
            not getattr(resolver.transport, "submission_forbidden", False):
        resolver.transport = gateway.transport
    guarded = gateway if getattr(gateway, "submission_forbidden", False) \
        else PreSubmissionGateway(gateway)
    return guarded


def broker_write_attempts(gateway: Any) -> List[str]:
    """Every refused venue write, at either layer, in order."""
    attempts = list(getattr(gateway, "attempts", []) or [])
    transport = getattr(gateway, "transport", None)
    attempts += list(getattr(transport, "attempts", []) or [])
    return attempts
