"""Main window and user settings views."""
import tkinter as tk
from tkinter import ttk


LABELS = {
    "Spotify": "Spotify",
    "Saat": "Ana ekran",
    "Gorsel": "Görsel",
    "Yazi": "Yazı",
    "GIF": "GIF",
    "Otomatik": "Otomatik",
}

BG = "#151819"
PANEL = "#1d2223"
FIELD = "#252b2c"
TEXT = "#f0f3f2"
MUTED = "#a0aaa7"
ACCENT = "#36c6ad"


def build_interface(app):
    app.geometry("1120x800")
    app.minsize(880, 680)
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
    app.mode_label = ttk.Label(header, text="Ana ekran", font=("Segoe UI", 17, "bold"))
    app.mode_label.pack(side="left")
    app._dark_button(header, "Ayarlar", app._open_settings).pack(side="right")

    nav = ttk.Frame(root)
    nav.pack(fill="x", pady=(0, 16))
    app.mode_buttons = {}
    for mode, label in LABELS.items():
        button = app._dark_button(nav, label, lambda m=mode: app._set_mode(m))
        button.pack(side="left", expand=True, fill="x", padx=(0, 7))
        app.mode_buttons[mode] = button

    preview_header = ttk.Frame(root)
    preview_header.pack(fill="x", pady=(0, 7))
    ttk.Label(preview_header, text="PANEL ÖNİZLEMESİ", style="Muted.TLabel").pack(side="left")
    ttk.Label(preview_header, text="64 × 16", style="Muted.TLabel").pack(side="right")
    app.preview_host = tk.Frame(root, bg="#202728", highlightthickness=1, highlightbackground="#30393a")
    app.preview_host.pack(fill="x")
    app.preview_label = tk.Label(app.preview_host, bg="#202728", borderwidth=0, anchor="center")
    app.preview_label.pack(fill="x", expand=True)
    app.preview_host.bind("<Configure>", app._preview_resized)

    brightness_row = ttk.Frame(root)
    brightness_row.pack(fill="x", pady=(14, 14))
    ttk.Label(brightness_row, text="Parlaklık").pack(side="left")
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
    app.editor_host.pack(fill="both", expand=True, pady=(2, 12))

    app.home_editor = ttk.Frame(app.editor_host)
    app.home_location_label = ttk.Label(
        app.home_editor,
        text=f"{app.weather_location.label} · Saat, hava ve sıcaklık",
        style="Muted.TLabel",
    )
    app.home_location_label.pack(side="left", anchor="center")
    app._dark_button(app.home_editor, "Konumu ayarla", lambda: app._open_settings("Konum")).pack(side="right")

    app.text_editor = ttk.Frame(app.editor_host)
    app.custom_text = tk.StringVar(value="Çok güzel")
    app.bottom_text = tk.StringVar(value="İyi ki buradasın")
    for label, variable, target in [
        ("Üst satır / Mesaj", app.custom_text, "artist"),
        ("Alt satır", app.bottom_text, "text"),
    ]:
        row = ttk.Frame(app.text_editor)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=label, width=19).pack(side="left")
        entry = _entry(row, variable, font=("Segoe UI", 11))
        entry.pack(side="left", expand=True, fill="x", ipady=6, padx=(0, 10))
        entry.bind("<Return>", lambda _event: app._set_mode("Yazi"))
        variable.trace_add("write", lambda *_: app._schedule_preview())
        app._dark_button(row, "Renk", lambda t=target: app._choose_text_color(t)).pack(side="right")

    app.text_layout = tk.StringVar(value="image_scroll")
    layouts = ttk.Frame(app.text_editor)
    layouts.pack(fill="x", pady=(8, 10))
    for label, key in [
        ("Tek satır", "plain_scroll"),
        ("Alt alta", "plain_two"),
        ("Görsel + kayma", "image_scroll"),
        ("Görsel + alt alta", "image_two"),
    ]:
        ttk.Radiobutton(
            layouts,
            text=label,
            variable=app.text_layout,
            value=key,
            command=lambda: app._set_text_layout(app.text_layout.get()),
        ).pack(side="left", padx=(0, 14))
    app._dark_button(app.text_editor, "Yazı görseli seç", app._choose_text_icon).pack(anchor="w")

    app.media_editor = ttk.Frame(app.editor_host)
    app.media_name = ttk.Label(app.media_editor, text="Dosya seçilmedi", style="Muted.TLabel", wraplength=820)
    app.media_name.pack(side="left", fill="x", expand=True, padx=(0, 12))
    app._dark_button(
        app.media_editor,
        "Dosya seç",
        lambda: app._choose_gif() if app.mode == "GIF" else app._choose_image(),
    ).pack(side="right")

    footer = ttk.Frame(root)
    footer.pack(fill="x", pady=(2, 0))
    send = app._dark_button(footer, "Panele gönder", lambda: app._render_current(send=True, priority=True))
    send.configure(bg=ACCENT, fg="#10201d", activebackground="#5bd8c1", activeforeground="#10201d")
    send.pack(side="left")
    app.live_button = app._dark_button(footer, "Güncellemeyi başlat", app._toggle_live)
    app.live_button.pack(side="left", padx=(9, 0))
    app.status_label = ttk.Label(footer, text="Hazır", style="Muted.TLabel", anchor="e")
    app.status_label.pack(side="right", fill="x", expand=True, padx=(12, 0))
    app.info = app.status_label

    build_settings(app)


