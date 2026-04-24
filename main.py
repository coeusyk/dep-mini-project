from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from analyzer import run_all
from cleaner import clean_city_data
from config import CITIES, DASHBOARD_HTML, OUTPUT_DIR, PAST_DAYS
from fetcher import FetchError, fetch_city_data
from visualizer import build_dashboard


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def _print_summary(results: dict) -> None:
    corr_df: pd.DataFrame = results["corr_df"]
    lag_by_city: dict[str, int] = results["best_lag_by_city"]
    forecast_dict: dict[str, pd.DataFrame] = results["forecast_dict"]

    print("\n=== Best PM2.5 Improvement Lag (Days) ===")
    for city, lag in lag_by_city.items():
        print(f"- {city}: {lag} day(s)")

    print("\n=== Correlation: PM2.5 vs Weather Variables ===")
    print(corr_df.round(3).to_string())

    print("\n=== ARIMA Forecast Day-1 PM2.5 ===")
    if not forecast_dict:
        print("- No forecasts generated (insufficient data).")
    else:
        for city, frame in forecast_dict.items():
            first_row = frame.iloc[0]
            print(
                f"- {city}: {first_row['forecast']:.2f} ug/m3 "
                f"(95% CI: {first_row['lower_ci']:.2f} to {first_row['upper_ci']:.2f})"
            )


def main() -> None:
    _configure_logging()
    logger = logging.getLogger("pipeline")

    clean_frames: dict[str, pd.DataFrame] = {}

    for city, coords in CITIES.items():
        logger.info("Fetching and cleaning data for %s", city)
        try:
            raw = fetch_city_data(city, coords["lat"], coords["lon"], PAST_DAYS)
            clean_frames[city] = clean_city_data(city, raw, expected_days=PAST_DAYS)
        except (FetchError, ValueError) as exc:
            logger.warning("Skipping %s due to data issue: %s", city, exc)

    if not clean_frames:
        raise RuntimeError("No valid city datasets were fetched. Cannot continue.")

    logger.info("Running analysis modules")
    results = run_all(clean_frames)

    logger.info("Building dashboard outputs")
    html_path = build_dashboard(
        city_frames=clean_frames,
        results=results,
        output_dir=Path(OUTPUT_DIR),
        dashboard_filename=DASHBOARD_HTML,
    )

    print(f"\nDashboard saved: {html_path}")
    _print_summary(results)


if __name__ == "__main__":
    main()
