"""Generate deterministic synthetic data for the Bayou Health Partners database.

All data is fake. `generate(seed)` returns plain Python rows (tuples) per table;
scripts/build_db.py inserts them. The same seed always produces identical rows,
so tests can assert exact numbers.

Built-in patterns (so the reports have something to find), all set by the
named "knobs" below:
  * no-shows are higher on Mondays and for appointments booked 31+ days out
  * Pearland underperforms: more no-shows, and fewer visits than it is staffed for
  * one commercial payer (Gulf Coast Health Plan) denies far more claims
  * a winter flu bump: more visits Dec-Feb, mostly extra sick visits
"""
from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta

from faker import Faker

SEED = 42

# ---------------------------------------------------------------------------
# Data window. Pinned (not computed from today) so a rebuild next month gives
# the same data and the tests' exact numbers never drift. It is "the 24 months
# ending last month" as of 2026-12-04; move it forward by hand if needed.
# ---------------------------------------------------------------------------
START_DATE = date(2024, 12, 1)
END_DATE = date(2026, 11, 30)
AS_OF_DATE = END_DATE  # snapshot date: claim statuses are as of this day

N_PATIENTS = 5_000
N_APPOINTMENTS = 40_000

# Clinic holidays: no appointments are scheduled on these days.
HOLIDAYS = {
    date(2024, 12, 25), date(2025, 1, 1), date(2025, 5, 26), date(2025, 7, 4),
    date(2025, 9, 1), date(2025, 11, 27), date(2025, 12, 25), date(2026, 1, 1),
    date(2026, 5, 25), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26),
}

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
# (payer_id, name, type). Names are fictional.
PAYERS = [
    (1, "Lone Star Commercial PPO", "Commercial"),
    (2, "Gulf Coast Health Plan", "Commercial"),
    (3, "Bayou Choice HMO", "Commercial"),
    (4, "Medicare (Traditional)", "Medicare"),
    (5, "Coastal Medicare Advantage", "Medicare"),
    (6, "Texas Medicaid Managed Care", "Medicaid"),
    (7, "Harbor Community Medicaid", "Medicaid"),
    (8, "Self-pay", "Self-pay"),
]
PAYER_TYPE = {pid: ptype for pid, _, ptype in PAYERS}

# (clinic_id, name, city, opened_date)
CLINICS = [
    (1, "Medical Center", "Houston", "2008-03-03"),
    (2, "Katy", "Katy", "2012-06-18"),
    (3, "The Woodlands", "The Woodlands", "2014-09-02"),
    (4, "Sugar Land", "Sugar Land", "2016-01-11"),
    (5, "Pearland", "Pearland", "2019-04-01"),
    (6, "Heights", "Houston", "2017-08-07"),
]

CLINIC_ZIPS = {
    1: ["77030", "77021", "77025", "77054", "77004"],
    2: ["77449", "77450", "77493", "77494"],
    3: ["77380", "77381", "77382", "77384", "77385"],
    4: ["77478", "77479", "77498"],
    5: ["77581", "77584", "77588"],
    6: ["77008", "77009", "77007", "77018"],
}

PROVIDERS_PER_CLINIC = 5
# Specialty mix per clinic; the patient pool a specialty draws from is below.
CLINIC_SPECIALTIES = ["Family Medicine", "Family Medicine", "Internal Medicine",
                      "Pediatrics", "Family Medicine"]
CREDENTIALS = ["MD", "MD", "MD", "DO", "NP", "PA"]

VISIT_TYPES = ["New Patient", "Follow-up", "Annual Physical", "Sick Visit"]

# ---------------------------------------------------------------------------
# Pattern knobs
# ---------------------------------------------------------------------------
WEAK_CLINIC_ID = 5               # Pearland
HIGH_DENIAL_PAYER_ID = 2         # Gulf Coast Health Plan

# Relative appointment demand per clinic. Pearland is *staffed* like a normal
# clinic (planned demand 1.0) but only gets 0.7 of that, so it is underused.
CLINIC_DEMAND = {1: 1.3, 2: 1.1, 3: 1.0, 4: 1.0, 5: 0.7, 6: 0.9}
CLINIC_PLANNED_DEMAND = {**CLINIC_DEMAND, 5: 1.0}

# No-show probability = base + Monday + lead-time + weak-clinic adjustments.
NO_SHOW_BASE = 0.07
NO_SHOW_MONDAY = 0.06
NO_SHOW_LEAD = {"0-7": 0.00, "8-30": 0.03, "31+": 0.10}
NO_SHOW_WEAK_CLINIC = 0.06
CANCEL_RATE = 0.09
FLOAT_RATE = 0.05                # share of visits at a clinic other than the provider's home

