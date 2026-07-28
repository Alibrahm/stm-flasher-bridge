# MODIFIED SCRIPT WITH FULL CHIP ERASE FUNCTIONALITY
import sys
import urllib.parse
import os
import requests
import subprocess
import serial
import json
import time
import threading

# Ensure console supports UTF-8 if available
if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")

# This app is built windowed (console=False) so it never shows its own window,
# but that alone doesn't stop child processes it spawns via subprocess.run(...)
# from popping up their own console (most visibly with shell=True, which runs
# the command through cmd.exe). Pass this on every subprocess.run(...) call in
# this file to keep those invisible too.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0


def _read_version():
    # VERSION is the single source of truth for the whole project (installers,
    # exe, releases). PyInstaller bundles it as a data file (see .spec), extracted
    # to sys._MEIPASS at runtime; running the .py directly reads it alongside the
    # script instead. Either way this never needs to be hand-edited here.
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(base_dir, "VERSION"), "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return "0.0.0-unknown"


__version__ = _read_version()

# Serial Port Configuration
LOGGING_PORT = "COM88"
LISTENING_PORT = "COM99"
BAUD_RATE = 115200
STM32_CLI = r"C:\\Program Files\\STMicroelectronics\\STM32Cube\\STM32CubeProgrammer\\bin\\STM32_Programmer_CLI.exe"

# Memory addresses
# v5 boards have dual-bank flash and carry a second copy of each image at the
# bank-2 mirror address. v6 boards' target flash is too small for a mirrored
# partition and only ever get the first copy.
ADDRESS_MAP = {
    "v5": {
        "bootloader": ["0x08000000", "0x08040000"],
        "production": ["0x08004000", "0x08044000"],
    },
    "v6": {
        "bootloader": ["0x08000000"],
        "production": ["0x08004000"],
    },
}
MAX_RETRIES = 10


def init_serial(port):
    try:
        return serial.Serial(port, BAUD_RATE, timeout=1)
    except Exception as e:
        print(json.dumps(
            {"status": "error", "message": f"Failed to open {port}", "details": str(e)}))
        return None


def kill_stale_instances():
    """Terminate any other running stm32_flasher.exe process before doing any
    work. Each browser step (bootloader/production flash) launches a fresh
    instance via the stmflasher:// protocol handler, but this .exe is built
    windowed (no console, no taskbar entry) - if the browser tab is refreshed
    or closed mid-flash, the previous instance keeps running invisibly and can
    still be holding COM88/COM99 or the ST-Link/SWD interface, blocking the
    new one from starting cleanly. Only acts when frozen (a real .exe with a
    stable, recognizable process name); skipped when run as a plain script,
    since sys.executable would just be python.exe there and killing by that
    name would affect unrelated processes.
    """
    if not getattr(sys, "frozen", False):
        return
    current_pid = os.getpid()
    exe_name = os.path.basename(sys.executable)
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW
        )
        for line in result.stdout.strip().splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) < 2:
                continue
            try:
                pid = int(parts[1])
            except ValueError:
                continue
            if pid != current_pid:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/F"],
                    capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW
                )
    except Exception:
        pass  # best-effort - never block startup on this


kill_stale_instances()


ser_log = init_serial(LOGGING_PORT)  # For logging
ser_listen = init_serial(LISTENING_PORT)  # For listening

raw_input = sys.argv[1].replace("stmflasher://", "").replace("\\", "/")
# Chrome canonicalizes bare "scheme://..." URLs that have no explicit path by
# appending a trailing "/" (WHATWG URL: authority-form URLs default to a "/" path).
# That lands on whichever query param happens to be last, corrupting its value
# (e.g. deviceVersion=v6 arrives here as "v6/"). Strip it before parsing so this
# doesn't silently break whatever ends up last in the query string.
raw_input = raw_input.rstrip("/")
params = urllib.parse.parse_qs(raw_input, keep_blank_values=True)
firmware_type = params.get("firmwareType", ["0"])[0]
file_name = params.get("fileName", ["firmware.bin"])[0].strip()
firmware_url = urllib.parse.unquote(
    params.get("url", [""])[0].strip().strip('"'))
