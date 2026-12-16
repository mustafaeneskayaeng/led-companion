from __future__ import annotations

import argparse
import asyncio
import time
from pathlib import Path

from .config import DEFAULT_RENDER_PATH, load_config
from .display import PanelDisplay, send_image, set_brightness
from .now_playing import TrackInfo, render_spotify_idle, render_now_playing
from .spotify_client import get_current_track


def run_test(args: argparse.Namespace) -> None:
    config = load_config()
    output = Path(args.output) if args.output else DEFAULT_RENDER_PATH
    track = TrackInfo(
        title=args.title,
        artist=args.artist,
        progress_ms=int(float(args.progress) * 1000),
        duration_ms=int(float(args.duration) * 1000),
        cover_path=Path(args.cover) if args.cover else None,
    )
    render_now_playing(config, track, output, tick=args.tick)
    print(f"Rendered: {output}")
    if not args.no_send:
        set_brightness(config)
        send_image(config, output)


async def _run_spotify_loop(args: argparse.Namespace) -> None:
    config = load_config()
    output = DEFAULT_RENDER_PATH
    last_key = None
    tick = 0

    async with PanelDisplay(config) as panel:
        while True:
            try:
                track = get_current_track(config)
                if not track:
                    render_spotify_idle(config, output)
                    key = ("idle", tick // 10)
                else:
                    key = (track.title, track.artist, track.is_playing, track.progress_ms // 5000, tick)
                    render_now_playing(config, track, output, tick=tick)

                if key != last_key or args.force_send:
                    await panel.send_image(output)
                    last_key = key

            except Exception as exc:
                print(f"Error: {exc}")

            tick += 1
            await asyncio.sleep(config.poll_seconds)


def run_spotify(args: argparse.Namespace) -> None:
    try:
        asyncio.run(_run_spotify_loop(args))
    except KeyboardInterrupt:
        print("Stopped.")


def run_gui(_args: argparse.Namespace) -> None:
    from .tk_bootstrap import configure_tk

    configure_tk()
    from .gui import run_gui as start_gui

    start_gui()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LED Companion V1")
    sub = parser.add_subparsers(dest="command", required=True)

    test = sub.add_parser("test", help="Render local now-playing test data")
    test.add_argument("--cover", help="Local cover image path")
    test.add_argument("--title", default="NUMB")
    test.add_argument("--artist", default="LINKIN PARK")
    test.add_argument("--progress", type=float, default=70, help="Progress in seconds")
    test.add_argument("--duration", type=float, default=187, help="Duration in seconds")
    test.add_argument("--tick", type=int, default=0, help="Text scroll tick")
    test.add_argument("--output", help="Output PNG path")
    test.add_argument("--no-send", action="store_true")
    test.set_defaults(func=run_test)

    spotify = sub.add_parser("spotify", help="Run Spotify Now Playing loop")
    spotify.add_argument("--force-send", action="store_true", help="Send every poll, even if content key is same")
    spotify.set_defaults(func=run_spotify)

    gui = sub.add_parser("gui", help="Open LED Companion desktop app")
    gui.set_defaults(func=run_gui)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)