def build_settings(app):
    window = tk.Toplevel(app)
    window.title("LED Companion · Ayarlar")
    window.geometry("640x500")
    window.minsize(600, 460)
    window.configure(bg=BG)
    window.transient(app)
    window.withdraw()
    window.protocol("WM_DELETE_WINDOW", window.withdraw)
    app.settings_window = window

    root = ttk.Frame(window, padding=20)
    root.pack(fill="both", expand=True)
    ttk.Label(root, text="Ayarlar", font=("Segoe UI", 18, "bold")).pack(anchor="w", pady=(0, 14))
    app.settings_notebook = ttk.Notebook(root)
    app.settings_notebook.pack(fill="both", expand=True)

    spotify = ttk.Frame(app.settings_notebook, padding=16)
    app.settings_notebook.add(spotify, text="Spotify")
    ttk.Label(spotify, text="Spotify Developer bilgileri", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(
        spotify,
        text="Kimlik bilgileri yalnızca bu Windows kullanıcısının yerel ayar dosyasına kaydedilir.",
        style="Muted.TLabel",
        wraplength=540,
    ).pack(anchor="w", pady=(4, 14))
    app.spotify_client_id_var = tk.StringVar(value=app.config_data.spotify_client_id)
    app.spotify_client_secret_var = tk.StringVar(value=app.config_data.spotify_client_secret)
    app.spotify_redirect_var = tk.StringVar(value=app.config_data.spotify_redirect_uri)
    _setting_field(spotify, "Client ID", app.spotify_client_id_var)
    secret_row = ttk.Frame(spotify)
    secret_row.pack(fill="x", pady=6)
    ttk.Label(secret_row, text="Client Secret", width=18).pack(side="left", anchor="w")
    app.spotify_secret_entry = _entry(secret_row, app.spotify_client_secret_var, show="*")
    app.spotify_secret_entry.pack(side="left", fill="x", expand=True, ipady=6)
    app.show_secret_var = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        spotify,
        text="Secret değerini göster",
        variable=app.show_secret_var,
        command=lambda: app.spotify_secret_entry.configure(show="" if app.show_secret_var.get() else "*"),
    ).pack(anchor="w", pady=(2, 10))
    _setting_field(spotify, "Redirect URI", app.spotify_redirect_var)
    ttk.Label(spotify, text="http://127.0.0.1:8888/callback", style="Muted.TLabel").pack(anchor="w", pady=(4, 0))

    panel = ttk.Frame(app.settings_notebook, padding=16)
    app.settings_notebook.add(panel, text="Panel")
    ttk.Label(panel, text="Bluetooth panel bağlantısı", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(
        panel,
        text="Panel açık ve iPixel Color bağlantısı kapalı olmalı.",
        style="Muted.TLabel",
    ).pack(anchor="w", pady=(4, 14))
    app.panel_address_var = tk.StringVar(value=app.config_data.panel_address)
    row = ttk.Frame(panel)
    row.pack(fill="x", pady=6)
    ttk.Label(row, text="Bluetooth adresi", width=18).pack(side="left", anchor="w")
    _entry(row, app.panel_address_var).pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 10))
    app._dark_button(row, "Paneli tara", app._scan_panel).pack(side="right")
    app.panel_settings_status = ttk.Label(panel, text="Tarama sonucu burada görünür.", style="Muted.TLabel")
    app.panel_settings_status.pack(anchor="w", pady=(8, 0))

    location = ttk.Frame(app.settings_notebook, padding=16)
    app.settings_notebook.add(location, text="Konum")
    ttk.Label(location, text="Hava durumu konumu", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(location, text="Hava verisi Open-Meteo'dan alınır; API anahtarı gerekmez.", style="Muted.TLabel").pack(
        anchor="w", pady=(4, 14)
    )
    city_row = ttk.Frame(location)
    city_row.pack(fill="x", pady=(0, 8))
    app.weather_query_var = tk.StringVar(value=app.weather_location.name)
    app.weather_city_entry = _entry(city_row, app.weather_query_var)
    app.weather_city_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 10))
    app._dark_button(city_row, "Şehir ara", app._search_weather_location).pack(side="right")
    result_row = ttk.Frame(location)
    result_row.pack(fill="x", pady=(0, 10))
    app.weather_result_var = tk.StringVar()
    app.weather_result_combo = ttk.Combobox(result_row, textvariable=app.weather_result_var, state="readonly")
    app.weather_result_combo.pack(side="left", fill="x", expand=True, padx=(0, 10))
    app._dark_button(result_row, "Konumu kaydet", app._save_weather_location).pack(side="right")
    app.weather_detail = ttk.Label(
        location,
        text=f"Seçili konum: {app.weather_location.label}",
        style="Muted.TLabel",
        wraplength=540,
    )
    app.weather_detail.pack(fill="x", anchor="w", pady=(8, 0))
    app._dark_button(location, "Havayı yenile", app._refresh_weather).pack(anchor="w", pady=(12, 0))

    footer = ttk.Frame(root)
    footer.pack(fill="x", pady=(14, 0))
    ttk.Label(footer, text="Ayarlar bu bilgisayarda kalır.", style="Muted.TLabel").pack(side="left")
    app._dark_button(footer, "Kapat", window.withdraw).pack(side="right")
    save = app._dark_button(footer, "Ayarları kaydet", app._save_settings)
    save.configure(bg=ACCENT, fg="#10201d", activebackground="#5bd8c1", activeforeground="#10201d")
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


