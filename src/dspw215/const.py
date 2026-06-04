"""Protocol constants for the D-Link DSP-W215 smart plug.

All values here were verified by reverse-engineering the HNAP handler
(``/usr/bin/my_cgi.cgi``) shipped in firmware 1.14/1.24. See ``docs/protocol.md``.
"""

from __future__ import annotations

HNAP_NAMESPACE = "http://purenetworks.com/HNAP1/"
SOAP_ENVELOPE_NS = "http://schemas.xmlsoap.org/soap/envelope/"

DEFAULT_PORT = 80
DEFAULT_USERNAME = "Admin"
DEFAULT_TIMEOUT = 10.0
HNAP_PATH = "/HNAP1/"
MYCGI_PATH = "/my_cgi.cgi"

# Module IDs used by the firmware's HNAP handlers.
MODULE_SOCKET = 1       # relay on/off
MODULE_POWER_METER = 2  # GetCurrentPowerConsumption / GetPMWarningThreshold
MODULE_TEMPERATURE = 3  # GetCurrentTemperature

# Security types accepted by SetWirelessClientSettings (<Type> node).
SECURITY_TYPES = (
    "NONE",
    "WEP-OPEN",
    "WEP-SHARED",
    "WPA-PSK",
    "WPA2-PSK",
    "WPAORWPA2-PSK",
)

# Encryption modes accepted by <Encryption> node.
ENCRYPTION_TYPES = ("NONE", "TKIP", "AES", "TKIPORAES", "WEP-64", "WEP-128")

DEFAULT_RADIO_ID = "RADIO_2.4GHz"

# The plug's address while in out-of-box / AP setup mode.
SETUP_MODE_ADDRESS = "192.168.0.60"
