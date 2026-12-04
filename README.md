# Clinic Operations Database & Reporting Dashboard

**A 6-table SQL database, 5 tested SQL reports and a Streamlit dashboard that answer an operations director's questions for a fictional network of 6 Houston clinics.**

`Python` · `SQL` · `SQLite` · `Streamlit` · `Plotly` · `pytest` · built with Claude Code

🔗 **Live demo:** _coming soon_ <!-- TODO: add the Streamlit Community Cloud URL -->

![Dashboard overview](docs/screenshots/overview.png)

---

## The business problem

**Bayou Health Partners** is a made-up network of 6 outpatient clinics around Houston (Medical Center, Katy, The Woodlands, Sugar Land, Pearland and Heights). Its operations director wants one dashboard that answers four questions:

- **Where are we losing appointments?** (no-shows)
- **Which providers are overbooked or underused?**
- **Which insurers deny the most claims, and why?**
- **How much money is still uncollected, and how old is it?**

> All data is synthetic, generated with Faker and a fixed seed. There is no real patient information.

## The 5 reports and what they found

Numbers below cover the full 24 months (Dec 2024 – Nov 2026) across all clinics. Each one is pinned in a test.

| # | Report | Finding from the data |
|---|---|---|
| 1 | [No-show rate](reports/01_no_show_rate.sql): by clinic & month, and by booking lead time | Visits booked **31+ days out are missed 21.3%** of the time, vs **9.7%** for those booked within a week. **Pearland runs 19.8%** while the other clinics run 12–13%, and **Mondays hit 18.2%** vs about 12% on other weekdays. |
| 2 | [Provider utilization](reports/02_provider_utilization.sql): completed visits ÷ slot capacity, ranked and flagged | **4 providers are overbooked** (the top one is at **131%**) and **6 are underused**. **5 of the 6 underused providers work at Pearland**, which averages 52% utilization. |
| 3 | [Claim denial rate by payer](reports/03_denial_rate_by_payer.sql): denial %, top reason, $ denied | **Gulf Coast Health Plan denies 20.2%** of claims, about 2.4× the 8.5% network rate. That is **$155K denied**, most often for *"Prior authorization required"*. |
| 4 | [A/R aging](reports/04_ar_aging.sql): unpaid $ in 0–30 / 31–60 / 61–90 / 90+ day buckets, by payer | **$560K is uncollected, and $228K (41%) of it is over 90 days old.** Self-pay is the largest balance at $153K, and 60% of that is 90+ days old. |
| 5 | [Revenue & volume trend](reports/05_revenue_trend.sql): monthly visits and collections, month-over-month change | **There is a clear winter flu bump.** Completed visits peak at **1,684 in Jan 2026**, vs **1,189 in Jul 2026** (+42%). |

## Screenshots

| | |
|---|---|
| ![No-show rate](docs/screenshots/no-shows.png) | ![Denials and A/R aging](docs/screenshots/denials-ar.png) |
| **No-shows** by clinic and month (Pearland stands out) and by booking lead time | **Denial rate by payer** and **A/R aging** buckets |

![Filtered to one clinic](docs/screenshots/filtered.png)
*The sidebar filters by clinic and date range. Here it is set to Heights, and the KPI tiles and every chart update together.*

## Data model

```mermaid
erDiagram
    CLINICS ||--o{ PROVIDERS : "employs"
    CLINICS ||--o{ APPOINTMENTS : "hosts"
    PROVIDERS ||--o{ APPOINTMENTS : "sees"
    PATIENTS ||--o{ APPOINTMENTS : "books"
    PAYERS ||--o{ PATIENTS : "primary insurer of"
    PAYERS ||--o{ CLAIMS : "is billed"
    APPOINTMENTS ||--o| CLAIMS : "generates"

    CLINICS {
        int clinic_id PK
        text name
        text city
        text opened_date
    }
    PROVIDERS {
        int provider_id PK
        int clinic_id FK
        text name
        text specialty
        text hire_date
        int weekly_slot_capacity
    }
    PATIENTS {
        int patient_id PK
        int birth_year
        text gender
        text zip_code
        int primary_payer_id FK
        text created_date
    }
    PAYERS {
        int payer_id PK
        text name
        text type "Commercial | Medicare | Medicaid | Self-pay"
    }
    APPOINTMENTS {
        int appointment_id PK
        int patient_id FK
        int provider_id FK
        int clinic_id FK
        text booked_at
        text scheduled_at
        text status "Completed | No-show | Cancelled"
        text visit_type
    }
    CLAIMS {
        int claim_id PK
        int appointment_id FK "UNIQUE"
        int payer_id FK
        numeric billed_amount
        numeric allowed_amount
        text status "Paid | Denied | Pending"
        text denial_reason
        text submitted_date
        text paid_date
    }
```

