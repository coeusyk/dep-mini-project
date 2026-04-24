# Air Quality Intelligence Dashboard
## Mini Project 3 — Real-Time API Data Analysis (v2 — Single API Architecture)

---

## Project Overview

**Hypothesis**: Rainfall temporarily reduces particulate matter (PM2.5) levels in Indian cities — but how significant is the effect, and how long does it last?

This project fetches live air quality and weather data across three Indian cities (Bengaluru, Delhi, Mumbai) from a **single zero-auth API**, cleans and merges the variables, and presents a multi-panel dashboard combining correlation analysis, regime classification, and a 7-day ARIMA forecast.

---

## ⚡ Architecture Change from v1

**OpenAQ has been dropped entirely.**

The previous plan used OpenAQ for PM2.5 and Open-Meteo for weather — two APIs, two auth states, manual station hunting, and format alignment overhead.

**v2 uses Open-Meteo exclusively** for both air quality and weather variables via two endpoints on the same base domain:

| Endpoint | Base URL | Variables Fetched |
|----------|----------|-------------------|
| Air Quality | `https://air-quality-api.open-meteo.com/v1/air-quality` | `pm2_5`, `us_aqi`, `european_aqi` |
| Historical Weather | `https://archive-api.open-meteo.com/v1/archive` | `precipitation_sum`, `temperature_2m_mean`, `relative_humidity_2m_mean` |

**Benefits**:
- Zero registration, zero API keys, zero rate limit concerns
- Identical JSON structure across both endpoints → trivial merge
- Covers 90 days of historical hourly data for any coordinate worldwide
- Data sourced from CAMS (Copernicus Atmosphere Monitoring Service) — scientifically credible

---

## Research Question

> *"Does precipitation clean the air? Quantify the lag between rainfall and PM2.5 improvement across Bengaluru, Delhi, and Mumbai."*

---

## Data Sources

| Variable | API Endpoint | Parameters | Auth |
|----------|-------------|------------|------|
| PM2.5 (µg/m³) | Open-Meteo Air Quality | `pm2_5`, `us_aqi` | None |
| Precipitation (mm) | Open-Meteo Historical Weather | `precipitation_sum` | None |
| Temperature (°C) | Open-Meteo Historical Weather | `temperature_2m_mean` | None |
| Humidity (%) | Open-Meteo Historical Weather | `relative_humidity_2m_mean` | None |

---

## Project Architecture

### Module Breakdown

```
dep-mini-project/
├── main.py            # Orchestrator: runs full pipeline
├── fetcher.py         # API layer: two Open-Meteo calls per city
├── cleaner.py         # Merge, validate, derive computed columns
├── analyzer.py        # Correlation, lag cross-correlation, ARIMA
├── visualizer.py      # 4-panel Plotly dashboard → HTML + PNGs
├── config.py          # City coordinates, date ranges, constants
├── requirements.txt
└── README.md          # Hypothesis + methodology + findings
```

---

### `config.py`
All constants live here. No hardcoded values anywhere else.

```
CITIES = {
    "Bengaluru": {"lat": 12.9716, "lon": 77.5946},
    "Delhi":     {"lat": 28.6139, "lon": 77.2090},
    "Mumbai":    {"lat": 19.0760, "lon": 72.8777},
}

PAST_DAYS    = 90       # Historical window
LAG_MAX_HRS  = 48       # Max lag to test in cross-correlation
ARIMA_ORDER  = (2,1,2)  # Same order as tsft project
FORECAST_DAYS = 7
AQI_THRESHOLDS = {      # US AQI breakpoints for category labels
    "Good": 50,
    "Moderate": 100,
    "Unhealthy for Sensitive Groups": 150,
    "Unhealthy": 200,
    "Hazardous": 300,
}
```

---

### `fetcher.py`
**Responsibility**: Two Open-Meteo API calls per city → two raw DataFrames.

