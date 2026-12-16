from __future__ import annotations

import asyncio
import hashlib
import os
import shutil
import time
from pathlib import Path
from typing import Optional

from .config import APP_DATA_DIR, Config, ROOT
from .now_playing import TrackInfo

_spotify_api_retry_at = 0.0


def _app_data_dir() -> Path:
    path = APP_DATA_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def _token_cache_path() -> Path:
    path = _app_data_dir() / ".spotify_token_cache"
    old_paths = (
        ROOT / ".spotify_token_cache",
        ROOT / "_internal" / ".spotify_token_cache",
        Path(__file__).resolve().parents[1] / ".spotify_token_cache",
    )
    if not path.exists():
        for old_path in dict.fromkeys(item.resolve() for item in old_paths):
            if old_path != path.resolve() and old_path.is_file():
                shutil.copy2(old_path, path)
                break
    return path


def _cache_cover(url: str | None) -> Path | None:
    if not url:
        return None

    import requests

    cache_dir = _app_data_dir() / "spotify_covers"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
    path = cache_dir / f"{digest}.jpg"
    if path.exists() and path.stat().st_size > 0:
        return path

    response = requests.get(url, timeout=8)
    response.raise_for_status()
    path.write_bytes(response.content)
    return path


def _cache_media_cover(data: bytes) -> Path | None:
    if not data:
        return None

    cache_dir = _app_data_dir() / "spotify_covers"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(data).hexdigest()
    path = cache_dir / f"windows-{digest}.png"
    if not path.exists():
        path.write_bytes(data)
    return path


async def _windows_media_track_async() -> Optional[TrackInfo]:
    if os.name != "nt":
        return None

    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus,
    )
    from winrt.windows.storage.streams import DataReader

    manager = await GlobalSystemMediaTransportControlsSessionManager.request_async()
    session = next(
        (
            item
            for item in manager.get_sessions()
            if "spotify" in item.source_app_user_model_id.casefold()
        ),
        None,
    )
    if session is None:
        return None

    properties = await session.try_get_media_properties_async()
    if not properties or not properties.title:
        return None

    timeline = session.get_timeline_properties()
    playback = session.get_playback_info()
    cover_path = None
    if properties.thumbnail:
        stream = await properties.thumbnail.open_read_async()
        reader = DataReader(stream.get_input_stream_at(0))
        loaded = await reader.load_async(stream.size)
        data = bytearray(loaded)
        reader.read_bytes(data)
        cover_path = _cache_media_cover(bytes(data))

    progress_ms = max(0, int(timeline.position.total_seconds() * 1000))
    duration_ms = max(0, int(timeline.end_time.total_seconds() * 1000))
    return TrackInfo(
        title=properties.title,
        artist=properties.artist or properties.album_artist or "Unknown Artist",
        progress_ms=progress_ms,
        duration_ms=duration_ms,
        cover_path=cover_path,
        is_playing=(
            playback.playback_status
            == GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING
        ),
    )


def _windows_media_track() -> Optional[TrackInfo]:
    try:
        return asyncio.run(_windows_media_track_async())
    except Exception:
        return None


def get_current_track(config: Config) -> Optional[TrackInfo]:
    global _spotify_api_retry_at

    import spotipy
    from spotipy.exceptions import SpotifyException
    from spotipy.oauth2 import SpotifyOAuth

    if not config.spotify_client_id or not config.spotify_client_secret:
        raise RuntimeError("config.json icinde Spotify client bilgileri eksik.")

    if time.monotonic() >= _spotify_api_retry_at:
        auth = SpotifyOAuth(
            client_id=config.spotify_client_id,
            client_secret=config.spotify_client_secret,
            redirect_uri=config.spotify_redirect_uri,
            scope="user-read-currently-playing user-read-playback-state",
            cache_path=str(_token_cache_path()),
            requests_timeout=8,
            open_browser=True,
        )
        spotify = spotipy.Spotify(
            auth_manager=auth,
            requests_timeout=8,
            retries=0,
            status_retries=0,
            backoff_factor=0,
        )
        try:
            current = spotify.current_playback(additional_types="track")
            if not current or not current.get("item"):
                current = spotify.current_user_playing_track()
            if current and current.get("item"):
                item = current["item"]
                images = item.get("album", {}).get("images", [])
                cover_url = images[-1]["url"] if images else None
                artist_list = item.get("artists", [])
                first_artist = artist_list[0]["name"] if artist_list else "Unknown Artist"
                return TrackInfo(
                    title=item.get("name", "Unknown"),
                    artist=first_artist,
                    progress_ms=int(current.get("progress_ms") or 0),
                    duration_ms=int(item.get("duration_ms") or 0),
                    cover_path=_cache_cover(cover_url),
                    cover_url=cover_url,
                    is_playing=bool(current.get("is_playing")),
                )
        except SpotifyException as exc:
            if exc.http_status == 429:
                headers = getattr(exc, "headers", None) or {}
                retry_seconds = int(headers.get("Retry-After", 300))
                _spotify_api_retry_at = time.monotonic() + max(30, retry_seconds)
            else:
                _spotify_api_retry_at = time.monotonic() + 15
        except Exception:
            _spotify_api_retry_at = time.monotonic() + 15

    return _windows_media_track()
