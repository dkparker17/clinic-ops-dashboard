# CLAUDE.md

Read SPEC.md before doing anything. It is the source of truth for scope, tables and reports.

## Project
Clinic Operations Database & Reporting Dashboard: a portfolio project. SQLite database, synthetic data, 5 SQL reports, Streamlit dashboard.

## Layout
```
db/schema.sql          # CREATE TABLE statements, with FKs and CHECK constraints
scripts/generate_data.py   # Faker + random.seed(42) -> inserts sample data
scripts/build_db.py        # drops/rebuilds data/clinic.db from schema + generator
reports/01_no_show_rate.sql ... 05_revenue_trend.sql
app.py                 # Streamlit dashboard
src/queries.py         # loads .sql files, runs them with parameters, returns DataFrames
tests/                 # pytest: schema, data sanity, one test per report
data/                  # generated DB lives here (gitignored)
```

## Rules
- Write SQL in plain `.sql` files, never as long strings inside Python. Use named parameters (`:clinic_id`, `:start_date`) for filters.
- Stick to standard SQL wherever possible, and comment anything SQLite-specific.
- Data generation must be deterministic (fixed seed), so the tests can assert exact numbers.
- Keep the realistic patterns listed in SPEC.md so the reports show real findings.
- Use a virtual env (`.venv`) and record dependencies in `requirements.txt`.
- After each change, run `pytest -q`. Don't call a step done while tests are failing.
- Keep it simple: no ORMs, no Docker, no auth. This is a showcase, not a product.
- Commit at the end of each working step with a clear message.
- Never add Co-Authored-By or other AI attribution lines to commit messages.

## Working with me
I'm practicing AI-assisted development. Before a big change, give a short plan. Afterwards, explain in 2–3 sentences what you did and why, so I can talk about it in an interview.
