# Home Assistant integration

`dspw215` integrates with Home Assistant over MQTT using **MQTT Discovery**, so
you don't edit any HA YAML — the entities appear automatically. This is more
capable than HA's built-in `dlink` integration on these older plugs, which
disables energy reporting in the legacy protocol mode the DSP-W215 needs.

## Prerequisites

- An MQTT broker (e.g. the **Mosquitto broker** add-on).
- The **MQTT integration** configured in Home Assistant and pointed at that broker.
- The plug commissioned onto your LAN (see [commissioning.md](commissioning.md))
  with a known IP (a DHCP reservation is recommended).

## Run the bridge

```bash
pip install 'dspw215[mqtt]'

dspw215 --host 192.168.1.50 --pin 123456 \
        mqtt --broker 192.168.1.10 --mqtt-user ha --mqtt-pass secret
```

Within a few seconds Home Assistant creates one device with four entities:

| Entity | Type | Notes |
|--------|------|-------|
| `switch.<name>_socket` | switch | relay on/off |
| `sensor.<name>_power` | sensor | W, `device_class: power` |
| `sensor.<name>_energy` | sensor | kWh, `device_class: energy`, `state_class: total_increasing` |
| `sensor.<name>_temperature` | sensor | °C |

The device shows model `DSP-W215`, the firmware version, and the MAC.

## Add energy to the Energy dashboard

Settings → Dashboards → **Energy** → *Individual devices* → **Add device** →
pick `sensor.<name>_energy`. Statistics begin accruing on the next hour boundary.

`sensor.<name>_energy` is the plug's own lifetime kWh counter reported as
`total_increasing`, so HA handles counter resets correctly.

## Options

```
dspw215 ... mqtt
  --broker HOST          MQTT broker (env DSPW215_MQTT_BROKER, default localhost)
  --mqtt-port 1883
  --mqtt-user / --mqtt-pass   (env DSPW215_MQTT_USER / DSPW215_MQTT_PASS)
  --mqtt-tls             use TLS to the broker
  --base-topic dspw215   base MQTT topic
  --discovery-prefix homeassistant
  --node-id ID           unique id (default: device MAC)
  --name "Lounge Plug"   friendly device name in HA
  --interval 30          poll seconds
```

### MQTT topics

```
dspw215/<node>/availability   online | offline   (LWT = offline)
dspw215/<node>/state          {"state":"ON","power":42.0,"energy":13.6,"temperature":31.0}
dspw215/<node>/set            ON | OFF            (HA -> plug)
```

## Running 24/7

Use the provided [systemd unit](../systemd/dspw215-mqtt.service):

```bash
sudo cp systemd/dspw215-mqtt.service /etc/systemd/system/
sudo cp systemd/dspw215-mqtt.env /etc/dspw215-mqtt.env   # edit secrets
sudo systemctl enable --now dspw215-mqtt
journalctl -u dspw215-mqtt -f
```

Run one service instance per plug (copy the unit with a different name, or use a
templated unit), each with its own `DSPW215_HOST`.

## Removing the entities

The discovery messages are retained. To make HA forget the device, clear them:

```bash
mosquitto_pub -h BROKER -t 'homeassistant/switch/dspw215_<node>/socket/config' -r -n
# ...repeat for the three sensor config topics
```
