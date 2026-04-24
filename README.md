# Air Quality Intelligence Dashboard

DEP Mini Project 3: Real-Time API Data Analysis (Open-Meteo single API architecture)

## 1. Hypothesis

Rainfall temporarily reduces particulate matter (PM2.5) in Indian cities. This project quantifies how strong that effect is and how long it takes to appear in Bengaluru, Delhi, and Mumbai.

## 2. Data Source: Why Open-Meteo

This project uses Open-Meteo only, with no API keys or sign-up:

- Air quality endpoint: pm2_5, us_aqi (hourly)
- Historical weather endpoint: precipitation_sum, temperature_2m_mean, relative_humidity_2m_mean (daily)

Benefits:

- Fully reproducible and zero-auth
- Uniform response structure across endpoints
- Easy merge between weather and air quality pipelines

## 3. Pipeline Overview

Open-Meteo Air Quality + Open-Meteo Historical Weather -> fetcher.py -> cleaner.py -> analyzer.py -> visualizer.py -> outputs/dashboard.html + outputs/panel_1.png to panel_4.png

Module responsibilities:

- config.py: city coordinates and constants
- fetcher.py: API requests with retry and timeout handling
- cleaner.py: timestamp parsing, daily alignment, feature engineering
- analyzer.py: correlation matrix, lag cross-correlation, ARIMA forecast
- visualizer.py: 4-panel interactive dashboard and static panel exports
- main.py: orchestrates the full end-to-end pipeline

## 4. Cleaning Decisions and Justification

- Hourly AQI is resampled to daily mean to match daily weather granularity.
- PM2.5 values above 500 ug/m3 are treated as outliers and replaced with NaN.
- A warning is logged if merged coverage is below 70 percent for any city.
- Inner join by date is used so analysis runs only on complete daily rows.
- Rainfall is not capped because extreme precipitation is a valid meteorological signal.

Derived features:

- aqi_category from US AQI thresholds
- rain_event where precipitation_sum > 1.0 mm
- pm25_7d_fwd as forward smoothed PM2.5 signal

## 5. Analysis Methodology

- Pearson correlation: PM2.5 vs precipitation, temperature, humidity per city
- Lag cross-correlation: corr(precipitation_t, pm2_5_{t+k}) for k in 0..48 days
- Best lag k* is the lag with the most negative correlation
- ARIMA(2,1,2): 7-day PM2.5 forecast per city with 95 percent confidence interval

## 6. Key Findings (Expected Pattern)

- Rainfall typically shows a delayed PM2.5 reduction, often strongest after 1 to 3 days in inland cities.
- Humidity can correlate positively with PM2.5 when rainfall is absent, indicating stagnant conditions.
- Coastal city dynamics may produce weaker rainfall-cleansing signatures.
- Forecast panel provides practical short-range PM2.5 outlook for comparison across cities.

## 7. How to Run

1. Create and activate a virtual environment.
2. Install dependencies:

	pip install -r requirements.txt

3. Run the pipeline:

	python main.py

Outputs are written to outputs/:

- dashboard.html
- panel_1.png
- panel_2.png
- panel_3.png
- panel_4.png

