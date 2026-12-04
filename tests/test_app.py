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
