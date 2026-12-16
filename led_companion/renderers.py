from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from .config import Config
from .pixel_font import draw_text, paste_text_window, render_text_strip, text_size


def _paste_center_or_scroll(
    base: Image.Image,
    xy: tuple[int, int],
    size: tuple[int, int],
    text: str,
    fill: tuple[int, int, int],
    tick: int = 0,
    compact: bool = True,
) -> None:
    label = text.strip()
    strip = render_text_strip(label, fill, compact=compact)
    window_w, window_h = size
    if strip.width <= window_w:
        x = xy[0] + max(0, (window_w - strip.width) // 2)
        y = xy[1] + max(0, (window_h - strip.height) // 2)
        base.paste(strip, (x, y), strip)
        return
    paste_text_window(base, xy, size, label, fill, tick=tick, compact=compact)


def render_fit_image(config: Config, source: Path, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.open(source).convert("RGBA")
    image.thumbnail((config.panel_width, config.panel_height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (config.panel_width, config.panel_height), (0, 0, 0, 255))
    canvas.alpha_composite(image, ((config.panel_width - image.width) // 2, (config.panel_height - image.height) // 2))
    canvas.convert("RGB").save(output_path)
    return output_path


def _fit_icon(source: Path, size: int = 16) -> Image.Image:
    image = Image.open(source).convert("RGBA")
    image.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 255))
    canvas.alpha_composite(image, ((size - image.width) // 2, (size - image.height) // 2))
    return canvas.convert("RGB")


def render_image_text(
    config: Config,
    icon_path: Path | None,
    text: str,
    output_path: Path,
    tick: int = 0,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    draw = ImageDraw.Draw(image)

    if icon_path and icon_path.exists():
        image.paste(_fit_icon(icon_path), (0, 0))
    else:
        draw.rectangle((2, 2, 13, 13), outline=config.artist_color)
        draw.point((5, 6), fill=config.artist_color)
        draw.line((3, 12, 8, 8, 13, 12), fill=config.artist_color)

    _paste_center_or_scroll(
        image,
        (18, 4),
        (config.panel_width - 18, 7),
        text.strip() or "MESAJ",
        config.text_color,
        tick=tick,
        compact=False,
    )
    image.save(output_path)
    return output_path


def render_plain_scrolling_text(
    config: Config,
    text: str,
    output_path: Path,
    tick: int = 0,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    _paste_center_or_scroll(
        image,
        (1, 4),
        (config.panel_width - 2, 7),
        text.strip() or "MESAJ",
        config.text_color,
        tick=tick,
        compact=False,
    )
    image.save(output_path)
    return output_path


def render_two_line_text(
    config: Config,
    top_text: str,
    bottom_text: str,
    output_path: Path,
    tick: int = 0,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    _paste_center_or_scroll(
        image,
        (1, 0),
        (config.panel_width - 2, 7),
        top_text.strip() or "UST YAZI",
        config.artist_color,
        tick=tick,
        compact=False,
    )
    _paste_center_or_scroll(
        image,
        (1, 9),
        (config.panel_width - 2, 7),
        bottom_text.strip() or "ALT YAZI",
        config.text_color,
        tick=tick // 2,
        compact=False,
    )
    image.save(output_path)
    return output_path


def render_image_two_line_text(
    config: Config,
    icon_path: Path | None,
    top_text: str,
    bottom_text: str,
    output_path: Path,
    tick: int = 0,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    draw = ImageDraw.Draw(image)

    if icon_path and icon_path.exists():
        image.paste(_fit_icon(icon_path), (0, 0))
    else:
        draw.rectangle((2, 2, 13, 13), outline=config.artist_color)
        draw.point((5, 6), fill=config.artist_color)
        draw.line((3, 12, 8, 8, 13, 12), fill=config.artist_color)

    _paste_center_or_scroll(
        image,
        (18, 0),
        (config.panel_width - 18, 7),
        top_text.strip() or "UST YAZI",
        config.artist_color,
        tick=tick,
        compact=False,
    )
    _paste_center_or_scroll(
        image,
        (18, 9),
        (config.panel_width - 18, 7),
        bottom_text.strip() or "ALT YAZI",
        config.text_color,
        tick=tick // 2,
        compact=False,
    )
    image.save(output_path)
    return output_path


def _fit_frame(image: Image.Image, width: int, height: int, zoom: float = 1.18) -> Image.Image:
    image = image.convert("RGBA")
    scale = min(width / image.width, height / image.height) * zoom
    resized = image.resize(
        (max(1, int(image.width * scale)), max(1, int(image.height * scale))),
        Image.Resampling.LANCZOS,
    )

    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 255))
    left = (width - resized.width) // 2
    top = (height - resized.height) // 2
    canvas.alpha_composite(resized, (left, top))
    return canvas.convert("RGB")


def render_cover_gif(config: Config, source: Path, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.open(source)
    frames: list[Image.Image] = []
    durations: list[int] = []

    index = 0
    while True:
        try:
            image.seek(index)
        except EOFError:
            break
        frames.append(_fit_frame(image.copy(), config.panel_width, config.panel_height))
        durations.append(int(image.info.get("duration", 80)))
        index += 1

    if not frames:
        raise ValueError("GIF icinde kare bulunamadi.")

    frames[0].save(
        output_path,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=False,
    )
    return output_path


def render_message(
    config: Config,
    output_path: Path,
    title: str,
    detail: str,
    tick: int = 0,
    accent: tuple[int, int, int] | None = None,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    accent = accent or config.artist_color
    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    paste_text_window(image, (1, 1), (config.panel_width - 2, 5), title, accent, tick=0, compact=True)
    paste_text_window(image, (1, 8), (config.panel_width - 2, 5), detail, config.text_color, tick=tick, compact=True)
    ImageDraw.Draw(image).line((0, 15, config.panel_width - 1, 15), fill=accent)
    image.save(output_path)
    return output_path
