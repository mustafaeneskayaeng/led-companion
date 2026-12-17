from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import requests
from bleak import BleakScanner
from pypixelcolor.commands import send_image as send_image_command
from pypixelcolor.commands import set_brightness as set_brightness_command
from pypixelcolor.lib.device_session import DeviceSession

from .config import Config


async def scan_led_devices() -> list[tuple[str, str]]:
    devices = await BleakScanner.discover()
    return [
        (device.name or "Unknown", device.address)
        for device in devices
        if device.name and "LED" in device.name.upper()
    ]


class PanelDisplay:
    def __init__(self, config: Config):
        self.config = config
        self.session = DeviceSession(config.panel_address)

    async def __aenter__(self) -> "PanelDisplay":
        await self.session.connect()
        await self.session.execute_command(set_brightness_command.set_brightness, self.config.brightness)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.session.disconnect()

    async def send_image(self, image_path: Path, save_slot: int = 0) -> None:
        await self.session.execute_command(
            send_image_command.send_image,
            str(image_path),
            resize_method="fit",
            save_slot=save_slot,
        )

    async def set_brightness(self, value: int) -> None:
        await self.session.execute_command(set_brightness_command.set_brightness, int(value))


class Esp32BridgeDisplay:
    """Send panel frames through an ESP32 Wi-Fi-to-iPixel BLE bridge."""

    def __init__(self, config: Config):
        self.base_url = config.esp32_url.rstrip("/")

    async def __aenter__(self) -> "Esp32BridgeDisplay":
        if not self.base_url:
            raise RuntimeError("Set the ESP32 bridge URL in Settings > Panel.")
        response = await asyncio.to_thread(requests.get, f"{self.base_url}/status", timeout=5)
        response.raise_for_status()
        state = response.json()
        if not state.get("panel_connected"):
            raise RuntimeError("ESP32 is online, but its iPixel panel is not connected.")
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        return None

    async def send_image(self, image_path: Path, save_slot: int = 0) -> None:
        suffix = image_path.suffix.lower()
        response = await asyncio.to_thread(
            requests.post,
            f"{self.base_url}/frame",
            data=image_path.read_bytes(),
            headers={
                "Content-Type": "application/octet-stream",
                "X-Image-Format": "gif" if suffix == ".gif" else "png",
                "X-Save-Slot": str(save_slot),
            },
            timeout=45,
        )
        response.raise_for_status()

    async def set_brightness(self, value: int) -> None:
        response = await asyncio.to_thread(
            requests.post,
            f"{self.base_url}/brightness",
            data=str(max(0, min(100, int(value)))),
            headers={"Content-Type": "text/plain"},
            timeout=10,
        )
        response.raise_for_status()


def create_panel_display(config: Config) -> PanelDisplay | Esp32BridgeDisplay:
    drivers = {"pc_ble": PanelDisplay, "esp32": Esp32BridgeDisplay}
    try:
        return drivers[config.connection_mode](config)
    except KeyError as exc:
        raise ValueError(f"Unsupported panel transport: {config.connection_mode}") from exc

def send_image(config: Config, image_path: Path) -> None:
    command = [
        sys.executable,
        "-m",
        "pypixelcolor",
        "-a",
        config.panel_address,
        "-c",
        "send_image",
        str(image_path),
        "resize_method=fit",
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(_short_error(result.stderr or result.stdout))


def set_brightness(config: Config) -> None:
    command = [
        sys.executable,
        "-m",
        "pypixelcolor",
        "-a",
        config.panel_address,
        "-c",
        "set_brightness",
        str(config.brightness),
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(_short_error(result.stderr or result.stdout))


def _short_error(output: str) -> str:
    if "was not found" in output:
        return "Panel bulunamadi. Panel acik mi, telefondaki iPixel Color kapali mi?"
    if "Bluetooth radio is not powered on" in output:
        return "Bluetooth kapali gorunuyor."
    return output.strip().splitlines()[-1] if output.strip() else "Bilinmeyen panel hatasi."
