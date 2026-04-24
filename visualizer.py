from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import CITY_COLORS

AQI_COLOR_MAP = {
    "Good": "#2A9D8F",
    "Moderate": "#E9C46A",
    "Unhealthy for Sensitive Groups": "#F4A261",
    "Unhealthy": "#E76F51",
    "Hazardous": "#8D0801",
    "Very Hazardous": "#5A0002",
}


def _export_panel(fig: go.Figure, path: Path) -> None:
    fig.write_image(str(path), width=1200, height=700, scale=2)


def build_dashboard(
    city_frames: dict[str, pd.DataFrame],
    results: dict,
    output_dir: Path,
    dashboard_filename: str,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)

    fig = make_subplots(
        rows=2,
        cols=2,
        specs=[[{"secondary_y": True}, {"secondary_y": False}], [{"secondary_y": False}, {"secondary_y": False}]],
        subplot_titles=(
            "PM2.5 and Precipitation (90 Days)",
            "Humidity vs PM2.5 by AQI Category",
            "Lag Cross-Correlation (0-48 Days)",
            "ARIMA 7-Day PM2.5 Forecast",
        ),
        vertical_spacing=0.12,
        horizontal_spacing=0.10,
    )

    panel1 = go.Figure()
    for city, df in city_frames.items():
        color = CITY_COLORS.get(city, "#457B9D")
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df["pm2_5"],
                mode="lines",
                name=f"{city} PM2.5",
                legendgroup=city,
                line={"color": color, "width": 2},
                showlegend=True,
            ),
            row=1,
            col=1,
            secondary_y=False,
        )
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df["precipitation_sum"],
                name=f"{city} Rain",
                legendgroup=city,
                marker={"color": color, "opacity": 0.35},
                showlegend=False,
            ),
            row=1,
            col=1,
            secondary_y=True,
        )
        panel1.add_trace(go.Scatter(x=df.index, y=df["pm2_5"], mode="lines", name=f"{city} PM2.5", line={"color": color, "width": 2}))
        panel1.add_trace(go.Bar(x=df.index, y=df["precipitation_sum"], name=f"{city} Rain", marker={"color": color, "opacity": 0.35}))

    scatter_df = pd.concat(
        [
            df.assign(city=city).reset_index()
            for city, df in city_frames.items()
        ],
        ignore_index=True,
    )
    scatter = px.scatter(
        scatter_df,
        x="relative_humidity_2m_mean",
        y="pm2_5",
        color="aqi_category",
        symbol="city",
        color_discrete_map=AQI_COLOR_MAP,
        opacity=0.8,
    )
    panel2 = scatter
    for tr in scatter.data:
        tr.showlegend = False
        fig.add_trace(tr, row=1, col=2)

    lag_df = results["lag_df"]
    panel3 = go.Figure()
    for city in lag_df.columns:
        color = CITY_COLORS.get(city, "#457B9D")
        fig.add_trace(
            go.Scatter(
                x=lag_df.index,
                y=lag_df[city],
                mode="lines",
                name=f"{city} Lag Corr",
                line={"color": color, "dash": "solid"},
                showlegend=False,
            ),
            row=2,
            col=1,
        )
        panel3.add_trace(go.Scatter(x=lag_df.index, y=lag_df[city], mode="lines", name=f"{city}", line={"color": color}))

        k_star = results["best_lag_by_city"].get(city, 0)
        fig.add_vline(x=k_star, line_dash="dot", line_color=color, opacity=0.45, row=2, col=1)
        panel3.add_vline(x=k_star, line_dash="dot", line_color=color, opacity=0.45)

    panel4 = go.Figure()
    for city, forecast_df in results["forecast_dict"].items():
        color = CITY_COLORS.get(city, "#457B9D")
        history = city_frames[city]["pm2_5"].dropna().tail(30)
        fig.add_trace(
            go.Scatter(
                x=history.index,
                y=history,
                mode="lines",
                line={"color": color, "width": 2},
                name=f"{city} History",
                showlegend=False,
            ),
            row=2,
            col=2,
        )
        fig.add_trace(
            go.Scatter(
                x=forecast_df.index,
                y=forecast_df["forecast"],
                mode="lines",
                line={"color": color, "dash": "dash", "width": 2},
                name=f"{city} Forecast",
                showlegend=False,
            ),
            row=2,
            col=2,
        )
        fig.add_trace(
            go.Scatter(
                x=list(forecast_df.index) + list(forecast_df.index[::-1]),
                y=list(forecast_df["upper_ci"]) + list(forecast_df["lower_ci"][::-1]),
                fill="toself",
                fillcolor="rgba(69,123,157,0.18)",
                line={"color": "rgba(255,255,255,0)"},
                hoverinfo="skip",
                showlegend=False,
                name=f"{city} 95% CI",
            ),
            row=2,
            col=2,
        )

        panel4.add_trace(go.Scatter(x=history.index, y=history, mode="lines", name=f"{city} History", line={"color": color, "width": 2}))
        panel4.add_trace(go.Scatter(x=forecast_df.index, y=forecast_df["forecast"], mode="lines", name=f"{city} Forecast", line={"color": color, "dash": "dash", "width": 2}))
        panel4.add_trace(
            go.Scatter(
                x=list(forecast_df.index) + list(forecast_df.index[::-1]),
                y=list(forecast_df["upper_ci"]) + list(forecast_df["lower_ci"][::-1]),
                fill="toself",
                fillcolor="rgba(69,123,157,0.18)",
                line={"color": "rgba(255,255,255,0)"},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    fig.update_yaxes(title_text="PM2.5 (ug/m3)", row=1, col=1, secondary_y=False)
    fig.update_yaxes(title_text="Precipitation (mm)", row=1, col=1, secondary_y=True)
    fig.update_xaxes(title_text="Date", row=1, col=1)

    fig.update_xaxes(title_text="Humidity (%)", row=1, col=2)
    fig.update_yaxes(title_text="PM2.5 (ug/m3)", row=1, col=2)

    fig.update_xaxes(title_text="Lag (days)", row=2, col=1)
    fig.update_yaxes(title_text="Correlation", row=2, col=1)

    fig.update_xaxes(title_text="Date", row=2, col=2)
    fig.update_yaxes(title_text="PM2.5 (ug/m3)", row=2, col=2)

    fig.update_layout(
        title="Air Quality Intelligence Dashboard",
        template="plotly_white",
        barmode="overlay",
        height=980,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0.0},
        margin={"l": 60, "r": 40, "t": 90, "b": 60},
    )

    html_path = output_dir / dashboard_filename
    fig.write_html(str(html_path), include_plotlyjs="cdn")

    _export_panel(panel1, output_dir / "panel_1.png")
    _export_panel(panel2, output_dir / "panel_2.png")
    _export_panel(panel3, output_dir / "panel_3.png")
    _export_panel(panel4, output_dir / "panel_4.png")

    return html_path
