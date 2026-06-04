"""Command-line interface for the DSP-W215.

Connection settings can come from flags or environment variables:

    DSPW215_HOST, DSPW215_PIN, DSPW215_PORT

Examples
--------
    dspw215 --host 192.168.1.50 --pin 123456 info
    dspw215 on
    dspw215 read --json
    dspw215 --host 192.168.0.60 --pin 123456 commission --ssid Home --password secret
    dspw215 mqtt --broker 192.168.1.10 --mqtt-user ha --mqtt-pass pw
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from typing import Optional

from . import __version__
from .client import DSPW215
from .const import (
    DEFAULT_PORT,
    DEFAULT_RADIO_ID,
    ENCRYPTION_TYPES,
    SECURITY_TYPES,
)
from .exceptions import DSPW215Error

_LOGGER = logging.getLogger("dspw215")


def _build_client(args: argparse.Namespace) -> DSPW215:
    host = args.host or os.environ.get("DSPW215_HOST")
    pin = args.pin or os.environ.get("DSPW215_PIN")
    port = args.port or int(os.environ.get("DSPW215_PORT", DEFAULT_PORT))
    if not host or not pin:
        raise SystemExit(
            "error: --host and --pin are required (or set DSPW215_HOST / DSPW215_PIN)"
        )
    return DSPW215(host, pin, port=port, timeout=args.timeout)


def _add_connection_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--host", help="device IP/hostname (env DSPW215_HOST)")
    p.add_argument("--pin", help="6-digit PIN from the label (env DSPW215_PIN)")
    p.add_argument("--port", type=int, help=f"HTTP port (default {DEFAULT_PORT})")
    p.add_argument("--timeout", type=float, default=10.0, help="request timeout (s)")
    p.add_argument("--debug", action="store_true", help="verbose logging")


# --------------------------------------------------------------------------- #
# Sub-command handlers
# --------------------------------------------------------------------------- #
def _cmd_info(client: DSPW215, args) -> int:
    info = client.get_device_info()
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        for key, value in info.items():
            print(f"{key:12}: {value}")
    return 0


def _cmd_state(client: DSPW215, args) -> int:
    print("ON" if client.get_state() else "OFF")
    return 0


def _cmd_on(client: DSPW215, args) -> int:
    client.set_state(True)
    print("ON")
    return 0


def _cmd_off(client: DSPW215, args) -> int:
    client.set_state(False)
    print("OFF")
    return 0


def _cmd_toggle(client: DSPW215, args) -> int:
    print("ON" if client.toggle() else "OFF")
    return 0


def _cmd_power(client: DSPW215, args) -> int:
    value = client.get_power()
    print("unavailable" if value is None else f"{value:g} W")
    return 0 if value is not None else 1


def _cmd_energy(client: DSPW215, args) -> int:
    value = client.get_total_consumption()
    print("unavailable" if value is None else f"{value:g} kWh")
    return 0 if value is not None else 1


def _cmd_temp(client: DSPW215, args) -> int:
    value = client.get_temperature()
    print("unavailable" if value is None else f"{value:g} °C")
    return 0 if value is not None else 1


def _cmd_read(client: DSPW215, args) -> int:
    snap = client.read_all()
    if args.json:
        print(json.dumps(snap))
    else:
        print(f"state       : {'ON' if snap['state'] else 'OFF'}")
        print(f"power_w     : {snap['power_w']}")
        print(f"energy_kwh  : {snap['energy_kwh']}")
        print(f"temperature : {snap['temperature_c']}")
    return 0


def _cmd_scan(client: DSPW215, args) -> int:
    nets = client.scan_networks()
    if args.json:
        print(json.dumps(nets, indent=2))
        return 0
    if not nets:
        print("no networks found")
        return 1
    for net in nets:
        ssid = net.get("SSID", "?")
        sec = net.get("SecurityType", "?")
        sig = net.get("SignalStrength", "?")
        print(f"{ssid:32} {sec:16} signal={sig}")
    return 0


def _cmd_reboot(client: DSPW215, args) -> int:
    client.reboot()
    print("reboot requested")
    return 0


def _cmd_commission(client: DSPW215, args) -> int:
    print(
        f"Commissioning: SSID={args.ssid!r} security={args.security}/{args.encryption}"
    )
    client.configure_wifi(
        args.ssid,
        args.password,
        security=args.security,
        encryption=args.encryption,
        radio_id=args.radio,
    )
    print(
        "OK — the plug accepted the settings and will reboot to join the network.\n"
        "It will get a new DHCP address; find it on your router, then use that\n"
        "IP (still with the same PIN) for control and the MQTT bridge."
    )
    return 0


def _cmd_mqtt(client: DSPW215, args) -> int:
    from .mqtt_bridge import BridgeConfig, run_bridge  # lazy: optional dependency

    cfg = BridgeConfig(
        broker=args.broker or os.environ.get("DSPW215_MQTT_BROKER", "localhost"),
        port=args.mqtt_port,
        username=args.mqtt_user or os.environ.get("DSPW215_MQTT_USER"),
        password=args.mqtt_pass or os.environ.get("DSPW215_MQTT_PASS"),
        base_topic=args.base_topic,
        discovery_prefix=args.discovery_prefix,
        node_id=args.node_id,
        device_name=args.name,
        poll_interval=args.interval,
        tls=args.mqtt_tls,
    )
    return run_bridge(client, cfg)


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dspw215",
        description="Control and monitor a D-Link DSP-W215 smart plug.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, handler, help_text, *, json_opt=False):
        sp = sub.add_parser(name, help=help_text)
        _add_connection_args(sp)
        if json_opt:
            sp.add_argument("--json", action="store_true", help="machine-readable JSON")
        sp.set_defaults(func=handler)
        return sp

    add("info", _cmd_info, "show device identity", json_opt=True)
    add("state", _cmd_state, "print relay state (ON/OFF)")
    add("on", _cmd_on, "turn the socket on")
    add("off", _cmd_off, "turn the socket off")
    add("toggle", _cmd_toggle, "toggle the socket")
    add("power", _cmd_power, "print instantaneous power (W)")
    add("energy", _cmd_energy, "print lifetime energy (kWh)")
    add("temp", _cmd_temp, "print internal temperature (°C)")
    add("read", _cmd_read, "print a full sensor snapshot", json_opt=True)
    add("scan", _cmd_scan, "scan for Wi-Fi networks", json_opt=True)
    add("reboot", _cmd_reboot, "reboot the device")

    sp = add("commission", _cmd_commission, "join the plug to a Wi-Fi network (setup mode)")
    sp.add_argument("--ssid", required=True, help="target network name")
    sp.add_argument("--password", required=True, help="plaintext Wi-Fi passphrase")
    sp.add_argument("--security", default="WPA2-PSK", choices=SECURITY_TYPES)
    sp.add_argument("--encryption", default="AES", choices=ENCRYPTION_TYPES)
    sp.add_argument("--radio", default=DEFAULT_RADIO_ID, help="radio id")

    sp = add("mqtt", _cmd_mqtt, "run the Home Assistant MQTT bridge (foreground)")
    sp.add_argument("--broker", help="MQTT broker host (env DSPW215_MQTT_BROKER)")
    sp.add_argument("--mqtt-port", type=int, default=1883)
    sp.add_argument("--mqtt-user", help="MQTT username (env DSPW215_MQTT_USER)")
    sp.add_argument("--mqtt-pass", help="MQTT password (env DSPW215_MQTT_PASS)")
    sp.add_argument("--mqtt-tls", action="store_true", help="use TLS to the broker")
    sp.add_argument("--base-topic", default="dspw215", help="base MQTT topic")
    sp.add_argument("--discovery-prefix", default="homeassistant",
                    help="HA discovery prefix")
    sp.add_argument("--node-id", help="unique node id (default: device MAC)")
    sp.add_argument("--name", help="friendly device name in Home Assistant")
    sp.add_argument("--interval", type=float, default=30.0,
                    help="poll interval seconds (default 30)")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if getattr(args, "debug", False) else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        client = _build_client(args)
        return args.func(client, args)
    except DSPW215Error as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
