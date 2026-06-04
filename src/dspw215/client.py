"""HNAP1 client for the D-Link DSP-W215 smart plug.

Stdlib-only (``urllib``) so the core library has no third-party dependencies.

Authentication model
---------------------
The DSP-W215 (original firmware, e.g. 1.0x) authenticates **once** and then
expects every subsequent request to be signed with the *same* timestamp that
was fixed at login. This is the behaviour pyW215 calls the "legacy protocol".
We follow it: a single :meth:`authenticate` fixes ``timestamp`` and
``private_key``, and all later requests reuse them. On any failure we
transparently re-authenticate once and retry.

    PrivateKey    = HMAC-MD5(key=PublicKey + PIN, msg=Challenge)        .hex().upper()
    LoginPassword = HMAC-MD5(key=PrivateKey,      msg=Challenge)        .hex().upper()
    HNAP_AUTH     = HMAC-MD5(key=PrivateKey, msg=Timestamp+'"'+SoapAction+'"').hex().upper()
                    + " " + Timestamp
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
import xml.etree.ElementTree as ET
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .const import (
    DEFAULT_PORT,
    DEFAULT_RADIO_ID,
    DEFAULT_TIMEOUT,
    DEFAULT_USERNAME,
    ENCRYPTION_TYPES,
    HNAP_NAMESPACE,
    HNAP_PATH,
    MODULE_POWER_METER,
    MODULE_SOCKET,
    MODULE_TEMPERATURE,
    MYCGI_PATH,
    SECURITY_TYPES,
    SOAP_ENVELOPE_NS,
)
from .exceptions import AuthenticationError, CommandError, CommunicationError

_LOGGER = logging.getLogger(__name__)


def _hmac_md5(key: str, msg: str) -> str:
    return hmac.new(key.encode(), msg.encode(), hashlib.md5).hexdigest().upper()


class DSPW215:
    """Synchronous client for one DSP-W215 plug.

    Args:
        host: IP address or hostname of the plug.
        pin: The 6-digit PIN from the device label (this is the password).
        port: HTTP port (default 80).
        username: HNAP username (default ``Admin``).
        timeout: Per-request socket timeout in seconds.
    """

    def __init__(
        self,
        host: str,
        pin: str,
        port: int = DEFAULT_PORT,
        username: str = DEFAULT_USERNAME,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.host = host
        self.port = port
        self.pin = str(pin)
        self.username = username
        self.timeout = timeout
        self._base = f"http://{host}:{port}"
        self._url = f"{self._base}{HNAP_PATH}"
        self._private_key: Optional[str] = None
        self._cookie: Optional[str] = None
        self._timestamp: Optional[str] = None

    # ------------------------------------------------------------------ #
    # Low-level HNAP plumbing
    # ------------------------------------------------------------------ #
    @staticmethod
    def _envelope(action: str, body: str) -> str:
        return (
            '<?xml version="1.0" encoding="utf-8"?>'
            f'<soap:Envelope xmlns:soap="{SOAP_ENVELOPE_NS}">'
            "<soap:Body>"
            f'<{action} xmlns="{HNAP_NAMESPACE}">{body}</{action}>'
            "</soap:Body></soap:Envelope>"
        )

    def _auth_header(self, action: str) -> str:
        assert self._private_key and self._timestamp
        soap_action = f'"{HNAP_NAMESPACE}{action}"'
        digest = _hmac_md5(self._private_key, f"{self._timestamp}{soap_action}")
        return f"{digest} {self._timestamp}"

    def _post(self, action: str, body: str, authenticated: bool) -> ET.Element:
        envelope = self._envelope(action, body)
        headers = {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f'"{HNAP_NAMESPACE}{action}"',
        }
        if authenticated:
            headers["HNAP_AUTH"] = self._auth_header(action)
            headers["Cookie"] = f"uid={self._cookie}"
        _LOGGER.debug("POST %s action=%s body=%s", self._url, action, body)
        req = Request(self._url, data=envelope.encode(), headers=headers)
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            raise CommunicationError(f"HTTP {exc.code} for {action}: {exc.reason}") from exc
        except (URLError, OSError) as exc:
            raise CommunicationError(f"Cannot reach {self.host}: {exc}") from exc
        _LOGGER.debug("RESP %s: %s", action, raw[:400])
        try:
            return ET.fromstring(raw)
        except ET.ParseError as exc:
            raise CommunicationError(f"Malformed XML for {action}: {exc}") from exc

    @staticmethod
    def _text(root: ET.Element, tag: str) -> str:
        for elem in root.iter():
            local = elem.tag.rsplit("}", 1)[-1]
            if local == tag:
                return (elem.text or "").strip()
        return ""

    # ------------------------------------------------------------------ #
    # Authentication
    # ------------------------------------------------------------------ #
    @property
    def authenticated(self) -> bool:
        return self._private_key is not None

    def authenticate(self) -> None:
        """Perform the HNAP challenge/response login. Idempotent-ish: call again to refresh."""
        challenge_body = (
            "<Action>request</Action>"
            f"<Username>{self.username}</Username>"
            "<LoginPassword></LoginPassword>"
            "<Captcha></Captcha>"
        )
        root = self._post("Login", challenge_body, authenticated=False)
        challenge = self._text(root, "Challenge")
        cookie = self._text(root, "Cookie")
        public_key = self._text(root, "PublicKey")
        if not (challenge and cookie and public_key):
            raise AuthenticationError("Device did not return a login challenge")

        self._cookie = cookie
        self._timestamp = str(int(time.time()))
        self._private_key = _hmac_md5(public_key + self.pin, challenge)
        login_password = _hmac_md5(self._private_key, challenge)

        login_body = (
            "<Action>login</Action>"
            f"<Username>{self.username}</Username>"
            f"<LoginPassword>{login_password}</LoginPassword>"
            "<Captcha></Captcha>"
        )
        root = self._post("Login", login_body, authenticated=True)
        result = self._text(root, "LoginResult")
        if result.lower() != "success":
            self._private_key = None
            raise AuthenticationError(
                f"Login failed (result={result!r}). Check the PIN and that the "
                "plug is reachable."
            )
        _LOGGER.info("Authenticated to %s", self.host)

    def _call(self, action: str, body: str = "") -> ET.Element:
        """Send an authenticated action, re-authenticating once on failure."""
        if not self.authenticated:
            self.authenticate()
        try:
            return self._post(action, body, authenticated=True)
        except CommunicationError:
            _LOGGER.debug("%s failed; re-authenticating and retrying", action)
            self._private_key = None
            self.authenticate()
            return self._post(action, body, authenticated=True)

    @staticmethod
    def _require_ok(root: ET.Element, action: str) -> ET.Element:
        result = DSPW215._text(root, f"{action}Result")
        if result and result.upper() != "OK":
            raise CommandError(action, result)
        return root

    # ------------------------------------------------------------------ #
    # Device information
    # ------------------------------------------------------------------ #
    def get_device_info(self) -> dict:
        """Return identity fields used for Home Assistant device registration."""
        root = self._call("GetDeviceSettings")
        return {
            "model": self._text(root, "ModelName") or "DSP-W215",
            "device_name": self._text(root, "DeviceName"),
            "vendor": self._text(root, "VendorName") or "D-Link",
            "firmware": self._text(root, "FirmwareVersion"),
            "hardware": self._text(root, "HardwareVersion"),
            "mac": self._text(root, "DeviceMacId"),
        }

    # ------------------------------------------------------------------ #
    # Relay (switch)
    # ------------------------------------------------------------------ #
    def get_state(self) -> bool:
        """Return ``True`` if the socket relay is on."""
        body = f"<ModuleID>{MODULE_SOCKET}</ModuleID>"
        root = self._call("GetSocketSettings", body)
        return self._text(root, "OPStatus").lower() == "true"

    def set_state(self, on: bool) -> None:
        """Turn the socket relay on or off.

        The ``<Controller>1</Controller>`` field is required by this firmware;
        omitting it (as some clients do in "non-legacy" mode) is a no-op.
        """
        body = (
            f"<ModuleID>{MODULE_SOCKET}</ModuleID>"
            "<NickName>Socket 1</NickName>"
            "<Description>Socket 1</Description>"
            f"<OPStatus>{'true' if on else 'false'}</OPStatus>"
            "<Controller>1</Controller>"
        )
        root = self._call("SetSocketSettings", body)
        self._require_ok(root, "SetSocketSettings")

    def toggle(self) -> bool:
        """Flip the relay; return the new state."""
        new_state = not self.get_state()
        self.set_state(new_state)
        return new_state

    # ------------------------------------------------------------------ #
    # Sensors
    # ------------------------------------------------------------------ #
    def get_power(self) -> Optional[float]:
        """Instantaneous power draw in watts (``None`` if unavailable)."""
        body = f"<ModuleID>{MODULE_POWER_METER}</ModuleID>"
        try:
            root = self._call("GetCurrentPowerConsumption", body)
            value = self._text(root, "CurrentConsumption")
            if value:
                return float(value)
        except (CommunicationError, CommandError, ValueError):
            _LOGGER.debug("HNAP power read failed, trying my_cgi fallback")
        return self._power_via_mycgi()

    def get_total_consumption(self) -> Optional[float]:
        """Lifetime energy counter in kWh (``None`` if unavailable).

        Suitable for the Home Assistant Energy dashboard
        (``state_class: total_increasing``).
        """
        body = f"<ModuleID>{MODULE_POWER_METER}</ModuleID>"
        try:
            root = self._call("GetPMWarningThreshold", body)
            value = self._text(root, "TotalConsumption")
            if value and value.upper() != "N/A":
                return float(value)
        except (CommunicationError, CommandError, ValueError):
            _LOGGER.debug("Total consumption read failed")
        return None

    def get_temperature(self) -> Optional[float]:
        """Internal temperature in °C (``None`` if unavailable)."""
        body = f"<ModuleID>{MODULE_TEMPERATURE}</ModuleID>"
        try:
            root = self._call("GetCurrentTemperature", body)
            value = self._text(root, "CurrentTemperature")
            if value:
                return float(value)
        except (CommunicationError, CommandError, ValueError):
            _LOGGER.debug("Temperature read failed")
        return None

    def _power_via_mycgi(self) -> Optional[float]:
        """Unauthenticated power read via ``/my_cgi.cgi`` ('Meter Watt')."""
        url = f"{self._base}{MYCGI_PATH}"
        req = Request(url, data=b"request=create_chklst")
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                text = resp.read().decode("utf-8", errors="replace")
        except (URLError, OSError) as exc:
            _LOGGER.debug("my_cgi power read failed: %s", exc)
            return None
        for line in text.splitlines():
            if line.startswith("Meter Watt:"):
                try:
                    return float(line.split(":", 1)[1].strip())
                except ValueError:
                    return None
        return None

    def read_all(self) -> dict:
        """Return a snapshot dict: ``state`` (bool), ``power_w``, ``energy_kwh``, ``temperature_c``."""
        return {
            "state": self.get_state(),
            "power_w": self.get_power(),
            "energy_kwh": self.get_total_consumption(),
            "temperature_c": self.get_temperature(),
        }

    # ------------------------------------------------------------------ #
    # Maintenance / commissioning
    # ------------------------------------------------------------------ #
    def reboot(self) -> None:
        self._require_ok(self._call("Reboot"), "Reboot")

    def scan_networks(self) -> list[dict]:
        """Trigger a site survey and return the list of visible APs."""
        body = f"<RadioID>{DEFAULT_RADIO_ID}</RadioID>"
        self._call("SetTriggerWirelessSiteSurvey", body)
        time.sleep(3)
        root = self._call("GetSiteSurvey", body)
        networks: list[dict] = []
        for info in root.iter():
            if info.tag.rsplit("}", 1)[-1] in ("APStatInfo", "WirelessApInfo"):
                net = {
                    child.tag.rsplit("}", 1)[-1]: (child.text or "").strip()
                    for child in info
                }
                networks.append(net)
        return networks

    def configure_wifi(
        self,
        ssid: str,
        password: str,
        security: str = "WPA2-PSK",
        encryption: str = "AES",
        radio_id: str = DEFAULT_RADIO_ID,
    ) -> None:
        """Join the plug to a Wi-Fi network (run while in setup/AP mode).

        Field schema verified against the firmware's SetWirelessClientSettings
        handler. ``password`` is the **plaintext** passphrase. After an OK the
        plug reboots and joins the target network with a new DHCP address.
        """
        security = security.upper()
        encryption = encryption.upper()
        if security not in SECURITY_TYPES:
            raise ValueError(f"security must be one of {SECURITY_TYPES}")
        if encryption not in ENCRYPTION_TYPES:
            raise ValueError(f"encryption must be one of {ENCRYPTION_TYPES}")
        body = (
            f"<RadioID>{radio_id}</RadioID>"
            "<Enabled>true</Enabled>"
            f"<SSID>{ssid}</SSID>"
            "<ESSID></ESSID>"
            "<ChannelWidth>0</ChannelWidth>"
            f"<Type>{security}</Type>"
            f"<Encryption>{encryption}</Encryption>"
            f"<Key>{password}</Key>"
        )
        root = self._call("SetWirelessClientSettings", body)
        self._require_ok(root, "SetWirelessClientSettings")
