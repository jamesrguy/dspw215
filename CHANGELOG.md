# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/), and this project adheres to
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-06-04

Initial release.

### Added
- `DSPW215` HNAP client (stdlib-only): authentication, relay control, power /
  energy / temperature reads, Wi-Fi commissioning, site survey, reboot.
- `dspw215` CLI with subcommands: `info`, `state`, `on`, `off`, `toggle`,
  `power`, `energy`, `temp`, `read`, `scan`, `commission`, `reboot`, `mqtt`.
- Home Assistant MQTT bridge with MQTT Discovery (switch + power/energy/
  temperature sensors), availability via LWT, and command handling.
- Documentation: commissioning guide, Home Assistant guide, reverse-engineered
  protocol notes, troubleshooting.
- systemd unit and example environment file.

### Notes
- Verified against DSP-W215 hardware rev A1, firmware 1.0x–1.24.
- Wi-Fi key is sent as plaintext and the relay command includes
  `<Controller>1</Controller>`, both required by the original firmware
  (see `docs/protocol.md`).
