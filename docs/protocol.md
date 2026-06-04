# DSP-W215 HNAP protocol notes

These notes were derived by reverse-engineering the DSP-W215 firmware (the HNAP
handler binary `/usr/bin/my_cgi.cgi`, hardware rev A1, firmware 1.14/1.24). They
explain the choices made in this library. They are not official D-Link docs.

## Transport

- Endpoint: `http://<device>/HNAP1/`, `POST`, `Content-Type: text/xml; charset=utf-8`.
- SOAP 1.1 envelope; the action element is namespaced `http://purenetworks.com/HNAP1/`.
- A second, smaller endpoint exists at `/my_cgi.cgi` (see *Power* below).

## Authentication

```
PrivateKey    = HMAC_MD5(key = PublicKey + PIN, msg = Challenge).hex().upper()
LoginPassword = HMAC_MD5(key = PrivateKey,      msg = Challenge).hex().upper()
```

1. `POST Login` with `<Action>request</Action>` → device returns `Challenge`,
   `Cookie`, `PublicKey`.
2. Compute the two values above; `POST Login` with `<Action>login</Action>` and
   `<LoginPassword>` set to `LoginPassword`. Expect `<LoginResult>success</LoginResult>`.
3. Every later request carries:
   ```
   Cookie: uid=<Cookie>
   HNAP_AUTH: <SIG> <Timestamp>
   SIG = HMAC_MD5(key = PrivateKey, msg = Timestamp + '"' + <full SOAPAction URL> + '"').hex().upper()
   ```

**Key point (the "legacy" behaviour):** the original firmware fixes the
`Timestamp` **once at login** and expects it reused for the whole session. This
library authenticates once and reuses `Timestamp`/`PrivateKey`, re-authenticating
only on failure. (pyW215 calls this `use_legacy_protocol`; newer firmware
re-authenticates per request instead.)

## Relay control

- Read: `GetSocketSettings` with `<ModuleID>1</ModuleID>` →
  `…<SocketInfo>…<OPStatus>true|false</OPStatus>…`.
- Write: `SetSocketSettings`:
  ```xml
  <ModuleID>1</ModuleID>
  <NickName>Socket 1</NickName>
  <Description>Socket 1</Description>
  <OPStatus>true|false</OPStatus>
  <Controller>1</Controller>
  ```
  **`<Controller>1</Controller>` is required.** Omitting it (as some clients do
  in "non-legacy" mode) leaves the relay unchanged — this is the usual reason
  switching "only works in legacy mode".

## Sensors

| Quantity | Action | Module | Response field | Type |
|----------|--------|--------|----------------|------|
| Power (now) | `GetCurrentPowerConsumption` | 2 | `CurrentConsumption` | int W |
| Energy (lifetime) | `GetPMWarningThreshold` | 2 | `TotalConsumption` | kWh |
| Temperature | `GetCurrentTemperature` | 3 | `CurrentTemperature` | int °C |

The module id is passed as `<ModuleID>N</ModuleID>` in the request body.

### Unauthenticated power endpoint

`POST /my_cgi.cgi` with body `request=create_chklst` returns plain text
including a line:

```
Meter Watt: <watts>
```

No HNAP auth required. This library uses it as a fallback for instantaneous
power when the HNAP read fails. (It does **not** expose total energy — that's
why pyW215's legacy mode reports `N/A` for energy.)

## Wi-Fi commissioning — `SetWirelessClientSettings`

Run while the plug is in setup/AP mode. The handler reads each node below and
**rejects the request if any is missing**, so send them all:

```xml
<RadioID>RADIO_2.4GHz</RadioID>      <!-- also accepts RADIO_24GHz / RADIO_0 -->
<Enabled>true</Enabled>
<SSID>YourNetwork</SSID>
<ESSID></ESSID>                       <!-- optional BSSID lock; tag must be present -->
<ChannelWidth>0</ChannelWidth>        <!-- 0 / 20 / 40 -->
<Type>WPA2-PSK</Type>                 <!-- NOT <SecurityType> -->
<Encryption>AES</Encryption>          <!-- NOT <Encryptions> (singular here) -->
<Key>YourPlaintextPassphrase</Key>    <!-- PLAINTEXT -->
```

- Valid `Type`: `NONE`, `WEP-OPEN`, `WEP-SHARED`, `WPA-PSK`, `WPA2-PSK`, `WPAORWPA2-PSK`.
- Valid `Encryption`: `TKIP`, `AES`, `TKIPORAES` (WEP uses `WEP-64`/`WEP-128`).
- **The `<Key>` is the plaintext passphrase.** The 128-hex value you see when
  *reading* settings is a display-only obfuscation produced on the response path
  (`get_AES_encrypt`); the set path stores the key verbatim.

Common error results: `ERROR_BAD_RADIOID`, `ERROR_BAD_ENABLED`,
`ERROR_BAD_CHANNEL_WIDTH`, `ERROR_BAD_SECURITYTYPE`, `ERROR_ENCRYPTION_NOT_SUPPORTED`.

> Note: `SetAPClientSettings` is a separate action that uses the *plural*
> `<SecurityType>` / `<Encryptions>` names — don't confuse the two.

## Device identity — `GetDeviceSettings`

Returns `ModelName`, `DeviceName`, `VendorName`, `FirmwareVersion`,
`HardwareVersion`, `DeviceMacId`, and the full list of supported SOAP actions.
Used here to populate the Home Assistant device registry.
