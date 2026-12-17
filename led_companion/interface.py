"""Main window and user settings views."""
import tkinter as tk
from tkinter import ttk
from .i18n import tr


MODE_KEYS = {
    "Spotify": "mode.spotify",
    "Saat": "mode.home",
    "Gorsel": "mode.image",
    "Yazi": "mode.text",
    "GIF": "mode.gif",
    "Otomatik": "mode.auto",
}

BG = "#151819"
PANEL = "#1d2223"
FIELD = "#252b2c"
TEXT = "#f0f3f2"
MUTED = "#a0aaa7"
ACCENT = "#36c6ad"


def _label(app, parent, key, **options):
    widget = ttk.Label(parent, text=tr(app.language, key), **options)
    widget._translation_key = key
    return widget


def _mark(widget, key):
    widget._translation_key = key
    return widget


def build_interface(app):
    app.geometry("940x540")
    app.minsize(820, 500)
    app.configure(bg=BG)
    app.option_add("*Font", ("Segoe UI", 10))

    style = ttk.Style(app)
    style.theme_use("clam")
    style.configure("App.TFrame", background=BG)
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED)
    style.configure("TScale", background=BG, troughcolor="#333b3b")
    style.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT)
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
    style.configure("TRadiobutton", background=BG, foreground=TEXT)
    style.map("TRadiobutton", background=[("active", BG)])
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(16, 9))
    style.map("TNotebook.Tab", background=[("selected", "#29423d")], foreground=[("selected", TEXT)])

    titlebar = tk.Frame(app, bg="#1a1f20", height=44)
    titlebar.pack(fill="x")
    titlebar.pack_propagate(False)
    app.titlebar = titlebar
    if getattr(app, "window_icon_image", None):
        app.title_icon_label = tk.Label(titlebar, image=app.window_icon_image, bg="#1a1f20")
        app.title_icon_label.pack(side="left", padx=(12, 8))
        app.title_icon_label.bind("<ButtonPress-1>", app._drag_window)
    app.window_title_label = tk.Label(
        titlebar, text="LED Companion", bg="#1a1f20", fg=TEXT, font=("Segoe UI", 10, "bold")
    )
    app.window_title_label.pack(side="left", fill="y")
    app.window_title_label.bind("<ButtonPress-1>", app._drag_window)
    app.window_title_label.bind("<Double-Button-1>", lambda _event: app._toggle_maximize())
    controls = tk.Frame(titlebar, bg="#1a1f20")
    controls.pack(side="right", fill="y")
    app.minimize_button = _window_button(controls, "—", app.iconify)
    app.maximize_button = _window_button(controls, "□", app._toggle_maximize)
    _window_button(controls, "×", app._on_close, close=True)
    titlebar.bind("<ButtonPress-1>", app._drag_window)
    titlebar.bind("<Double-Button-1>", lambda _event: app._toggle_maximize())

    root = ttk.Frame(app, style="App.TFrame", padding=(22, 16, 22, 18))
    root.pack(fill="both", expand=True)

    header = ttk.Frame(root)
    header.pack(fill="x", pady=(0, 14))
    app.mode_label = _label(app, header, "mode.home", font=("Segoe UI", 17, "bold"))
    app.mode_label.pack(side="left")
    app._dark_button(header, tr(app.language, "settings"), app._open_settings, key="settings").pack(side="right")

    nav = ttk.Frame(root)
    nav.pack(fill="x", pady=(0, 16))
    app.mode_buttons = {}
    for mode, key in MODE_KEYS.items():
        button = app._dark_button(nav, tr(app.language, key), lambda m=mode: app._set_mode(m), key=key)
        button.pack(side="left", expand=True, fill="x", padx=(0, 7))
        app.mode_buttons[mode] = button

    preview_header = ttk.Frame(root)
    preview_header.pack(fill="x", pady=(0, 7))
    _label(app, preview_header, "preview", style="Muted.TLabel").pack(side="left")
    ttk.Label(preview_header, text="64 × 16", style="Muted.TLabel").pack(side="right")
    app.preview_area = ttk.Frame(root)
    app.preview_area.pack(fill="x")
    app.preview_host = tk.Frame(app.preview_area, bg=BG, borderwidth=0)
    app.preview_host.pack(anchor="center")
    app.preview_label = tk.Label(app.preview_host, bg=BG, borderwidth=0, anchor="center")
    app.preview_label.pack()
    app.preview_area.bind("<Configure>", app._preview_resized)

    brightness_row = ttk.Frame(root)
    brightness_row.pack(fill="x", pady=(14, 14))
    _label(app, brightness_row, "brightness").pack(side="left")
    app.brightness = tk.IntVar(value=app.config_data.brightness)
    ttk.Scale(
        brightness_row,
        from_=1,
        to=100,
        variable=app.brightness,
        command=app._brightness_changed,
    ).pack(side="left", fill="x", expand=True, padx=14)
    app.brightness_text = tk.StringVar(value=f"{app.config_data.brightness}%")
    ttk.Label(brightness_row, textvariable=app.brightness_text, width=5, anchor="e").pack(side="right")

    app.editor_host = ttk.Frame(root)
    app.editor_host.pack(fill="x", pady=(2, 12))

    app.home_editor = ttk.Frame(app.editor_host)
    app.home_location_label = _label(app, app.home_editor, "home_summary", style="Muted.TLabel")
    app.home_location_label.pack(side="left", anchor="center")
    app._dark_button(
        app.home_editor, tr(app.language, "set_location"), lambda: app._open_settings("Konum"), key="set_location"
    ).pack(side="right")

    app.text_editor = ttk.Frame(app.editor_host)
    app.custom_text = tk.StringVar(value="Çok güzel")
    app.bottom_text = tk.StringVar(value="İyi ki buradasın")
    for label_key, variable, target in [
        ("text_top", app.custom_text, "artist"),
        ("text_bottom", app.bottom_text, "text"),
    ]:
        row = ttk.Frame(app.text_editor)
        row.pack(fill="x", pady=4)
        _label(app, row, label_key, width=19).pack(side="left")
        entry = _entry(row, variable, font=("Segoe UI", 11))
        entry.pack(side="left", expand=True, fill="x", ipady=6, padx=(0, 10))
        entry.bind("<Return>", lambda _event: app._set_mode("Yazi"))
        variable.trace_add("write", lambda *_: app._schedule_preview())
        app._dark_button(row, tr(app.language, "color"), lambda t=target: app._choose_text_color(t), key="color").pack(side="right")

    app.text_layout = tk.StringVar(value="image_scroll")
    layouts = ttk.Frame(app.text_editor)
    layouts.pack(fill="x", pady=(8, 10))
    for label_key, layout_key in [
        ("layout.single", "plain_scroll"),
        ("layout.stacked", "plain_two"),
        ("layout.image_scroll", "image_scroll"),
        ("layout.image_stacked", "image_two"),
    ]:
        radio = ttk.Radiobutton(
            layouts,
            text=tr(app.language, label_key),
            variable=app.text_layout,
            value=layout_key,
            command=lambda: app._set_text_layout(app.text_layout.get()),
        )
        _mark(radio, label_key).pack(side="left", padx=(0, 14))
    app._dark_button(
        app.text_editor, tr(app.language, "choose_text_image"), app._choose_text_icon, key="choose_text_image"
    ).pack(anchor="w")

    app.media_editor = ttk.Frame(app.editor_host)
    app.media_name = _label(app, app.media_editor, "file_none", style="Muted.TLabel", wraplength=820)
    app.media_name.pack(side="left", fill="x", expand=True, padx=(0, 12))
    app._dark_button(
        app.media_editor,
        tr(app.language, "choose_file"),
        lambda: app._choose_gif() if app.mode == "GIF" else app._choose_image(),
        key="choose_file",
    ).pack(side="right")

    footer = tk.Frame(root, bg="#1b2122", highlightthickness=1, highlightbackground="#2c3637")
    footer.pack(fill="x", pady=(3, 0))
    footer_inner = tk.Frame(footer, bg="#1b2122", height=48)
    footer_inner.pack_propagate(False)
    footer_inner.pack(fill="x", padx=10, pady=9)
    app.send_button = app._dark_button(
        footer_inner,
        tr(app.language, "send_now"),
        lambda: app._render_current(send=True, priority=True),
        key="send_now",
        primary=True,
        large=True,
    )
    app.send_button.pack(side="left", fill="y", ipady=6)
    app.live_button = app._dark_button(
        footer_inner, tr(app.language, "live_start"), app._toggle_live, key="live_start", large=True
    )
    app.live_button.pack(side="left", fill="y", padx=(9, 0), ipady=6)
    app.status_label = ttk.Label(footer_inner, text="", style="Muted.TLabel", anchor="e")
    app.status_label.pack(side="right", padx=(14, 0))
    app.info = app.status_label

    build_settings(app)
    localize_widgets(app)


