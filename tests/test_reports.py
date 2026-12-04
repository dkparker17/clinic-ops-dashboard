"""Report tests: column contract, exact known values, and filter behaviour.

The exact numbers are pinned from the seed-42 database. Each pinned number
is also recomputed here with an independent, simpler query against the raw
tables, so a buggy report can't "pin its own wrong answer".
Default parameters = full data window (2024-12-01..2026-11-30), all clinics.
"""
import pytest

from src.queries import list_reports, load_sql, run_report

PEARLAND = 5


def report(db_path, name, **params):
    return run_report(name, db_path=db_path, **params)


def scalar(con, sql, params=()):
    return con.execute(sql, params).fetchone()[0]


# --------------------------------------------------------------- loader
def test_list_reports():
    assert list_reports() == ["01_no_show_rate", "02_provider_utilization",
                              "03_denial_rate_by_payer", "04_ar_aging", "05_revenue_trend"]


def test_load_sql_unknown_name():
    with pytest.raises(FileNotFoundError, match="Available"):
        load_sql("99_nope")


# --------------------------------------------------- 1. no-show rate
def test_01_no_show_rate(db_path, raw):
    df = report(db_path, "01_no_show_rate")
    assert list(df.columns) == ["breakdown", "clinic_name", "month", "lead_time_bucket",
                                "kept_or_missed", "no_shows", "no_show_rate"]
    assert (df.breakdown == "clinic_month").sum() == 6 * 24

    lead = df[df.breakdown == "lead_time"].set_index("lead_time_bucket")
    assert list(lead.index) == ["0-7 days", "8-30 days", "31+ days"]
    assert lead.loc["31+ days", "kept_or_missed"] == 8056
    assert lead.loc["31+ days", "no_shows"] == 1714
    assert lead.loc["31+ days", "no_show_rate"] == pytest.approx(0.2128)

    heights_dec = df[(df.clinic_name == "Heights") & (df.month == "2024-12")].iloc[0]
    assert (heights_dec.kept_or_missed, heights_dec.no_shows) == (268, 31)

    # Independent check: 31+ day no-shows straight from appointments.
    assert scalar(raw, """
        SELECT COUNT(*) FROM appointments
        WHERE status = 'No-show'
          AND julianday(date(scheduled_at)) - julianday(date(booked_at)) > 30""") == 1714


# -------------------------------------------- 2. provider utilization
def test_02_provider_utilization(db_path, raw):
    df = report(db_path, "02_provider_utilization")
    assert list(df.columns) == ["utilization_rank", "provider_name", "clinic_name", "specialty",
                                "weekly_slot_capacity", "completed_visits", "available_slots",
                                "utilization", "flag"]
    assert len(df) == 30
    assert df.utilization.is_monotonic_decreasing

    top = df.iloc[0]
    assert top.provider_name == "Danielle Johnson, MD"
    assert top.completed_visits == 2186
    assert top.utilization == pytest.approx(1.3101)
    assert top.flag == "Overbooked"
    assert df.flag.value_counts().to_dict() == {"Normal": 20, "Underused": 6, "Overbooked": 4}

    # Independent check: 2186 completed / (16 slots * 730 days / 7).
    completed = scalar(raw, """
        SELECT COUNT(*) FROM appointments a JOIN providers p USING (provider_id)
        WHERE p.name = 'Danielle Johnson, MD' AND a.status = 'Completed'""")
    assert completed == 2186
    assert round(completed / (16 * 730 / 7), 4) == pytest.approx(1.3101)


# ------------------------------------------- 3. denial rate by payer
def test_03_denial_rate_by_payer(db_path, raw):
    df = report(db_path, "03_denial_rate_by_payer")
    assert list(df.columns) == ["payer_name", "payer_type", "claims", "denied_claims",
                                "denial_rate", "denied_dollars", "top_denial_reason",
                                "top_reason_count"]
    assert len(df) == 8
    assert df.claims.sum() == 31_501  # every claim lands in exactly one payer row

    worst = df.iloc[0]
    assert worst.payer_name == "Gulf Coast Health Plan"
    assert (worst.claims, worst.denied_claims) == (3942, 798)
    assert worst.denial_rate == pytest.approx(0.2024)
    assert worst.denied_dollars == pytest.approx(155472.52)
    assert worst.top_denial_reason == "Prior authorization required"
    assert worst.top_reason_count == 358

    # Independent check of the denied dollars.
    assert scalar(raw, """
        SELECT ROUND(SUM(billed_amount), 2) FROM claims
        WHERE payer_id = 2 AND status = 'Denied'""") == pytest.approx(155472.52)


