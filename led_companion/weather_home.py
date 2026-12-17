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


def _draw_readable_text(
    image: Image.Image,
    xy: tuple[int, int],
    text: str,
    fill: tuple[int, int, int],
    spacing: int = 1,
    compact: bool = False,
) -> None:
    width, height = compact_text_size(text, spacing) if compact else text_size(text, spacing)
    mask = Image.new("L", (max(1, width), height), 0)
    draw_text(ImageDraw.Draw(mask), (0, 0), text, 255, spacing, compact=compact)
    x, y = xy
    background_image = image.copy()
    for mask_y in range(height):
        for mask_x in range(width):
            alpha = mask.getpixel((mask_x, mask_y)) / 255
            if not alpha:
                continue
            px, py = x + mask_x + 1, y + mask_y + 1
            if px >= image.width or py >= image.height:
                continue
            background = background_image.getpixel((px, py))[:3]
            luminance = 0.2126 * background[0] + 0.7152 * background[1] + 0.0722 * background[2]
            target = (38, 51, 60) if luminance > 128 else (170, 187, 197)
            shadow = _blend(background, target, 0.42)
            image.putpixel((px, py), _blend(background, shadow, alpha * 0.38))
    draw_text(ImageDraw.Draw(image), xy, text, fill, spacing, compact=compact)


def _sun_spec(
    phase: str,
    weather_code: int | None,
) -> tuple[int, int, int, tuple[tuple[int, int, int], tuple[int, int, int]]] | None:
    if phase == "night":
        return None
    if phase == "dawn":
        return 4, 8, 8, ((255, 222, 145), (245, 139, 112))
    if phase == "dusk":
        return 4, 8, 8, ((255, 190, 118), (236, 101, 118))
    if weather_code is None or weather_code in {0, 1, 2}:
        return 4, 1 if weather_code == 2 else 3, 8, ((255, 224, 133), (255, 191, 91))
    return None


def _add_sun_glow(image: Image.Image, phase: str, logical_scale: int = 1) -> Image.Image:
    scale = 6
    high = Image.new("RGBA", (image.width * scale, image.height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(high)
    color = {
        "dawn": (255, 183, 139),
        "day": (255, 221, 151),
        "dusk": (255, 150, 131),
    }[phase]
    center_y = 12 if phase in {"dawn", "dusk"} else 7
    cx, cy = 8 * logical_scale * scale, center_y * logical_scale * scale
    radius = 4 * logical_scale * scale
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=color + (12,))
    radius = 3 * logical_scale * scale
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=color + (16,))
    high = high.filter(ImageFilter.GaussianBlur(0.8 * scale * logical_scale)).resize(
        image.size, Image.Resampling.LANCZOS
    )
    return Image.alpha_composite(image.convert("RGBA"), high).convert("RGB")


def _draw_soft_sun(
    image: Image.Image,
    x: int,
    y: int,
    size: int = 6,
    gradient: tuple[tuple[int, int, int], tuple[int, int, int]] | None = None,
) -> None:
    scale = 6
    margin = 1
    region = size + margin * 2
    mask = Image.new("L", (region * scale, region * scale), 0)
    mask_draw = ImageDraw.Draw(mask)
    offset = margin * scale
    mask_draw.ellipse((offset, offset, offset + size * scale - 1, offset + size * scale - 1), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(0.35 * scale)).resize((region, region), Image.Resampling.LANCZOS)

    color_layer = Image.new("RGB", (region, region))
    color_draw = ImageDraw.Draw(color_layer)
    solid = (255, 205, 102)
    for row in range(region):
        sun_row = max(0, min(size - 1, row - margin))
        color = _blend(gradient[0], gradient[1], sun_row / max(1, size - 1)) if gradient else solid
        color_draw.line((0, row, region - 1, row), fill=color)
    image.paste(color_layer, (x - margin, y - margin), mask)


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
    return cloud, _blend(cloud, (24, 34, 49), 0.64)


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
        ((0.04, 0.38, 0.97, 0.99), (0.00, 0.31, 0.39, 0.84), (0.15, 0.08, 0.58, 0.91),
         (0.38, 0.00, 0.77, 0.94), (0.67, 0.24, 1.00, 0.85)),
        ((0.05, 0.40, 0.96, 0.99), (0.00, 0.34, 0.37, 0.84), (0.14, 0.13, 0.57, 0.92),
         (0.39, 0.00, 0.79, 0.94), (0.66, 0.23, 1.00, 0.87)),
        ((0.05, 0.39, 0.96, 0.99), (0.00, 0.35, 0.34, 0.86), (0.15, 0.12, 0.55, 0.91),
         (0.38, 0.00, 0.76, 0.94), (0.63, 0.20, 0.98, 0.86)),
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
) -> None:
    draw.bitmap((x, y), mask, fill=color)
    shade = Image.new("L", mask.size)
    shade_draw = ImageDraw.Draw(shade)
    for row in range(mask.height):
        depth = row / max(1, mask.height - 1)
        alpha = round(34 * max(0.0, min(1.0, (depth - 0.48) / 0.52)))
        shade_draw.line((0, row, mask.width - 1, row), fill=alpha)
    draw.bitmap((x, y), ImageChops.multiply(mask, shade), fill=shadow)


