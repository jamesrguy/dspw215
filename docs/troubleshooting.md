# Troubleshooting

Run any command with `--debug` to see the raw HNAP requests and responses.

## Authentication / connection

**`Login failed` / `AuthenticationError`**
- Wrong PIN. Use the 6-digit PIN from the label (not your Wi-Fi password).
- The device limits rapid logins on some firmware. Wait ~30 s and retry. This
  tool authenticates once and reuses the session, which avoids the limit.

**`Cannot reach <host>` / timeouts**
- Wrong IP. After commissioning the plug moves to a new DHCP address — check the
  router. During commissioning it is at `192.168.0.60`.
- You're not on the same network/subnet as the plug.

## Commissioning

**`commission` returns an `ERROR_*` result**

| Result | Fix |
|--------|-----|
| `ERROR_BAD_RADIOID` | use `--radio RADIO_2.4GHz` |
| `ERROR_BAD_SECURITYTYPE` | pick a valid `--security` (see commissioning.md) |
| `ERROR_ENCRYPTION_NOT_SUPPORTED` | wrong `--encryption` for that security type; try `AES` or `TKIPORAES` |
| `ERROR_BAD_CHANNEL_WIDTH` | leave `--radio`/defaults alone |

**Says `OK` but the plug never appears on my network**
- 2.4 GHz / WPA2 issue: the plug is 2.4 GHz, WPA2-max. For WPA2/WPA3 or
  band-steered single-SSID routers, try `--security WPAORWPA2-PSK --encryption TKIPORAES`
  and ensure a reachable 2.4 GHz WPA2 path.
- Double-check the passphrase (it's sent verbatim).

## Switching

**Relay won't switch (but reads work)**
- This tool always sends `<Controller>1</Controller>`, which the firmware
  requires. If you're using another client, that missing field is the usual
  cause. See `docs/protocol.md`.

## Sensors

**`power`/`energy`/`temp` print `unavailable`**
- `energy` (`GetPMWarningThreshold` → `TotalConsumption`) is sometimes empty on
  a freshly reset plug until it has measured for a while.
- `power` falls back to the unauthenticated `/my_cgi.cgi` endpoint; if that's
  also blocked you'll get `unavailable`.
- Only the DSP-W215 has the power meter; W110/W245 do not.

## MQTT bridge

**`paho-mqtt is not installed`**
- `pip install 'dspw215[mqtt]'`.

**Entities don't appear in Home Assistant**
- The MQTT integration must be configured in HA and pointed at the same broker.
- Watch discovery traffic: `mosquitto_sub -h BROKER -t 'homeassistant/#' -v`.
- Check the bridge log (`--debug`, or `journalctl -u dspw215-mqtt -f`).

**Energy sensor shows `unknown` intermittently**
- Expected if a poll misses the value; `total_increasing` tolerates gaps.
  Increase `--interval` if you're hammering the device.
