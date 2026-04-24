from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from config import AQI_THRESHOLDS, TIMEZONE

LOGGER = logging.getLogger(__name__)


def _categorize_aqi(series: pd.Series) -> pd.Series:
    bins = [-np.inf]
    labels = []
    for label, threshold in AQI_THRESHOLDS.items():
        bins.append(threshold)
        labels.append(label)
    bins.append(np.inf)
    labels.append("Very Hazardous")
    return pd.cut(series, bins=bins, labels=labels, include_lowest=True).astype("string")


def clean_city_data(city: str, raw: dict[str, pd.DataFrame], expected_days: int) -> pd.DataFrame:
    aqi_raw = raw["aqi"].copy()
    weather_raw = raw["weather"].copy()

    aqi_raw["time"] = pd.to_datetime(aqi_raw["time"], errors="coerce")
    aqi_raw = aqi_raw.dropna(subset=["time"]).set_index("time")
    if aqi_raw.index.tz is None:
        aqi_raw.index = aqi_raw.index.tz_localize(TIMEZONE)
    else:
        aqi_raw.index = aqi_raw.index.tz_convert(TIMEZONE)

    aqi_daily = aqi_raw[["pm2_5", "us_aqi"]].resample("D").mean()

    weather_raw["date"] = pd.to_datetime(weather_raw["date"], errors="coerce")
    weather_raw = weather_raw.dropna(subset=["date"]).set_index("date")
    if weather_raw.index.tz is None:
        weather_raw.index = weather_raw.index.tz_localize(TIMEZONE)
    else:
        weather_raw.index = weather_raw.index.tz_convert(TIMEZONE)
    weather_daily = weather_raw.resample("D").mean()

    merged = pd.merge(
        aqi_daily,
        weather_daily,
        left_index=True,
        right_index=True,
        how="inner",
    ).sort_index()

    missing_ratio = max(0.0, (expected_days - len(merged)) / max(expected_days, 1))
    if missing_ratio > 0.30:
        LOGGER.warning(
            "%s has %.1f%% missing days after merge; continuing analysis.",
            city,
            missing_ratio * 100,
        )

    outlier_mask = merged["pm2_5"] > 500
    outlier_count = int(outlier_mask.sum())
    if outlier_count > 0:
        LOGGER.warning("%s has %d PM2.5 outliers > 500; replacing with NaN.", city, outlier_count)
        merged.loc[outlier_mask, "pm2_5"] = np.nan

    merged["aqi_category"] = _categorize_aqi(merged["us_aqi"])
    merged["rain_event"] = merged["precipitation_sum"].fillna(0) > 1.0
    merged["pm25_7d_fwd"] = merged["pm2_5"].shift(-7).rolling(7).mean()

    merged.index.name = "date"
    return merged