imei = params.get("imei", ["unknown"])[0].strip()
device_version = params.get("deviceVersion", ["v5"])[0].strip().lower()
if device_version not in ADDRESS_MAP:
    device_version = "v5"

# Base directory for storing firmware files. Firmware binaries are cached by
# filename only - shared across every device that flashes the same SKU/version -
# rather than per-IMEI. The previous per-IMEI layout meant every new device
# re-downloaded the identical firmware binary from scratch, even though the same
# file had just been downloaded moments earlier for the last device on this same
# production run, wasting a full download per device instead of just once.
base_dir = os.getenv("LOCALAPPDATA", os.path.expanduser("~"))
firmware_root = os.path.join(base_dir, "STMFlasher", "Firmware")
production_dir = os.path.join(firmware_root, "Production")
bootloader_dir = os.path.join(firmware_root, "Bootloader")
os.makedirs(production_dir, exist_ok=True)
os.makedirs(bootloader_dir, exist_ok=True)

# Per-device directory: only the log lives here now, kept separate from the
# shared firmware cache above since it's a legitimate per-device audit trail.
imei_dir = os.path.join(base_dir, "STMFlasher", imei)
os.makedirs(imei_dir, exist_ok=True)
log_file_path = os.path.join(imei_dir, "log.txt")
# Target directory for firmware download based on firmware type
target_directory = production_dir if firmware_type == "0" else bootloader_dir
firmware_path = os.path.join(target_directory, f"{file_name}")


class FatalError(Exception):
    """Raise when we should abort the run cleanly with a logged error."""
    pass


def safe_exit(code: int = 1):
    """Close serials safely and exit with code."""
    try:
        if ser_log and ser_log.is_open:
            ser_log.close()
    except Exception:
        pass
    try:
        if ser_listen and ser_listen.is_open:
            ser_listen.close()
    except Exception:
        pass
    sys.exit(code)


def send_log(status, message, stage, details=None):
    try:
        log_data = {"status": status, "message": message, "stage": stage}
        if details is not None:
            log_data["details"] = details
        log_json = json.dumps(log_data, ensure_ascii=False)
    except Exception as e:
        # As a last resort, fall back to a minimal, ascii-safe log line
        log_json = json.dumps(
            {"status": "error", "message": f"Failed to encode log JSON: {e}",
                "stage": "Logger"},
            ensure_ascii=True
        )

    # Mirror to stdout for debugging
    try:
        print("Sending log:", log_json, flush=True)
    except Exception:
        pass

    # Serial
    if ser_log and getattr(ser_log, "is_open", False):
        try:
            ser_log.write((log_json + "\n").encode("utf-8", errors="replace"))
        except Exception as e:
            try:
                print(json.dumps(
                    {"status": "warning", "message": "Serial send failed",
                        "details": str(e)}
                ))
            except Exception:
                pass

    # File
    try:
        with open(log_file_path, "a", encoding="utf-8", errors="replace") as log_file:
            log_file.write(log_json + "\n")
    except Exception as e:
        # Don't crash if disk is unwritable
        try:
            print(json.dumps(
                {"status": "warning", "message": "File log failed",
                    "details": str(e)}
            ))
        except Exception:
            pass



def listen_for_data():
    if ser_listen and ser_listen.is_open:
        try:
            while True:
                if ser_listen.in_waiting > 0:
                    data = ser_listen.readline().decode("utf-8").strip()
                    if data:
                        print(f"Received data: {data}")
                        try:
                            parsed_data = json.loads(data)
                            if 'status' in parsed_data:
                                send_log(parsed_data.get("status", "info"), parsed_data.get(
                                    "message", ""), parsed_data.get("stage", "Listen"))
                        except json.JSONDecodeError as e:
                            send_log("error", "Failed to parse JSON",
                                     "Listen", {"error": str(e)})
        except Exception as e:
            send_log("warning", "Error while listening",
                     "Listen", {"error": str(e)})


listen_thread = threading.Thread(target=listen_for_data)
listen_thread.daemon = True
listen_thread.start()

send_log("info", f"STM Flasher v{__version__} starting.", "Main")

if not firmware_url:
    send_log("error", "Missing firmware URL", "Parameter Parsing")
    sys.exit(1)