# Winter flu bump: monthly volume multiplier, and a higher sick-visit share.
MONTH_VOLUME = {12: 1.30, 1: 1.35, 2: 1.25, 3: 1.05, 11: 1.05, 7: 0.95}
ANNUAL_GROWTH = 0.04             # mild growth so the revenue trend is not flat
VISIT_MIX = {"normal": [0.15, 0.45, 0.20, 0.20], "winter": [0.12, 0.38, 0.15, 0.35]}

# Lead-time bucket probabilities (0-7, 8-30, 31+ days) by visit type.
LEAD_MIX = {
    "New Patient": [0.25, 0.45, 0.30],
    "Follow-up": [0.35, 0.45, 0.20],
    "Annual Physical": [0.15, 0.35, 0.50],
    "Sick Visit": [0.90, 0.10, 0.00],
}
LEAD_RANGES = {"0-7": (0, 7), "8-30": (8, 30), "31+": (31, 90)}

BILLED_RANGE = {
    "New Patient": (250, 350), "Follow-up": (120, 180),
    "Annual Physical": (200, 280), "Sick Visit": (130, 200),
}

DENIAL_RATE = {1: 0.07, 2: 0.22, 3: 0.08, 4: 0.05, 5: 0.09, 6: 0.08, 7: 0.10, 8: 0.0}
DENIAL_REASONS = ["Prior authorization required", "Coding error", "Not medically necessary",
                  "Duplicate claim", "Coverage terminated", "Missing documentation"]
DENIAL_REASON_WEIGHTS = [0.15, 0.25, 0.15, 0.15, 0.15, 0.15]
HIGH_DENIAL_REASON_WEIGHTS = [0.45, 0.15, 0.15, 0.05, 0.10, 0.10]

# Allowed amount as a share of billed, and days from submission to payment.
ALLOWED_RATIO = {"Commercial": (0.70, 0.82), "Medicare": (0.50, 0.60),
                 "Medicaid": (0.40, 0.50), "Self-pay": (0.60, 0.60)}
PAYMENT_LAG = {"Commercial": (20, 45), "Medicare": (14, 30),
               "Medicaid": (30, 60), "Self-pay": (15, 120)}
DENIAL_LAG = (10, 30)            # days until a denial comes back
STUCK_RATE = {"Commercial": 0.03, "Medicare": 0.02, "Medicaid": 0.05, "Self-pay": 0.15}

# Target utilization used to size weekly_slot_capacity (see _providers).
EXPECTED_COMPLETION = 0.78
TARGET_UTILIZATION = (0.75, 0.95)
HEAVY_PROVIDER_FACTOR = 1.5      # overbooked providers get this much extra demand
LIGHT_PROVIDER_FACTOR = 0.55     # underused providers get this much of normal demand

