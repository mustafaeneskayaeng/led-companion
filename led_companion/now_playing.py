from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from .config import Config, ROOT
from .pixel_font import draw_text, paste_text_window, text_size


@dataclass(frozen=True)
class TrackInfo:
    title: str
    artist: str
    progress_ms: int
    duration_ms: int
    cover_path: Optional[Path] = None
    cover_url: Optional[str] = None
    is_playing: bool = True


def _font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/tahoma.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def _load_cover(track: TrackInfo) -> Image.Image:
    if track.cover_path:
        return Image.open(track.cover_path).convert("RGBA")
    if track.cover_url:
        import requests

        response = requests.get(track.cover_url, timeout=15)
        response.raise_for_status()
        return Image.open(BytesIO(response.content)).convert("RGBA")
    return Image.new("RGBA", (16, 16), (20, 20, 20, 255))


def _boost_color(color: tuple[int, int, int]) -> tuple[int, int, int]:
    strongest = max(color)
    if strongest < 24:
        return (220, 224, 228)
    scale = 255 / strongest
    boosted = tuple(max(18, min(255, int(channel * scale))) for channel in color)
    return boosted  # type: ignore[return-value]


def _color_candidates(image: Image.Image) -> tuple[
    list[tuple[int, tuple[int, int, int]]],
    list[tuple[int, tuple[int, int, int]]],
]:
    candidates: list[tuple[int, tuple[int, int, int]]] = []
    neutral_candidates: list[tuple[int, tuple[int, int, int]]] = []
    sample = image.convert("RGB").resize((12, 12), Image.Resampling.BILINEAR)
    colors = sample.getcolors(144) or []
    for count, color in colors:
        r, g, b = color
        brightness = (r + g + b) / 3
        saturation = max(color) - min(color)
        if brightness > 235:
            continue
        if brightness >= 18:
            neutral_score = int(count * brightness)
            neutral_candidates.append((neutral_score, color))
        if brightness < 10 or saturation < 10:
            continue
        score = int(count * (saturation * 2.2 + brightness * 0.25))
        candidates.append((score, color))
    return candidates, neutral_candidates


def _dominant_color(image: Image.Image) -> tuple[int, int, int]:
    candidates, neutral_candidates = _color_candidates(image)
    if not candidates:
        if neutral_candidates:
            return _boost_color(max(neutral_candidates, key=lambda item: item[0])[1])
        return (220, 224, 228)
    return _boost_color(max(candidates, key=lambda item: item[0])[1])


def _background_color_from_cover(image: Image.Image) -> tuple[int, int, int]:
    candidates, neutral_candidates = _color_candidates(image)
    source = max(candidates or neutral_candidates, key=lambda item: item[0])[1] if (candidates or neutral_candidates) else (22, 22, 24)
    r, g, b = source
    return (
        max(10, min(68, int(r * 0.34))),
        max(10, min(68, int(g * 0.34))),
        max(10, min(68, int(b * 0.34))),
    )


def _fit_cover_16(image: Image.Image) -> Image.Image:
    image = image.copy()
    image = ImageEnhance.Color(image).enhance(1.35)
    image = ImageEnhance.Contrast(image).enhance(1.22)
    image = ImageEnhance.Sharpness(image).enhance(1.8)
    image.thumbnail((16, 16), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (16, 16), (0, 0, 0, 255))
    canvas.alpha_composite(image, ((16 - image.width) // 2, (16 - image.height) // 2))
    return canvas.convert("RGB")


def _spotify_logo_16(inverted: bool = False) -> Image.Image:
    image = Image.new("RGB", (16, 16), (0, 0, 0))
    green = (30, 215, 96)
    black = (0, 0, 0)
    logo = (
        "................",
        "......GGGG......",
        "....GGGGGGGG....",
        "...GGGGGGGGGG...",
        "..GGGGGGGGGGGG..",
        "..GWWWWWWWWWGG..",
        ".GGGGGGGGGWWWGG.",
        ".GGGWWWWWWGGGGG.",
        ".GGGWGGGGWWWGGG.",
        ".GGGGWWWWGGGGGG.",
        "..GGWGGGWWWGGG..",
        "..GGGGGGGGGGGG..",
        "...GGGGGGGGGG...",
        "....GGGGGGGG....",
        "......GGGG......",
        "................",
    )
    colors = {
        "G": black if inverted else green,
        "W": green if inverted else black,
    }
    for y, row in enumerate(logo):
        for x, value in enumerate(row):
            if value in colors:
                image.putpixel((x, y), colors[value])
    return image


def _draw_pause_icon(draw: ImageDraw.ImageDraw) -> None:
    draw.rectangle((10, 1, 15, 8), fill=(0, 0, 0))
    draw.rectangle((11, 2, 12, 7), fill=(255, 255, 255))
    draw.rectangle((14, 2, 15, 7), fill=(255, 255, 255))


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def _windowed_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int, tick: int) -> str:
    if _text_width(draw, text, font) <= width:
        return text

    padded = f"{text}   "
    chars = max(1, len(padded))
    start = tick % chars
    rotated = padded[start:] + padded[:start]

    result = ""
    for char in rotated:
        if _text_width(draw, result + char, font) > width:
            break
        result += char
    return result


def _dim_color(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(channel * factor))) for channel in color)  # type: ignore[return-value]


