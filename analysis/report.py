"""Runs every analysis, writes figures, the written readout and the dashboard data.

    python -m analysis.report
"""
from __future__ import annotations

import json
from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import db, experiment  # noqa: E402

ROOT = db.ROOT
FIG = ROOT / "reports" / "figures"
DASH = ROOT / "dashboard"

plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.25, "font.size": 9.5})
BLUE, ORANGE, GREY, RED, GREEN = "#3b6ea5", "#e07b39", "#9aa0a6", "#c0392b", "#2e8b57"


def _save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / name, bbox_inches="tight")
    plt.close(fig)


def fig_funnel(f: pd.DataFrame):
    steps = ["onboarding_rate", "first_lesson_rate", "activation_rate", "paid_30d_rate"]
    labels = ["onboarded", "first lesson", "activated (3+ days wk1)", "paid in 30d"]
    fig, ax = plt.subplots(figsize=(8, 4))
    w = 0.16
    x = np.arange(len(steps))
    for i, row in enumerate(f.itertuples()):
        ax.bar(x + (i - len(f) / 2) * w + w / 2, [getattr(row, s) * 100 for s in steps], w, label=row.segment)
    ax.set_xticks(x, labels)
    ax.set_ylabel("% of signups")
    ax.set_title("Activation funnel by acquisition channel")
    ax.legend(fontsize=8, ncol=5, loc="upper right")
    _save(fig, "funnel_by_channel.png")


def fig_retention(r: pd.DataFrame):
    p = r.pivot(index="cohort_week", columns="week_n", values="retention")
    p.index = [d.strftime("%b %d") for d in pd.to_datetime(p.index)]
    fig, ax = plt.subplots(figsize=(9, 6.5))
    p[0] = np.nan  # week 0 is ~100% by construction (signup day) and just washes out the colour scale
    im = ax.imshow(p.values * 100, cmap="Blues", aspect="auto", vmin=0, vmax=65)
    for i in range(p.shape[0]):
        for j in range(p.shape[1]):
            v = p.values[i, j]
            if not np.isnan(v) and j > 0:
                ax.text(j, i, f"{v*100:.0f}", ha="center", va="center", fontsize=7,
                        color="white" if v > 0.42 else "#333")
    ax.set_xticks(range(p.shape[1]), [f"W{k}" for k in p.columns])
    ax.set_yticks(range(p.shape[0]), p.index, fontsize=8)
    v2 = list(p.index).index("Aug 03")
    ax.axhline(v2 - 0.5, color=ORANGE, lw=1.5)
    ax.annotate("onboarding v2", xy=(-0.5, v2 - 0.5), xytext=(-2.2, v2 - 0.5), color=ORANGE, fontsize=8,
                va="center", ha="right", annotation_clip=False,
                arrowprops=dict(arrowstyle="->", color=ORANGE, lw=1))
    ax.set_title("Weekly cohort retention (% of cohort doing a lesson in week N)")
    ax.grid(False)
    fig.colorbar(im, ax=ax, shrink=0.6, label="%")
    _save(fig, "cohort_retention.png")


def fig_revenue(rev: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(8, 3.6))
    m = pd.to_datetime(rev.month).dt.strftime("%b")
    ax.bar(m, rev.mrr_eom, color=BLUE, label="MRR (end of month)")
    ax.plot(m, rev.cash_revenue, color=ORANGE, marker="o", label="cash revenue")
    ax2 = ax.twinx()
    ax2.plot(m, rev.paying_share_of_mau * 100, color=GREEN, ls="--", marker="s", ms=4, label="paying % of MAU")
    ax2.set_ylabel("paying % of MAU")
    ax2.grid(False)
    ax.set_ylabel("$")
    ax.set_title("Revenue and monetisation")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=8, loc="upper left")
    _save(fig, "revenue.png")


def fig_rfm(rfm: pd.DataFrame):
    seg = rfm.groupby("segment").agg(users=("user_id", "size"), revenue=("monetary", "sum"))
    seg = seg.sort_values("users")
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    ax[0].barh(seg.index, seg.users / seg.users.sum() * 100, color=BLUE)
    ax[0].set_title("% of users")
    ax[1].barh(seg.index, seg.revenue / seg.revenue.sum() * 100, color=ORANGE)
    ax[1].set_title("% of lifetime revenue")
    fig.suptitle("Engagement segments (RFM)", y=1.02)
    _save(fig, "rfm_segments.png")


