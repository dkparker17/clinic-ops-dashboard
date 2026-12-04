# Project 1 Spec: Clinic Operations Database & Reporting Dashboard

## Business scenario
**Bayou Health Partners** is a made-up network of 6 outpatient clinics around the Houston area: Medical Center, Katy, The Woodlands, Sugar Land, Pearland and Heights. Its operations director wants one dashboard to answer four questions. Where are we losing appointments? Which providers are overbooked or underused? Which insurers deny the most claims? How much money is still uncollected, and how old is it?

Why this scenario: Houston's job market is heavily healthcare (Texas Medical Center), it ties to my Memorial Hermann / Epic internship, and it shows the same production-support habits I use at FAST: clean data, validated queries and reports people trust.

**All data is dummy-data** No real patient information.

## Stack
| Layer | Choice | Why |
|---|---|---|
| Database | SQLite (standard SQL, ports easily to Postgres/SQL Server) | Zero setup, anyone can clone and run it |
| Data generation | Python + Faker, fixed random seed | Realistic, reproducible sample data |
| Reports | Plain `.sql` files, one per report | Shows SQL skill directly in the repo |
| Dashboard | Streamlit + Plotly | Python-only, free hosting on Streamlit Community Cloud for a live link |
| Tests | pytest | Checks each report against known numbers |

## Tables (6)
| Table | Key columns | Approx. rows |
|---|---|---|
| `clinics` | clinic_id, name, city, opened_date | 6 |
| `providers` | provider_id, clinic_id (FK), name, specialty, hire_date, weekly_slot_capacity | ~30 |
| `patients` | patient_id, birth_year, gender, zip_code, primary_payer_id (FK), created_date | ~5,000 |
| `payers` | payer_id, name, type (Commercial / Medicare / Medicaid / Self-pay) | ~8 |
| `appointments` | appointment_id, patient_id, provider_id, clinic_id, booked_at, scheduled_at, status (Completed / No-show / Cancelled), visit_type | ~40,000 over 24 months |
| `claims` | claim_id, appointment_id (FK, completed only), payer_id, billed_amount, allowed_amount, status (Paid / Denied / Pending), denial_reason, submitted_date, paid_date | ~30,000 |

Built-in realistic patterns, so the reports have something to find: no-shows spike on Mondays and for appointments booked 30+ days out, one clinic underperforms, one payer denies noticeably more, and there's a seasonal flu bump in winter.

## The 5 reports
1. **No-show rate**: by clinic and month, plus by booking lead time (0–7, 8–30, 31+ days).
2. **Provider utilization**: completed visits ÷ weekly slot capacity, ranked, with over- and under-used providers flagged.
3. **Claim denial rate by payer**: denial %, top denial reasons and dollars denied.
4. **Accounts receivable aging**: unpaid claim dollars in 0–30 / 31–60 / 61–90 / 90+ day buckets, by payer.
5. **Monthly revenue & volume trend**: completed visits and collected dollars per month, with month-over-month change.

The dashboard has a sidebar filter for clinic and date range, KPI tiles at the top (visits, no-show %, denial %, A/R over 90 days) and one chart per report.

## Done means
- `python -m scripts.build_db` creates the database from scratch in seconds
- every report has a `.sql` file and a passing test
- `streamlit run app.py` shows the dashboard; also deployed with a public link
- README with a schema diagram, screenshots, how to run it and "what I'd do next"

## Resume line (draft)
*Clinic Operations Analytics Dashboard*: designed a 6-table SQL database with 75K+ synthetic records and built a Streamlit dashboard of 5 operational reports (no-show rate, provider utilization, payer denial rate, A/R aging, revenue trend), with SQL query tests. Python, SQL, SQLite, Streamlit, pytest. Built using Claude Code.
