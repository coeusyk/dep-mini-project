from __future__ import annotations

import time
from typing import Any

import pandas as pd
import requests

from config import TIMEZONE

AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
REQUEST_TIMEOUT = 10


class FetchError(RuntimeError):
    pass


def _request_with_retry(url: str, params: dict[str, Any]) -> dict[str, Any]:
    for attempt in range(2):
        try:
            response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
            if response.status_code != 200:
                raise FetchError(
                    f"HTTP {response.status_code} from {response.url}: {response.text[:200]}"
                )
            return response.json()
        except requests.Timeout as exc:
            if attempt == 0:
                time.sleep(2)
                continue
            raise FetchError(f"Timeout calling {url} with params={params}") from exc
        except requests.RequestException as exc:
            raise FetchError(f"Request failed for {url}: {exc}") from exc
    raise FetchError(f"Failed to fetch from {url}")


def fetch_air_quality(city: str, lat: float, lon: float, past_days: int) -> pd.DataFrame:
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "pm2_5,us_aqi",
        "past_days": past_days,
        "timezone": TIMEZONE,
    }
    payload = _request_with_retry(AIR_QUALITY_URL, params)

    hourly = payload.get("hourly", {})
    times = hourly.get("time")
    pm25 = hourly.get("pm2_5")
    us_aqi = hourly.get("us_aqi")

    if not times or pm25 is None or us_aqi is None:
        raise ValueError(f"No data returned for {city}")

    return pd.DataFrame({"time": times, "pm2_5": pm25, "us_aqi": us_aqi})


def fetch_weather(city: str, lat: float, lon: float, past_days: int) -> pd.DataFrame:
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "precipitation_sum,temperature_2m_mean,relative_humidity_2m_mean",
        "past_days": past_days,
        "timezone": TIMEZONE,
    }
    payload = _request_with_retry(WEATHER_URL, params)

    daily = payload.get("daily", {})
    times = daily.get("time")
    precip = daily.get("precipitation_sum")
    temp = daily.get("temperature_2m_mean")
    humidity = daily.get("relative_humidity_2m_mean")

    if not times or precip is None or temp is None or humidity is None:
        raise ValueError(f"No data returned for {city}")

    return pd.DataFrame(
        {
            "date": times,
            "precipitation_sum": precip,
            "temperature_2m_mean": temp,
            "relative_humidity_2m_mean": humidity,
        }
    )


def fetch_city_data(city: str, lat: float, lon: float, past_days: int) -> dict[str, pd.DataFrame]:
    return {
        "aqi": fetch_air_quality(city, lat, lon, past_days),
        "weather": fetch_weather(city, lat, lon, past_days),
    }