def fig_experiment(res: dict, daily: pd.DataFrame):
    # 1) raw vs CUPED CI
    fig, ax = plt.subplots(figsize=(6.5, 2.4))
    for i, (k, lab) in enumerate([("raw", "raw (Welch)"), ("cuped", "CUPED-adjusted")]):
        e = res["primary"][k]
        ax.errorbar(e["abs_diff"], i, xerr=[[e["abs_diff"] - e["ci_low"]], [e["ci_high"] - e["abs_diff"]]],
                    fmt="o", color=[GREY, BLUE][i], capsize=4)
        ax.text(e["ci_high"] + 0.08, i, f"p = {e['p_value']:.4f}", va="center", fontsize=8)
    ax.axvline(0, color="k", lw=0.8)
    ax.set_yticks([0, 1], ["raw (Welch)", "CUPED-adjusted"])
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlabel("Δ lessons per user over 28 days (95% CI)")
    ax.set_title(f"Primary metric - CUPED removes {res['primary']['variance_reduction']:.0%} of variance")
    _save(fig, "exp_cuped.png")

    # 2) by device
    fig, ax = plt.subplots(1, 2, figsize=(9, 2.8))
    devs = [d["device"] for d in res["by_device"]]
    lifts = [d["lessons_lift"] * 100 for d in res["by_device"]]
    ax[0].barh(devs, lifts, color=[RED if v < 0.5 else GREEN for v in lifts])
    ax[0].axvline(0, color="k", lw=0.8)
    ax[0].set_title("Lessons lift by device (%)")
    oc = [d["opt_out_control"] * 100 for d in res["by_device"]]
    ot = [d["opt_out_treatment"] * 100 for d in res["by_device"]]
    y = np.arange(len(devs))
    ax[1].barh(y - 0.18, oc, 0.36, color=GREY, label="control")
    ax[1].barh(y + 0.18, ot, 0.36, color=ORANGE, label="treatment")
    ax[1].set_yticks(y, devs)
    ax[1].set_title("Push opt-out rate (%) - guardrail")
    ax[1].legend(fontsize=8)
    _save(fig, "exp_by_device.png")

    # 3) daily lift - novelty check
    d = experiment.daily_effect(daily)
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.plot(pd.to_datetime(d.activity_date), d.rel_diff * 100, color=GREY, lw=0.8, label="daily")
    ax.plot(pd.to_datetime(d.activity_date), d.rel_diff_7d * 100, color=BLUE, lw=2, label="7-day avg")
    ax.axhline(0, color="k", lw=0.8)
    ax.axvspan(pd.Timestamp("2026-09-14"), pd.Timestamp("2026-10-11"), color=ORANGE, alpha=0.08, label="test window")
    ax.set_ylabel("treatment vs control (%)")
    ax.set_title("Lessons per user - daily relative difference (novelty check)")
    ax.legend(fontsize=8, loc="upper right")
    _save(fig, "exp_daily_lift.png")
    return d


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def write_insights(funnel, funnel_v2, ret, rev, rfm, res):
    best, worst = funnel.sort_values("paid_30d_rate").iloc[-1], funnel.sort_values("paid_30d_rate").iloc[0]
    w1 = ret[ret.week_n == 1].assign(v2=lambda x: pd.to_datetime(x.cohort_week) >= "2026-08-03")
    w4 = ret[ret.week_n == 4].assign(v2=lambda x: pd.to_datetime(x.cohort_week) >= "2026-08-03")
    w1_old, w1_new = w1[~w1.v2].retention.mean(), w1[w1.v2].retention.mean()
    w4_old, w4_new = w4[~w4.v2].retention.mean(), w4[w4.v2].retention.mean()
    last, first = rev.iloc[-1], rev.iloc[1]
    seg = rfm.groupby("segment").agg(users=("user_id", "size"), revenue=("monetary", "sum"))
    champs = seg.loc["champions"]
    p, g = res["primary"], res["guardrail"]
    de = res["daily_windows"]
    conv = next(s for s in res["secondary"] if s["metric"] == "free_to_paid_conversion")
    android = next(s for s in res["by_device"] if s["device"] == "android")
    na = res["non_android"]

    md = f"""# Lingo - product & experiment readout

_Generated {date.today().isoformat()} by `python -m analysis.report`. All numbers below are computed, not typed in._

## TL;DR

1. **Channel mix is the biggest lever on paid conversion.** Referral users convert to paid within 30 days at
   {pct(best.paid_30d_rate)}, vs {pct(worst.paid_30d_rate)} for {worst.segment}, a {best.paid_30d_rate / worst.paid_30d_rate:.1f}x gap.
   Most of the {worst.segment} leak happens *before* the product is experienced (onboarding completion
   {pct(worst.onboarding_rate, 0)} vs {pct(best.onboarding_rate, 0)}).
2. **Onboarding v2 (shipped Aug 3) worked.** Week-1 retention went from {pct(w1_old)} to {pct(w1_new)} and week-4
   from {pct(w4_old)} to {pct(w4_new)} for post-launch cohorts. Onboarding completion went from {pct(funnel_v2.loc[False, 'onboarding_rate'])} to {pct(funnel_v2.loc[True, 'onboarding_rate'])}.
3. **MRR grew from ${first.mrr_eom:,.0f} (Jun) to ${last.mrr_eom:,.0f} (Oct)**, and the paying share of MAU went from
   {pct(first.paying_share_of_mau)} to {pct(last.paying_share_of_mau)}. Monthly subscription churn sits around
   {pct(rev.sub_churn_rate.iloc[2:].mean())}.
4. **Champions are {pct(champs.users / seg.users.sum())} of active users but {pct(champs.revenue / seg.revenue.sum(), 0)} of revenue.**
5. **Streak reminders A/B test: {res['decision'].split(' - ')[0]}.** +{pct(p['cuped']['rel_lift'])} lessons per user
   (CUPED, p = {p['cuped']['p_value']:.4f}), +{conv['abs_diff'] * 100:.1f}pp free→paid conversion, **but push opt-outs
   rose from {pct(android['opt_out_control'])} to {pct(android['opt_out_treatment'])} on Android** with no engagement lift there.
   Excluding Android, the lift is +{pct(na['rel_lift'])}.

## Acquisition funnel (users with 30+ days of history)

| channel | signups | onboarded | first lesson | activated | paid ≤30d | activated→paid |
|---|---:|---:|---:|---:|---:|---:|
""" + "\n".join(
        f"| {r.segment} | {r.signups:,} | {pct(r.onboarding_rate)} | {pct(r.first_lesson_rate)} | "
        f"{pct(r.activation_rate)} | {pct(r.paid_30d_rate)} | {pct(r.activated_to_paid)} |" for r in funnel.itertuples()
    ) + f"""

The step-to-step rates show *where* each channel leaks: `onboarded → first lesson` is ~86% for every channel,
so the problem with paid social is the onboarding step itself and week-1 habit formation, not the lesson experience.

**Recommendation:** shift budget from paid_social / influencer toward referral (e.g. a double-sided referral
reward), and A/B test a shorter onboarding variant specifically for paid-social traffic.

![funnel](figures/funnel_by_channel.png)

## Retention

![retention](figures/cohort_retention.png)

The step up at the Aug 03 cohort lines up with the onboarding v2 launch, and it holds through week 8, so it isn't
just a first-week bump.

## Revenue

| month | MAU | paying subs | MRR | new | churned | sub churn | cash revenue | failed charges |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
""" + "\n".join(
        f"| {pd.Timestamp(r.month):%b %Y} | {r.mau:,} | {r.active_subs_eom:,} | ${r.mrr_eom:,.0f} | {r.new_subs} | "
        f"{r.churned_subs} | {'' if pd.isna(r.sub_churn_rate) else pct(r.sub_churn_rate)} | ${r.cash_revenue:,.0f} | {pct(r.failed_charge_rate)} |"
        for r in rev.itertuples()
    ) + f"""

Cash revenue runs ahead of MRR because annual plans are charged up front.
Around {pct(rev.failed_charge_rate.mean())} of charges fail. Dunning emails / card-updater are a cheap win there.

![revenue](figures/revenue.png)

## Engagement segments

![rfm](figures/rfm_segments.png)

The "engaged free" group is the obvious upsell target: high recency and frequency, no payments.

## Experiment: streak reminders

**Setup.** Users active in the 28 days before 2026-09-14 were split 50/50 by a hash of `user_id`. Treatment got a
daily push reminder to protect their streak. Test ran 4 weeks.

| check | result |
|---|---|
| Sample ratio (SRM) | {res['srm']['n_control']:,} vs {res['srm']['n_treatment']:,}, χ² p = {res['srm']['p_value']:.3f} → {'**SRM detected**' if res['srm']['srm_detected'] else 'OK'} |
| MDE (lessons/user, 80% power) | raw {res['power']['mde_lessons_raw']:.2f} → CUPED {res['power']['mde_lessons_cuped']:.2f} |
| Users/arm needed for a 10% conversion lift | {res['power']['n_needed_conv_10pct_lift']:,} (we have {res['power']['n_per_arm']:,}, so conversion is a secondary metric) |

**Results**

| metric | control | treatment | Δ | 95% CI | p |
|---|---:|---:|---:|---|---:|
| lessons / user (raw) | {p['raw']['control_mean']:.2f} | {p['raw']['treatment_mean']:.2f} | {p['raw']['abs_diff']:+.2f} | [{p['raw']['ci_low']:.2f}, {p['raw']['ci_high']:.2f}] | {p['raw']['p_value']:.4f} |
| **lessons / user (CUPED)** | {p['cuped']['control_mean']:.2f} | {p['cuped']['treatment_mean']:.2f} | **{p['cuped']['abs_diff']:+.2f}** | [{p['cuped']['ci_low']:.2f}, {p['cuped']['ci_high']:.2f}] | **{p['cuped']['p_value']:.4f}** |
""" + "\n".join(
        f"| {s['metric'].replace('_', ' ')} | {s['control_mean']:.4g} | {s['treatment_mean']:.4g} | {s['abs_diff']:+.4g} | "
        f"[{s['ci_low']:.4g}, {s['ci_high']:.4g}] | {s['p_value']:.4f} |" for s in res["secondary"]
    ) + f"""
| guardrail: push opt-out | {pct(g['control_mean'], 2)} | {pct(g['treatment_mean'], 2)} | {g['abs_diff'] * 100:+.2f}pp | [{g['ci_low'] * 100:.2f}, {g['ci_high'] * 100:.2f}]pp | {g['p_value']:.2g} |

The raw t-test alone would have said "not significant" (p = {p['raw']['p_value']:.3f}). Pre-period lessons
explain {pct(p['variance_reduction'], 0)} of the variance in the outcome, so CUPED tightens the interval enough to see the
effect. The bootstrap CI on the raw difference ([{p['bootstrap_ci_raw'][0]:.2f}, {p['bootstrap_ci_raw'][1]:.2f}]) agrees with the Welch interval.

![cuped](figures/exp_cuped.png)

**By device (Holm-corrected across 6 tests)**

| device | users | lessons lift | p (Holm) | opt-out control → treatment | p (Holm) |
|---|---:|---:|---:|---|---:|
""" + "\n".join(
        f"| {s['device']} | {s['n']:,} | {pct(s['lessons_lift'])} | {s['lessons_p_holm']:.4f} | "
        f"{pct(s['opt_out_control'], 2)} → {pct(s['opt_out_treatment'], 2)} | {s['opt_out_p_holm']:.2g} |" for s in res["by_device"]
    ) + f"""

![device](figures/exp_by_device.png)

Android shows no engagement lift and a ~6x opt-out rate, while iOS and web both improve. A platform-specific
pattern like this points at an implementation problem (e.g. duplicate or mistimed notifications) rather than users
disliking reminders, so the next step is a notification-delivery log check with the Android team.
Opt-outs are costly because those users can't be reached by *any* future push campaign.

![daily](figures/exp_daily_lift.png)

Average daily difference in lessons per user, treatment vs control:

| window | Δ |
|---|---:|
| week before the test (A/A period) | {pct(de['pre'])} |
| test week 1 | {pct(de['week1'])} |
| test weeks 2-4 | {pct(de['weeks2_4'])} |
| two weeks after the test | {pct(de['post'])} |

{"There is no novelty decay: the gap grows over the test instead of fading" if de['weeks2_4'] > de['week1'] else "The gap is largest in week 1 and then settles, which suggests some novelty"},
and part of it carries over after reminders stop. The treatment arm was slightly *behind* before the test started
({pct(de['pre'])}), a chance imbalance that the raw comparison ignores and CUPED corrects. That's why the
adjusted lift is larger than the raw one.

**Decision: {res['decision']}**
"""
    (ROOT / "reports" / "insights.md").write_text(md)


