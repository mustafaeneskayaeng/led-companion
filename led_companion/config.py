from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "LED Companion"
CONFIG_PATH = APP_DATA_DIR / "config.json"
DEFAULT_RENDER_PATH = APP_DATA_DIR / "work" / "rendered" / "now_playing.png"


@dataclass(frozen=True)
class Config:
    language: str = "en"
    connection_mode: str = "pc_ble"
    esp32_url: str = ""
    panel_address: str = ""
    panel_width: int = 64
    panel_height: int = 16
    brightness: int = 30
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = "http://127.0.0.1:8888/callback"
    poll_seconds: int = 3
    text_color: tuple[int, int, int] = (255, 255, 255)
    artist_color: tuple[int, int, int] = (0, 255, 136)
    progress_color: tuple[int, int, int] = (0, 255, 136)
    background_color: tuple[int, int, int] = (0, 0, 0)


def _rgb(value: object, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    if not isinstance(value, list) or len(value) != 3:
        return fallback
    return tuple(max(0, min(255, int(v))) for v in value)  # type: ignore[return-value]


def _migrate_legacy_config(path: Path) -> None:
    candidates = (
        ROOT / "config.json",
        Path(sys.executable).resolve().parent / "config.json",
        Path(sys.executable).resolve().parent / "_internal" / "config.json",
    )
    for candidate in dict.fromkeys(item.resolve() for item in candidates):
        if candidate == path.resolve() or not candidate.is_file():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(candidate, path)
        return


def load_config(path: Path | None = None) -> Config:
    path = path or CONFIG_PATH
    if not path.exists() and path == CONFIG_PATH:
        _migrate_legacy_config(path)
    if not path.exists():
        return Config()

    raw = json.loads(path.read_text(encoding="utf-8"))
    defaults = Config()
    language = raw.get("language", defaults.language)
    connection_mode = raw.get("connection_mode", defaults.connection_mode)
    return Config(
        language=language if isinstance(language, str) and language in {"en", "tr"} else defaults.language,
        connection_mode=(
            connection_mode
            if isinstance(connection_mode, str) and connection_mode in {"pc_ble", "esp32"}
            else defaults.connection_mode
        ),
        esp32_url=str(raw.get("esp32_url", defaults.esp32_url)).rstrip("/"),
        panel_address=str(raw.get("panel_address", defaults.panel_address)),
        panel_width=int(raw.get("panel_width", defaults.panel_width)),
        panel_height=int(raw.get("panel_height", defaults.panel_height)),
        brightness=int(raw.get("brightness", defaults.brightness)),
        spotify_client_id=str(raw.get("spotify_client_id", "")),
        spotify_client_secret=str(raw.get("spotify_client_secret", "")),
        spotify_redirect_uri=str(raw.get("spotify_redirect_uri", defaults.spotify_redirect_uri)),
        poll_seconds=int(raw.get("poll_seconds", defaults.poll_seconds)),
        text_color=_rgb(raw.get("text_color"), defaults.text_color),
        artist_color=_rgb(raw.get("artist_color"), defaults.artist_color),
        progress_color=_rgb(raw.get("progress_color"), defaults.progress_color),
        background_color=_rgb(raw.get("background_color"), defaults.background_color),
    )


def save_config(config: Config, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    values = {
        "language": config.language if config.language in {"en", "tr"} else "en",
        "connection_mode": (
            config.connection_mode
            if isinstance(config.connection_mode, str) and config.connection_mode in {"pc_ble", "esp32"}
            else "pc_ble"
        ),
        "esp32_url": config.esp32_url.rstrip("/"),
        "panel_address": config.panel_address,
        "panel_width": config.panel_width,
        "panel_height": config.panel_height,
        "brightness": config.brightness,
        "spotify_client_id": config.spotify_client_id,
        "spotify_client_secret": config.spotify_client_secret,
        "spotify_redirect_uri": config.spotify_redirect_uri,
        "poll_seconds": config.poll_seconds,
        "text_color": list(config.text_color),
        "artist_color": list(config.artist_color),
        "progress_color": list(config.progress_color),
        "background_color": list(config.background_color),
    }
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
