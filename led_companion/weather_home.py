from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .config import Config
from .pixel_font import compact_text_size, draw_text, text_size
from .weather import WeatherSnapshot, weather_kind


DAY_PALETTES = {
    "clear": ((37, 116, 145), (80, 148, 149)),
    "cloud": ((77, 112, 121), (118, 132, 130)),
    "fog": ((96, 122, 128), (137, 143, 138)),
    "rain": ((48, 91, 105), (102, 121, 123)),
    "snow": ((77, 116, 133), (137, 151, 153)),
    "storm": ((46, 70, 86), (105, 93, 107)),
}
TWILIGHT_PALETTES = {
    "dawn": ((74, 91, 135), (162, 124, 150)),
    "dusk": ((65, 77, 116), (159, 98, 112)),
}
TWILIGHT_TINTS = {
    "dawn": (220, 158, 163),
    "dusk": (234, 127, 137),
}
NIGHT_PALETTES = {
    "clear": ((35, 46, 72), (68, 68, 89)),
    "cloud": ((43, 56, 70), (89, 94, 99)),
    "fog": ((64, 73, 78), (116, 121, 119)),
    "rain": ((37, 50, 65), (81, 93, 99)),
    "snow": ((47, 64, 79), (105, 114, 120)),
    "storm": ((33, 41, 59), (88, 79, 90)),
}


