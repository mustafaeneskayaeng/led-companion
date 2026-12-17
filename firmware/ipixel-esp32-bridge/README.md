# LED Companion ESP32 Bridge

This firmware lets the Windows app send frames over Wi-Fi to an ESP32, which forwards them over BLE to an iPixel Color-compatible panel. It targets the 64 × 16 `LED_BLE_*` panel used during this project's development.

## Requirements

- ESP32 board with Wi-Fi and BLE Central support. The PlatformIO target is a common ESP32 DevKit/WROOM board.
- 4 MB flash; the firmware uses the `max_app_4MB.csv` partition layout.
- An iPixel Color-compatible BLE panel. The ESP32 and panel must be in BLE range.
- PlatformIO Core or VS Code with the PlatformIO extension.

This is not a universal LED-matrix firmware. HUB75, WS2812/NeoPixel, USB-only, and other BLE panel protocols need their own hardware driver. See the root README for the supported transports.

## Build with PlatformIO

From this folder:

```powershell
pio run
pio run -t upload
pio device monitor -b 115200
```

## Build with Arduino IDE

1. Install **esp32 by Espressif Systems** from Boards Manager.
2. Install **NimBLE-Arduino** by h2zero and **WiFiManager** by tzapu from Library Manager.
3. Open `firmware/arduino/LED_Companion_Bridge/LED_Companion_Bridge.ino`.
4. Select **ESP32 Dev Module**, choose the board's serial port, and click Upload.
5. Open Serial Monitor at `115200` baud.

The Arduino sketch includes the shared firmware source from `ipixel-esp32-bridge/src/main.cpp`; keep both folders in the repository layout.

On first boot, connect to the `LEDCompanion-Setup` Wi-Fi access point and enter the home Wi-Fi credentials. The serial monitor prints the bridge IP address.

Open `http://<bridge-ip>/` on the same network. Use **Scan panels**, select the iPixel device, and save it. Keep the vendor phone app disconnected while the ESP32 owns the panel BLE connection.

## Desktop app

In **Settings → Panel**, choose **ESP32 · Wi-Fi bridge**, enter `http://<bridge-ip>`, and save. Keep the ESP32 and PC on the same trusted home network. The bridge has no authentication or HTTPS; do not expose it to the public internet or forward port 80.

The bridge supports static frames, GIF uploads up to 96 KB, and brightness changes. Firmware must be flashed manually; this repository does not ship a prebuilt binary.

## Protocol note

Frame transfer follows the documented iPixel Color image framing used by `pypixelcolor` (MIT): image type, total length, CRC-32, slot, 12 KB windows, and BLE acknowledgements. The bridge firmware is an independent Arduino/NimBLE implementation.
