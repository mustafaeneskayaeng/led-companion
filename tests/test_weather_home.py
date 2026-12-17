from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

from led_companion.config import Config
from led_companion.pixel_font import text_size
from led_companion.weather import WeatherLocation, WeatherSnapshot, weather_description, weather_kind
from led_companion.weather_home import _ambient_cloud_mass, _cloud_palette, _draw_weather_icon, _solar_phase, render_weather_home


class WeatherHomeTests(unittest.TestCase):
    def test_weather_descriptions_are_turkish(self) -> None:
        self.assertEqual(weather_description(0), "Açık")
        self.assertEqual(weather_description(61), "Hafif yağmur")
        self.assertEqual(weather_description(95), "Gök gürültüsü")

    def test_weather_descriptions_support_english(self) -> None:
        self.assertEqual(weather_description(0, "en"), "Clear")
        self.assertEqual(weather_description(61, "en"), "Light rain")

    def test_renders_colorful_64_by_16_frame(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        snapshot = WeatherSnapshot(location, 21.6, 20.2, 2, True, 24.0, 16.0, datetime.now())
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "home.png"
            render_weather_home(Config(), output, snapshot, datetime(2026, 12, 16, 18, 42))
            with Image.open(output) as image:
                rgb = image.convert("RGB")
                self.assertEqual(rgb.size, (64, 16))
                self.assertGreater(len(rgb.getcolors(64 * 16) or []), 20)
                self.assertFalse(any(rgb.getpixel((x, y)) == (0, 0, 0) for y in range(16) for x in range(64)))

    def test_english_home_uses_english_month_abbreviation(self) -> None:
        location = WeatherLocation("Istanbul", "", "Turkey", 41.0, 29.0)
        snapshot = WeatherSnapshot(location, 21.6, 20.2, 0, True, 24.0, 16.0, datetime.now())
        now = datetime(2026, 2, 16, 12, 0)
        with tempfile.TemporaryDirectory() as temp:
            english = Path(temp) / "english.png"
            turkish = Path(temp) / "turkish.png"
            render_weather_home(Config(), english, snapshot, now, language="en")
            render_weather_home(Config(), turkish, snapshot, now, language="tr")
            self.assertNotEqual(english.read_bytes(), turkish.read_bytes())

    def test_weather_unavailable_still_renders_clock(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "home.png"
            render_weather_home(Config(), output, None, datetime(2026, 12, 16, 18, 42))
            with Image.open(output) as image:
                rgb = image.convert("RGB")
                self.assertEqual(rgb.size, (64, 16))
                self.assertGreater(len(rgb.getcolors(64 * 16) or []), 20)

    def test_sunrise_and_sunset_drive_twilight_and_night(self) -> None:
        sunrise = datetime(2026, 12, 16, 5, tzinfo=timezone.utc).timestamp()
        sunset = datetime(2026, 12, 16, 14, tzinfo=timezone.utc).timestamp()
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        snapshot = WeatherSnapshot(location, 8, 7, 0, True, 10, 4, datetime.now(), sunrise, sunset)
        dusk_time = datetime.fromtimestamp(sunset - 30 * 60, timezone.utc)
        night_time = datetime.fromtimestamp(sunset + 2 * 60 * 60, timezone.utc)
        self.assertEqual(_solar_phase(snapshot, dusk_time), "dusk")
        self.assertEqual(_solar_phase(snapshot, night_time), "night")

    def test_evening_sun_is_warm_colored(self) -> None:
        now = datetime(2026, 12, 16, 14, 0, tzinfo=timezone.utc)
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        snapshot = WeatherSnapshot(
            location,
            8,
            7,
            0,
            True,
            10,
            4,
            now,
            now.timestamp() - 12 * 60 * 60,
            now.timestamp() + 20 * 60,
        )
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "sunset.png"
            render_weather_home(Config(), output, snapshot, now)
            with Image.open(output) as image:
                sun = image.getpixel((6, 9))
                self.assertGreater(sun[0], 240)
                self.assertGreater(sun[1], 150)
                self.assertLess(sun[2], 140)

    def test_clouds_and_stars_extend_into_the_background(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        now = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
        sunrise = now.timestamp() - 3 * 60 * 60
        sunset = now.timestamp() + 5 * 60 * 60
        cloudy = WeatherSnapshot(location, 14, 12, 3, True, 18, 9, now, sunrise, sunset)
        night = WeatherSnapshot(location, 14, 12, 0, False, 18, 9, now, sunrise, now.timestamp() - 60 * 60)
        with tempfile.TemporaryDirectory() as temp:
            cloud_path = Path(temp) / "cloud.png"
            night_path = Path(temp) / "night.png"
            render_weather_home(Config(), cloud_path, cloudy, now)
            render_weather_home(Config(), night_path, night, now)
            with Image.open(cloud_path) as image:
                cloud_edge = image.getpixel((0, 6))
                self.assertNotEqual(cloud_edge, (145, 166, 165))
                self.assertLessEqual(max(abs(a - b) for a, b in zip(cloud_edge, (145, 166, 165))), 20)
            with Image.open(night_path) as image:
                star = image.getpixel((52, 1))
                self.assertGreater(star[0], 100)
                self.assertGreater(star[2], 150)

    def test_day_sun_is_warm_without_horizon_band(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        weather = WeatherSnapshot(
            location,
            14,
            12,
            0,
            True,
            18,
            9,
            now,
            now.timestamp() - 6 * 60 * 60,
            now.timestamp() + 6 * 60 * 60,
        )
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "landscape.png"
            render_weather_home(Config(), output, weather, now)
            with Image.open(output) as image:
                self.assertEqual(image.getpixel((7, 6)), (255, 205, 102))
                self.assertEqual(image.getpixel((8, 3)), (255, 205, 102))
                self.assertGreater(image.getpixel((0, 15))[1], 100)
                self.assertNotEqual(image.getpixel((0, 15)), (39, 70, 62))

    def test_clear_day_suns_share_size_and_position(self) -> None:
        bounds = []
        clear_sun_pixels = []
        partly_cloudy_pixels = []
        for code in (0, 1, 2):
            image = Image.new("RGB", (16, 16), (1, 2, 3))
            _draw_weather_icon(ImageDraw.Draw(image), code, "day", (1, 2, 3))
            sun_pixels = [
                (x, y)
                for y in range(16)
                for x in range(16)
                if image.getpixel((x, y)) == (255, 205, 102)
            ]
            if code == 2:
                partly_cloudy_pixels = sun_pixels
            else:
                clear_sun_pixels = sun_pixels
                bounds.append((min(x for x, _ in sun_pixels), min(y for _, y in sun_pixels),
                               max(x for x, _ in sun_pixels), max(y for _, y in sun_pixels)))
        self.assertEqual(bounds, [(4, 3, 11, 10)] * 2)
        self.assertGreater(len(partly_cloudy_pixels), 0)
        self.assertLess(len(partly_cloudy_pixels), len(clear_sun_pixels))

    def test_twilight_suns_keep_full_size_near_lower_edge(self) -> None:
        for phase in ("dawn", "dusk"):
            image = Image.new("RGB", (16, 16), (1, 2, 3))
            _draw_weather_icon(ImageDraw.Draw(image), 0, phase, (1, 2, 3))
            sun_pixels = [
                (x, y)
                for y in range(16)
                for x in range(16)
                if image.getpixel((x, y)) != (1, 2, 3)
            ]
            self.assertEqual(
                (min(x for x, _ in sun_pixels), min(y for _, y in sun_pixels),
                 max(x for x, _ in sun_pixels), max(y for _, y in sun_pixels)),
                (4, 8, 11, 15),
            )

    def test_fog_adds_soft_haze_instead_of_only_icon_lines(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        weather = WeatherSnapshot(
            location,
            9,
            8,
            45,
            True,
            11,
            7,
            now,
            now.timestamp() - 6 * 60 * 60,
            now.timestamp() + 6 * 60 * 60,
        )
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "fog.png"
            render_weather_home(Config(), output, weather, now)
            with Image.open(output) as image:
                self.assertGreater(len(image.getcolors(64 * 16) or []), 80)

    def test_weather_precipitation_moves_without_changing_clear_sky(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        sunrise = now.timestamp() - 6 * 60 * 60
        sunset = now.timestamp() + 6 * 60 * 60
        with tempfile.TemporaryDirectory() as temp:
            for code in (0, 61, 71):
                frames = []
                for frame in (0, 1):
                    output = Path(temp) / f"{code}-{frame}.png"
                    weather = WeatherSnapshot(location, 8, 7, code, True, 10, 4, now, sunrise, sunset)
                    render_weather_home(Config(), output, weather, now, animation_frame=frame)
                    frames.append(output.read_bytes())
                self.assertEqual(frames[0] == frames[1], code == 0)

    def test_snow_has_no_hard_ground_band(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        weather = WeatherSnapshot(
            location, 0, -2, 71, True, 2, -4, now,
            now.timestamp() - 6 * 60 * 60,
            now.timestamp() + 6 * 60 * 60,
        )
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "snow.png"
            render_weather_home(Config(), output, weather, now)
            with Image.open(output) as image:
                edge = image.getpixel((0, 15))
                self.assertLessEqual(max(abs(a - b) for a, b in zip(edge, (137, 151, 153))), 3)

    def test_cloud_cover_spans_the_panel_and_tints_by_weather(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        sunrise, sunset = now.timestamp() - 6 * 60 * 60, now.timestamp() + 6 * 60 * 60
        center_colors = []
        for code in (3, 61, 71, 95):
            weather = WeatherSnapshot(location, 14, 12, code, True, 18, 9, now, sunrise, sunset)
            with tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / "cloud.png"
                render_weather_home(Config(), output, weather, now)
                with Image.open(output) as image:
                    cloud, shadow = _cloud_palette("day", weather_kind(code))
                    for x in (0, 63):
                        self.assertTrue(
                            any(
                                min(
                                    max(abs(a - b) for a, b in zip(image.getpixel((x, y)), target))
                                    for target in (cloud, shadow)
                                ) <= 28
                                for y in range(4, 10)
                            )
                        )
                    center_colors.append(image.getpixel((30, 8)))
        self.assertEqual(len(set(center_colors)), 4)

    def test_cloud_shapes_are_not_reused_as_identical_tiles(self) -> None:
        shapes = []
        for variant in range(3):
            image = Image.new("RGB", (64, 16), (20, 30, 40))
            _ambient_cloud_mass(ImageDraw.Draw(image), 0, 2, 64, 10, (120, 145, 160), (70, 90, 110), variant)
            shapes.append(image.tobytes())
        self.assertEqual(len(set(shapes)), 3)

    def test_cloud_bottom_edges_break_into_separate_puffs(self) -> None:
        background = (20, 30, 40)
        image = Image.new("RGB", (64, 16), background)
        _ambient_cloud_mass(ImageDraw.Draw(image), 0, 2, 64, 10, (120, 145, 160), (70, 90, 110), 0)
        self.assertTrue(any(image.getpixel((x, 9)) == background for x in range(64)))

    def test_rain_and_snow_icons_do_not_hold_static_particles(self) -> None:
        for code, particle_color in ((61, (125, 213, 208)), (71, (252, 255, 247))):
            image = Image.new("RGB", (16, 16), (1, 2, 3))
            _draw_weather_icon(ImageDraw.Draw(image), code, "day", (20, 30, 40))
            self.assertNotIn(particle_color, image.get_flattened_data())

    def test_storm_lightning_is_a_thin_stroke(self) -> None:
        image = Image.new("RGB", (16, 16), (1, 2, 3))
        _draw_weather_icon(ImageDraw.Draw(image), 95, "day", (20, 30, 40))
        bolt_pixels = [pixel for pixel in image.get_flattened_data() if pixel == (221, 226, 255)]
        self.assertGreater(len(bolt_pixels), 0)
        self.assertLessEqual(len(bolt_pixels), 8)

    def test_twilight_uses_a_multicolor_sky_gradient(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        now = datetime(2026, 12, 16, 17, 50, tzinfo=timezone.utc)
        weather = WeatherSnapshot(
            location, 14, 12, 0, True, 18, 9, now,
            now.timestamp() - 10 * 60 * 60,
            now.timestamp() + 20 * 60,
        )
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "dusk.png"
            render_weather_home(Config(), output, weather, now)
            with Image.open(output) as image:
                self.assertEqual(len({image.getpixel((0, y)) for y in (0, 6, 10, 15)}), 4)

    def test_clock_colon_is_thin(self) -> None:
        self.assertEqual(text_size(":")[0], 1)

    def test_each_weather_has_dawn_day_dusk_and_night_sky(self) -> None:
        location = WeatherLocation("İstanbul", "", "Türkiye", 41.0, 29.0)
        cases = (
            (datetime(2026, 12, 16, 5, 50, tzinfo=timezone.utc), 5, 40, 18),
            (datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc), 6, 0, 18),
            (datetime(2026, 12, 16, 17, 50, tzinfo=timezone.utc), 6, 0, 18),
            (datetime(2026, 12, 16, 22, 0, tzinfo=timezone.utc), 6, 0, 18),
        )
        for code in (0, 1, 2, 3, 61, 71, 45, 95):
            sky_colors = set()
            with tempfile.TemporaryDirectory() as temp:
                output = Path(temp) / "sky.png"
                for now, sunrise_hour, sunrise_minute, sunset_hour in cases:
                    sunrise = datetime(2026, 12, 16, sunrise_hour, sunrise_minute, tzinfo=timezone.utc).timestamp()
                    sunset = datetime(2026, 12, 16, sunset_hour, 0, tzinfo=timezone.utc).timestamp()
                    weather = WeatherSnapshot(
                        location, 14, 12, code, now.hour in range(6, 18), 18, 9, now, sunrise, sunset
                    )
                    render_weather_home(Config(), output, weather, now)
                    with Image.open(output) as image:
                        sky_colors.add(image.getpixel((63, 0)))
            self.assertEqual(len(sky_colors), 4, f"weather code {code} needs four distinct sky phases")


if __name__ == "__main__":
    unittest.main()