def build_settings(app):
    window = tk.Toplevel(app)
    window.title("LED Companion · Settings")
    window.geometry("620x500")
    window.minsize(580, 460)
    window.configure(bg=BG)
    window.transient(app)
    window.withdraw()
    window.update_idletasks()
    app._set_dark_native_titlebar(window)
    window.protocol("WM_DELETE_WINDOW", window.withdraw)
    app.settings_window = window

    root = ttk.Frame(window, padding=20)
    root.pack(fill="both", expand=True)
    _label(app, root, "settings.title", font=("Segoe UI", 18, "bold")).pack(anchor="w", pady=(0, 14))
    app.settings_notebook = ttk.Notebook(root)
    app.settings_notebook.pack(fill="both", expand=True)

    general = ttk.Frame(app.settings_notebook, padding=16)
    app.settings_notebook.add(general, text=tr(app.language, "settings.general"))
    app.settings_tab_frames = {"settings.general": general}
    _label(app, general, "settings.language", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    _label(app, general, "settings.language_note", style="Muted.TLabel").pack(anchor="w", pady=(4, 16))
    language_row = ttk.Frame(general)
    language_row.pack(fill="x", pady=4)
    app.language_var = tk.StringVar(value="English" if app.language == "en" else "Türkçe")
    _label(app, language_row, "settings.language", width=18).pack(side="left", anchor="w")
    app.language_combo = ttk.Combobox(
        language_row, textvariable=app.language_var, values=("English", "Türkçe"), state="readonly", width=18
    )
    app.language_combo.pack(side="left", anchor="w", ipady=4)

    spotify = ttk.Frame(app.settings_notebook, padding=16)
    app.settings_notebook.add(spotify, text=tr(app.language, "settings.spotify"))
    app.settings_tab_frames["settings.spotify"] = spotify
    _label(app, spotify, "spotify.details", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    _label(
        app,
        spotify,
        "spotify.local_note",
        style="Muted.TLabel",
        wraplength=540,
    ).pack(anchor="w", pady=(4, 14))
    app.spotify_client_id_var = tk.StringVar(value=app.config_data.spotify_client_id)
    app.spotify_client_secret_var = tk.StringVar(value=app.config_data.spotify_client_secret)
    app.spotify_redirect_var = tk.StringVar(value=app.config_data.spotify_redirect_uri)
    _setting_field(app, spotify, "Client ID", app.spotify_client_id_var)
    secret_row = ttk.Frame(spotify)
    secret_row.pack(fill="x", pady=6)
    ttk.Label(secret_row, text="Client Secret", width=18).pack(side="left", anchor="w")
    app.spotify_secret_entry = _entry(secret_row, app.spotify_client_secret_var, show="*")
    app.spotify_secret_entry.pack(side="left", fill="x", expand=True, ipady=6)
    app.show_secret_var = tk.BooleanVar(value=False)
    app.show_secret_checkbutton = ttk.Checkbutton(
        spotify,
        text=tr(app.language, "spotify.show_secret"),
        variable=app.show_secret_var,
        command=lambda: app.spotify_secret_entry.configure(show="" if app.show_secret_var.get() else "*"),
    )
    _mark(app.show_secret_checkbutton, "spotify.show_secret").pack(anchor="w", pady=(2, 10))
    _setting_field(app, spotify, "Redirect URI", app.spotify_redirect_var)
    _label(app, spotify, "spotify.redirect_note", style="Muted.TLabel").pack(anchor="w", pady=(4, 0))
    ttk.Label(spotify, text="http://127.0.0.1:8888/callback", style="Muted.TLabel").pack(anchor="w", pady=(2, 0))

    panel = ttk.Frame(app.settings_notebook, padding=16)
    app.settings_notebook.add(panel, text=tr(app.language, "settings.panel"))
    app.settings_tab_frames["settings.panel"] = panel
    _label(app, panel, "panel.details", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    app.panel_address_var = tk.StringVar(value=app.config_data.panel_address)
    app.connection_mode_var = tk.StringVar(value=app.config_data.connection_mode)
    _label(app, panel, "panel.connection_mode").pack(anchor="w", pady=(12, 4))
    method_row = ttk.Frame(panel)
    method_row.pack(fill="x", pady=(0, 10))
    for mode, key in (("pc_ble", "panel.mode_pc_ble"), ("esp32", "panel.mode_esp32")):
        radio = ttk.Radiobutton(method_row, text=tr(app.language, key), variable=app.connection_mode_var, value=mode)
        _mark(radio, key).pack(side="left", padx=(0, 18))

    app.direct_panel_settings = ttk.Frame(panel)
    _label(app, app.direct_panel_settings, "panel.note", style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
    direct_row = ttk.Frame(app.direct_panel_settings)
    direct_row.pack(fill="x", pady=4)
    _label(app, direct_row, "panel.address", width=18).pack(side="left", anchor="w")
    _entry(direct_row, app.panel_address_var).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 10))
    app._dark_button(direct_row, tr(app.language, "panel.scan"), app._scan_panel, key="panel.scan").pack(side="right")

    app.bridge_panel_settings = ttk.Frame(panel)
    _label(app, app.bridge_panel_settings, "panel.bridge_note", style="Muted.TLabel", wraplength=520).pack(
        anchor="w", pady=(0, 8)
    )
    bridge_row = ttk.Frame(app.bridge_panel_settings)
    bridge_row.pack(fill="x", pady=4)
    _label(app, bridge_row, "panel.bridge_url", width=18).pack(side="left", anchor="w")
    app.esp32_url_var = tk.StringVar(value=app.config_data.esp32_url)
    _entry(bridge_row, app.esp32_url_var).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 10))
    app._dark_button(
        bridge_row, tr(app.language, "panel.bridge_check"), app._check_esp32_bridge, key="panel.bridge_check"
    ).pack(side="right")

    app.panel_settings_status = _label(app, panel, "panel.scan_note", style="Muted.TLabel")
    app.panel_settings_status.pack(anchor="w", pady=(8, 0))
    app.connection_mode_var.trace_add("write", lambda *_: sync_connection_settings(app))
    sync_connection_settings(app)

    location = ttk.Frame(app.settings_notebook, padding=16)
    app.settings_notebook.add(location, text=tr(app.language, "settings.location"))
    app.settings_tab_frames["settings.location"] = location
    _label(app, location, "location.details", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    _label(app, location, "location.note", style="Muted.TLabel").pack(anchor="w", pady=(4, 14))
    city_row = ttk.Frame(location)
    city_row.pack(fill="x", pady=(0, 8))
    app.weather_query_var = tk.StringVar(value=app.weather_location.name)
    app.weather_city_entry = _entry(city_row, app.weather_query_var)
    app.weather_city_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 10))
    app._dark_button(city_row, tr(app.language, "location.search"), app._search_weather_location, key="location.search").pack(side="right")
    result_row = ttk.Frame(location)
    result_row.pack(fill="x", pady=(0, 10))
    app.weather_result_var = tk.StringVar()
    app.weather_result_combo = ttk.Combobox(result_row, textvariable=app.weather_result_var, state="readonly")
    app.weather_result_combo.pack(side="left", fill="x", expand=True, padx=(0, 10))
    app._dark_button(result_row, tr(app.language, "location.save"), app._save_weather_location, key="location.save").pack(side="right")
    app.weather_detail = _label(app, location, "location.selected", style="Muted.TLabel", wraplength=540)
    app.weather_detail.configure(text=tr(app.language, "location.selected", place=app.weather_location.label))
    app.weather_detail.pack(fill="x", anchor="w", pady=(8, 0))
    app._dark_button(
        location, tr(app.language, "location.refresh"), app._refresh_weather, key="location.refresh"
    ).pack(anchor="w", pady=(12, 0))

    footer = ttk.Frame(root)
    footer.pack(fill="x", pady=(14, 0))
    _label(app, footer, "settings.local_note", style="Muted.TLabel").pack(side="left")
    app._dark_button(footer, tr(app.language, "settings.close"), window.withdraw, key="settings.close").pack(side="right")
    save = app._dark_button(
        footer, tr(app.language, "settings.save"), app._save_settings, key="settings.save", primary=True
    )
    save.pack(side="right", padx=(0, 8))


