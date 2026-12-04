# Vibe-coding playbook: Project 1 in 5 sessions

How to use this: open a terminal in the project folder, run `claude`, then paste one session's prompt. Use **plan mode** (Shift+Tab until it says plan mode) for the first prompt of each session, read the plan, push back if something looks off, then let it build. Run `/clear` between sessions so each one starts fresh. CLAUDE.md and SPEC.md give it the context.

Your job is to steer and check, not type code. After each session, do the **You check** step yourself. That's the part you'll talk about in interviews.

---

## Session 0: setup (about 15 min)
1. Make a folder `clinic-ops-dashboard`, put SPEC.md, CLAUDE.md and this file in it.
2. `git init`, then create an empty **public** GitHub repo with the same name (no README, since we'll write one).
3. Run `claude` in the folder.

> Set up this project per CLAUDE.md: create the folder layout, a .venv, requirements.txt (streamlit, plotly, pandas, faker, pytest), a .gitignore (ignore .venv, data/*.db, __pycache__), and a README stub with a one-paragraph description from SPEC.md. Connect the remote [paste your GitHub repo URL], commit and push.

**You check:** the repo shows up on GitHub with the README.

---

## Session 1: schema (about 30 min)
> Read SPEC.md. Plan the schema in db/schema.sql for all 6 tables: primary keys, foreign keys, CHECK constraints for status/type values, and indexes the 5 reports will need. Explain each index. Then write it, plus a test that builds an empty DB from the schema and checks that every table and FK exists.

**You check:** open schema.sql and read every line. Ask "why" about anything you couldn't explain to an interviewer (for example: *"Why is payer_id on both patients and claims?"*).

---

## Session 2: realistic data (about 45 min)
> Write scripts/generate_data.py and scripts/build_db.py per SPEC.md: 24 months of data ending last month, seed 42. Build in the patterns from the spec (Monday and long-lead-time no-shows, one weak clinic, one high-denial payer, winter flu bump). Add pytest sanity checks: row counts in range, no orphan FKs, claims only for completed appointments, paid_date >= submitted_date. Run build_db and the tests.

**You check:** open the DB (`sqlite3 data/clinic.db` or the VS Code SQLite extension) and run 3 queries by hand, such as `SELECT status, COUNT(*) FROM appointments GROUP BY status;`. Do the numbers look like a real clinic?

---

## Session 3: the 5 reports (about 60 min)
> Write the 5 report queries from SPEC.md as reports/01–05 .sql files with :clinic_id (nullable = all) and :start_date/:end_date parameters. Add src/queries.py to load and run them into pandas. For each report write a pytest test that checks the output's shape and at least one exact known value. Then print a short findings summary: what does each report show in our data?

**You check:** pick one report and recompute one number by hand in SQL. If it doesn't match, have Claude debug it. That's your best interview story.

---

## Session 4: dashboard (about 60 min)
> Build app.py in Streamlit per SPEC.md: a sidebar filter for clinic and date range; KPI tiles (visits, no-show %, denial %, A/R over 90 days); one section per report with a Plotly chart and an expandable data table; clean, professional styling. If data/clinic.db is missing, build it on startup. Run it and fix any errors.

Then iterate in plain English, for example:
> The utilization chart is hard to read. Make it a horizontal bar sorted descending with a dashed line at 100%.

**You check:** click every filter combination you can think of. Anything broken or ugly gets one sentence back to Claude.

---

## Session 5: ship it (about 45 min)
> Write a strong README: what the project is, the business questions, a mermaid ER diagram of the schema, the 5 reports with one-line findings, how to run it locally, the tech stack, "How I built it" (AI-assisted with Claude Code: I wrote the spec, steered the design and verified the results), and "What I'd do next". Leave image placeholders in docs/screenshots/.

Then:
1. Take 3–4 dashboard screenshots and save them to `docs/screenshots/`.
2. Deploy for free at share.streamlit.io (sign in with GitHub, pick the repo, main file `app.py`) and add the live link to the README.
3. Commit and push.

**You check:** clone the repo into a new folder and follow your own README. Does it run?