def _cloud(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    color: tuple[int, int, int],
    shadow: tuple[int, int, int],
    variant: int = 2,
) -> None:
    render_scale = 4
    mask = _cloud_shape_mask(14 * render_scale, 8 * render_scale, variant).resize(
        (14, 8), Image.Resampling.LANCZOS
    )
    _draw_cloud_mask(draw, x, y, mask, color, shadow)


def _draw_moon_layer(image: Image.Image, scale: int = 1, y: int = 2) -> None:
    mask = Image.new("L", image.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((4 * scale, y * scale, 13 * scale - 1, (y + 9) * scale - 1), fill=255)
    draw.ellipse((7 * scale, (y - 2) * scale, 15 * scale - 1, (y + 7) * scale - 1), fill=0)
    image.paste((207, 225, 229), (0, 0), mask)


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
) -> None:
    mask = _cloud_shape_mask(width, height, variant)
    _draw_cloud_mask(draw, x, y, mask, cloud, shadow)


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
        layout = ((width - 22 * scale, 6 * scale, 20 * scale, 8 * scale, 2),)
    elif weather_code == 2:
        layout = ((width - 24 * scale, 5 * scale, 23 * scale, 9 * scale, 2),)
    elif weather_code == 3 or kind in {"rain", "snow", "storm"}:
        layout = (
            (-7 * scale, 2 * scale, 29 * scale, 12 * scale, 0),
            (15 * scale, 0, 31 * scale, 11 * scale, 2),
            (39 * scale, 1 * scale, 27 * scale, 14 * scale, 1),
        )
    else:
        return
    full_coverage = len(layout) > 1
    layered_colors = (
        cloud,
        _blend(cloud, (45, 60, 80), 0.24),
        cloud,
    )
    for index, (x, y, cloud_width, cloud_height, variant) in enumerate(layout):
        color = layered_colors[index] if full_coverage else cloud
        cloud_shadow = _blend(color, (24, 34, 49), 0.64)
        _ambient_cloud_mass(draw, x, y, cloud_width, cloud_height, color, cloud_shadow, variant)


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
    image: Image.Image,
    code: int,
    phase: str,
) -> None:
    draw = ImageDraw.Draw(image)
    kind = weather_kind(code)
    cloud_color, cloud_shadow = _cloud_palette(phase, kind)

    if kind == "fog":
        haze = (224, 231, 219) if phase != "night" else (170, 187, 190)
        _cloud(draw, 1, 2, cloud_color, cloud_shadow)
        draw.ellipse((2, 10, 8, 13), fill=haze)
        draw.ellipse((6, 9, 13, 12), fill=haze)
        draw.ellipse((10, 10, 15, 13), fill=haze)
        return
    if code == 2:
        cloud_y = 4 if phase == "day" else 7 if phase == "night" else 2
        _cloud(draw, 1, cloud_y, cloud_color, cloud_shadow)

    if kind == "storm":
        draw.polygon(
            ((9, 7), (7, 10), (8, 10), (6, 14), (10, 10), (8, 10), (9, 7)),
            fill=(255, 232, 163),
        )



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

    sun = _sun_spec(phase, weather.weather_code if weather else None)
    if sun:
        sun_x, sun_y, sun_size, sun_gradient = sun
        background = _add_sun_glow(background, phase, scale)
        _draw_soft_sun(
            background,
            sun_x * scale,
            sun_y * scale,
            sun_size * scale,
            sun_gradient,
        )
    if phase == "night":
        _draw_moon_layer(background, scale)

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
    if weather:
        _draw_weather_icon(image, weather.weather_code, phase)
    elif phase in {"dawn", "dusk"}:
        _draw_weather_icon(image, 0, phase)
    time_text = now.strftime("%H:%M")
    time_width, _ = text_size(time_text)
    time_x = (width - time_width) // 2
    _draw_readable_text(image, (time_x, 1), time_text, (245, 250, 255), spacing=1)

    temperature = f"{round(weather.temperature_c):d}" if weather else "--"
    temp_width, _ = text_size(temperature)
    degree_x = width - 4
    temp_x = max(48, degree_x - temp_width - 2)
    temp_color = (255, 231, 150)
    _draw_readable_text(image, (temp_x, 1), temperature, temp_color)
    degree_bg = image.getpixel((degree_x + 1, 2))[:3]
    degree_luminance = 0.2126 * degree_bg[0] + 0.7152 * degree_bg[1] + 0.0722 * degree_bg[2]
    degree_shadow = _blend(degree_bg, (38, 51, 60) if degree_luminance > 128 else (170, 187, 197), 0.58)
    draw.rectangle((degree_x + 1, 2, degree_x + 2, 3), outline=degree_shadow)
    draw.rectangle((degree_x, 1, degree_x + 1, 2), outline=temp_color)

    months = (
        ("", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
        if language == "en"
        else ("", "OCA", "ŞUB", "MAR", "NİS", "MAY", "HAZ", "TEM", "AĞU", "EYL", "EKİ", "KAS", "ARA")
    )
    date_text = f"{now.day:02d} {months[now.month]}"
    date_width, _ = compact_text_size(date_text)
    date_color = (47, 59, 68) if kind == "snow" else (223, 239, 249)
    date_x = (width - date_width) // 2
    date_y = height - 6
    _draw_readable_text(image, (date_x, date_y), date_text, date_color, compact=True)

    image.save(output_path)
    return output_path