def _window_button(parent, text, command, close=False):
    button = tk.Button(
        parent,
        text=text,
        command=command,
        bg="#1a1f20",
        fg="#ff7777" if close else TEXT,
        activebackground="#883f43" if close else "#343d3d",
        activeforeground="#ffffff",
        relief="flat",
        borderwidth=0,
        padx=0,
        width=6,
        font=("Segoe UI", 11),
        cursor="hand2",
    )
    button.pack(side="left", fill="y")
    return button


def _entry(parent, variable, show=None, font=("Segoe UI", 10)):
    return tk.Entry(
        parent,
        textvariable=variable,
        show=show,
        bg=FIELD,
        fg=TEXT,
        insertbackground=TEXT,
        relief="flat",
        borderwidth=0,
        font=font,
    )


def _setting_field(app, parent, label, variable):
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=6)
    ttk.Label(row, text=label, width=18).pack(side="left", anchor="w")
    entry = _entry(row, variable)
    entry.pack(side="left", fill="x", expand=True, ipady=6)
    return entry


def localize_widgets(app):
    def visit(parent):
        for widget in parent.winfo_children():
            key = getattr(widget, "_translation_key", None)
            if key:
                if key == "location.selected":
                    value = tr(app.language, key, place=app.weather_location.label)
                else:
                    value = tr(app.language, key)
                widget.configure(text=value)
            visit(widget)

    visit(app)
    for key, frame in app.settings_tab_frames.items():
        app.settings_notebook.tab(frame, text=tr(app.language, key))
    app.settings_window.title(f"LED Companion · {tr(app.language, 'settings.title')}")
    app.language_var.set("English" if app.language == "en" else "Türkçe")
    sync_connection_settings(app)


