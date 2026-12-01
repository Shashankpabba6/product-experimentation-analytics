"""Readout for the streak_reminders experiment."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import stats as st

ALPHA = 0.05
# pre-registered non-inferiority margin for the guardrail: opt-outs may rise by at most 2pp
GUARDRAIL_MARGIN = 0.02


def readout(users: pd.DataFrame) -> dict:
    c = users[users.variant == "control"]
    t = users[users.variant == "treatment"]
    out: dict = {"srm": st.srm_check(len(c), len(t))}

    # --- primary: lessons per user over 28 days, CUPED-adjusted with the pre-period -------------
    raw = st.welch("lessons_per_user", c.lessons, t.lessons)
    y_adj, theta, reduction = st.cuped_adjust(users.lessons.to_numpy(), users.pre_lessons.to_numpy())
    users = users.assign(lessons_cuped=y_adj)
    cup = st.welch("lessons_per_user", users.loc[users.variant == "control", "lessons_cuped"],
                   users.loc[users.variant == "treatment", "lessons_cuped"], method="welch t-test + CUPED")
    boot = st.bootstrap_diff(c.lessons.to_numpy(), t.lessons.to_numpy())
    out["primary"] = {"raw": raw.as_dict(), "cuped": cup.as_dict(), "theta": theta,
                      "variance_reduction": reduction, "bootstrap_ci_raw": boot}

    # --- secondary ----------------------------------------------------------------------------
    sec = [st.welch("active_days", c.active_days, t.active_days)]
    free_c, free_t = c[~c.was_paid_at_start], t[~t.was_paid_at_start]
    sec.append(st.two_proportions("free_to_paid_conversion", int(free_c.converted.sum()), len(free_c),
                                  int(free_t.converted.sum()), len(free_t)))
    sec.append(st.welch("active_days_2w_after_test", c.active_days_post, t.active_days_post))
    out["secondary"] = [e.as_dict() for e in sec]

    # --- guardrail: notification opt-outs (one-sided concern: must not go up much) -------------
    g = st.two_proportions("push_opt_out_rate", int(c.opted_out.sum()), len(c), int(t.opted_out.sum()), len(t))
    out["guardrail"] = g.as_dict()

    # --- heterogeneity by device, Holm-corrected ---------------------------------------------
    seg_rows = []
    for dev, g_users in users.groupby("device"):
        gc, gt = g_users[g_users.variant == "control"], g_users[g_users.variant == "treatment"]
        e = st.welch("lessons_cuped", gc.lessons_cuped, gt.lessons_cuped)
        o = st.two_proportions("opt_out", int(gc.opted_out.sum()), len(gc), int(gt.opted_out.sum()), len(gt))
        seg_rows.append({"device": dev, "n": len(g_users), "lessons_lift": e.rel_lift, "lessons_p": e.p_value,
                         "lessons_ci": [e.ci_low, e.ci_high], "opt_out_control": o.control_mean,
                         "opt_out_treatment": o.treatment_mean, "opt_out_p": o.p_value})
    adj = st.holm([r["lessons_p"] for r in seg_rows] + [r["opt_out_p"] for r in seg_rows])
    k = len(seg_rows)
    for i, r in enumerate(seg_rows):
        r["lessons_p_holm"], r["opt_out_p_holm"] = adj[i], adj[i + k]
    out["by_device"] = seg_rows

    # --- what the test could detect -------------------------------------------------------------
    n_arm = int(min(len(c), len(t)))
    out["power"] = {
        "n_per_arm": n_arm,
        "mde_lessons_raw": st.mde_mean(users.lessons.std(), n_arm),
        "mde_lessons_cuped": st.mde_mean(users.lessons_cuped.std(), n_arm),
        "n_needed_conv_10pct_lift": st.sample_size_proportion(float(free_c.converted.mean()), 0.10),
    }

    # --- what if we ship everywhere except android? ---------------------------------------------
    na = users[users.device != "android"]
    e = st.welch("lessons_cuped_non_android", na.loc[na.variant == "control", "lessons_cuped"],
                 na.loc[na.variant == "treatment", "lessons_cuped"])
    out["non_android"] = e.as_dict()
    out["decision"] = _decide(out)
    return out


def _decide(r: dict) -> str:
    if r["srm"]["srm_detected"]:
        return "INVALID - sample ratio mismatch, investigate assignment before reading results"
    prim = r["primary"]["cuped"]
    bad_seg = [s["device"] for s in r["by_device"] if s["opt_out_p_holm"] < ALPHA
               and s["opt_out_treatment"] - s["opt_out_control"] > GUARDRAIL_MARGIN]
    if prim["p_value"] < ALPHA and prim["abs_diff"] > 0 and bad_seg:
        return (f"SHIP WITH FIX - positive primary effect, but guardrail breached on {', '.join(bad_seg)}; "
                f"ship to other platforms, fix and re-test {', '.join(bad_seg)}")
    if prim["p_value"] < ALPHA and prim["abs_diff"] > 0:
        return "SHIP"
    return "DON'T SHIP - no detectable improvement on the primary metric"


def window_effects(daily: pd.DataFrame) -> dict:
    """Mean daily relative difference in a few windows around the test."""
    d = daily_effect(daily)
    dt = pd.to_datetime(d.activity_date)
    win = {
        "pre": (dt < "2026-09-14"),
        "week1": (dt >= "2026-09-14") & (dt < "2026-09-21"),
        "weeks2_4": (dt >= "2026-09-21") & (dt <= "2026-10-11"),
        "post": (dt > "2026-10-11"),
    }
    return {k: float(d.loc[m, "rel_diff"].mean()) for k, m in win.items()}


def daily_effect(daily: pd.DataFrame) -> pd.DataFrame:
    p = daily.pivot(index="activity_date", columns="variant", values="lessons_per_user")
    p["rel_diff"] = p["treatment"] / p["control"] - 1
    p["rel_diff_7d"] = p["rel_diff"].rolling(7, min_periods=3).mean()
    return p.reset_index()
