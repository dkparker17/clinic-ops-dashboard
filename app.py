"""Bayou Health Partners: Clinic Operations dashboard.

Run from the project root:  streamlit run app.py

Every number on the page comes from one of the tested report files in
reports/, run through src.queries.run_report. The KPI tiles are totals
of those same report results, so the tiles and charts always agree.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from scripts.build_db import build
from scripts.generate_data import END_DATE, START_DATE
from src import queries

# Set CLINIC_DB to point the app at another database (the tests use this).
DB_PATH = Path(os.environ.get("CLINIC_DB", queries.DB_PATH))

TITLE = "Bayou Health Partners — Clinic Operations"

# ------------------------------------------------------------------ palette
# Validated categorical order (CVD-safe for adjacent series). Colors are
# assigned to clinics by clinic_id, so a clinic keeps its color under any filter.
CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
PRIMARY = CATEGORICAL[0]
# One-hue sequential blue, light -> dark, for ordered A/R age buckets.
AGING = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
# Reserved status colors, always shown with a text label.
FLAG_COLORS = {"Overbooked": "#dc3c3d", "Normal": "#257de0", "Underused": "#fbb315"}
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'


# ------------------------------------------------------------------ data
def ensure_db(db_path: Path = DB_PATH) -> None:
    """Build the database from schema + seeded generator if it isn't there."""
    if not Path(db_path).is_file():
        with st.spinner("First run: building the sample database..."):
            build(db_path)


@st.cache_data(show_spinner=False)
def get_clinics(db_path: str) -> pd.DataFrame:
    return queries.list_clinics(db_path)


@st.cache_data(show_spinner=False)
def get_report(name: str, clinic_id: int | None, start: date, end: date,
               db_path: str) -> pd.DataFrame:
    return queries.run_report(name, clinic_id=clinic_id, start_date=start,
                              end_date=end, db_path=db_path)


# ------------------------------------------------------------------ helpers
def fmt_pct(x: float) -> str:
    return f"{x:.1%}"


def fmt_dollars(x: float) -> str:
    return f"${x:,.0f}"


def safe_ratio(num: float, den: float) -> float:
    return num / den if den else 0.0


MARGIN_T = 40          # room for the chart title
LEGEND_Y = -0.2        # target legend offset below the plot area (paper units)
LEGEND_GAP_PX = (64, 80)  # ...but keep the gap within this many px: clears tick
                          # labels + axis title without drifting on tall charts
LEGEND_ROW = 36       # px reserved for the legend row itself


def legend_text_color() -> str:
    """Legend text that reads on the active Streamlit theme (light or dark)."""
    try:
        theme_type = st.context.theme.type
    except Exception:  # no running app, e.g. plain imports in tests
        theme_type = None
    return "#e6e6e6" if theme_type == "dark" else INK_2


def legend_layout(height: int) -> tuple[dict, int]:
    """Legend below the chart, centered, on a transparent background.

    Returns (legend settings, bottom margin in px). Streamlit's Plotly theme
    replaces the paper color but never sets legend.bgcolor, which is why the
    legend used to show as a white box in dark mode, so we set it explicitly.
    The gap aims for y = -0.2 of the plot height, clamped to LEGEND_GAP_PX,
    because paper units scale with chart height (0.2 of a tall chart is ~150px).
    """
    rough_plot_h = height - MARGIN_T - LEGEND_GAP_PX[0] - LEGEND_ROW
    gap = round(min(max(-LEGEND_Y * rough_plot_h, LEGEND_GAP_PX[0]), LEGEND_GAP_PX[1]))
    bottom = gap + LEGEND_ROW
    plot_h = height - MARGIN_T - bottom  # exact, now that the margin is fixed
    legend = dict(orientation="h", xanchor="center", x=0.5,
                  yanchor="top", y=-gap / plot_h, title=None,
                  traceorder="normal",  # stacked bars would otherwise list in reverse
                  bgcolor="rgba(0,0,0,0)", borderwidth=0,
                  font=dict(color=legend_text_color()))
    return legend, bottom


