# Commissioning a DSP-W215

This is how you get a factory-fresh (or reset) plug onto your Wi-Fi **without**
the discontinued mydlink app.

## 1. Put the plug into setup / AP mode

A plug that has never been configured is already in setup mode. To reset an
existing one:

- Hold the **reset button** on the side of the plug for **~10 seconds** until
  the status light starts **blinking orange/amber**.
- Release. The plug reboots and starts its own Wi-Fi network.

### Reading the status light

| Light | Meaning | Ready to commission? |
|-------|---------|----------------------|
| Solid red | Booting, or just reset | wait |
| **Blinking orange/amber** | **Setup / AP mode — own `DSP-Wxxx` network up at `192.168.0.60`** | ✅ yes |
| Blinking green | Connecting / WPS in progress | no |
| Solid green | Already joined a network (won't be at `192.168.0.60`) | no |

Two checks that don't depend on interpreting the colour:

```bash
# A "DSP-Wxxx" SSID is being broadcast  -> setup mode
# and the setup IP answers:
ping 192.168.0.60
```

## 2. Join your computer to the plug's network

Connect your laptop's Wi-Fi to the `DSP-Wxxx` / `dlink-xxxx` network the plug is
broadcasting. Your machine gets an address in `192.168.0.x`; the plug is at
`192.168.0.60`.

## 3. (Optional) scan to confirm the plug can see your network

```bash
dspw215 --host 192.168.0.60 --pin 123456 scan
```

## 4. Send the Wi-Fi settings

```bash
dspw215 --host 192.168.0.60 --pin 123456 \
        commission --ssid "MyNetwork" --password "MyWiFiPassword"
```

Options:

| Flag | Default | Notes |
|------|---------|-------|
| `--security` | `WPA2-PSK` | `NONE`, `WEP-OPEN`, `WEP-SHARED`, `WPA-PSK`, `WPA2-PSK`, `WPAORWPA2-PSK` |
| `--encryption` | `AES` | `TKIP`, `AES`, `TKIPORAES` (or `WEP-64`/`WEP-128` for WEP) |
| `--radio` | `RADIO_2.4GHz` | the plug is 2.4 GHz only |

On success you'll see `OK` and the plug reboots to join your network.

> **Mixed-mode / WPA3 networks:** the DSP-W215 is **2.4 GHz, WPA2-max**. If your
> router runs a single SSID across bands or uses WPA2/WPA3, use
> `--security WPAORWPA2-PSK --encryption TKIPORAES` and make sure a 2.4 GHz
> WPA2 path exists.

## 5. Find the plug's new address

After it joins your network it gets a new DHCP address. Find it in your
router's client list (look for a D-Link MAC), then use that IP from now on:

```bash
dspw215 --host 192.168.1.50 --pin 123456 info
```

Tip: give the plug a **DHCP reservation** so its address is stable.

## If `commission` returns an error

The firmware returns a precise reason, which the CLI prints, e.g.:

- `ERROR_BAD_RADIOID` – wrong `--radio` value
- `ERROR_BAD_SECURITYTYPE` – wrong `--security` value
- `ERROR_ENCRYPTION_NOT_SUPPORTED` – wrong `--encryption` for that security type

See [troubleshooting.md](troubleshooting.md).