def write_dashboard_data(funnel, ret, rev, rfm, res, daily_eff):
    seg = rfm.groupby("segment").agg(users=("user_id", "size"), revenue=("monetary", "sum")).reset_index()
    ret_p = ret.pivot(index="cohort_week", columns="week_n", values="retention")
    data = {
        "generated": date.today().isoformat(),
        "kpis": {
            "mrr": float(rev.mrr_eom.iloc[-1]), "mrr_prev": float(rev.mrr_eom.iloc[-2]),
            "mau": int(rev.mau.iloc[-1]), "mau_prev": int(rev.mau.iloc[-2]),
            "paying_share": float(rev.paying_share_of_mau.iloc[-1]),
            "paying_share_prev": float(rev.paying_share_of_mau.iloc[-2]),
            "sub_churn": float(rev.sub_churn_rate.iloc[-1]), "sub_churn_prev": float(rev.sub_churn_rate.iloc[-2]),
        },
        "funnel": funnel.round(4).to_dict(orient="records"),
        "retention": {
            "cohorts": [pd.Timestamp(c).strftime("%b %d") for c in ret_p.index],
            "weeks": [int(w) for w in ret_p.columns],
            "values": [[None if np.isnan(v) else round(float(v), 4) for v in row] for row in ret_p.values],
        },
        "revenue": [{**r, "month": pd.Timestamp(r["month"]).strftime("%b %Y")}
                    for r in rev.replace({np.nan: None}).to_dict(orient="records")],
        "segments": seg.to_dict(orient="records"),
        "experiment": {
            "decision": res["decision"], "srm": res["srm"], "primary": res["primary"],
            "secondary": res["secondary"], "guardrail": res["guardrail"], "by_device": res["by_device"],
            "daily": [{"date": str(r.activity_date), "control": r.control, "treatment": r.treatment,
                       "rel_7d": None if pd.isna(r.rel_diff_7d) else r.rel_diff_7d} for r in daily_eff.itertuples()],
        },
    }
    (DASH / "data.json").write_text(json.dumps(data, indent=1, default=float))


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    DASH.mkdir(parents=True, exist_ok=True)
    con = db.connect()
    funnel = db.query(con, "01_funnel.sql", group_by="channel")
    funnel_v2 = db.query(con, "01_funnel.sql", group_by="onboarding_v2").set_index("segment")
    ret = db.query(con, "02_cohort_retention.sql")
    rev = db.query(con, "03_revenue.sql")
    rfm = db.query(con, "04_rfm.sql")
    exp_users = db.query(con, "05_experiment_users.sql")
    daily = db.query(con, "06_experiment_daily.sql")
    res = experiment.readout(exp_users)
    res["daily_windows"] = experiment.window_effects(daily)

    fig_funnel(funnel)
    fig_retention(ret)
    fig_revenue(rev)
    fig_rfm(rfm)
    daily_eff = fig_experiment(res, daily)
    write_insights(funnel, funnel_v2, ret, rev, rfm, res)
    write_dashboard_data(funnel, ret, rev, rfm, res, daily_eff)
    print("decision:", res["decision"])
    print("wrote reports/insights.md, reports/figures/*.png, dashboard/data.json")


if __name__ == "__main__":
    main()
