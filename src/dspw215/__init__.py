"""dspw215 — control & monitor the D-Link DSP-W215 smart plug, and bridge it to MQTT/Home Assistant."""

from __future__ import annotations

from .client import DSPW215
from .exceptions import (
    AuthenticationError,
    CommandError,
    CommunicationError,
    DSPW215Error,
)

__version__ = "0.1.0"
__all__ = [
    "DSPW215",
    "DSPW215Error",
    "CommunicationError",
    "AuthenticationError",
    "CommandError",
    "__version__",
]
