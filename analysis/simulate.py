"""Simulated product data for "Lingo" - a freemium language-learning app.

Tables written to data/ (CSV) and loaded into data/lingo.duckdb:

    users                 one row per signup
    onboarding_events     onboarding_complete / first_lesson timestamps
    daily_activity        user x day rows for days with >= 1 lesson
    subscriptions         paid subscriptions (monthly or annual), with end date if cancelled
    payments              every successful charge
    experiment_assignment users in the "streak_reminders" A/B test
    settings_changes      notification opt-outs (guardrail for the experiment)

What's baked in (the analysis should find these, not be told them):
* channel quality differs a lot (referral >> paid_social)
* the onboarding redesign shipped 2026-08-03 lifts week-1 retention for later cohorts
* streak_reminders test (2026-09-14 -> 2026-10-11): more lessons and a bit more conversion overall,
  but Android users got duplicated notifications -> no lift + higher opt-outs
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

START, END = date(2026, 5, 4), date(2026, 10, 25)          # Mondays/Sundays -> clean weekly cohorts
ONBOARDING_V2 = date(2026, 8, 3)
EXP_START, EXP_END = date(2026, 9, 14), date(2026, 10, 11)  # 4 full weeks
MONTHLY_PRICE, ANNUAL_PRICE = 12.99, 99.99

CHANNELS = {  # share, onboarding completion, engagement multiplier
    "organic":     (0.34, 0.66, 1.00),
    "paid_social": (0.30, 0.48, 0.70),
    "referral":    (0.12, 0.78, 1.35),
    "search_ads":  (0.16, 0.60, 0.95),
    "influencer":  (0.08, 0.52, 0.80),
}
DEVICES = {"ios": 0.42, "android": 0.46, "web": 0.12}
COUNTRIES = {"IN": 0.28, "US": 0.22, "BR": 0.12, "DE": 0.08, "GB": 0.08, "MX": 0.08, "ID": 0.07, "FR": 0.07}


def _choice(rng, d: dict, n: int):
    keys = list(d)
    p = np.array([v[0] if isinstance(v, tuple) else v for v in d.values()], dtype=float)
    return rng.choice(keys, size=n, p=p / p.sum())


def simulate(seed: int = 7, signups_per_day: int = 190) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    days = pd.date_range(START, END, freq="D").date
    n_days = len(days)

    # ---- users -------------------------------------------------------------------------------
    per_day = rng.poisson(signups_per_day * np.where([d.weekday() >= 5 for d in days], 1.3, 1.0))
    signup_idx = np.repeat(np.arange(n_days), per_day)
    n = len(signup_idx)
    users = pd.DataFrame({
        "user_id": np.arange(1, n + 1),
        "signup_date": [days[i] for i in signup_idx],
        "channel": _choice(rng, CHANNELS, n),
        "device": _choice(rng, DEVICES, n),
        "country": _choice(rng, COUNTRIES, n),
    })
    users["signup_ts"] = pd.to_datetime(users.signup_date) + pd.to_timedelta(rng.integers(0, 86400, n), unit="s")
    ch_onb = users.channel.map({k: v[1] for k, v in CHANNELS.items()}).to_numpy()
    ch_eng = users.channel.map({k: v[2] for k, v in CHANNELS.items()}).to_numpy()
    v2 = (users.signup_date >= ONBOARDING_V2).to_numpy()

    # ---- onboarding ---------------------------------------------------------------------------
    onb_p = np.clip(ch_onb + 0.07 * v2 - 0.04 * (users.device == "web").to_numpy(), 0, 0.95)
    onboarded = rng.random(n) < onb_p
    first_lesson = onboarded & (rng.random(n) < 0.86)
    onb_delay = pd.to_timedelta(rng.exponential(600, n).astype(int) + 60, unit="s")
    fl_delay = pd.to_timedelta(rng.exponential(3 * 3600, n).astype(int) + 120, unit="s")
    onboarding = pd.concat([
        pd.DataFrame({"user_id": users.user_id[onboarded], "event": "onboarding_complete",
                      "event_ts": (users.signup_ts + onb_delay)[onboarded]}),
        pd.DataFrame({"user_id": users.user_id[first_lesson], "event": "first_lesson",
                      "event_ts": (users.signup_ts + onb_delay + fl_delay)[first_lesson]}),
    ], ignore_index=True)

    # ---- daily activity -----------------------------------------------------------------------
    # each user: base engagement; activity decays with age; churned users stop for good
    engagement = rng.gamma(2.0, 0.5, n) * ch_eng * np.where(first_lesson, 1.0, 0.15)
    churn_hazard = np.clip(0.011 / np.maximum(engagement, 0.1), 0.002, 0.25) * np.where(v2, 0.82, 1.0)
    alive = np.zeros(n, bool)
    churned = np.zeros(n, bool)

    # experiment: users active in the 28 days before the start, 50/50 by hash
    exp_variant = np.full(n, "", dtype=object)
    last_active = np.full(n, -999)
    opt_out = np.zeros(n, bool)

    paid = np.zeros(n, bool)
    sub_rows, act_rows, settings_rows = [], [], []
    exp_day0 = days.tolist().index(EXP_START)
    exp_day_end = days.tolist().index(EXP_END)
    android = (users.device == "android").to_numpy()

    for t, d in enumerate(days):
        alive |= signup_idx == t
        if t == exp_day0:
            eligible = alive & ~churned & (last_active >= t - 28)
            # deterministic bucketing on user id, the way a feature-flag service would do it
            h = (users.user_id.to_numpy() * 2654435761) % 2**32
            exp_variant[eligible] = np.where(h[eligible] % 2 == 0, "control", "treatment")
        in_exp = (exp_variant == "treatment") & (exp_day0 <= t <= exp_day_end + 14)  # effect lingers a bit
        age = t - signup_idx
        active_now = alive & ~churned & (age >= 0)

        p_active = np.clip(0.55 * engagement * np.exp(-age / 120) + 0.04, 0, 0.92)
        weekday = d.weekday()
        p_active *= 1.12 if weekday in (5, 6) else 1.0
        lift = np.where(in_exp & ~android & ~opt_out, 1.09, 1.0)
        # novelty: first week of the test the reminders work even better
        if exp_day0 <= t < exp_day0 + 7:
            lift = np.where(in_exp & ~android & ~opt_out, 1.16, lift)
        p_active = np.clip(p_active * lift, 0, 0.95)
        p_active[age == 0] = np.where(first_lesson[age == 0], 1.0, 0.0)

        act = active_now & (rng.random(n) < p_active)
        idx = np.flatnonzero(act)
        lessons = 1 + rng.poisson(0.9 * np.minimum(engagement[idx], 3) * np.where(paid[idx], 1.4, 1.0))
        minutes = np.round(lessons * rng.gamma(5, 1.4, len(idx)), 1)
        act_rows.append(pd.DataFrame({"user_id": idx + 1, "activity_date": d, "lessons": lessons,
                                      "minutes": minutes}))
        last_active[idx] = t

        # free -> paid conversion: only engaged, active users convert
        conv_p = 0.0042 * np.minimum(engagement[idx], 2.5) * (1 + 0.25 * (lessons >= 3))
        conv_p = np.where(in_exp[idx] & ~android[idx], conv_p * 1.10, conv_p)
        conv = (~paid[idx]) & (rng.random(len(idx)) < conv_p)
        for u in idx[conv]:
            annual = rng.random() < 0.27
            sub_rows.append({"user_id": u + 1, "plan": "annual" if annual else "monthly", "start_date": d,
                             "price": ANNUAL_PRICE if annual else MONTHLY_PRICE})
        paid[idx[conv]] = True

        # guardrail: notification opt-outs
        oo_p = np.full(n, 0.0007)
        oo_p[in_exp & ~android] = 0.0009
        oo_p[in_exp & android] = 0.0045
        new_oo = active_now & ~opt_out & (exp_variant != "") & (rng.random(n) < oo_p) & (t >= exp_day0)
        for u in np.flatnonzero(new_oo):
            settings_rows.append({"user_id": u + 1, "changed_at": d, "setting": "push_notifications",
                                  "new_value": "off"})
        opt_out |= new_oo

        churned |= active_now & (rng.random(n) < churn_hazard)

    activity = pd.concat(act_rows, ignore_index=True)

    # ---- subscriptions + payments -------------------------------------------------------------
    subs = pd.DataFrame(sub_rows)
    subs.insert(0, "subscription_id", np.arange(1, len(subs) + 1))
    pay_rows, end_dates = [], []
    for s in subs.itertuples():
        months = 12 if s.plan == "annual" else 1
        cur = s.start_date
        monthly_cancel = 0.11 if s.plan == "monthly" else 0.0
        ended = None
        while cur <= END:
            pay_rows.append({"user_id": s.user_id, "subscription_id": s.subscription_id, "paid_at": cur,
                             "amount": s.price})
            nxt = (pd.Timestamp(cur) + pd.DateOffset(months=months)).date()
            if rng.random() < monthly_cancel:
                ended = nxt
                break
            cur = nxt
        end_dates.append(ended if ended and ended <= END else None)
    subs["end_date"] = end_dates
    payments = pd.DataFrame(pay_rows)
    payments.insert(0, "payment_id", np.arange(1, len(payments) + 1))
    # ~1.5% failed charges, kept in the table with status so revenue queries must filter
    payments["status"] = np.where(rng.random(len(payments)) < 0.015, "failed", "succeeded")

    assignment = pd.DataFrame({"user_id": users.user_id[exp_variant != ""],
                               "experiment": "streak_reminders",
                               "variant": exp_variant[exp_variant != ""],
                               "assigned_at": EXP_START})

    return {
        "users": users.drop(columns=["signup_ts"]).assign(signup_ts=users.signup_ts),
        "onboarding_events": onboarding.sort_values("event_ts").reset_index(drop=True),
        "daily_activity": activity,
        "subscriptions": subs,
        "payments": payments,
        "experiment_assignment": assignment,
        "settings_changes": pd.DataFrame(settings_rows, columns=["user_id", "changed_at", "setting", "new_value"]),
    }


def write(out: Path = DATA) -> Path:
    import duckdb

    out.mkdir(parents=True, exist_ok=True)
    tables = simulate()
    db = out / "lingo.duckdb"
    db.unlink(missing_ok=True)
    con = duckdb.connect(str(db))
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)
        con.register("tmp_df", df)
        con.execute(f"create table {name} as select * from tmp_df")
        con.unregister("tmp_df")
    con.close()
    return db


if __name__ == "__main__":
    db = write()
    import duckdb
    con = duckdb.connect(str(db), read_only=True)
    for t in ["users", "onboarding_events", "daily_activity", "subscriptions", "payments",
              "experiment_assignment", "settings_changes"]:
        print(f"{t:<22} {con.execute(f'select count(*) from {t}').fetchone()[0]:>10,}")