def download_firmware(url, path, retries=9):
    send_log("info", "Checking for existing firmware file",
             "Download", {"path": path})

    if os.path.exists(path):
        send_log("info", "Firmware file already exists, using the local version",
                 "Download", {"path": path})
        return True

    send_log("info", "Firmware file does not exist, downloading...",
             "Download", {"url": url})

    # Download to a temp file and only move it into place once it's fully
    # verified - a process killed mid-download (e.g. by kill_stale_instances on
    # the next invocation) then leaves only an orphaned .part file, never a
    # truncated file at `path` itself. That matters more now that the cache is
    # shared across every device: a corrupt cached file would otherwise poison
    # every subsequent device using the same firmware, not just one.
    tmp_path = path + ".part"

    for attempt in range(retries + 1):
        try:
            response = requests.get(url, stream=True, timeout=10)
            if response.status_code == 200:
                total_size = int(response.headers.get('Content-Length', 0))
                downloaded_size = 0

                with open(tmp_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            downloaded_size += len(chunk)

                if downloaded_size == total_size:
                    os.replace(tmp_path, path)  # atomic on the same filesystem
                    send_log("success", "Firmware downloaded successfully", "Download", {
                        "path": path, "size": downloaded_size})
                    return True
                else:
                    send_log("error", "Download incomplete", "Download", {
                        "expected_size": total_size, "downloaded_size": downloaded_size})
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
            else:
                send_log("error", "Download failed", "Download",
                         {"status_code": response.status_code})
                return False
        except requests.exceptions.RequestException as e:
            send_log("error", "Request failed", "Download", {"error": str(e)})

        send_log(
            "warning", f"Download attempt {attempt + 1} failed. Retrying...", "Download")
        time.sleep(1)

    send_log("error", "Firmware download failed after multiple attempts", "Download")
    return False


def full_chip_erase(retries=3):
    """
    Performs a full chip erase of the STM32 microcontroller.
    """
    send_log("info", "Starting full chip erase process...", "Chip Erase")
    cmd = f'"{STM32_CLI}" -c port=SWD -e all'

    for attempt in range(retries):
        send_log(
            "info", f"Erase attempt {attempt + 1}/{retries}", "Chip Erase")
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, shell=True, timeout=30,
                creationflags=NO_WINDOW)

            if "Mass erase successfully achieved" in result.stdout:
                send_log(
                    "success", "Full chip erase completed successfully.", "Chip Erase")
                return True
            else:
                send_log("error", "Chip erase command failed.", "Chip Erase", {
                    "stdout": result.stdout.strip(),
                    "stderr": result.stderr.strip()
                })
        except subprocess.TimeoutExpired:
            send_log("error", "Chip erase command timed out.", "Chip Erase")
        except Exception as e:
            send_log("error", "An exception occurred during chip erase.",
                     "Chip Erase", {"error": str(e)})

        time.sleep(2)

    send_log(
        "error", f"Full chip erase failed after {retries} attempts.", "Chip Erase")
    return False