def style_fig(fig: go.Figure, height: int = 360, **layout) -> go.Figure:
    """Shared look: system font, recessive grid, legend below, tight margins.

    Call after adding traces: the legend space is reserved only when the
    figure will actually show a legend (more than one trace, or showlegend=True).
    """
    legend, bottom = legend_layout(height)
    if not layout.get("showlegend", len(fig.data) > 1):
        bottom = 8
    fig.update_layout(
        template="plotly_white",
        height=height,
        font=dict(family=FONT, size=13, color=INK),
        margin=dict(l=8, r=16, t=MARGIN_T, b=bottom),
        legend=legend,
        hoverlabel=dict(font=dict(family=FONT)),
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        **layout,
    )
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=INK_2),
                     title_font=dict(color=INK_2), zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=INK_2),
                     title_font=dict(color=INK_2), zeroline=False)
    return fig


def show_chart(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def show_table(df: pd.DataFrame, column_config: dict | None = None) -> None:
    with st.expander("View data"):
        st.dataframe(df, width="stretch", hide_index=True,
                     column_config=column_config or {})


def month_axis(series: pd.Series) -> pd.Series:
    """'YYYY-MM' text -> first-of-month timestamps for a proper time axis."""
    return pd.to_datetime(series + "-01")


PCT = "percent"      # Streamlit preset: 0.123 -> 12.3%
USD = "dollar"       # Streamlit preset: 1234.5 -> $1,234.50


# ------------------------------------------------------------------ sections
def kpi_row(r01: pd.DataFrame, r03: pd.DataFrame, r04: pd.DataFrame,
            r05: pd.DataFrame) -> None:
    lead = r01[r01["breakdown"] == "lead_time"]
    tiles = [
        ("Completed visits", f"{int(r05['completed_visits'].sum()):,}",
         "Completed appointments in the selected range."),
        ("No-show rate",
         fmt_pct(safe_ratio(lead["no_shows"].sum(), lead["kept_or_missed"].sum())),
         "No-shows ÷ (completed + no-shows). Cancellations are excluded."),
        ("Claim denial rate",
         fmt_pct(safe_ratio(r03["denied_claims"].sum(), r03["claims"].sum())),
         "Denied claims ÷ all claims, for visits in the selected range."),
        ("A/R over 90 days", fmt_dollars(r04["bucket_90_plus"].sum()),
         "Unpaid billed dollars more than 90 days past submission, "
         "as of the end date."),
    ]
    for col, (label, value, help_text) in zip(st.columns(4), tiles):
        col.metric(label, value, help=help_text, border=True)


def section_no_show(df: pd.DataFrame, clinic_colors: dict[str, str]) -> None:
    st.subheader("1 · No-show rate")
    st.caption("Where are we losing appointments? No-shows ÷ (completed + "
               "no-shows), by clinic and month and by how far ahead the visit was booked.")
    if df.empty:
        st.info("No data for this selection.")
        return
    monthly = df[df["breakdown"] == "clinic_month"].copy()
    monthly["month_start"] = month_axis(monthly["month"])
    lead = df[df["breakdown"] == "lead_time"]

    left, right = st.columns([2, 1])
    with left:
        fig = go.Figure()
        for clinic, color in clinic_colors.items():
            part = monthly[monthly["clinic_name"] == clinic]
            if part.empty:
                continue
            fig.add_scatter(
                x=part["month_start"], y=part["no_show_rate"], name=clinic,
                mode="lines", line=dict(color=color, width=2),
                customdata=part[["no_shows", "kept_or_missed"]],
                hovertemplate=(f"<b>{clinic}</b><br>%{{x|%b %Y}}<br>"
                               "No-show rate %{y:.1%}<br>"
                               "%{customdata[0]:,} of %{customdata[1]:,} visits"
                               "<extra></extra>"))
        style_fig(fig, title=dict(text="Monthly no-show rate by clinic",
                                  font=dict(size=14)),
                  hovermode="closest", showlegend=True)
        fig.update_yaxes(tickformat=".0%", title="No-show rate", rangemode="tozero")
        fig.update_xaxes(tickformat="%b %Y", title=None)
        show_chart(fig)
    with right:
        fig = go.Figure(go.Bar(
            x=lead["lead_time_bucket"], y=lead["no_show_rate"],
            marker=dict(color=PRIMARY, cornerradius=4),
            text=[fmt_pct(v) for v in lead["no_show_rate"]],
            textposition="outside", textfont=dict(color=INK),
            customdata=lead[["no_shows", "kept_or_missed"]],
            hovertemplate=("<b>Booked %{x} ahead</b><br>No-show rate %{y:.1%}<br>"
                           "%{customdata[0]:,} of %{customdata[1]:,} visits"
                           "<extra></extra>")))
        style_fig(fig, title=dict(text="By booking lead time", font=dict(size=14)),
                  bargap=0.35)
        fig.update_yaxes(tickformat=".0%", title=None, rangemode="tozero",
                         range=[0, lead["no_show_rate"].max() * 1.2])
        fig.update_xaxes(title="Days between booking and visit")
        show_chart(fig)

    show_table(df.drop(columns=["breakdown"]), {
        "clinic_name": "Clinic", "month": "Month",
        "lead_time_bucket": "Lead time",
        "kept_or_missed": st.column_config.NumberColumn("Visits (kept + missed)", format="localized"),
        "no_shows": st.column_config.NumberColumn("No-shows", format="localized"),
        "no_show_rate": st.column_config.NumberColumn("No-show rate", format=PCT),
    })


def section_utilization(df: pd.DataFrame) -> None:
    st.subheader("2 · Provider utilization")
    st.caption("Which providers are overbooked or underused? Completed visits ÷ "
               "available slots (weekly capacity × weeks in range). "
               "Over 100% = overbooked, under 60% = underused.")
    if df.empty:
        st.info("No data for this selection.")
        return
    # Highest utilization at the top of a horizontal bar chart.
    plot = df.iloc[::-1]
    fig = go.Figure()
    for flag, color in FLAG_COLORS.items():
        part = plot[plot["flag"] == flag]
        if part.empty:
            continue
        fig.add_bar(
            y=part["provider_name"], x=part["utilization"], orientation="h",
            name=flag, marker=dict(color=color, cornerradius=4),
            customdata=part[["clinic_name", "specialty", "completed_visits",
                             "available_slots"]],
            hovertemplate=("<b>%{y}</b><br>%{customdata[0]} · %{customdata[1]}<br>"
                           "Utilization %{x:.0%}<br>"
                           "%{customdata[2]:,} visits / %{customdata[3]:,.0f} slots"
                           f"<br>{flag}<extra></extra>"))
    for x, label in [(0.6, "60%"), (1.0, "100%")]:
        fig.add_vline(x=x, line=dict(color=INK_2, width=1, dash="dash"),
                      annotation=dict(text=label, font=dict(color=INK_2, size=11)),
                      annotation_position="top")
    style_fig(fig, height=max(320, 24 * len(plot) + 90), bargap=0.25,
              barmode="overlay")
    fig.update_yaxes(categoryorder="array", categoryarray=list(plot["provider_name"]),
                     title=None, showgrid=False)
    fig.update_xaxes(tickformat=".0%", title="Utilization", rangemode="tozero")
    show_chart(fig)

    show_table(df, {
        "utilization_rank": "Rank", "provider_name": "Provider", "clinic_name": "Clinic",
        "specialty": "Specialty", "weekly_slot_capacity": "Weekly slots",
        "completed_visits": st.column_config.NumberColumn("Completed visits", format="localized"),
        "available_slots": st.column_config.NumberColumn("Available slots", format="%.0f"),
        "utilization": st.column_config.NumberColumn("Utilization", format=PCT),
        "flag": "Flag",
    })


def section_denials(df: pd.DataFrame) -> None:
    st.subheader("3 · Claim denial rate by payer")
    st.caption("Which insurers deny the most claims, why, and for how much? "
               "Denied claims ÷ all claims, for visits in the selected range.")
    if df.empty:
        st.info("No data for this selection.")
        return
    plot = df.iloc[::-1]  # highest denial rate at the top
    fig = go.Figure(go.Bar(
        y=plot["payer_name"], x=plot["denial_rate"], orientation="h",
        marker=dict(color=PRIMARY, cornerradius=4),
        text=[fmt_pct(v) for v in plot["denial_rate"]],
        textposition="outside", textfont=dict(color=INK),
        customdata=plot[["payer_type", "denied_claims", "claims", "denied_dollars",
                         "top_denial_reason"]].fillna("—"),
        hovertemplate=("<b>%{y}</b> (%{customdata[0]})<br>Denial rate %{x:.1%}<br>"
                       "%{customdata[1]:,} of %{customdata[2]:,} claims denied<br>"
                       "Denied $%{customdata[3]:,.0f}<br>"
                       "Top reason: %{customdata[4]}<extra></extra>")))
    style_fig(fig, height=max(300, 40 * len(plot) + 80), bargap=0.3)
    fig.update_yaxes(title=None, showgrid=False)
    fig.update_xaxes(tickformat=".0%", title="Denial rate", rangemode="tozero",
                     range=[0, plot["denial_rate"].max() * 1.15])
    show_chart(fig)

    show_table(df, {
        "payer_name": "Payer", "payer_type": "Type",
        "claims": st.column_config.NumberColumn("Claims", format="localized"),
        "denied_claims": st.column_config.NumberColumn("Denied", format="localized"),
        "denial_rate": st.column_config.NumberColumn("Denial rate", format=PCT),
        "denied_dollars": st.column_config.NumberColumn("Denied $", format=USD),
        "top_denial_reason": "Top denial reason",
        "top_reason_count": st.column_config.NumberColumn("Top reason count", format="localized"),
    })


def section_ar_aging(df: pd.DataFrame, end: date) -> None:
    st.subheader("4 · Accounts receivable aging")
    st.caption(f"How much is still uncollected, and how old is it? Unpaid billed "
               f"dollars as of {end:%b %d, %Y}, by days since the claim was submitted. "
               "Denied claims are excluded.")
    if df.empty:
        st.info("No unpaid claims for this selection.")
        return
    buckets = [("bucket_0_30", "0–30 days"), ("bucket_31_60", "31–60 days"),
               ("bucket_61_90", "61–90 days"), ("bucket_90_plus", "90+ days")]
    plot = df.iloc[::-1]  # largest balance at the top
    fig = go.Figure()
    for (col, label), color in zip(buckets, AGING):
        fig.add_bar(
            y=plot["payer_name"], x=plot[col], orientation="h", name=label,
            marker=dict(color=color, line=dict(color="#ffffff", width=2)),
            hovertemplate=(f"<b>%{{y}}</b><br>{label}: $%{{x:,.0f}}<extra></extra>"))
    style_fig(fig, height=max(300, 40 * len(plot) + 100), barmode="stack", bargap=0.3)
    fig.update_yaxes(title=None, showgrid=False)
    fig.update_xaxes(tickformat="$,.0f", title="Unpaid dollars")
    show_chart(fig)

    money = {c: st.column_config.NumberColumn(label, format=USD) for c, label in buckets}
    show_table(df, {
        "payer_name": "Payer", **money,
        "total_unpaid": st.column_config.NumberColumn("Total unpaid", format=USD),
        "unpaid_claims": st.column_config.NumberColumn("Unpaid claims", format="localized"),
    })


def section_revenue(df: pd.DataFrame) -> None:
    st.subheader("5 · Monthly revenue & volume trend")
    st.caption("How are visits and collections moving? Collections are counted in "
               "the month the payer paid, so they trail visits by a few weeks and "
               "the first month in a range looks low.")
    if df.empty:
        st.info("No data for this selection.")
        return
    plot = df.assign(month_start=month_axis(df["month"]))
    # Two charts side by side instead of one dual-axis chart, so each
    # measure has its own honest scale.
    left, right = st.columns(2)
    with left:
        fig = go.Figure(go.Bar(
            x=plot["month_start"], y=plot["completed_visits"],
            marker=dict(color=PRIMARY, cornerradius=4),
            customdata=plot[["visits_mom_pct"]].fillna(0),
            hovertemplate=("<b>%{x|%b %Y}</b><br>%{y:,} completed visits<br>"
                           "%{customdata[0]:+.1%} vs prior month<extra></extra>")))
        style_fig(fig, title=dict(text="Completed visits", font=dict(size=14)),
                  bargap=0.2)
        fig.update_yaxes(tickformat=",", title=None, rangemode="tozero")
        fig.update_xaxes(tickformat="%b %Y", title=None)
        show_chart(fig)
    with right:
        fig = go.Figure(go.Scatter(
            x=plot["month_start"], y=plot["collected_dollars"], mode="lines+markers",
            line=dict(color=PRIMARY, width=2), marker=dict(size=8, color=PRIMARY,
                                                          line=dict(color="#ffffff", width=2)),
            customdata=plot[["collected_mom_pct"]].fillna(0),
            hovertemplate=("<b>%{x|%b %Y}</b><br>$%{y:,.0f} collected<br>"
                           "%{customdata[0]:+.1%} vs prior month<extra></extra>")))
        style_fig(fig, title=dict(text="Collected dollars (by payment month)",
                                  font=dict(size=14)))
        fig.update_yaxes(tickformat="$,.0f", title=None, rangemode="tozero")
        fig.update_xaxes(tickformat="%b %Y", title=None)
        show_chart(fig)

    show_table(df, {
        "month": "Month",
        "completed_visits": st.column_config.NumberColumn("Completed visits", format="localized"),
        "collected_dollars": st.column_config.NumberColumn("Collected", format=USD),
        "visits_mom_change": st.column_config.NumberColumn("Visits Δ", format="%+d"),
        "visits_mom_pct": st.column_config.NumberColumn("Visits Δ %", format=PCT),
        "collected_mom_change": st.column_config.NumberColumn("Collected Δ", format=USD),
        "collected_mom_pct": st.column_config.NumberColumn("Collected Δ %", format=PCT),
    })


# ------------------------------------------------------------------ page
def sidebar(clinics: pd.DataFrame) -> tuple[int | None, date, date]:
    st.sidebar.header("Filters")
    options = ["All clinics", *sorted(clinics["name"])]
    choice = st.sidebar.selectbox("Clinic", options)
    clinic_id = (None if choice == "All clinics"
                 else int(clinics.loc[clinics["name"] == choice, "clinic_id"].iloc[0]))
    picked = st.sidebar.date_input("Date range", value=(START_DATE, END_DATE),
                                   min_value=START_DATE, max_value=END_DATE,
                                   format="MM/DD/YYYY")
    if not isinstance(picked, (tuple, list)) or len(picked) != 2:
        st.info("Pick an end date to complete the date range.")
        st.stop()
    start, end = picked
    st.sidebar.caption("A/R aging is measured as of the end date.")
    st.sidebar.divider()
    st.sidebar.caption("All data is synthetic (seeded Faker). No real patient information.")
    return clinic_id, start, end


def main() -> None:
    st.set_page_config(page_title=TITLE, page_icon="🏥", layout="wide")
    ensure_db()
    db = str(DB_PATH)

    st.title(TITLE)
    st.caption("Operations dashboard for 6 Houston-area outpatient clinics · "
               "synthetic data · SQLite + Streamlit")

    clinics = get_clinics(db)
    clinic_colors = dict(zip(clinics["name"], CATEGORICAL))  # ordered by clinic_id
    clinic_id, start, end = sidebar(clinics)

    names = queries.list_reports()
    r01, r02, r03, r04, r05 = (get_report(n, clinic_id, start, end, db) for n in names)

    kpi_row(r01, r03, r04, r05)
    st.divider()
    section_no_show(r01, clinic_colors)
    st.divider()
    section_utilization(r02)
    st.divider()
    section_denials(r03)
    st.divider()
    section_ar_aging(r04, end)
    st.divider()
    section_revenue(r05)


if __name__ == "__main__":
    main()
