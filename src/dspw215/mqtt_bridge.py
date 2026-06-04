"""MQTT bridge with Home Assistant MQTT Discovery for the DSP-W215.

Publishes a ``switch`` plus ``power``/``energy``/``temperature`` sensors, polls
the device on an interval, and accepts ON/OFF commands. Requires ``paho-mqtt``
(install the ``[mqtt]`` extra).

Topics (``base`` defaults to ``dspw215``, ``node`` defaults to the device MAC):

    {base}/{node}/availability   -> "online" / "offline"  (LWT = offline)
    {base}/{node}/state          -> JSON {state, power, energy, temperature}
    {base}/{node}/set            <- "ON" / "OFF"

Discovery configs are published retained under ``{discovery_prefix}`` so Home
Assistant auto-creates the entities (and removes them if you clear the topics).
"""

from __future__ import annotations

import json
import logging
import signal
import threading
from dataclasses import dataclass
from typing import Optional

from . import __version__
from .client import DSPW215
from .exceptions import DSPW215Error

_LOGGER = logging.getLogger("dspw215.mqtt")

try:
    import paho.mqtt.client as mqtt

    _HAVE_PAHO = True
except ImportError:  # pragma: no cover - exercised only without the extra
    _HAVE_PAHO = False


@dataclass
class BridgeConfig:
    broker: str = "localhost"
    port: int = 1883
    username: Optional[str] = None
    password: Optional[str] = None
    base_topic: str = "dspw215"
    discovery_prefix: str = "homeassistant"
    node_id: Optional[str] = None
    device_name: Optional[str] = None
    poll_interval: float = 30.0
    tls: bool = False


def _slug(value: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in value).strip("_").lower()