def sync_connection_settings(app):
    if not hasattr(app, "direct_panel_settings"):
        return
    app.direct_panel_settings.pack_forget()
    app.bridge_panel_settings.pack_forget()
    if app.connection_mode_var.get() == "esp32":
        app.bridge_panel_settings.pack(fill="x", pady=(0, 6))
    else:
        app.direct_panel_settings.pack(fill="x", pady=(0, 6))


def sync_interface(app):
    for mode, button in app.mode_buttons.items():
        selected = mode == app.mode
        button.configure(
            bg="#29423d" if selected else PANEL,
            fg="#f3f7f5" if selected else "#c5cecb",
            highlightbackground=ACCENT if selected else "#343c3d",
        )
    app.mode_label.configure(text=tr(app.language, MODE_KEYS.get(app.mode, "mode.home")))
    app.home_editor.pack_forget()
    app.text_editor.pack_forget()
    app.media_editor.pack_forget()
    if app.mode == "Saat":
        app.home_editor.pack(fill="x")
        app.home_location_label.configure(text=f"{app.weather_location.label} · {tr(app.language, 'home_summary')}")
    elif app.mode == "Yazi":
        app.text_editor.pack(fill="x")
    elif app.mode in {"GIF", "Gorsel"}:
        app.media_editor.pack(fill="x")
        selected = app.selected_gif if app.mode == "GIF" else app.selected_image
        app.media_name.configure(text=selected.name if selected else tr(app.language, "file_none"))
    actions = {
        "Spotify": ("action.spotify.send", "action.spotify.live"),
        "Saat": ("action.home.send", "action.home.live"),
        "Gorsel": ("action.image.send", None),
        "Yazi": ("action.text.send", "action.text.live"),
        "GIF": ("action.gif.send", None),
        "Otomatik": ("action.auto.send", "action.auto.live"),
    }
    send_key, live_key = actions.get(app.mode, ("send_now", None))
    app.send_button.configure(text=tr(app.language, send_key))
    if live_key:
        if not app.live_button.winfo_manager():
            app.live_button.pack(side="left", fill="y", padx=(9, 0), ipady=6)
        label_key = "live_stop" if app.live else live_key
        app.live_button.configure(text=tr(app.language, label_key))
    else:
        app.live_button.pack_forget()