**Interface**:
- Input: city name, lat, lon, past_days
- Output: `{"aqi": DataFrame, "weather": DataFrame}` per city

**Function 1 — `fetch_air_quality(lat, lon, past_days)`**
```
GET https://air-quality-api.open-meteo.com/v1/air-quality
params: latitude, longitude, hourly=[pm2_5, us_aqi], past_days=90, timezone=Asia/Kolkata
```

**Function 2 — `fetch_weather(lat, lon, past_days)`**
```
GET https://archive-api.open-meteo.com/v1/archive
params: latitude, longitude,
        daily=[precipitation_sum, temperature_2m_mean, relative_humidity_2m_mean],
        past_days=90, timezone=Asia/Kolkata
```

> Note: Air quality returns **hourly** data; weather archive returns **daily** data.  
> The cleaner handles frequency alignment.

**Error handling**:
- HTTP non-200 → raise with status code + URL logged
- Empty `hourly` block → raise `ValueError("No data returned for {city}")`
- Timeout (>10s) → retry once with `time.sleep(2)`, then skip city with warning

---

### `cleaner.py`
**Responsibility**: Transform raw DataFrames into one clean master DataFrame per city.

**Steps**:

1. **Parse timestamps** — convert Open-Meteo's ISO strings to `pd.DatetimIndex`, set timezone to `Asia/Kolkata`
2. **Resample AQI to daily mean** — hourly PM2.5 → `resample("D").mean()` to align with daily weather
3. **Merge on date index** — `pd.merge(aqi_daily, weather_daily, left_index=True, right_index=True, how="inner")`
4. **Validate coverage** — flag any city with >30% missing days; log warning but continue
5. **Outlier cap** — PM2.5 > 500 µg/m³ → set to NaN + log (sensor artefact)
6. **Derive columns**:

| Derived Column | Formula | Purpose |
|----------------|---------|---------|
| `aqi_category` | binned from `us_aqi` using AQI_THRESHOLDS | Colour coding in scatter panel |
| `rain_event` | `precipitation_sum > 1.0 mm` | Boolean flag for lag analysis |
| `pm25_7d_fwd` | `pm2_5.shift(-7).rolling(7).mean()` | Forward smoothed signal for lag |

**Output schema per city**:

| Column | Type | Unit |
|--------|------|------|
| `date` | DatetimeIndex | Daily, IST |
| `pm2_5` | float | µg/m³ |
| `us_aqi` | float | Index |
| `aqi_category` | str | Categorical |
| `precipitation_sum` | float | mm |
| `temperature_2m_mean` | float | °C |
| `relative_humidity_2m_mean` | float | % |
| `rain_event` | bool | — |
| `pm25_7d_fwd` | float | µg/m³ |

---

### `analyzer.py`
**Responsibility**: Compute all statistical outputs; visualizer only consumes these results.

**Analysis 1 — Pearson Correlation Matrix**
- Correlate `pm2_5` vs. `precipitation_sum`, `temperature_2m_mean`, `relative_humidity_2m_mean` per city
- Output: `corr_df` — shape `(3 cities × 3 weather variables)`

**Analysis 2 — Lag Cross-Correlation (Core)**
- For each city, compute `crosscorr(precipitation_t, pm2_5_{t+k})` for k = 0 to 48 days
- Since data is daily, lag k = days (not hours — adjusted from v1)
- Find `k*` = lag at which correlation is most negative (strongest cleaning effect)
- Output: `lag_df` — index = lag days (0–48), columns = city names

**Analysis 3 — ARIMA 7-Day Forecast**
- Fit `ARIMA(2,1,2)` on `pm2_5` daily series per city (last 60 days as training window)
- Generate 7-day forward forecast + 95% confidence interval
- Output: `forecast_dict[city]` = DataFrame with `{forecast, lower_ci, upper_ci}`

---

### `visualizer.py`
**Responsibility**: Build 4-panel interactive Plotly dashboard.

