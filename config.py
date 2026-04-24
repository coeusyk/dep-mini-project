from __future__ import annotations

CITIES = {
    "Bengaluru": {"lat": 12.9716, "lon": 77.5946},
    "Delhi": {"lat": 28.6139, "lon": 77.2090},
    "Mumbai": {"lat": 19.0760, "lon": 72.8777},
}

PAST_DAYS = 90
LAG_MAX_DAYS = 48
ARIMA_ORDER = (2, 1, 2)
ARIMA_TRAIN_DAYS = 60
FORECAST_DAYS = 7
TIMEZONE = "Asia/Kolkata"

AQI_THRESHOLDS = {
    "Good": 50,
    "Moderate": 100,
    "Unhealthy for Sensitive Groups": 150,
    "Unhealthy": 200,
    "Hazardous": 300,
}

CITY_COLORS = {
    "Delhi": "#E63946",
    "Mumbai": "#F4A261",
    "Bengaluru": "#2A9D8F",
}

OUTPUT_DIR = "outputs"
DASHBOARD_HTML = "dashboard.html"
