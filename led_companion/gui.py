from __future__ import annotations

import asyncio
import ctypes
import hashlib
import os
import shutil
import tempfile
import queue
import threading
import tkinter as tk
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageTk
import requests

from .config import DEFAULT_RENDER_PATH, ROOT, load_config, save_config
from .display import Esp32BridgeDisplay, PanelDisplay, create_panel_display, scan_led_devices
from .now_playing import TrackInfo, render_idle, render_now_playing, render_spotify_idle
from .renderers import (
    render_cover_gif,
    render_fit_image,
    render_image_two_line_text,
    render_image_text,
    render_message,
    render_plain_scrolling_text,
    render_two_line_text,
)
from .spotify_client import get_current_track
from .interface import MODE_KEYS, build_interface, localize_widgets, sync_interface
from .i18n import tr
from .weather import (
    WEATHER_REFRESH_SECONDS,
    WeatherLocation,
    WeatherSnapshot,
    fetch_weather,
    load_weather_location,
    save_weather_location,
    search_locations,
    weather_description,
    weather_kind,
)
from .weather_home import render_weather_home


class LedCompanionApp(tk.Tk):
    LIVE_MODES = {"Spotify", "Saat", "Yazi", "Otomatik"}
    SCROLL_STEP = 7
    TEXT_REFRESH_MS = 250
    SPOTIFY_REFRESH_MS = 350
    WEATHER_ANIMATION_MS = 1200

    def __init__(self) -> None:
        if os.name == "nt":
            try:
                set_app_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
                set_app_id.argtypes = [ctypes.c_wchar_p]
                set_app_id.restype = ctypes.c_long
                set_app_id("LEDCompanion.Desktop")
            except (AttributeError, OSError, ctypes.ArgumentError):
                pass
        super().__init__()
        self.title("LED Companion")

        self.config_data = load_config()
        self.language = self.config_data.language
        self.weather_location = load_weather_location()
        self.weather_snapshot: WeatherSnapshot | None = None
        self.weather_locations: list[WeatherLocation] = []
        self.weather_results: queue.Queue[tuple[str, object]] = queue.Queue()
        self.weather_polling = False
        self.weather_last_poll = 0.0
        self.weather_animation_frame = 0
        self.timer_after: str | None = None
        self.render_path = DEFAULT_RENDER_PATH
        self.gif_render_path = DEFAULT_RENDER_PATH.parent / "current.gif"
        self.output_path: Path = DEFAULT_RENDER_PATH
        self.mode = "Saat"
        self.tick = 0
        self.live = False
        self.sending = False
        self.selected_image: Path | None = None
        self.selected_gif: Path | None = None
        self.text_icon: Path | None = None
        self.text_layout = tk.StringVar(value="image_scroll")
        self.brightness_after: str | None = None
        self.preview_resize_after: str | None = None
        self._drag_origin: tuple[int, int, int, int] | None = None
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.panel_jobs: queue.Queue[tuple[str, object] | None] = queue.Queue()
        self.panel_thread: threading.Thread | None = None
        self.spotify_cached_track: TrackInfo | None = None
        self.spotify_last_poll = 0.0
        self.spotify_track_fetched_at = 0.0
        self.spotify_polling = False
        self.last_sent_digest = None
        self.preview_after = None
        self.window_icon_image = None
        self._load_app_icon()

        self._build_ui()
        self._render_current(send=False)
        self.after(100, self._apply_native_chrome)
        self.after(300, self._process_events)
        self.timer_after = self.after(1000, self._timer)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        build_interface(self)
        return

    def _tr(self, key: str, **values: object) -> str:
        return tr(self.language, key, **values)

    def _load_app_icon(self) -> None:
        ico = ROOT / "assets" / "led-companion.ico"
        png = ROOT / "assets" / "led-companion.png"
        try:
            self.iconbitmap(default=str(ico))
        except tk.TclError:
            pass
        try:
            with Image.open(png) as source:
                icon = source.convert("RGBA").resize((28, 28), Image.Resampling.NEAREST)
            self.window_icon_image = ImageTk.PhotoImage(icon)
            self.iconphoto(True, self.window_icon_image)
        except (OSError, tk.TclError):
            self.window_icon_image = None

    def _apply_native_chrome(self) -> None:
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.GetAncestor.restype = ctypes.c_void_p
            hwnd = user32.GetAncestor(ctypes.c_void_p(self.winfo_id()), 2)
            if not hwnd:
                raise OSError("Top-level window handle not found")
            user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
            user32.SetWindowLongW.restype = ctypes.c_long
            user32.SetWindowPos.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_uint,
            ]
            user32.SetWindowPos.restype = ctypes.c_bool
            user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.ShowWindow.restype = ctypes.c_bool
            user32.ShowWindow(hwnd, 0)
            style = user32.GetWindowLongW(hwnd, -16)
            style = (style & ~(0x00C00000 | 0x00040000)) | 0x00080000 | 0x00020000 | 0x00010000
            user32.SetWindowLongW(hwnd, -16, style)
            ex_style = user32.GetWindowLongW(hwnd, -20)
            ex_style = (ex_style & ~0x00000080) | 0x00040000
            user32.SetWindowLongW(hwnd, -20, ex_style)
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
            try:
                dwmapi = ctypes.windll.dwmapi
                dwmapi.DwmSetWindowAttribute.argtypes = [
                    ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint,
                ]
                dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
                dark_mode = ctypes.c_int(1)
                frame_color = ctypes.c_int(0x00201F1A)
                for attribute, value in (
                    (20, dark_mode),
                    (34, frame_color),
                    (35, frame_color),
                ):
                    dwmapi.DwmSetWindowAttribute(
                        hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value),
                    )
            except (AttributeError, OSError, ctypes.ArgumentError):
                pass
            user32.ShowWindow(hwnd, 5)
        except (AttributeError, OSError, ctypes.ArgumentError):
            pass

    def _set_dark_native_titlebar(self, window: tk.Misc) -> None:
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.GetAncestor.restype = ctypes.c_void_p
            hwnd = user32.GetAncestor(ctypes.c_void_p(window.winfo_id()), 2)
            if not hwnd:
                return
            dwmapi = ctypes.windll.dwmapi
            dwmapi.DwmSetWindowAttribute.argtypes = [
                ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint,
            ]
            dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
            dark_mode = ctypes.c_int(1)
            frame_color = ctypes.c_int(0x00201F1A)
            for attribute, value in ((20, dark_mode), (34, frame_color), (35, frame_color)):
                dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value),
                )
        except (AttributeError, OSError, ctypes.ArgumentError, tk.TclError):
            pass

    def _drag_window(self, _event: tk.Event) -> None:
        if os.name == "nt":
            try:
                user32 = ctypes.windll.user32
                user32.ReleaseCapture()
                hwnd = user32.GetAncestor(self.winfo_id(), 2)
                user32.PostMessageW(hwnd, 0x00A1, 2, 0)
                return
            except (AttributeError, OSError):
                pass

    def _toggle_maximize(self) -> None:
        self.state("normal" if self.state() == "zoomed" else "zoomed")
        self.maximize_button.configure(text="❐" if self.state() == "zoomed" else "□")

    def _open_settings(self, tab: str | None = None) -> None:
        if tab:
            tabs = {"Genel": 0, "Spotify": 1, "Panel": 2, "Konum": 3}
            self.settings_notebook.select(tabs.get(tab, 0))
        self.settings_window.deiconify()
        self.after_idle(lambda: self._set_dark_native_titlebar(self.settings_window))
        self.settings_window.lift()
        self.settings_window.focus_force()

    def _save_settings(self) -> None:
        self.config_data = replace(
            self.config_data,
            language="en" if self.language_var.get() == "English" else "tr",
            connection_mode=self.connection_mode_var.get(),
            esp32_url=self.esp32_url_var.get().strip().rstrip("/"),
            panel_address=self.panel_address_var.get().strip(),
            spotify_client_id=self.spotify_client_id_var.get().strip(),
            spotify_client_secret=self.spotify_client_secret_var.get().strip(),
            spotify_redirect_uri=self.spotify_redirect_var.get().strip(),
        )
        try:
            save_config(self.config_data)
        except OSError as exc:
            messagebox.showerror(self._tr("settings.save_error"), str(exc), parent=self.settings_window)
            return
        self.language = self.config_data.language
        localize_widgets(self)
        sync_interface(self)
        self.panel_settings_status.configure(text=self._tr("settings.panel_saved"))
        if self.weather_snapshot:
            self._show_weather_summary(self.weather_snapshot)
        else:
            self.weather_detail.configure(
                text=self._tr("location.selected", place=self.weather_location.label)
            )
        self.settings_window.withdraw()
        self.status_label.configure(text=self._tr("settings.saved"))
        if self.mode in {"Spotify", "Otomatik"}:
            self.spotify_last_poll = 0.0
            self._render_current(send=self.live, priority=True)

    def _preview_resized(self, _event: tk.Event | None = None) -> None:
        if self.preview_resize_after:
            self.after_cancel(self.preview_resize_after)
        self.preview_resize_after = self.after(70, self._update_preview)

    def _dark_button(
        self,
        parent: tk.Misc,
        text: str,
        command,
        *,
        key: str | None = None,
        primary: bool = False,
        large: bool = False,
    ) -> tk.Button:
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg="#2ba88f" if primary else "#252d2f",
            fg="#10211e" if primary else "#e4eae8",
            activebackground="#3ab79e" if primary else "#303a3c",
            activeforeground="#10211e" if primary else "#ffffff",
            relief="flat",
            padx=18 if large else 13,
            pady=8 if large else 7,
            height=2 if large else 0,
            highlightthickness=1 if large or primary else 0,
            highlightbackground="#258d7a" if primary else "#30393a",
            cursor="hand2",
            font=("Segoe UI", 10, "bold" if large or primary else "normal"),
        )
        if key:
            button._translation_key = key
        return button

    def _brightness_changed(self, _value: str) -> None:
        value = int(float(_value))
        self.brightness_text.set(f"{value}%")
        self.config_data = replace(self.config_data, brightness=value)
        if self.brightness_after:
            self.after_cancel(self.brightness_after)
        self.brightness_after = self.after(350, self._queue_brightness)

    def _set_text_layout(self, layout: str) -> None:
        self.text_layout.set(layout)
        self.mode = "Yazi"
        self.live = True
        sync_interface(self)
        self._render_current(send=True, priority=True)

    def _choose_text_color(self, target: str) -> None:
        current = self.config_data.artist_color if target == "artist" else self.config_data.text_color
        initial = f"#{current[0]:02x}{current[1]:02x}{current[2]:02x}"
        _rgb, hex_color = colorchooser.askcolor(color=initial, title=self._tr("dialog.text_color"))
        if not hex_color:
            return
        selected = tuple(int(hex_color[index:index + 2], 16) for index in (1, 3, 5))
        if target == "artist":
            self.config_data = replace(self.config_data, artist_color=selected)
        else:
            self.config_data = replace(self.config_data, text_color=selected)
        if self.mode in {"Yazi", "Spotify", "Otomatik"}:
            self._render_current(send=True, priority=True)

    def _set_mode(self, mode: str) -> None:
        if mode == "Gorsel" and not self.selected_image:
            self._choose_image()
            return
        if mode == "GIF" and not self.selected_gif:
            self._choose_gif()
            return
        self.mode = mode
        self.mode_label.configure(text=f"Mod: {mode}")
        self.live = mode in self.LIVE_MODES
        self.live_button.configure(text="Canli Durdur" if self.live else "Canli Baslat")
        self._render_current(send=True, priority=True)
        self._schedule_weather_animation()

    def _choose_image(self) -> None:
        path = filedialog.askopenfilename(
            title=self._tr("dialog.image"),
            filetypes=[(self._tr("dialog.images"), "*.png *.jpg *.jpeg *.bmp *.webp"), (self._tr("dialog.all_files"), "*.*")],
        )
        if path:
            self.selected_image = Path(path)
            self.mode = "Gorsel"
            self.live = False
            self.live_button.configure(text="Canli Baslat")
            self.mode_label.configure(text="Mod: Gorsel")
            self._render_current(send=True, priority=True)

    def _choose_text_icon(self) -> None:
        path = filedialog.askopenfilename(
            title=self._tr("dialog.text_image"),
            filetypes=[(self._tr("dialog.images"), "*.png *.jpg *.jpeg *.bmp *.webp"), (self._tr("dialog.all_files"), "*.*")],
        )
        if path:
            self.text_icon = Path(path)
            self.mode = "Yazi"
            self.live = False
            self.live_button.configure(text="Canli Baslat")
            self.mode_label.configure(text="Mod: Yazi")
            self._render_current(send=True, priority=True)

    def _choose_gif(self) -> None:
        path = filedialog.askopenfilename(
            title=self._tr("dialog.gif"),
            filetypes=[
                (self._tr("dialog.gifs"), "*.gif"),
                (self._tr("dialog.animated_webp"), "*.webp"),
                (self._tr("dialog.all_files"), "*.*"),
            ],
        )
        if path:
            self.selected_gif = Path(path)
            self.mode = "GIF"
            self.live = False
            self.live_button.configure(text="Canli Baslat")
            self.mode_label.configure(text="Mod: GIF")
            self._render_current(send=True, priority=True)

    def _get_spotify_track(self) -> TrackInfo | None:
        now = time.monotonic()
        if not self.spotify_polling and now - self.spotify_last_poll >= self.config_data.poll_seconds:
            self.spotify_polling = True
            self.spotify_last_poll = now
            threading.Thread(target=self._spotify_poll_worker, daemon=True).start()

        track = self.spotify_cached_track
        if track and track.is_playing and track.duration_ms > 0:
            elapsed_ms = int((now - self.spotify_track_fetched_at) * 1000)
            return replace(track, progress_ms=min(track.duration_ms, track.progress_ms + elapsed_ms))
        return track

    def _spotify_poll_worker(self) -> None:
        try:
            track = get_current_track(self.config_data)
            self.spotify_cached_track = track
            self.spotify_track_fetched_at = time.monotonic()
            if track:
                self.events.put(("status.spotify_updated", track.title[:20]))
            else:
                self.events.put(("status.spotify_wait", None))
        except Exception as exc:
            message = str(exc)
            self.events.put(("status.spotify_error", message))
        finally:
            self.spotify_polling = False

    def _render_current(self, send: bool, priority: bool = False) -> None:
        try:
            sync_interface(self)
            self.output_path = self.render_path
            if self.mode == "Spotify":
                track = self._get_spotify_track()
                if track:
                    render_now_playing(
                        self.config_data,
                        track,
                        self.render_path,
                        tick=self.tick,
                    )
                else:
                    render_spotify_idle(self.config_data, self.render_path)
                    if self.spotify_polling:
                        send = False
            elif self.mode == "Saat":
                self._request_weather()
                render_weather_home(
                    self.config_data,
                    self.render_path,
                    self.weather_snapshot,
                    animation_frame=self.weather_animation_frame,
                    language=self.language,
                )
            elif self.mode == "Gorsel":
                if self.selected_image:
                    render_fit_image(self.config_data, self.selected_image, self.render_path)
                else:
                    render_message(self.config_data, self.render_path, "GORSEL", "DOSYA SEC", tick=self.tick)
            elif self.mode == "Yazi":
                layout = self.text_layout.get()
                if layout == "plain_scroll":
                    render_plain_scrolling_text(
                        self.config_data,
                        self.custom_text.get(),
                        self.render_path,
                        tick=self.tick,
                    )
                elif layout == "plain_two":
                    render_two_line_text(
                        self.config_data,
                        self.custom_text.get(),
                        self.bottom_text.get(),
                        self.render_path,
                        tick=self.tick,
                    )
                elif layout == "image_two":
                    render_image_two_line_text(
                        self.config_data,
                        self.text_icon or self.selected_image,
                        self.custom_text.get(),
                        self.bottom_text.get(),
                        self.render_path,
                        tick=self.tick,
                    )
                else:
                    render_image_text(
                        self.config_data,
                        self.text_icon or self.selected_image,
                        self.custom_text.get(),
                        self.render_path,
                        tick=self.tick,
                    )
            elif self.mode == "GIF":
                if self.selected_gif:
                    self.output_path = render_cover_gif(self.config_data, self.selected_gif, self.gif_render_path)
                else:
                    render_message(self.config_data, self.render_path, "GIF", "DOSYA SEC", tick=self.tick)
            elif self.mode == "Otomatik":
                track = self._get_spotify_track()
                if track:
                    render_now_playing(
                        self.config_data,
                        track,
                        self.render_path,
                        tick=self.tick,
                    )
                else:
                    self._request_weather()
                    render_weather_home(
                        self.config_data,
                        self.render_path,
                        self.weather_snapshot,
                        animation_frame=self.weather_animation_frame,
                        language=self.language,
                    )
            else:
                render_idle(self.config_data, self.render_path, self.mode[:8])

            self._update_preview()
            if send:
                self._send_current(force=priority)
        except Exception as exc:
            self.status_label.configure(text=self._tr("status.error", error=exc))

    def _update_preview(self) -> None:
        self.preview_resize_after = None
        try:
            with Image.open(self.output_path) as source:
                source.seek(0)
                image = source.convert("RGB")
        except (OSError, EOFError):
            return
        available_width = self.preview_area.winfo_width() - 24
        if available_width < 64:
            available_width = max(320, self.winfo_width() - 64)
        target_width = min(832, available_width)
        target_height = max(1, round(target_width * image.height / image.width))
        image = image.resize((target_width, target_height), Image.Resampling.NEAREST)
        self.preview_image = ImageTk.PhotoImage(image)
        self.preview_label.configure(image=self.preview_image)

    def _send_current(self, force: bool = False) -> None:
        if self.sending and not force:
            return
        digest = hashlib.sha256(self.output_path.read_bytes()).hexdigest()
        if not force and digest == self.last_sent_digest:
            return
        self._ensure_panel_thread()
        if force:
            self._clear_panel_queue()
        self.sending = True
        kind = "gif" if self.output_path.suffix.lower() == ".gif" else "image"
        if kind == "gif":
            kind = "gif_direct"
        mode_name = self._tr(MODE_KEYS.get(self.mode, "mode.home"))
        self.status_label.configure(text=self._tr("status.sending", mode=mode_name))
        with tempfile.NamedTemporaryFile(prefix="led-frame-", suffix=self.output_path.suffix, delete=False) as temporary:
            snapshot = Path(temporary.name)
        shutil.copyfile(self.output_path, snapshot)
        self.last_sent_digest = digest
        self.panel_jobs.put((kind, snapshot))

    def _schedule_preview(self) -> None:
        if self.preview_after:
            self.after_cancel(self.preview_after)
        self.preview_after = self.after(180, lambda: self._render_current(send=False))

    def _request_weather(self, force: bool = False) -> None:
        now = time.monotonic()
        if self.weather_polling or (not force and now - self.weather_last_poll < WEATHER_REFRESH_SECONDS):
            return
        self.weather_polling = True
        self.weather_last_poll = now
        threading.Thread(
            target=self._weather_poll_worker,
            args=(self.weather_location,),
            daemon=True,
        ).start()

    def _weather_poll_worker(self, location: WeatherLocation) -> None:
        try:
            self.weather_results.put(("snapshot", fetch_weather(location)))
        except Exception as exc:
            self.weather_last_poll = time.monotonic() - WEATHER_REFRESH_SECONDS + 60
            self.weather_results.put(("weather_error", str(exc)))
        finally:
            self.weather_polling = False

    def _refresh_weather(self) -> None:
        if self.weather_polling:
            self.weather_detail.configure(text=self._tr("location.refresh_busy"))
            return
        self.weather_detail.configure(text=self._tr("location.refreshing", place=self.weather_location.label))
        self._request_weather(force=True)

    def _search_weather_location(self) -> None:
        query = self.weather_query_var.get().strip()
        if len(query) < 2:
            self.weather_detail.configure(text=self._tr("location.query_short"))
            return
        self.weather_detail.configure(text=self._tr("location.searching"))

        def worker() -> None:
            try:
                self.weather_results.put(("locations", search_locations(query)))
            except Exception as exc:
                self.weather_results.put(("search_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _save_weather_location(self) -> None:
        selected = self.weather_result_var.get()
        location = next((item for item in self.weather_locations if item.label == selected), None)
        if location is None:
            self.weather_detail.configure(text=self._tr("location.choose_first"))
            return
        try:
            save_weather_location(location)
        except OSError as exc:
            self.weather_detail.configure(text=self._tr("location.save_error", error=exc))
            return
        self.weather_location = location
        self.weather_snapshot = None
        self.weather_last_poll = 0.0
        self.weather_detail.configure(text=self._tr("location.saved", place=location.label))
        self._request_weather(force=True)
        if self.mode in {"Saat", "Otomatik"}:
            self._render_current(send=self.live, priority=True)

    def _process_weather_results(self) -> None:
        while True:
            try:
                kind, payload = self.weather_results.get_nowait()
            except queue.Empty:
                return

            if kind == "locations":
                self.weather_locations = payload  # type: ignore[assignment]
                choices = [location.label for location in self.weather_locations]
                self.weather_result_combo.configure(values=choices)
                if choices:
                    self.weather_result_var.set(choices[0])
                    self.weather_detail.configure(text=self._tr("location.found", count=len(choices)))
                else:
                    self.weather_detail.configure(text=self._tr("location.not_found"))
            elif kind == "snapshot":
                snapshot = payload
                if snapshot.location != self.weather_location:  # type: ignore[union-attr]
                    self.weather_last_poll = 0.0
                    self._request_weather(force=True)
                    continue
                self.weather_snapshot = snapshot  # type: ignore[assignment]
                snapshot = self.weather_snapshot
                self._show_weather_summary(snapshot)
                if self.mode in {"Saat", "Otomatik"}:
                    self._render_current(send=self.live, priority=True)
                    self._schedule_weather_animation()
            elif kind in {"weather_error", "search_error"}:
                message = str(payload).splitlines()[0]
                key = "weather.error" if kind == "weather_error" else "location.search_error"
                self.weather_detail.configure(text=self._tr(key, error=message))
                if kind == "weather_error" and self.mode in {"Saat", "Otomatik"}:
                    self._render_current(send=self.live, priority=True)

    def _clear_panel_queue(self) -> None:
        while True:
            try:
                job = self.panel_jobs.get_nowait()
                if job and job[0] in {"image", "gif_direct"}:
                    Path(job[1]).unlink(missing_ok=True)
            except queue.Empty:
                return

    def _show_weather_summary(self, snapshot: WeatherSnapshot) -> None:
        self.weather_detail.configure(
            text=self._tr(
                "weather.summary",
                place=snapshot.location.label,
                condition=weather_description(snapshot.weather_code, self.language),
                temp=snapshot.temperature_c,
                feels=snapshot.apparent_temperature_c,
                low=snapshot.low_c,
                high=snapshot.high_c,
            )
        )

    def _queue_brightness(self) -> None:
        save_config(self.config_data)
        self._ensure_panel_thread()
        self.panel_jobs.put(("brightness", int(self.brightness.get())))

    def _ensure_panel_thread(self) -> None:
        if self.panel_thread is None or not self.panel_thread.is_alive():
            self.panel_thread = threading.Thread(target=self._panel_worker, daemon=True)
            self.panel_thread.start()

    def _panel_worker(self) -> None:
        async def run() -> None:
            panel: PanelDisplay | Esp32BridgeDisplay | None = None

            async def connect_panel() -> PanelDisplay | Esp32BridgeDisplay:
                active = create_panel_display(self.config_data)
                await active.__aenter__()
                return active

            async def close_panel() -> None:
                nonlocal panel
                if panel is None:
                    return
                try:
                    await panel.__aexit__(None, None, None)
                except Exception:
                    pass
                panel = None

            while True:
                job = await asyncio.to_thread(self.panel_jobs.get)
                if job is None:
                    await close_panel()
                    return

                attempts = 0
                while attempts < 3:
                    attempts += 1
                    try:
                        if panel is None:
                            panel = await connect_panel()

                        kind, payload = job
                        if kind == "image":
                            await panel.send_image(payload)  # type: ignore[union-attr,arg-type]
                            self.events.put(("status.panel_updated", None))
                        elif kind == "gif_direct":
                            await panel.send_image(payload, save_slot=0)  # type: ignore[union-attr,arg-type]
                            self.events.put(("status.gif_sent", None))
                        elif kind == "brightness":
                            await panel.set_brightness(int(payload))  # type: ignore[union-attr]
                            self.events.put(("status.brightness", int(payload)))
                        break
                    except Exception as exc:
                        await close_panel()
                        if attempts >= 3:
                            self.events.put(("status.send_error", str(exc)))
                        else:
                            self.events.put(("status.reconnecting", None))
                            await asyncio.sleep(1.0)

                if job[0] in {"image", "gif_direct"}:
                    Path(job[1]).unlink(missing_ok=True)

        asyncio.run(run())

    def _scan_panel(self) -> None:
        if self.connection_mode_var.get() == "esp32":
            self._check_esp32_bridge()
            return
        self.panel_settings_status.configure(text=self._tr("panel.scanning"))

        def worker() -> None:
            try:
                devices = asyncio.run(scan_led_devices())
                if not devices:
                    self.events.put(("status.panel_not_found", None))
                    return
                name, address = devices[0]
                self.events.put(("panel.found", (name, address)))
            except Exception as exc:
                self.events.put(("status.scan_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _check_esp32_bridge(self) -> None:
        url = self.esp32_url_var.get().strip().rstrip("/")
        if not url:
            self.panel_settings_status.configure(text=self._tr("status.bridge_url_missing"))
            return
        self.panel_settings_status.configure(text=self._tr("panel.bridge_checking"))

        def worker() -> None:
            try:
                response = requests.get(f"{url}/status", timeout=5)
                response.raise_for_status()
                state = response.json()
                state_key = "panel.state_connected" if state.get("panel_connected") else "panel.state_disconnected"
                panel_state = self._tr(state_key)
                self.events.put(("status.bridge_online", panel_state))
            except Exception as exc:
                self.events.put(("status.bridge_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _toggle_live(self) -> None:
        self.live = not self.live
        sync_interface(self)
        self.status_label.configure(text=self._tr("status.live_on" if self.live else "status.live_off"))
        if self.live:
            self._render_current(send=True, priority=True)
            self._schedule_weather_animation()

    def _weather_animation_active(self) -> bool:
        weather_mode = self.mode == "Saat" or (self.mode == "Otomatik" and self.spotify_cached_track is None)
        return bool(
            weather_mode
            and self.weather_snapshot
            and weather_kind(self.weather_snapshot.weather_code) in {"rain", "snow", "storm"}
        )

    def _schedule_weather_animation(self) -> None:
        if not self._weather_animation_active():
            return
        if self.timer_after:
            self.after_cancel(self.timer_after)
        self.timer_after = self.after(self.WEATHER_ANIMATION_MS, self._timer)

    def _timer(self) -> None:
        self.tick += self.SCROLL_STEP
        animating_weather = self._weather_animation_active()
        if animating_weather:
            self.weather_animation_frame += 1
        if self.live or self.mode == "Saat":
            self._render_current(send=self.live, priority=False)
        if self.mode == "Yazi":
            delay = self.TEXT_REFRESH_MS
        elif self.mode in {"Spotify", "Otomatik"}:
            delay = (
                self.WEATHER_ANIMATION_MS
                if self.mode == "Otomatik" and animating_weather
                else self.SPOTIFY_REFRESH_MS
            )
        elif self.mode == "Saat":
            delay = self.WEATHER_ANIMATION_MS if animating_weather else max(250, (60 - datetime.now().second) * 1000)
        else:
            delay = self.config_data.poll_seconds * 1000
        self.timer_after = self.after(delay, self._timer)

    def _process_events(self) -> None:
        self._process_weather_results()
        while not self.events.empty():
            key, payload = self.events.get()
            if key == "panel.found":
                name, address = payload
                message = self._tr("status.panel_found", name=name)
                self.panel_address_var.set(address)
                self.config_data = replace(self.config_data, panel_address=address)
                self.panel_settings_status.configure(text=message)
                try:
                    save_config(self.config_data)
                except OSError as exc:
                    self.panel_settings_status.configure(text=self._tr("panel.save_error", error=exc))
            elif key == "status.brightness":
                message = self._tr(key, value=payload)
            elif key == "status.spotify_updated":
                message = self._tr(key, title=payload)
            elif key in {"status.send_error", "status.scan_error", "status.spotify_error", "status.bridge_error"}:
                message = self._tr(key, error=payload)
            elif key == "status.bridge_online":
                message = self._tr(key, state=payload)
            else:
                message = self._tr(key)
            self.status_label.configure(text=message)
            if key in {"status.panel_not_found", "status.scan_error", "status.bridge_online", "status.bridge_error"}:
                self.panel_settings_status.configure(text=message)
            if key == "status.spotify_updated" and self.mode in {"Spotify", "Otomatik"}:
                self.sending = False
                self._render_current(send=self.live, priority=True)
            if key in {"status.panel_updated", "status.gif_sent"}:
                self.sending = False
            if key == "status.send_error":
                self.sending = False
                self.last_sent_digest = None
                self.panel_thread = None
        self.after(300, self._process_events)

    def _on_close(self) -> None:
        self.panel_jobs.put(None)
        self.destroy()


def run_gui() -> None:
    try:
        app = LedCompanionApp()
        app.mainloop()
    except tk.TclError as exc:
        messagebox.showerror("LED Companion", str(exc))
