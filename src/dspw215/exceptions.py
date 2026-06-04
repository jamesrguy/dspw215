"""Exception hierarchy for :mod:`dspw215`."""

from __future__ import annotations


class DSPW215Error(Exception):
    """Base class for all errors raised by this package."""


class CommunicationError(DSPW215Error):
    """The device could not be reached or returned a malformed response."""


class AuthenticationError(DSPW215Error):
    """HNAP login failed (wrong PIN, or device refused the challenge)."""


class CommandError(DSPW215Error):
    """The device accepted the request but returned a non-OK result.

    The firmware's exact error string (e.g. ``ERROR_BAD_RADIOID``,
    ``ERROR_BAD_SECURITYTYPE``) is available as :attr:`result`.
    """

    def __init__(self, action: str, result: str) -> None:
        self.action = action
        self.result = result
        super().__init__(f"{action} returned {result!r}")
