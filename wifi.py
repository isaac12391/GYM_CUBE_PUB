import logging
import os
import subprocess
import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class WifiNetwork:
    ssid: str
    security: str
    signal: int


def read_connection_status():
    try:
        result = subprocess.run(
            ["nmcli", "-t", "-f", "TYPE,STATE", "device", "status"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            env={**os.environ, "LC_ALL": "C"},
        )
    except FileNotFoundError:
        raise RuntimeError("NetworkManager nmcli not found") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Wi-Fi status check timed out") from None
    except OSError as error:
        raise RuntimeError(f"Wi-Fi status check failed: {error}") from error
    if result.returncode:
        raise RuntimeError(f"Wi-Fi status check failed: {result.stderr.strip() or 'nmcli error'}")

    for line in result.stdout.splitlines():
        if not line:
            continue
        fields = split_nmcli_line(line)
        if len(fields) != 2:
            raise RuntimeError("Wi-Fi status check returned an unexpected response")
        if fields[0] == "wifi":
            state = fields[1]
            if state == "connected" or state.startswith("connected ("):
                return True
    return False


class WifiMonitor:
    def __init__(self):
        self.connected = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    def _poll(self):
        reported_error = False
        while not self._stop.is_set():
            try:
                self.connected = read_connection_status()
                if reported_error:
                    logging.info("Wi-Fi status monitoring recovered")
                    reported_error = False
            except RuntimeError as error:
                self.connected = None
                if not reported_error:
                    logging.warning("Wi-Fi status unavailable: %s", error)
                    reported_error = True
            self._stop.wait(5)

    def close(self):
        self._stop.set()
        self._thread.join(timeout=0.2)


def split_nmcli_line(line):
    fields = [""]
    escaped = False
    for char in line:
        if escaped:
            fields[-1] += char
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("")
        else:
            fields[-1] += char
    if escaped:
        fields[-1] += "\\"
    return fields


def scan_networks():
    try:
        result = subprocess.run(
            ["nmcli", "-t", "--escape", "yes", "-f", "SSID,SECURITY,SIGNAL",
             "device", "wifi", "list", "--rescan", "yes"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25,
        )
    except FileNotFoundError:
        raise RuntimeError("NetworkManager nmcli not found") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Wi-Fi scan timed out") from None
    except OSError as error:
        raise RuntimeError(f"Wi-Fi scan failed: {error}") from error
    if result.returncode:
        raise RuntimeError(f"Wi-Fi scan failed: {result.stderr.strip() or 'nmcli error'}")

    networks = {}
    for line in result.stdout.splitlines():
        fields = split_nmcli_line(line)
        if len(fields) != 3 or not fields[0] or not fields[2].isdigit():
            continue
        security = "" if fields[1] == "--" else fields[1]
        network = WifiNetwork(fields[0], security, int(fields[2]))
        key = (network.ssid, network.security)
        if key not in networks or network.signal > networks[key].signal:
            networks[key] = network
    return sorted(networks.values(), key=lambda network: (-network.signal, network.ssid))


def connect_network(network, password):
    try:
        result = subprocess.run(
            ["nmcli", "--wait", "30", "--ask", "device", "wifi", "connect", network.ssid],
            input=password + "\n" if password else "",
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40,
        )
    except FileNotFoundError:
        raise RuntimeError("NetworkManager nmcli not found") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Wi-Fi connection timed out") from None
    except OSError as error:
        raise RuntimeError(f"Wi-Fi connection failed: {error}") from error
    if result.returncode:
        detail = result.stderr.strip().replace(password, "[hidden]") if password else result.stderr.strip()
        raise RuntimeError(f"Connection failed: {detail or 'nmcli error'}")
