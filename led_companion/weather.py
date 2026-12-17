from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import requests


GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_REFRESH_SECONDS = 15 * 60


@dataclass(frozen=True)
class WeatherLocation:
    name: str
    admin1: str
    country: str
    latitude: float
    longitude: float

    @property
    def label(self) -> str:
        parts = [self.name]
        if self.admin1 and self.admin1.casefold() != self.name.casefold():
            parts.append(self.admin1)
        if self.country:
            parts.append(self.country)
        return ", ".join(parts)


@dataclass(frozen=True)
class WeatherSnapshot:
    location: WeatherLocation
    temperature_c: float
    apparent_temperature_c: float
    weather_code: int
    is_day: bool
    high_c: float
    low_c: float
    fetched_at: datetime
    sunrise_epoch: float | None = None
    sunset_epoch: float | None = None


def _location_path() -> Path:
    root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    return root / "LED Companion" / "weather_location.json"


def _istanbul() -> WeatherLocation:
    return WeatherLocation("İstanbul", "", "Türkiye", 41.0082, 28.9784)


def load_weather_location() -> WeatherLocation:
    path = _location_path()
    if not path.exists():
        return _istanbul()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return WeatherLocation(
            name=str(data["name"]),
            admin1=str(data.get("admin1", "")),
            country=str(data.get("country", "")),
            latitude=float(data["latitude"]),
            longitude=float(data["longitude"]),
        )
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
        return _istanbul()


def save_weather_location(location: WeatherLocation) -> None:
    path = _location_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "name": location.name,
                "admin1": location.admin1,
                "country": location.country,
                "latitude": location.latitude,
                "longitude": location.longitude,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def search_locations(query: str) -> list[WeatherLocation]:
    response = requests.get(
        GEOCODING_URL,
        params={"name": query, "count": 8, "language": "tr", "format": "json"},
        timeout=10,
        headers={"User-Agent": "LED-Companion/1.0"},
    )
    response.raise_for_status()
    results = response.json().get("results", [])
    locations: list[WeatherLocation] = []
    seen_labels: set[str] = set()
    for item in results:
        if not item.get("name") or item.get("latitude") is None or item.get("longitude") is None:
            continue
        location = WeatherLocation(
            name=str(item["name"]),
            admin1=str(item.get("admin1", "")),
            country=str(item.get("country", "")),
            latitude=float(item["latitude"]),
            longitude=float(item["longitude"]),
        )
        key = location.label.casefold()
        if key not in seen_labels:
            seen_labels.add(key)
            locations.append(location)
    return locations


def fetch_weather(location: WeatherLocation) -> WeatherSnapshot:
    response = requests.get(
        FORECAST_URL,
        params={
            "latitude": location.latitude,
            "longitude": location.longitude,
            "current": "temperature_2m,apparent_temperature,is_day,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,sunrise,sunset",
            "forecast_days": 1,
            "timezone": "auto",
            "timeformat": "unixtime",
        },
        timeout=12,
        headers={"User-Agent": "LED-Companion/1.0"},
    )
    response.raise_for_status()
    payload = response.json()
    current = payload["current"]
    daily = payload["daily"]
    return WeatherSnapshot(
        location=location,
        temperature_c=float(current["temperature_2m"]),
        apparent_temperature_c=float(current["apparent_temperature"]),
        weather_code=int(current["weather_code"]),
        is_day=bool(current["is_day"]),
        high_c=float(daily["temperature_2m_max"][0]),
        low_c=float(daily["temperature_2m_min"][0]),
        fetched_at=datetime.now().astimezone(),
        sunrise_epoch=float(daily["sunrise"][0]),
        sunset_epoch=float(daily["sunset"][0]),
    )


def weather_description(code: int, language: str = "tr") -> str:
    descriptions = {
        0: "Açık",
        1: "Az bulutlu",
        2: "Parçalı bulutlu",
        3: "Bulutlu",
        45: "Sisli",
        48: "Yoğun sis",
        51: "Çisenti",
        53: "Çisenti",
        55: "Yoğun çisenti",
        56: "Donan çisenti",
        57: "Donan çisenti",
        61: "Hafif yağmur",
        63: "Yağmur",
        65: "Kuvvetli yağmur",
        66: "Donan yağmur",
        67: "Donan yağmur",
        71: "Hafif kar",
        73: "Kar yağışı",
        75: "Yoğun kar",
        77: "Kar taneleri",
        80: "Sağanak",
        81: "Sağanak yağış",
        82: "Kuvvetli sağanak",
        85: "Kar sağanağı",
        86: "Yoğun kar sağanağı",
        95: "Gök gürültüsü",
        96: "Dolu ve fırtına",
        99: "Kuvvetli fırtına",
    }
    if language == "en":
        english = {
            0: "Clear", 1: "Mainly clear", 2: "Partly cloudy", 3: "Cloudy",
            45: "Fog", 48: "Dense fog", 51: "Drizzle", 53: "Drizzle", 55: "Heavy drizzle",
            56: "Freezing drizzle", 57: "Freezing drizzle", 61: "Light rain", 63: "Rain",
            65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain", 71: "Light snow",
            73: "Snowfall", 75: "Heavy snow", 77: "Snow grains", 80: "Showers",
            81: "Rain showers", 82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers",
            95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm",
        }
        return english.get(code, "Weather")
    return descriptions.get(code, "Hava durumu")


def weather_kind(code: int) -> str:
    if code >= 95:
        return "storm"
    if code in {71, 73, 75, 77, 85, 86}:
        return "snow"
    if code in {45, 48}:
        return "fog"
    if code in {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}:
        return "rain"
    if code in {0, 1}:
        return "clear"
    return "cloud"