**Output**: `dashboard.html` (standalone, shareable) + `panel_1.png` through `panel_4.png`

#### Panel Layout — `make_subplots(rows=2, cols=2)`

| Panel | Position | Type | Shows |
|-------|----------|------|-------|
| **1** | Row 1, Col 1 | Dual-axis line + bar | PM2.5 line (left axis) + daily precipitation bar (right axis), 90 days, 3 city traces |
| **2** | Row 1, Col 2 | Scatter | Humidity vs PM2.5, colour = `aqi_category`, shape = city |
| **3** | Row 2, Col 1 | Line | Lag cross-correlation (0–30 days), one line per city, vertical marker at `k*` |
| **4** | Row 2, Col 2 | Line + shaded CI | ARIMA 7-day PM2.5 forecast, dashed = future, shaded = 95% CI |

**Colour system** (consistent across all panels):
- Delhi → Red `#E63946`
- Mumbai → Orange `#F4A261`
- Bengaluru → Teal `#2A9D8F`
- AQI scale: Green → Yellow → Orange → Red → Maroon (US AQI standard)

---

### `main.py`
Linear pipeline orchestrator:

```
1. Load config.py
2. For each city:
     raw = fetcher.fetch_all(city)
     clean_df = cleaner.clean(raw)
3. results = analyzer.run_all(clean_dfs)
4. visualizer.build(clean_dfs, results)
5. Print summary: lag k* per city, correlation table, forecast day-1 value
```

---

## Data Flow

```
Open-Meteo Air Quality API ─────┐
  (pm2_5, us_aqi — hourly)      │
                                 ├──► fetcher.py ──► cleaner.py ──► analyzer.py ──► visualizer.py
Open-Meteo Historical API ──────┘                        │               │               │
  (precip, temp, humidity — daily)               master_df/city    corr + lag +    dashboard.html
                                                                    ARIMA results   + 4 PNGs
```

---

## Cleaning Decisions (Teacher-Facing Documentation)

| Issue | Decision | Justification |
|-------|----------|---------------|
| Hourly AQI vs daily weather | Resample AQI to daily mean | Aligns frequencies; daily mean is standard in AQI reporting |
| PM2.5 > 500 µg/m³ | Replace with NaN + log | Beyond sensor reliable range; CAMS model artefact |
| >30% missing days in a city | Warn but continue | Transparency; does not silently distort city average |
| Lag in days (not hours) | Daily resolution post-resample | Hourly weather archive unavailable free; daily is sufficient for rainfall effect |
| Outlier in precipitation | No cap | Extreme rainfall is real signal, not artefact |
| Merge strategy | Inner join on date | Only analyse days with both AQI and weather — avoids NaN propagation |

---

## Key Insights to Present

1. **Lag finding**: Identify at which day post-rainfall PM2.5 drops most per city (expected: 1–3 days for Delhi, weaker for Bengaluru)
2. **Humidity paradox**: High humidity without rain correlates with *higher* PM2.5 — fog traps particulates
3. **City contrast**: Mumbai's coastal profile behaves differently — lower baseline PM2.5, weaker rainfall response
4. **ARIMA forecast**: Forward PM2.5 outlook per city — demonstrates practical public health relevance

---

## Requirements

```
requests==2.32.0
pandas==2.2.2
numpy==1.26.4
statsmodels==0.14.2
plotly==5.22.0
scipy==1.13.0
kaleido==0.2.1        # for PNG export from Plotly
```

---

## README Structure (for submission)

```
1. Hypothesis
2. Data Source — Why Open-Meteo (reproducibility, zero-auth)
3. Pipeline Overview (diagram)
4. Cleaning Decisions with justifications
5. Analysis Methodology
6. Key Findings
7. How to Run (single command: python main.py)
```

---

*Project Type: Real-Time API Data Analysis | Domain: Environmental / Public Health*  
*Stack: Python · pandas · statsmodels · Plotly · Open-Meteo API*  
*API Keys Required: None*