def _visible_color(color: tuple[int, int, int], floor: int = 42) -> tuple[int, int, int]:
    strongest = max(color)
    if strongest == 0 or strongest >= floor:
        return color
    scale = floor / strongest
    return tuple(max(0, min(255, int(channel * scale))) for channel in color)  # type: ignore[return-value]


def _contrast_color(color: tuple[int, int, int], background: tuple[int, int, int]) -> tuple[int, int, int]:
    boosted = _boost_color(color)
    distance = sum(abs(boosted[index] - background[index]) for index in range(3))
    if distance < 120:
        strongest = max(range(3), key=lambda index: color[index])
        channels = [210, 210, 210]
        channels[strongest] = 255
        return tuple(channels)  # type: ignore[return-value]
    return boosted


def render_now_playing(
    config: Config,
    track: TrackInfo,
    output_path: Path,
    tick: int = 0,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    draw = ImageDraw.Draw(image)
    raw_cover = _load_cover(track)
    cover = _fit_cover_16(raw_cover)
    background = _background_color_from_cover(raw_cover)
    accent = _dominant_color(raw_cover)
    title_color = _contrast_color(accent, background)
    artist_color = _visible_color(_dim_color(accent, 0.84), 54)

    text_x = 17
    text_w = config.panel_width - text_x
    draw.rectangle((16, 0, config.panel_width - 1, config.panel_height - 1), fill=background)
    image.paste(cover, (0, 0))
    if not track.is_playing:
        _draw_pause_icon(draw)

    title = track.title
    artist = track.artist

    paste_text_window(image, (text_x, 1), (text_w, 5), title, title_color, tick=tick, compact=True)
    paste_text_window(image, (text_x, 8), (text_w, 5), artist, artist_color, tick=tick // 2, compact=True)

    if track.duration_ms > 0:
        ratio = max(0.0, min(1.0, track.progress_ms / track.duration_ms))
    else:
        ratio = 0.0

    bar_x = text_x
    bar_y = 15
    bar_w = text_w
    fill_w = int(bar_w * ratio)
    draw.line((bar_x, bar_y, bar_x + bar_w - 1, bar_y), fill=_visible_color(_dim_color(title_color, 0.24), 34))
    draw.point((bar_x + bar_w - 1, bar_y), fill=_visible_color(_dim_color(title_color, 0.45), 48))
    if fill_w > 0:
        head_x = bar_x + fill_w - 1
        draw.line((bar_x, bar_y, head_x, bar_y), fill=accent)
        draw.point((head_x, max(0, bar_y - 1)), fill=_boost_color(accent))
        if fill_w > 2:
            draw.point((bar_x, max(0, bar_y - 1)), fill=_visible_color(_dim_color(accent, 0.62), 58))

    image.save(output_path)
    return output_path


def render_spotify_idle(config: Config, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    draw = ImageDraw.Draw(image)
    image.paste(_spotify_logo_16(), (0, 0))
    draw_text(draw, (18, 4), "Spotify", (30, 215, 96), compact=False)
    image.save(output_path)
    return output_path


def render_idle(config: Config, output_path: Path, text: str = "Spotify") -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    draw = ImageDraw.Draw(image)
    label = text[:10]
    width, _ = text_size(label)
    draw_text(draw, ((config.panel_width - width) // 2, 4), label, config.artist_color)
    image.save(output_path)
    return output_path


def render_clock(config: Config, output_path: Path, now: Optional[datetime] = None) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now()

    image = Image.new("RGB", (config.panel_width, config.panel_height), config.background_color)
    draw = ImageDraw.Draw(image)

    time_text = now.strftime("%H:%M")
    date_text = now.strftime("%d.%m.%Y")

    time_w, _ = text_size(time_text)
    date_w, _ = text_size(date_text)
    draw_text(draw, ((config.panel_width - time_w) // 2, 0), time_text, config.text_color)
    draw_text(draw, ((config.panel_width - date_w) // 2, 8), date_text, config.artist_color)

    image.save(output_path)
    return output_path