def _setting_field(parent, label, variable):
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=6)
    ttk.Label(row, text=label, width=18).pack(side="left", anchor="w")
    entry = _entry(row, variable)
    entry.pack(side="left", fill="x", expand=True, ipady=6)
    return entry


def sync_interface(app):
    for mode, button in app.mode_buttons.items():
        selected = mode == app.mode
        button.configure(
            bg="#29423d" if selected else PANEL,
            fg="#f3f7f5" if selected else "#c5cecb",
            highlightbackground=ACCENT if selected else "#343c3d",
        )
    app.mode_label.configure(text=LABELS.get(app.mode, app.mode))
    app.home_editor.pack_forget()
    app.text_editor.pack_forget()
    app.media_editor.pack_forget()
    if app.mode == "Saat":
        app.home_editor.pack(fill="x")
        app.home_location_label.configure(text=f"{app.weather_location.label} · Saat, hava ve sıcaklık")
    elif app.mode == "Yazi":
        app.text_editor.pack(fill="x")
    elif app.mode in {"GIF", "Gorsel"}:
        app.media_editor.pack(fill="x")
        selected = app.selected_gif if app.mode == "GIF" else app.selected_image
        app.media_name.configure(text=selected.name if selected else "Dosya seçilmedi")
    app.live_button.configure(text="Güncellemeyi durdur" if app.live else "Güncellemeyi başlat")
