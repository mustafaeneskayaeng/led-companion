# LED Companion

LED Companion is a Windows desktop app for controlling iPixel Color-compatible BLE LED panels. It includes Spotify Now Playing, a pixel-art clock and weather display, images, text layouts, and GIF playback.

## Screenshots

### Main screen

![LED Companion main screen](docs/images/app-main.png)

### Pixel-art weather display

The updated scenes show how the home screen changes with weather and time of day.

![Weather and time-of-day scene gallery](docs/images/weather-scenes.png)

### Rain and snow animation

Precipitation moves across the full display while live updates run.

![Looping rain and snow preview](docs/images/weather-motion.gif)

## Features

- Find, connect to, and reconnect to supported panels over Bluetooth LE.
- Send frames directly from Windows or through an optional ESP32 Wi-Fi bridge.
- Show Spotify track title, first artist, album art, and playback progress.
- Display a pixel-art clock with local time, date, and Open-Meteo weather.
- Send images, custom text layouts, and animated GIFs.
- Preview content at the panel's aspect ratio before sending it.
- Switch between English and Turkish in Settings.
- Keep Spotify credentials and device settings in the local Windows user profile.

## Compatibility

LED Companion does not support every LED matrix automatically. Different panels use different BLE, USB, Wi-Fi, or GPIO protocols.

Direct PC Bluetooth and the ESP32 bridge target iPixel Color-compatible BLE panels using the protocol supported by [`pypixelcolor`](https://github.com/lucagoc/pypixelcolor). The tested panel family during development is the 64 × 16 `LED_BLE_*` device.

The optional ESP32 firmware targets a common ESP32 DevKit/WROOM board and forwards frames to the same iPixel BLE panel. It is not a universal matrix controller. HUB75, WS2812/NeoPixel, USB-only, and panels with other BLE protocols need their own driver. Hardware and firmware should be tested together before relying on a new panel model.

## Requirements

- Windows 10 or 11
- Python 3.14 (tested) and the packages in `requirements.txt`
- A Bluetooth LE adapter and a compatible iPixel Color panel for direct mode
- An ESP32 with Wi-Fi and BLE Central support for bridge mode

## Run from source

Open PowerShell in the project folder:

```powershell
python -m pip install -r requirements.txt
python .\main.py gui
```

Open **Settings → Panel** to scan for a device and choose **PC Bluetooth** or **ESP32 Wi-Fi bridge**. Keep the vendor phone app disconnected while LED Companion is connected to the panel.

## Display modes

- **Send to panel** sends the selected static view once. GIF mode uploads the animation.
- **Start updates** keeps dynamic modes current: Spotify follows playback, the home screen refreshes time and weather, and scrolling text advances.
- Images and GIFs stay as selected until changed; they do not need continuous updates.

## Spotify setup

1. Create an app in the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard).
2. Add `http://127.0.0.1:8888/callback` as a Redirect URI.
3. In LED Companion, open **Settings → Spotify** and enter the app's Client ID and Client Secret.
4. Save settings, open Spotify mode, and approve access in the browser when prompted.

Never commit a Client Secret, `config.json`, or Spotify token cache. User settings and token cache are stored under `%LOCALAPPDATA%\LED Companion`. If a Client Secret has been exposed publicly, rotate it in the Spotify Developer Dashboard.

## Optional ESP32 bridge

The bridge source and Arduino IDE instructions are in [`firmware/ipixel-esp32-bridge/README.md`](firmware/ipixel-esp32-bridge/README.md). PlatformIO downloads its compiler, ESP32 framework, and libraries the first time it builds; later builds reuse the local packages.

The bridge exposes an unauthenticated HTTP service on the local network. Use it only on a trusted private network. Do not expose it to the public internet or forward its port.

## Local preview and tests

Render a sample Spotify screen without sending it to the panel:

```powershell
python .\main.py test --title "test-title" --artist "test-artist" --progress 70 --duration 187 --no-send
```

Run the test suite and syntax check:

```powershell
python -m unittest discover -s tests -v
python -m compileall -q led_companion main.py "LED Companion.pyw"
```

## Build the Windows app

```powershell
.\build_exe.ps1
```

The release output is written to `dist-github-release\LED Companion\LED Companion.exe`. The build script excludes local configuration, Spotify credentials, and token caches.

## Security and project scope

- Local config, token caches, build outputs, and backups are excluded by `.gitignore`.
- `config.example.json` contains sample values only.
- LED Companion is an independent community project. Spotify and iPixel Color names and marks belong to their respective owners.
- Contributions for additional panel protocols should add a dedicated driver rather than assume all matrices share one transport.