class Bridge:
    def __init__(self, client: DSPW215, cfg: BridgeConfig) -> None:
        if not _HAVE_PAHO:
            raise DSPW215Error(
                "paho-mqtt is not installed. Install with: pip install 'dspw215[mqtt]'"
            )
        self.client = client
        self.cfg = cfg
        self._stop = threading.Event()
        self._info: dict = {}
        self.node_id = ""
        self.base = ""
        self._mqtt: "mqtt.Client" = None  # type: ignore[assignment]

    # -- topic helpers ----------------------------------------------------- #
    @property
    def t_availability(self) -> str:
        return f"{self.base}/availability"

    @property
    def t_state(self) -> str:
        return f"{self.base}/state"

    @property
    def t_set(self) -> str:
        return f"{self.base}/set"

    # -- lifecycle --------------------------------------------------------- #
    def run(self) -> int:
        # Identify the device first (also validates PIN/connectivity).
        self.client.authenticate()
        self._info = self.client.get_device_info()
        mac = self._info.get("mac") or ""
        self.node_id = self.cfg.node_id or _slug(mac) or _slug(self.client.host)
        self.base = f"{self.cfg.base_topic}/{self.node_id}"
        if not self.cfg.device_name:
            self.cfg.device_name = self._info.get("device_name") or "DSP-W215"
        _LOGGER.info("Device %s (%s) -> node_id=%s", self._info.get("model"), mac, self.node_id)

        self._mqtt = self._make_mqtt_client()
        self._mqtt.will_set(self.t_availability, "offline", qos=1, retain=True)
        if self.cfg.username:
            self._mqtt.username_pw_set(self.cfg.username, self.cfg.password)
        if self.cfg.tls:
            self._mqtt.tls_set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: self._stop.set())

        _LOGGER.info("Connecting to MQTT %s:%s", self.cfg.broker, self.cfg.port)
        self._mqtt.connect(self.cfg.broker, self.cfg.port, keepalive=60)
        self._mqtt.loop_start()

        try:
            while not self._stop.is_set():
                self._poll_and_publish()
                self._stop.wait(self.cfg.poll_interval)
        finally:
            self._shutdown()
        return 0

    def _make_mqtt_client(self) -> "mqtt.Client":
        client_id = f"dspw215-{self.node_id}"
        try:  # paho-mqtt >= 2.0
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        except (AttributeError, TypeError):  # paho-mqtt 1.x
            c = mqtt.Client(client_id=client_id)
        c.on_connect = self._on_connect
        c.on_message = self._on_message
        return c

    def _shutdown(self) -> None:
        _LOGGER.info("Shutting down")
        try:
            self._mqtt.publish(self.t_availability, "offline", qos=1, retain=True)
            self._mqtt.loop_stop()
            self._mqtt.disconnect()
        except Exception:  # pragma: no cover - best effort
            pass

    # -- MQTT callbacks ---------------------------------------------------- #
    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        _LOGGER.info("MQTT connected (%s)", reason_code)
        client.subscribe(self.t_set, qos=1)
        client.publish(self.t_availability, "online", qos=1, retain=True)
        self._publish_discovery()

    def _on_message(self, client, userdata, msg) -> None:
        payload = msg.payload.decode("utf-8", "replace").strip().upper()
        _LOGGER.info("Command %s -> %s", msg.topic, payload)
        if payload not in ("ON", "OFF"):
            return
        try:
            self.client.set_state(payload == "ON")
            self._poll_and_publish()  # reflect new state immediately
        except DSPW215Error as exc:
            _LOGGER.error("Failed to set state: %s", exc)

    # -- discovery & state ------------------------------------------------- #
    def _device_block(self) -> dict:
        block = {
            "identifiers": [f"dspw215_{self.node_id}"],
            "name": self.cfg.device_name,
            "model": self._info.get("model") or "DSP-W215",
            "manufacturer": self._info.get("vendor") or "D-Link",
        }
        if self._info.get("firmware"):
            block["sw_version"] = self._info["firmware"]
        if self._info.get("mac"):
            block["connections"] = [["mac", self._info["mac"]]]
        return block

    def _publish_discovery(self) -> None:
        device = self._device_block()
        origin = {"name": "dspw215", "sw_version": __version__}
        avail = {
            "availability_topic": self.t_availability,
            "payload_available": "online",
            "payload_not_available": "offline",
        }
        common = {"device": device, "origin": origin, "state_topic": self.t_state, **avail}

        entities = {
            ("switch", "socket"): {
                "name": "Socket",
                "command_topic": self.t_set,
                "value_template": "{{ value_json.state }}",
                "payload_on": "ON",
                "payload_off": "OFF",
                "icon": "mdi:power-socket",
            },
            ("sensor", "power"): {
                "name": "Power",
                "device_class": "power",
                "unit_of_measurement": "W",
                "state_class": "measurement",
                "value_template": "{{ value_json.power | default('') }}",
            },
            ("sensor", "energy"): {
                "name": "Energy",
                "device_class": "energy",
                "unit_of_measurement": "kWh",
                "state_class": "total_increasing",
                "value_template": "{{ value_json.energy | default('') }}",
            },
            ("sensor", "temperature"): {
                "name": "Temperature",
                "device_class": "temperature",
                "unit_of_measurement": "°C",
                "state_class": "measurement",
                "value_template": "{{ value_json.temperature | default('') }}",
            },
        }
        for (component, key), payload in entities.items():
            payload = {**common, **payload, "unique_id": f"dspw215_{self.node_id}_{key}"}
            topic = f"{self.cfg.discovery_prefix}/{component}/dspw215_{self.node_id}/{key}/config"
            self._mqtt.publish(topic, json.dumps(payload), qos=1, retain=True)
        _LOGGER.info("Published Home Assistant discovery for %d entities", len(entities))

    def _poll_and_publish(self) -> None:
        try:
            snap = self.client.read_all()
        except DSPW215Error as exc:
            _LOGGER.warning("Poll failed, marking offline: %s", exc)
            self._mqtt.publish(self.t_availability, "offline", qos=1, retain=True)
            return
        payload = {"state": "ON" if snap["state"] else "OFF"}
        if snap["power_w"] is not None:
            payload["power"] = snap["power_w"]
        if snap["energy_kwh"] is not None:
            payload["energy"] = snap["energy_kwh"]
        if snap["temperature_c"] is not None:
            payload["temperature"] = snap["temperature_c"]
        self._mqtt.publish(self.t_availability, "online", qos=1, retain=True)
        self._mqtt.publish(self.t_state, json.dumps(payload), qos=1, retain=True)
        _LOGGER.debug("Published state %s", payload)


def run_bridge(client: DSPW215, cfg: BridgeConfig) -> int:
    """Entry point used by the CLI ``mqtt`` sub-command."""
    return Bridge(client, cfg).run()