def flash_firmware(path, addresses, stage, retries=10, final_reset=False):
    """
    Programs `path` to each address in `addresses` without resetting between writes.
    Performs a single reset only if `final_reset` is True (i.e., after Production Flash).
    Retries the whole set with exponential backoff on failure.
    """
    if not os.path.exists(path):
        send_log("error", "Firmware file not found", stage, {"path": path})
        return False

    SUCCESS_HINTS = (
        "Download verified successfully",
        "File download complete",
        "Verification OK",
    )

    for attempt in range(retries):
        flashed_addresses = []
        failing_output = None

        for address in addresses:
            cmd = f'"{STM32_CLI}" -c port=SWD -w "{path}" {address} -v'
            send_log("info", f"Writing firmware to {address}", stage)

            try:
                result = subprocess.run(
                    cmd, capture_output=True, text=True, shell=True, timeout=90,
                    creationflags=NO_WINDOW
                )
                stdout = (result.stdout or "").strip()
                stderr = (result.stderr or "").strip()
                ok = (result.returncode == 0) and any(h in stdout for h in SUCCESS_HINTS)

                if ok:
                    send_log("success", f"Write successful for {address}", stage)
                    flashed_addresses.append(address)
                else:
                    failing_output = {"stdout": stdout[-2000:], "stderr": stderr[-2000:], "rc": result.returncode}
                    send_log("error", f"Write failed for {address}", stage, failing_output)
                    break

            except subprocess.TimeoutExpired:
                failing_output = {"timeout": True, "address": address}
                send_log("error", "Flashing process timed out", stage, failing_output)
                break
            except Exception as e:
                failing_output = {"exception": str(e), "address": address}
                send_log("error", "Flashing process failed", stage, failing_output)
                break

        if set(flashed_addresses) == set(addresses):
            send_log("success",
                     f"All {stage} memory addresses flashed successfully: {', '.join(flashed_addresses)}",
                     stage)

            if final_reset:
                time.sleep(0.25)  # small settle
                send_log("info", "All writes complete. Resetting the device.", stage)
                reset_cmd = f'"{STM32_CLI}" -c port=SWD -rst'
                try:
                    reset_result = subprocess.run(
                        reset_cmd, capture_output=True, text=True, shell=True, timeout=10,
                        creationflags=NO_WINDOW
                    )
                    if reset_result.returncode == 0:
                        send_log("success", "Device reset successfully.", stage)
                    else:
                        send_log("warning", "Reset command returned a non-zero exit code.",
                                 stage,
                                 {"stdout": (reset_result.stdout or "").strip()[-1000:],
                                  "stderr": (reset_result.stderr or "").strip()[-1000:],
                                  "rc": reset_result.returncode})
                except Exception as e:
                    send_log("warning", "Could not reset the device.", stage, {"error": str(e)})
            else:
                # Explicitly state we are deferring reset to the Production stage
                send_log("info", "Writes complete. Deferring reset until Production Flash is done.", stage)

            return True

        delay = min(3 * (2 ** attempt), 15)
        send_log("warning",
                 f"Flashing attempt {attempt + 1} failed. Retrying in {delay} seconds...",
                 stage,
                 failing_output if failing_output else None)
        time.sleep(delay)

    send_log("error", f"{stage} firmware flashing failed after multiple attempts.", stage)
    return False


# ------------------- MODIFIED SECTION START -------------------
# Main execution logic
if download_firmware(firmware_url, firmware_path):
    send_log("info", "Download successful, starting flashing process", "Main")
    send_log("info", f"Using '{device_version}' address map.", "Main")

    # No separate "is the device connected" pre-check here anymore - it used
    # to call `STM32_Programmer_CLI -l` first, which consistently took ~26-28s
    # to enumerate the probe on this setup, paid in full on every single
    # invocation (twice per device: once for bootloader, once for production)
    # even when the device was already connected and about to be flashed
    # successfully. full_chip_erase() and flash_firmware() below already have
    # to connect to the ST-Link as part of their own -e/-w commands, so this
    # was pure duplicated work - a genuinely disconnected device now surfaces
    # as a failure from those commands' own retry loops instead.
    # Check the firmware type to decide whether to erase
    if firmware_type == "1":  # This is the BOOTLOADER
        send_log("info", "Bootloader flash requested, performing full chip erase first.", "Main")
        # Erase ONLY if flashing the bootloader
        if full_chip_erase():
            send_log("info", "Chip erase successful, proceeding to flash bootloader.", "Main")
            flash_firmware(firmware_path, ADDRESS_MAP[device_version]["bootloader"],
                           "Bootloader Flash", final_reset=False)
        else:
            # Erase failed, so we abort the process
            send_log("error", "Aborting bootloader flash due to chip erase failure.", "Main")
            sys.exit(1)

    elif firmware_type == "0":  # This is the PRODUCTION firmware
        send_log("info", "Production flash requested, SKIPPING chip erase.", "Main")
        # Go directly to flashing without erasing
        flash_firmware(firmware_path, ADDRESS_MAP[device_version]["production"],
                       "Production Flash", final_reset=True)

    else:
        send_log("error", f"Unknown firmware type '{firmware_type}'. Aborting.", "Main")
        sys.exit(1)
else:
    send_log("error", "Firmware download failed, aborting", "Download")
    sys.exit(1)

# Ensure serial connections are closed
if ser_log:
    ser_log.close()
if ser_listen:
    ser_listen.close()
