"""Dashboard tests: the module imports cleanly, and the page renders end to end."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_app_imports():
    import app  # importing must not start the UI (main() is guarded)

    assert callable(app.main)


def test_app_runs(db_path, monkeypatch):
    """Render the whole page headlessly against the test database."""
    monkeypatch.setenv("CLINIC_DB", str(db_path))
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception
    assert at.title[0].value == "Bayou Health Partners — Clinic Operations"
    assert [m.label for m in at.metric] == [
        "Completed visits", "No-show rate", "Claim denial rate", "A/R over 90 days"]
    assert len(at.subheader) == 5

    # Filtering to one clinic re-runs every report without errors.
    at.sidebar.selectbox[0].select("Pearland").run()
    assert not at.exception


def test_legend_sits_below_chart_on_transparent_background():
    """Legends must not cover the title or show as a white box on dark themes."""
    import plotly.graph_objects as go

    import app

    for height in (300, 360, 420, 900):
        fig = go.Figure([go.Bar(y=[1], name="a"), go.Bar(y=[2], name="b")])
        app.style_fig(fig, height=height)
        legend, margin = fig.layout.legend, fig.layout.margin
        assert legend.orientation == "h"
        assert (legend.xanchor, legend.x, legend.yanchor) == ("center", 0.5, "top")
        assert legend.y < 0  # below the plot area, never up by the title
        assert legend.bgcolor == "rgba(0,0,0,0)"
        # The bottom margin holds the gap down to the legend plus its row.
        plot_h = height - margin.t - margin.b
        assert margin.b >= -legend.y * plot_h + app.LEGEND_ROW - 1


def test_no_legend_space_for_single_series_charts():
    import plotly.graph_objects as go

    import app

    fig = app.style_fig(go.Figure(go.Bar(y=[1, 2])))
    assert fig.layout.margin.b == 8