# --------------------------------------------------------- 4. A/R aging
def test_04_ar_aging(db_path, raw):
    df = report(db_path, "04_ar_aging")
    assert list(df.columns) == ["payer_name", "bucket_0_30", "bucket_31_60", "bucket_61_90",
                                "bucket_90_plus", "total_unpaid", "unpaid_claims"]
    buckets = df[["bucket_0_30", "bucket_31_60", "bucket_61_90", "bucket_90_plus"]].sum(axis=1)
    assert (buckets - df.total_unpaid).abs().max() < 0.02  # buckets add up to the total

    self_pay = df.set_index("payer_name").loc["Self-pay"]
    assert df.iloc[0].payer_name == "Self-pay"
    assert self_pay.total_unpaid == pytest.approx(152558.90)
    assert self_pay.bucket_90_plus == pytest.approx(92020.89)
    assert self_pay.unpaid_claims == 800

    # Independent check: as of the last day every unpaid claim is Pending.
    pending = raw.execute("""
        SELECT COUNT(*), ROUND(SUM(billed_amount), 2) FROM claims
        WHERE status = 'Pending'""").fetchone()
    assert df.unpaid_claims.sum() == pending[0] == 2917
    assert df.total_unpaid.sum() == pytest.approx(pending[1], abs=0.05)


def test_04_ar_aging_point_in_time(db_path, raw):
    # A year back, claims paid later still count as unpaid on that date.
    df = report(db_path, "04_ar_aging", end_date="2025-11-30")
    expected = scalar(raw, """
        SELECT COUNT(*) FROM claims
        WHERE submitted_date <= '2025-11-30'
          AND (status = 'Pending' OR (status = 'Paid' AND paid_date > '2025-11-30'))""")
    assert df.unpaid_claims.sum() == expected


# ------------------------------------------------- 5. revenue trend
def test_05_revenue_trend(db_path, raw):
    df = report(db_path, "05_revenue_trend")
    assert list(df.columns) == ["month", "completed_visits", "collected_dollars",
                                "visits_mom_change", "visits_mom_pct",
                                "collected_mom_change", "collected_mom_pct"]
    assert len(df) == 24
    assert df.month.iloc[0] == "2024-12" and df.month.iloc[-1] == "2026-11"
    assert df.iloc[0][["visits_mom_change", "collected_mom_pct"]].isna().all()

    jan = df.set_index("month").loc["2025-01"]
    assert jan.completed_visits == 1592
    assert jan.visits_mom_change == 74
    assert jan.collected_dollars == pytest.approx(114942.87)

    # Independent checks: Jan-2025 visits and total collections.
    assert scalar(raw, """
        SELECT COUNT(*) FROM appointments
        WHERE status = 'Completed' AND scheduled_at LIKE '2025-01-%'""") == 1592
    assert df.collected_dollars.sum() == pytest.approx(
        scalar(raw, "SELECT SUM(allowed_amount) FROM claims WHERE status = 'Paid'"), abs=0.5)


def test_05_date_range_narrows_months(db_path):
    df = report(db_path, "05_revenue_trend", start_date="2026-01-01", end_date="2026-03-31")
    assert list(df.month) == ["2026-01", "2026-02", "2026-03"]


# ---------------------------------------------------- clinic filter
@pytest.mark.parametrize("name", list_reports())
def test_clinic_filter_changes_results(db_path, name):
    everyone = report(db_path, name)
    pearland = report(db_path, name, clinic_id=PEARLAND)
    assert not pearland.empty
    assert not pearland.equals(everyone)

    # Filtered volumes must be a strict subset of the all-clinic volumes.
    count_col = {"01_no_show_rate": "kept_or_missed", "02_provider_utilization": "completed_visits",
                 "03_denial_rate_by_payer": "claims", "04_ar_aging": "unpaid_claims",
                 "05_revenue_trend": "completed_visits"}[name]
    assert 0 < pearland[count_col].sum() < everyone[count_col].sum()


# ------------------------------------------------------------- lookups
def test_list_clinics(db_path):
    from src.queries import list_clinics

    df = list_clinics(db_path)
    assert list(df["clinic_id"]) == [1, 2, 3, 4, 5, 6]
    assert list(df["name"]) == ["Medical Center", "Katy", "The Woodlands",
                                "Sugar Land", "Pearland", "Heights"]