# Column order of each table's rows, in insert (parent-first) order.
COLUMNS = {
    "payers": ("payer_id", "name", "type"),
    "clinics": ("clinic_id", "name", "city", "opened_date"),
    "providers": ("provider_id", "clinic_id", "name", "specialty", "hire_date",
                  "weekly_slot_capacity"),
    "patients": ("patient_id", "birth_year", "gender", "zip_code", "primary_payer_id",
                 "created_date"),
    "appointments": ("appointment_id", "patient_id", "provider_id", "clinic_id", "booked_at",
                     "scheduled_at", "status", "visit_type"),
    "claims": ("claim_id", "appointment_id", "payer_id", "billed_amount", "allowed_amount",
               "status", "denial_reason", "submitted_date", "paid_date"),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _months():
    """(year, month) for each month in the window."""
    y, m = START_DATE.year, START_DATE.month
    while date(y, m, 1) <= END_DATE:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _business_days(y, m):
    d = date(y, m, 1)
    days = []
    while d.month == m:
        if d.weekday() < 5 and d not in HOLIDAYS and START_DATE <= d <= END_DATE:
            days.append(d)
        d += timedelta(days=1)
    return days


def _split(total, weights):
    """Split an integer total by weights so the parts sum exactly to total."""
    s = sum(weights)
    raw = [total * w / s for w in weights]
    parts = [int(r) for r in raw]
    remainders = sorted(range(len(raw)), key=lambda i: raw[i] - parts[i], reverse=True)
    for i in remainders[: total - sum(parts)]:
        parts[i] += 1
    return parts


def _random_date(rng, lo, hi):
    return lo + timedelta(days=rng.randint(0, (hi - lo).days))


def _ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# Table generators
# ---------------------------------------------------------------------------
def _providers(rng, fake, n_weeks):
    """Providers, plus each one's actual demand weight (used to assign visits).

    weekly_slot_capacity is scaled to this synthetic volume: the clinic sized
    each provider's schedule from *planned* demand at a 75-95% target
    utilization. Actual demand then differs for a few providers (heavy/light)
    and for the weak clinic, which is what the utilization report surfaces.
    """
    rows, demand, planned = [], {}, {}
    pid = 0
    for clinic_id, _, _, opened in CLINICS:
        heavy, light = rng.sample(range(PROVIDERS_PER_CLINIC), 2)
        for i, specialty in enumerate(CLINIC_SPECIALTIES):
            pid += 1
            noise = rng.uniform(0.8, 1.2)
            planned[pid] = CLINIC_PLANNED_DEMAND[clinic_id] * noise
            factor = 1.0
            # Heavy/light providers only in some clinics, so flags stay rare.
            if clinic_id in (1, 2, 4) and i == heavy:
                factor = HEAVY_PROVIDER_FACTOR
            elif clinic_id in (3, 5, 6) and i == light:
                factor = LIGHT_PROVIDER_FACTOR
            demand[pid] = CLINIC_DEMAND[clinic_id] * noise * factor
            name = f"{fake.first_name()} {fake.last_name()}, {rng.choice(CREDENTIALS)}"
            hire = _random_date(rng, max(date.fromisoformat(opened), date(2010, 1, 1)),
                                date(2024, 6, 28))
            rows.append([pid, clinic_id, name, specialty, hire.isoformat(), None])

    total_demand = sum(demand.values())
    for row in rows:
        pid = row[0]
        weekly_completed = (N_APPOINTMENTS * planned[pid] / total_demand
                            * EXPECTED_COMPLETION / n_weeks)
        row[5] = max(5, round(weekly_completed / rng.uniform(*TARGET_UTILIZATION)))
    return [tuple(r) for r in rows], demand


def _patients(rng):
    """Patient attributes (created_date filled in later) and per-clinic pools."""
    patients = []
    pools = {c[0]: {"kids": [], "adults": [], "all": []} for c in CLINICS}
    clinic_ids = [c[0] for c in CLINICS]
    clinic_w = [CLINIC_DEMAND[c] for c in clinic_ids]
    for pid in range(1, N_PATIENTS + 1):
        home = rng.choices(clinic_ids, clinic_w)[0]
        group = rng.choices(["kid", "adult", "senior"], [0.22, 0.58, 0.20])[0]
        if group == "kid":
            birth_year = rng.randint(2009, 2023)
            payer = rng.choices([6, 7, 1, 2, 3, 8], [0.28, 0.22, 0.18, 0.12, 0.15, 0.05])[0]
        elif group == "adult":
            birth_year = rng.randint(1962, 2008)
            payer = rng.choices([1, 2, 3, 6, 7, 4, 8], [0.28, 0.18, 0.22, 0.06, 0.06, 0.03, 0.17])[0]
        else:
            birth_year = rng.randint(1936, 1961)
            payer = rng.choices([4, 5, 1, 3, 8], [0.45, 0.40, 0.05, 0.05, 0.05])[0]
        gender = rng.choices(["Female", "Male", "Other"], [0.52, 0.47, 0.01])[0]
        zip_code = rng.choice(CLINIC_ZIPS[home])
        patients.append([pid, birth_year, gender, zip_code, payer, None])
        # Visit frequency varies a lot between patients (a few frequent flyers).
        weight = rng.lognormvariate(0, 0.8)
        pools[home]["kids" if group == "kid" else "adults"].append((pid, weight))
        pools[home]["all"].append((pid, weight))

    # Precompute cumulative weights for fast weighted sampling.
    for clinic_pools in pools.values():
        for key, members in clinic_pools.items():
            ids = [p for p, _ in members]
            cum, running = [], 0.0
            for _, w in members:
                running += w
                cum.append(running)
            clinic_pools[key] = (ids, cum)
    return patients, pools


def _appointments(rng, providers, demand, pools):
    provider_ids = [p[0] for p in providers]
    provider_w = [demand[p] for p in provider_ids]
    provider_clinic = {p[0]: p[1] for p in providers}
    provider_pool = {p[0]: {"Pediatrics": "kids", "Internal Medicine": "adults"}.get(p[3], "all")
                     for p in providers}
    clinic_ids = [c[0] for c in CLINICS]
    slots = [time(8 + i // 2, 30 * (i % 2)) for i in range(18)]  # 08:00 .. 16:30

    months = list(_months())
    month_w = [MONTH_VOLUME.get(m, 1.0) * (1 + ANNUAL_GROWTH * i / 12)
               for i, (_, m) in enumerate(months)]
    counts = _split(N_APPOINTMENTS, month_w)

    rows = []
    aid = 0
    for (y, m), n in zip(months, counts):
        days = _business_days(y, m)
        mix = VISIT_MIX["winter" if m in (12, 1, 2) else "normal"]
        for _ in range(n):
            aid += 1
            provider = rng.choices(provider_ids, provider_w)[0]
            home = provider_clinic[provider]
            clinic = home
            if rng.random() < FLOAT_RATE:
                clinic = rng.choice([c for c in clinic_ids if c != home])
            ids, cum = pools[home][provider_pool[provider]]
            patient = rng.choices(ids, cum_weights=cum)[0]

            visit_type = rng.choices(VISIT_TYPES, mix)[0]
            day = rng.choice(days)
            scheduled = datetime.combine(day, rng.choice(slots))
            bucket = rng.choices(["0-7", "8-30", "31+"], LEAD_MIX[visit_type])[0]
            lead = rng.randint(*LEAD_RANGES[bucket])
            if lead == 0:
                booked = scheduled - timedelta(minutes=rng.randint(15, 120))
            else:
                booked = datetime.combine(day - timedelta(days=lead),
                                          time(rng.randint(7, 18), rng.choice([0, 15, 30, 45])))

            p_no_show = NO_SHOW_BASE + NO_SHOW_LEAD[bucket]
            if day.weekday() == 0:
                p_no_show += NO_SHOW_MONDAY
            if clinic == WEAK_CLINIC_ID:
                p_no_show += NO_SHOW_WEAK_CLINIC
            r = rng.random()
            if r < CANCEL_RATE:
                status = "Cancelled"
            elif r < CANCEL_RATE + p_no_show:
                status = "No-show"
            else:
                status = "Completed"
            rows.append((aid, patient, provider, clinic, _ts(booked), _ts(scheduled),
                         status, visit_type))
    return rows


def _claims(rng, appointments, patient_payer):
    rows = []
    cid = 0
    for aid, patient, _, _, _, scheduled, status, visit_type in appointments:
        if status != "Completed":
            continue  # claims exist only for completed visits
        cid += 1
        payer = patient_payer[patient]
        ptype = PAYER_TYPE[payer]
        billed = round(rng.uniform(*BILLED_RANGE[visit_type]), 2)
        visit_day = date.fromisoformat(scheduled[:10])
        submitted = min(visit_day + timedelta(days=rng.randint(1, 4)), AS_OF_DATE)

        allowed = reason = paid = None
        if rng.random() < DENIAL_RATE[payer]:
            # Denied, but only once the payer has responded by the snapshot date.
            if submitted + timedelta(days=rng.randint(*DENIAL_LAG)) <= AS_OF_DATE:
                claim_status = "Denied"
                weights = (HIGH_DENIAL_REASON_WEIGHTS if payer == HIGH_DENIAL_PAYER_ID
                           else DENIAL_REASON_WEIGHTS)
                reason = rng.choices(DENIAL_REASONS, weights)[0]
            else:
                claim_status = "Pending"
        elif rng.random() < STUCK_RATE[ptype]:
            claim_status = "Pending"  # stuck in follow-up: ages into the 90+ bucket
        else:
            paid_day = submitted + timedelta(days=rng.randint(*PAYMENT_LAG[ptype]))
            if paid_day <= AS_OF_DATE:
                claim_status = "Paid"
                paid = paid_day.isoformat()
                allowed = round(billed * rng.uniform(*ALLOWED_RATIO[ptype]), 2)
            else:
                claim_status = "Pending"  # not paid yet as of the snapshot
        rows.append((cid, aid, payer, billed, allowed, claim_status, reason,
                     submitted.isoformat(), paid))
    return rows


def generate(seed: int = SEED) -> dict[str, list[tuple]]:
    """Return {table: rows}, rows matching COLUMNS[table]. Deterministic per seed."""
    rng = random.Random(seed)
    fake = Faker("en_US")
    fake.seed_instance(seed)

    n_weeks = ((END_DATE - START_DATE).days + 1) / 7
    providers, demand = _providers(rng, fake, n_weeks)
    patients, pools = _patients(rng)
    appointments = _appointments(rng, providers, demand, pools)

    # created_date: shortly before the patient's first booking (or, for the
    # few patients with no visits, a random date in the window).
    first_booking = {}
    for _, patient, _, _, booked, *_ in appointments:
        d = date.fromisoformat(booked[:10])
        if patient not in first_booking or d < first_booking[patient]:
            first_booking[patient] = d
    for p in patients:
        if p[0] in first_booking:
            p[5] = (first_booking[p[0]] - timedelta(days=rng.randint(0, 720))).isoformat()
        else:
            p[5] = _random_date(rng, START_DATE, END_DATE).isoformat()

    patient_payer = {p[0]: p[4] for p in patients}
    claims = _claims(rng, appointments, patient_payer)

    return {
        "payers": list(PAYERS),
        "clinics": list(CLINICS),
        "providers": providers,
        "patients": [tuple(p) for p in patients],
        "appointments": appointments,
        "claims": claims,
    }