| Table | Rows |
|---|---:|
| clinics | 6 |
| providers | 30 |
| payers | 8 |
| patients | 5,000 |
| appointments | 40,000 |
| claims | 31,501 |

- **Integrity lives in the schema.** Foreign keys are on, CHECK constraints limit statuses and types to fixed lists, and cross-column rules are enforced too (a denial reason exists only on Denied claims, a paid date only on Paid ones, and `booked_at <= scheduled_at`).
- **The indexes follow the reports.** Each index matches an access path one of the reports uses, for example a covering `(clinic_id, scheduled_at, status)` index for no-show and volume counts. See [`db/schema.sql`](db/schema.sql) for the reasoning behind each one.

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Database | SQLite, standard SQL | Zero setup. SQLite-specific bits are commented so it ports to Postgres or SQL Server. |
| Data | Python + Faker, `seed 42` | Realistic and fully reproducible, so tests can assert exact numbers |
| Reports | Plain `.sql` files with named params (`:clinic_id`, `:start_date`, `:end_date`) | The SQL is readable on its own in the repo, with no ORM |
| Dashboard | Streamlit + Plotly | Python-only and free to host |
| Tests | pytest | Covers the schema, data sanity, one test per report, and an app smoke test |

## Run it locally

Requires Python 3.11+.

**Windows (PowerShell)**
```powershell
git clone <repo-url>; cd clinic-ops-dashboard
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m scripts.build_db      # builds data/clinic.db in a few seconds
pytest -q                       # all tests should pass
streamlit run app.py            # opens http://localhost:8501
```

**Mac / Linux**
```bash
git clone <repo-url> && cd clinic-ops-dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.build_db
pytest -q
streamlit run app.py
```

> If you skip `build_db`, the app builds the database itself on first launch.

## Project structure

```
db/schema.sql                 # 6 tables: PKs, FKs, CHECK constraints, report indexes
scripts/generate_data.py      # Faker + fixed seed, with the realistic patterns built in
scripts/build_db.py           # drops and rebuilds data/clinic.db
reports/01_no_show_rate.sql   # one plain-SQL file per report...
reports/...                   # ...through 05_revenue_trend.sql
reports/lookups/clinics.sql   # sidebar clinic list
src/queries.py                # loads .sql files, binds parameters, returns DataFrames
app.py                        # Streamlit dashboard: KPI tiles + one section per report
tests/                        # test_schema, test_data, test_reports, test_app
docs/screenshots/             # images used in this README
data/                         # generated DB (gitignored)
```

## How I built it

I built this project with AI assistance, using **Claude Code** as a pair programmer. My role was to direct the work and verify it:

- **I wrote the spec.** [`SPEC.md`](SPEC.md) defines the scenario, tables, reports and "done" criteria. [`CLAUDE.md`](CLAUDE.md) sets the rules: SQL lives in `.sql` files, data generation is deterministic, tests run after every step and there is one commit per step.
- **I steered the design decisions** in plan mode before any code was written. Examples: plain SQL instead of an ORM; a seeded generator with built-in patterns (Monday no-shows, an underperforming clinic, a high-denial payer, a winter flu bump) so the reports find something real; A/R aging measured *as of* the selected end date; two side-by-side charts instead of a misleading dual-axis chart.
- **I reviewed and checked the results by hand.** I queried the database directly to confirm the patterns showed up, and checked report numbers against independent queries. The tests do the same: each pinned number is recomputed from the raw tables with a simpler query, so a buggy report can't pin its own wrong answer.

The session-by-session prompts are in [`PROMPTS.md`](PROMPTS.md).

## What I'd do next

- **Deploy** to Streamlit Community Cloud and add the live link above.
- **Port to Postgres** to show the schema works on a server database (identity columns, real `DATE` types).
- **Add a no-show risk score** using lead time + weekday + clinic, so front-desk staff can double-confirm high-risk bookings.
- **Add drill-downs**: click a payer to see its denied claims, or a provider to see their weekly load.
- **Run pytest in CI** with GitHub Actions on every push.
- **Polish the dark theme**: the charts use a light background, which makes some chart titles hard to read in Streamlit's dark mode.
