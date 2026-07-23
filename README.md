# STM Flasher Bridge

Browser-to-STM32 firmware flashing tool via custom `stmflasher://` protocol handler.

## Features

- **Browser Integration**: Trigger firmware flashing from web apps via `stmflasher://` URL protocol
- **Dual-bank Flashing**: Supports bootloader and production firmware at configurable memory addresses
- **Virtual COM Port Logging**: Real-time flash progress via COM88/COM99 loopback pair
- **Full Chip Erase**: Optional mass erase before bootloader writes
- **Retry Logic**: Exponential backoff on flash failures

## Requirements

- Windows 10/11 (x64)
- [STM32CubeProgrammer](https://www.st.com/en/development-tools/stm32cubeprog.html) installed at default path
- Python 3.8+ (for development) or use pre-built `.exe`
- ST-LINK debugger connected to target STM32

## Installation

### Option 1: Pre-built Installer
Download `STMFlasher_Installer.exe` from [Releases](../../releases) and run as Administrator.

The installer will:
1. Install com0com v2.2.2.0 virtual serial port driver
2. Create COM88 ↔ COM99 loopback pair
3. Register `stmflasher://` protocol handler
4. Apply browser policies for Chrome and Edge

### Option 2: Development Setup
```powershell
# Clone and install dependencies
pip install pyserial requests pyinstaller

# Build executable
pyinstaller stm32_flasher.spec

# Compile installer (requires Inno Setup 6)
iscc stmbrowsersilent.iss
```

## Usage

Trigger from browser or command line:
```
stmflasher://firmwareType=0&fileName=app.bin&url=https://example.com/fw.bin&imei=123456789
```

| Parameter | Values | Description |
|-----------|--------|-------------|
| `firmwareType` | `0` = Production, `1` = Bootloader | Determines flash addresses and whether to erase |
| `fileName` | Any string | Local filename for caching |
| `url` | URL | Firmware download URL |
| `imei` | String | Device identifier (creates subfolder for logs/cache) |
| `deviceVersion` | `v5` (default) or `v6` | Selects the memory map below. Unrecognized/omitted values fall back to `v5`. |

### Memory Addresses

**v5** — dual-bank flash, each image is mirrored at a bank-2 address:

| Type | Bank 1 | Bank 2 |
|------|--------|--------|
| Bootloader | `0x08000000` | `0x08040000` |
| Production | `0x08004000` | `0x08044000` |

**v6** — single copy only, no bank-2 mirror. Confirmed via `STM32_Programmer_CLI` against real hardware: STM32G07x, 128K flash total (64 × 2K pages) — not the STM32G0B0/512K originally assumed. That flash is too small to fit a mirrored partition; v6's corruption recovery is handled separately, at runtime, via external flash + OTA bootloader logic — see the V6 Bootloader/OTA spec:

| Type | Address | Notes |
|------|---------|-------|
| Bootloader | `0x08000000` | 16K |
| Production | `0x08004000` | Remaining 112K, shared with an internal Security Keys section per the OTA spec — exact split unconfirmed |

## com0com Driver Note

This project uses **com0com v2.2.2.0** (signed before July 2015) instead of v3.0 to avoid Windows "Code 52" driver signature enforcement errors on:
- Clean Windows 10 1607+ installations
- Windows 11 with Secure Boot enabled

The v2.2.2.0 driver signature predates Microsoft's kernel-mode driver policy change and is accepted natively without test signing or Secure Boot modifications.

## Project Structure

```
├── stm32_flasher.py          # Main flasher script
├── stm32_flasher.bat         # Protocol handler launcher (dev)
├── stm32_flasher.spec        # PyInstaller build spec
├── stmbrowsersilent.iss      # Inno Setup installer (dev/script version)
├── setup_com_ports.bat       # Manual COM port setup utility
├── VERSION                   # Single source of truth for the release version (semver)
├── CHANGELOG.md               # Human-readable history of what shipped in each release
├── com0com/                  # v2.2.2.0 driver files (bundled)
└── BuildVersion/
    ├── stmcompiler.iss       # Inno Setup installer (production/exe version)
    └── com0com/              # v2.2.2.0 driver files (bundled)
```

## Versioning & Releases

This project follows [Semantic Versioning](https://semver.org/) (`MAJOR.MINOR.PATCH`). The `VERSION` file at the repo root is the only place the number is hand-edited — everything else derives from it at build time:

- The exe reads it at runtime (bundled as a PyInstaller data file) and logs it on startup.
- Both Inno Setup installers receive it via `/DMyAppVersion=...` from CI, so `AppVersion` can never drift between the dev and production installer again.
- On a tag push, CI checks the tag against `VERSION` and fails the build if they don't match, before spending time compiling anything.

To cut a release:
1. Bump `VERSION` (e.g. `1.6.0` → `1.6.1`) and add an entry to `CHANGELOG.md`.
2. Commit, then tag and push: `git tag v1.6.1 && git push origin v1.6.1`.
3. CI builds the exe and both installers, stamps the version into their filenames, and publishes them to a GitHub Release automatically.

For a local one-off build without cutting a release, `iscc stmbrowsersilent.iss` (no `/D` flag) still works — it falls back to `0.0.0-dev`.

## Uninstall

Run the uninstaller from Windows Settings → Apps → STM Flasher, or execute:
```
%LOCALAPPDATA%\STMFlasher\unins000.exe
```

This removes:
- Virtual COM ports (COM88/COM99)
- com0com driver
- All STMFlasher files and cached firmware
- Registry protocol handler

## License

MIT
