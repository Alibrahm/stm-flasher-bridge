# com0com Virtual COM Port Dependency

This document describes the `com0com` virtual serial port driver that STM Flasher depends on, and exactly how the installer sets it up. It's bundled with the STM Flasher installer — this file is a reference for anyone building, maintaining, or troubleshooting that installer, not a manual setup guide for operators.

## What it is and why STM Flasher needs it

STM Flasher streams its live progress log (download status, chip erase, flash writes) to the browser over a **virtual serial port**, not a network connection. `com0com` creates a loopback pair of virtual COM ports — `COM88` and `COM99` — that are wired to each other in software: anything written to one is immediately readable on the other.

- STM Flasher writes its JSON log lines to **COM88**.
- The browser (via the Web Serial API) opens **COM99** and reads those lines to drive the "STM Flasher Live Logs" panel.

Without this pair present and correctly configured, the browser has no way to receive live progress from STM Flasher.

## Version requirement: 2.2.2.0 — never v3.0

**Only com0com v2.2.2.0 is supported.** Version 3.0 fails with a Windows driver-signing error (**Code 52**) on this setup and must not be installed. If a machine somehow has v3.0 installed, it needs to be removed before v2.2.2.0 can be installed cleanly — the installer already does this automatically (see below).

## How the installer handles this (automatic — no manual steps required)

The STM Flasher installer (`stmbrowsersilent.iss`) bundles everything needed and configures it silently as part of installation, in four steps:

| Step | What happens | How |
|---|---|---|
| 1. Remove old v3.0 | If `C:\Program Files (x86)\com0com\uninstall.exe` exists, it's run silently (`/S`) to remove any existing v3.0 install before proceeding | `Exec(...uninstall.exe, '/S', ...)` |
| 2. Install v2.2.2.0 | The bundled, signed installer (`Setup_com0com_v2.2.2.0_W7_x64_signed.exe`) is run silently | `Exec(..., '/S', ...)` |
| 3. Create COM88/COM99 | Any stale port pairs in slots 0/1 are removed first, then the COM88/COM99 pair is created | `setupc.exe remove 0`, `remove 1`, then `install PortName=COM88 PortName=COM99` |
| 4. Configure baud rate | Both ports are set to 115200 baud, 8 data bits, no parity, 1 stop bit | `mode COM88: BAUD=115200 PARITY=N DATA=8 STOP=1` (and same for COM99) |

`setupc.exe` is located automatically — the installer checks the standard system install path first (`C:\Program Files (x86)\com0com\setupc.exe`), and falls back to the bundled copy at `%LOCALAPPDATA%\STMFlasher\com0com\setupc.exe` if that's not found (this fallback copy is bundled specifically so this still works even if com0com's own installer doesn't register the standard path for some reason).

At the end of installation, a summary dialog reports how many of the 4 steps succeeded. If any step fails, the dialog explicitly tells the user:

> "You may need to run `setup_com_ports.bat` manually as Administrator."

`setup_com_ports.bat` is bundled alongside STM Flasher (installed to `%LOCALAPPDATA%\STMFlasher\setup_com_ports.bat`) as the manual fallback — it independently removes any existing port pairs and recreates a clean COM88/COM99 pair using the same `setupc.exe` calls.

## Uninstall behavior

Uninstalling STM Flasher also cleans up com0com:

1. Removes the COM88/COM99 port pair (`setupc.exe remove 0` / `remove 1`)
2. Silently uninstalls the com0com driver itself
3. Force-deletes the entire `%LOCALAPPDATA%\STMFlasher` directory (including any runtime-created per-device folders)

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| COM99 doesn't appear in "Select Serial Port" | com0com not installed, or install/port-creation step failed silently | Run `setup_com_ports.bat` as Administrator, or reinstall STM Flasher |
| Code 52 / driver signature error | com0com v3.0 is installed instead of v2.2.2.0 | Uninstall v3.0 completely, then reinstall STM Flasher (which installs the correct v2.2.2.0) |
| Port pair exists but STM Flasher log doesn't show in browser | Baud rate mismatch, or a stale/duplicate port pair in a different slot | Re-run `setup_com_ports.bat` — it removes stale pairs (slots 0/1) before recreating COM88/COM99 |
| Installer summary reports "steps succeeded: fewer than 4 of 4" | One of the four automated steps above failed | Check the install log; run `setup_com_ports.bat` manually as Administrator as a fallback |

## Reference files in this repo

- `Setup_com0com_v2.2.2.0_W7_x64_signed.exe` — the bundled, signed installer for the correct version
- `com0com/` — additional bundled com0com files (fallback `setupc.exe` location)
- `setup_com_ports.bat` — manual/fallback script that (re)creates the COM88/COM99 pair
- `stmbrowsersilent.iss` — Inno Setup script containing the automated install/uninstall logic described above
