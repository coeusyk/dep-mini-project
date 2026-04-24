from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA

from config import ARIMA_ORDER, ARIMA_TRAIN_DAYS, FORECAST_DAYS, LAG_MAX_DAYS

LOGGER = logging.getLogger(__name__)
WEATHER_FEATURES = [
    "precipitation_sum",
    "temperature_2m_mean",
    "relative_humidity_2m_mean",
]


def _city_correlations(city_df: pd.DataFrame) -> pd.Series:
    values = {}
    for feature in WEATHER_FEATURES:
        pair = city_df[["pm2_5", feature]].dropna()
        values[feature] = pair["pm2_5"].corr(pair[feature]) if len(pair) > 2 else np.nan
    return pd.Series(values)


def build_correlation_table(city_frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = {city: _city_correlations(df) for city, df in city_frames.items()}
    return pd.DataFrame(rows).T


def build_lag_correlation(city_frames: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, dict[str, int]]:
    lag_index = list(range(0, LAG_MAX_DAYS + 1))
    lag_df = pd.DataFrame(index=lag_index)
    best_lag_by_city: dict[str, int] = {}

    for city, df in city_frames.items():
        correlations = []
        precip = df["precipitation_sum"]
        pm25 = df["pm2_5"]

        for lag in lag_index:
            shifted = pm25.shift(-lag)
            pair = pd.concat([precip, shifted], axis=1).dropna()
            if len(pair) > 2:
                correlations.append(pair.iloc[:, 0].corr(pair.iloc[:, 1]))
            else:
                correlations.append(np.nan)

        lag_series = pd.Series(correlations, index=lag_index)
        lag_df[city] = lag_series
        best_lag_by_city[city] = int(lag_series.idxmin(skipna=True)) if not lag_series.isna().all() else 0

    lag_df.index.name = "lag_days"
    return lag_df, best_lag_by_city


def build_forecasts(city_frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    forecasts: dict[str, pd.DataFrame] = {}
    for city, df in city_frames.items():
        series = df["pm2_5"].dropna().tail(ARIMA_TRAIN_DAYS)
        if len(series) < 20:
            LOGGER.warning("Skipping ARIMA for %s due to insufficient data (%d points).", city, len(series))
            continue

        model = ARIMA(series, order=ARIMA_ORDER)
        fit = model.fit()
        pred = fit.get_forecast(steps=FORECAST_DAYS)
        ci = pred.conf_int(alpha=0.05)

        forecast_df = pd.DataFrame(
            {
                "forecast": pred.predicted_mean,
                "lower_ci": ci.iloc[:, 0],
                "upper_ci": ci.iloc[:, 1],
            }
        )
        forecasts[city] = forecast_df

    return forecasts


def run_all(city_frames: dict[str, pd.DataFrame]) -> dict[str, Any]:
    corr_df = build_correlation_table(city_frames)
    lag_df, best_lag_by_city = build_lag_correlation(city_frames)
    forecast_dict = build_forecasts(city_frames)
    return {
        "corr_df": corr_df,
        "lag_df": lag_df,
        "best_lag_by_city": best_lag_by_city,
        "forecast_dict": forecast_dict,
    }