def _blend(start: tuple[int, int, int], end: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
    return tuple(round(a + (b - a) * ratio) for a, b in zip(start, end))  # type: ignore[return-value]


def _cloud_palette(phase: str, kind: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    colors = {
        "dawn": {
            "clear": (219, 186, 183), "cloud": (189, 165, 180), "rain": (137, 128, 157),
            "snow": (205, 194, 211), "storm": (103, 91, 126), "fog": (195, 184, 196),
        },
        "day": {
            "clear": (186, 202, 185), "cloud": (145, 166, 165), "rain": (118, 148, 160),
            "snow": (176, 205, 217), "storm": (91, 112, 137), "fog": (196, 203, 190),
        },
        "dusk": {
            "clear": (222, 172, 145), "cloud": (183, 139, 151), "rain": (133, 114, 143),
            "snow": (203, 170, 182), "storm": (102, 77, 109), "fog": (209, 178, 177),
        },
        "night": {
            "clear": (116, 137, 134), "cloud": (92, 112, 122), "rain": (76, 99, 117),
            "snow": (145, 172, 190), "storm": (65, 73, 94), "fog": (135, 150, 157),
        },
    }
    cloud = colors[phase][kind]
    return cloud, _blend(cloud, (31, 42, 59), 0.52)


def _solar_phase(weather: WeatherSnapshot | None, now: datetime) -> str:
    if weather and weather.sunrise_epoch and weather.sunset_epoch:
        current = now.timestamp()
        sunrise = weather.sunrise_epoch
        sunset = weather.sunset_epoch
        if sunrise - 25 * 60 <= current <= sunrise + 20 * 60:
            return "dawn"
        if sunset - 35 * 60 <= current <= sunset + 5 * 60:
            return "dusk"
        if current < sunrise or current > sunset:
            return "night"
        return "day"
    if weather:
        return "day" if weather.is_day else "night"

    hour = now.hour + now.minute / 60
    if 5.6 <= hour < 6.3:
        return "dawn"
    if 17.4 <= hour < 18.0:
        return "dusk"
    return "day" if 6.3 <= hour < 17.4 else "night"


def _cloud_shape_mask(width: int, height: int, variant: int) -> Image.Image:
    layouts = (
        ((0.02, 0.34, 0.98, 0.95), (0.03, 0.20, 0.47, 0.86), (0.24, 0.02, 0.69, 0.78), (0.53, 0.16, 0.97, 0.89)),
        ((0.03, 0.39, 0.94, 0.97), (0.02, 0.17, 0.49, 0.88), (0.30, 0.00, 0.79, 0.77), (0.60, 0.23, 0.99, 0.93)),
        ((0.05, 0.33, 0.98, 0.95), (0.00, 0.19, 0.39, 0.91), (0.22, 0.04, 0.64, 0.79), (0.48, 0.00, 0.84, 0.79), (0.66, 0.18, 1.00, 0.92)),
    )
    mask = Image.new("L", (width, height), 0)
    shape = ImageDraw.Draw(mask)
    for left, top, right, bottom in layouts[variant % len(layouts)]:
        x0 = round((width - 1) * left)
        y0 = round((height - 1) * top)
        x1 = max(x0 + 1, round((width - 1) * right))
        y1 = max(y0 + 1, round((height - 1) * bottom))
        shape.ellipse((x0, y0, min(width - 1, x1), min(height - 1, y1)), fill=255)
    return mask


def _draw_cloud_mask(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    mask: Image.Image,
    color: tuple[int, int, int],
    shadow: tuple[int, int, int],
    scale: int = 1,
) -> None:
    draw.bitmap((x, y + scale), mask, fill=shadow)
    draw.bitmap((x, y), mask, fill=color)
    shade = Image.new("L", mask.size)
    shade_draw = ImageDraw.Draw(shade)
    for row in range(mask.height):
        depth = row / max(1, mask.height - 1)
        alpha = round(58 * max(0.0, min(1.0, (depth - 0.38) / 0.62)))
        shade_draw.line((0, row, mask.width - 1, row), fill=alpha)
    draw.bitmap((x, y), ImageChops.multiply(mask, shade), fill=shadow)


def _cloud(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    color: tuple[int, int, int],
    shadow: tuple[int, int, int],
    variant: int = 0,
) -> None:
    mask = _cloud_shape_mask(14, 8, variant)
    _draw_cloud_mask(draw, x, y, mask, color, shadow)
    draw.point((x + 5 + variant, y + 1), fill=_blend(color, (240, 235, 222), 0.15))


def _sun(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    size: int = 6,
    gradient: tuple[tuple[int, int, int], tuple[int, int, int]] | None = None,
) -> None:
    if gradient is None:
        draw.ellipse((x, y, x + size - 1, y + size - 1), fill=(255, 205, 102))
        return
    mask = Image.new("1", (size, size))
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=1)
    for dy in range(size):
        color = _blend(gradient[0], gradient[1], dy / max(1, size - 1))
        for dx in range(size):
            if mask.getpixel((dx, dy)):
                draw.point((x + dx, y + dy), fill=color)


def _moon(draw: ImageDraw.ImageDraw, sky: tuple[int, int, int], y: int = 2) -> None:
    moon = (207, 225, 229)
    draw.ellipse((4, y, 12, y + 8), fill=moon)
    draw.ellipse((7, y - 2, 14, y + 6), fill=sky)


def _ambient_cloud(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    cloud: tuple[int, int, int],
    shadow: tuple[int, int, int],
) -> None:
    mask = _cloud_shape_mask(width, 7, 1)
    _draw_cloud_mask(draw, x, y, mask, cloud, shadow)


def _ambient_cloud_mass(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    height: int,
    cloud: tuple[int, int, int],
    shadow: tuple[int, int, int],
    variant: int = 0,
    scale: int = 1,
) -> None:
    mask = _cloud_shape_mask(width, height, variant)
    _draw_cloud_mask(draw, x, y, mask, cloud, shadow, scale)
    highlights = ((0.20, 0.28), (0.48, 0.14), (0.77, 0.29))
    highlight = _blend(cloud, (240, 235, 222), 0.18)
    for index, (x_ratio, y_ratio) in enumerate(highlights):
        point = (round((width - 1) * x_ratio), round((height - 1) * y_ratio))
        if mask.getpixel(point):
            radius = max(1, scale)
            draw.ellipse(
                (x + point[0] - radius, y + point[1] - radius // 2,
                 x + point[0] + radius, y + point[1] + radius // 2),
                fill=highlight,
            )
            if index % 2 == variant % 2 and point[0] + 1 < width and mask.getpixel((point[0] + 1, point[1])):
                draw.ellipse(
                    (x + point[0] + 1, y + point[1] - radius // 2,
                     x + point[0] + 1 + radius, y + point[1] + radius // 2),
                    fill=highlight,
                )


def _draw_cloud_field(
    draw: ImageDraw.ImageDraw,
    width: int,
    weather_code: int,
    kind: str,
    cloud: tuple[int, int, int],
    shadow: tuple[int, int, int],
    scale: int = 1,
) -> None:
    if weather_code == 1:
        layout = ((width - 20 * scale, 3 * scale, 20 * scale, 8 * scale, 2),)
    elif weather_code == 2:
        layout = ((7 * scale, 3 * scale, 23 * scale, 9 * scale, 1),
                  (41 * scale, 2 * scale, 25 * scale, 10 * scale, 2))
    elif kind == "rain":
        layout = ((-4 * scale, 3 * scale, 24 * scale, 9 * scale, 1),
                  (19 * scale, scale, 25 * scale, 11 * scale, 0),
                  (44 * scale, 4 * scale, 24 * scale, 8 * scale, 2))
    elif kind == "snow":
        layout = ((-5 * scale, scale, 26 * scale, 10 * scale, 2),
                  (19 * scale, 4 * scale, 24 * scale, 9 * scale, 1),
                  (43 * scale, 2 * scale, 27 * scale, 10 * scale, 0))
    elif kind in {"cloud", "storm"}:
        layout = ((-6 * scale, 2 * scale, 25 * scale, 10 * scale, 0),
                  (19 * scale, 4 * scale, 26 * scale, 9 * scale, 1),
                  (44 * scale, scale, 27 * scale, 11 * scale, 2))
    else:
        return
    for x, y, cloud_width, cloud_height, variant in layout:
        _ambient_cloud_mass(draw, x, y, cloud_width, cloud_height, cloud, shadow, variant, scale)


def _draw_atmosphere(
    draw: ImageDraw.ImageDraw,
    width: int,
    height: int,
    kind: str,
    phase: str,
    weather_code: int,
    animation_frame: int = 0,
    scale: int = 1,
) -> None:
    if phase == "night":
        stars = (
            (2, 1), (11, 4), (19, 3), (25, 0), (31, 6), (35, 2), (43, 6), (52, 1), (61, 4),
            (6, 12), (15, 12), (23, 8), (29, 14), (33, 13), (39, 9), (48, 12), (57, 10),
            (28, 5), (45, 0), (55, 6), (60, 14), (3, 7),
        )
        for index, (x, y) in enumerate(stars):
            if x < width // scale and y < height // scale:
                px, py = x * scale, y * scale
                draw.rectangle(
                    (px, py, px + scale - 1, py + scale - 1),
                    fill=(152, 181, 191) if index % 4 else (219, 222, 210),
                )
                if index % 5 == 0 and px + 2 * scale <= width:
                    draw.rectangle(
                        (px + scale, py, px + 2 * scale - 1, py + scale - 1),
                        fill=(101, 128, 142),
                    )

    if kind == "cloud" or weather_code == 1:
        cloud, shadow = _cloud_palette(phase, kind)
        _draw_cloud_field(draw, width, weather_code, kind, cloud, shadow, scale)
    elif kind in {"rain", "storm", "snow"}:
        cloud, shadow = _cloud_palette(phase, kind)
        _draw_cloud_field(draw, width, weather_code, kind, cloud, shadow, scale)

    if kind in {"rain", "storm"}:
        rain = {
            "day": (167, 215, 215),
            "dawn": (194, 209, 227),
            "dusk": (226, 183, 191),
            "night": (139, 180, 197),
        }[phase]
        for index, base_x in enumerate(range(scale, width, 5 * scale)):
            speed = 2 if index % 3 else 3
            x = (base_x + (animation_frame // 2) * (1 if index % 2 else -1) * scale) % width
            y = (index * 7 + animation_frame * speed) * scale % height
            length = (2 + int(index % 3 == 0)) * scale
            draw.line((x, y, x - scale, min(height - 1, y + length)), fill=rain, width=scale)
    elif kind == "snow":
        snow = (252, 255, 246) if phase != "night" else (213, 230, 241)
        flakes = ((2, 2), (8, 9), (14, 5), (20, 1), (25, 12), (31, 6), (37, 2), (43, 10), (49, 4), (55, 13), (61, 8))
        for index, (base_x, base_y) in enumerate(flakes):
            drift = animation_frame // 3 * (1 if index % 2 else -1)
            x = (base_x + drift) % (width // scale) * scale
            y = (base_y + animation_frame * (2 if index % 4 == 0 else 1)) % (height // scale) * scale
            draw.rectangle((x, y, x + scale - 1, y + scale - 1), fill=snow)
            if index % 4 == 0:
                second_x = (x + scale) % width
                draw.rectangle((second_x, y, second_x + scale - 1, y + scale - 1), fill=snow)


def _draw_weather_icon(
    draw: ImageDraw.ImageDraw,
    code: int,
    phase: str,
    sky: tuple[int, int, int],
) -> None:
    kind = weather_kind(code)
    cloud_color, cloud_shadow = _cloud_palette(phase, kind)

    if phase == "night":
        _moon(draw, sky)
    elif phase in {"dawn", "dusk"}:
        sun_gradient = ((255, 222, 145), (245, 139, 112)) if phase == "dawn" else ((255, 190, 118), (236, 101, 118))
        _sun(draw, 4, 8, 8, sun_gradient)
    elif code == 2:
        _sun(draw, 4, 1, 8)
    elif code in {0, 1}:
        _sun(draw, 4, 3, 8)

    if kind == "fog":
        haze = (224, 231, 219) if phase != "night" else (170, 187, 190)
        _cloud(draw, 1, 2, cloud_color, cloud_shadow)
        draw.ellipse((2, 10, 8, 13), fill=haze)
        draw.ellipse((6, 9, 13, 12), fill=haze)
        draw.ellipse((10, 10, 15, 13), fill=haze)
        return
    if kind != "clear":
        cloud_y = 4 if phase == "day" and code == 2 else 2
        _cloud(draw, 1, cloud_y, cloud_color, cloud_shadow)

    if kind == "storm":
        draw.line(((8, 10), (6, 13), (8, 13), (6, 15)), fill=(221, 226, 255), width=1)



def _apply_fog_haze(image: Image.Image, phase: str, scale: int = 1) -> Image.Image:
    colors = {
        "day": (238, 240, 228, 130),
        "dawn": (230, 221, 238, 118),
        "dusk": (255, 212, 207, 112),
        "night": (203, 215, 222, 108),
    }
    width, height = image.size
    haze = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(haze)
    draw.ellipse((-width // 4, height // 4, width // 2, height + 4), fill=colors[phase])
    draw.ellipse((width // 8, height // 6, width * 7 // 8, height), fill=colors[phase][:3] + (88,))
    draw.ellipse((width * 3 // 5, height // 4, width + width // 4, height + 4), fill=colors[phase])
    haze = haze.filter(ImageFilter.GaussianBlur(2.8 * scale))
    return Image.alpha_composite(image.convert("RGBA"), haze).convert("RGB")


def render_weather_home(
    config: Config,
    output_path: Path,
    weather: WeatherSnapshot | None,
    now: datetime | None = None,
    animation_frame: int = 0,
    language: str = "tr",
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now().astimezone()
    width, height = config.panel_width, config.panel_height
    weather_code = weather.weather_code if weather else 0
    kind = weather_kind(weather_code)
    phase = _solar_phase(weather, now)
    if phase == "night":
        start, end = NIGHT_PALETTES[kind]
    elif phase in TWILIGHT_PALETTES:
        start, end = TWILIGHT_PALETTES[phase]
    else:
        start, end = DAY_PALETTES[kind]

    scale = 4
    background_width, background_height = width * scale, height * scale
    background = Image.new("RGB", (background_width, background_height))
    pixels = background.load()
    daytime_glow = (108, 161, 151)
    for y in range(background_height):
        vertical = (y / max(1, background_height - 1)) ** 1.15
        sky_color = _blend(start, end, vertical)
        if phase in {"dawn", "dusk"}:
            smooth_warmth = 0.18 * 4 * vertical * (1 - vertical)
            sky_color = _blend(sky_color, TWILIGHT_TINTS[phase], smooth_warmth)
        for x in range(background_width):
            color = sky_color
            side_light = max(0.0, 1.0 - abs(x / max(1, background_width - 1) - 0.12) / 0.88)
            if phase in {"dawn", "dusk"}:
                strength = max(0.0, vertical - 0.24) * 0.13 * side_light
                color = _blend(color, TWILIGHT_TINTS[phase], strength)
            elif phase == "day" and kind == "clear":
                strength = max(0.0, vertical - 0.45) * 0.08 * side_light
                color = _blend(color, daytime_glow, strength)
            pixels[x, y] = color

    if kind == "fog":
        background = _apply_fog_haze(background, phase, scale)
    background_draw = ImageDraw.Draw(background)
    _draw_atmosphere(
        background_draw,
        background_width,
        background_height,
        kind,
        phase,
        weather_code,
        animation_frame,
        scale,
    )
    image = background.resize((width, height), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    icon_sky = image.getpixel((8, min(2, height - 1)))
    if weather:
        _draw_weather_icon(draw, weather.weather_code, phase, icon_sky)
    elif phase == "night":
        _moon(draw, icon_sky)
    elif phase in {"dawn", "dusk"}:
        _draw_weather_icon(draw, 0, phase, icon_sky)
    else:
        _sun(draw, 4, 3, 8)
    time_text = now.strftime("%H:%M")
    time_width, _ = text_size(time_text)
    draw_text(draw, ((width - time_width) // 2, 1), time_text, (236, 248, 255), spacing=1)

    temperature = f"{round(weather.temperature_c):d}" if weather else "--"
    temp_width = compact_text_size(temperature)[0]
    degree_x = width - 4
    temp_x = max(48, degree_x - temp_width - 2)
    temp_color = (160, 244, 231)
    draw_text(draw, (temp_x, 2), temperature, temp_color, compact=True)
    draw.point((degree_x, 2), fill=temp_color)
    draw.point((degree_x + 1, 1), fill=temp_color)
    draw.point((degree_x + 2, 2), fill=temp_color)
    draw.point((degree_x + 1, 3), fill=temp_color)

    months = (
        ("", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
        if language == "en"
        else ("", "OCA", "ŞUB", "MAR", "NİS", "MAY", "HAZ", "TEM", "AĞU", "EYL", "EKİ", "KAS", "ARA")
    )
    date_text = f"{now.day:02d} {months[now.month]}"
    date_width, _ = compact_text_size(date_text)
    date_color = (47, 59, 68) if kind == "snow" else (223, 239, 249)
    draw_text(draw, ((width - date_width) // 2, height - 6), date_text, date_color, compact=True)

    image.save(output_path)
    return output_path
