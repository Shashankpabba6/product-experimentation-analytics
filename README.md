# Product & Experimentation Analytics

End-to-end product analytics for **Lingo**, a (simulated) freemium language-learning app: acquisition
funnel, cohort retention, revenue / MRR, engagement segmentation, and a full **A/B test readout**
with SRM checks, CUPED variance reduction, bootstrap CIs, multiple-testing correction and guardrail metrics.

SQL does the heavy lifting (DuckDB); Python handles the statistics, charts and the written readout; and a
small static dashboard is served by nginx. Everything runs in Docker with one command.

![dashboard](reports/figures/dashboard_overview.png)

## Key findings

The full write-up is in **[reports/insights.md](reports/insights.md)**. It's regenerated from the data
on every run, so none of the numbers are typed in by hand.

1. **Channel mix is the biggest lever.** Referral signups convert to paid within 30 days at **8.4%** vs **2.2%** for
   paid social (3.8x). Paid social mostly leaks at onboarding (51% complete vs 79%), not inside the product.
2. **Onboarding v2 worked.** Cohorts after the Aug 3 launch retain better at week 1 (**53% → 59%**) and week 4
   (**33% → 39%**), and the gap holds through week 8.
3. **MRR grew ~5x from June to October**, with the paying share of MAU going from 5% to 17%.
4. **Champions are ~4% of active users but ~64% of revenue.** "Engaged free" users are the obvious upsell pool.
5. **Streak-reminder experiment: ship with a fix.** +6.4% lessons per user (CUPED, p = 0.0001) and +1.3pp
   free→paid conversion, but **Android push opt-outs rose from 1.6% to 9.8%** with no engagement lift there.
   Recommendation: ship on iOS/web, fix Android delivery, then re-test.

## The A/B test in more detail

| check | result |
|---|---|
| **SRM** (χ² vs planned 50/50) | 3,817 vs 3,749 → p = 0.43, assignment looks healthy |
| **Primary metric**: lessons / user over 28 days | raw Welch p = **0.088** (not significant) |
| **Same metric, CUPED** with pre-period lessons | p = **0.0001**, 58% of variance removed, MDE 1.84 → 1.19 lessons |
| **Bootstrap CI** (raw) | agrees with the Welch CI |
| **Guardrail**: push opt-out, +2pp non-inferiority margin | breached on Android only (Holm-adjusted across devices) |
| **Novelty** check | no decay: the effect grows over the 4 weeks and partly persists after |

![CUPED](reports/figures/exp_cuped.png)
![by device](reports/figures/exp_by_device.png)

Two subtle points:

- The treatment arm happened to be ~2% *behind* control in the week before the test (a chance imbalance).
  The raw comparison ignores that, but CUPED doesn't, which is why the adjusted lift (+6.4%) is larger than the
  raw one (+4.3%).
- With ~3.7k users per arm, the test is **underpowered for conversion** (a 10% relative lift would need ~26k
  per arm), so conversion is reported as a secondary metric, not used for the decision.

The decision logic is in code (`analysis/experiment.py::_decide`), so it's explicit and reviewable rather than
a judgment call after seeing the numbers.

## Other analyses

<p float="left">
  <img src="reports/figures/funnel_by_channel.png" width="49%" />
  <img src="reports/figures/revenue.png" width="49%" />
</p>

![retention](reports/figures/cohort_retention.png)

## SQL

| file | what it answers |
|---|---|
| `sql/01_funnel.sql` | signup → onboarding → first lesson → activated (3+ days in week 1) → paid in 30 days, with step-to-step rates; `{group_by}` lets the same query cut by channel, device, month or onboarding version |
| `sql/02_cohort_retention.sql` | weekly cohort × week-N retention, showing only fully observed cells (no fake drop-off at the right edge) |
| `sql/03_revenue.sql` | MRR with annual plans amortised, new/churned subs, sub churn rate, cash revenue (excluding failed charges), ARPPU, paying share of MAU |
| `sql/04_rfm.sql` | recency / frequency / monetary scoring with `ntile`, mapped to named segments |
| `sql/05_experiment_users.sql` | one row per experiment user with pre-period covariates and outcomes; aggregates *before* joining so nothing fans out |
| `sql/06_experiment_daily.sql` | daily lessons per assigned user by variant, used for the novelty check |

## Running it

```bash
make up       # builds, simulates data, runs every analysis, serves the dashboard at http://localhost:8080
make report   # just regenerate reports/insights.md + figures + dashboard/data.json
make test     # pytest in the container
make down
```

Without Docker:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m analysis.report               # writes data/lingo.duckdb, reports/, dashboard/data.json
python -m http.server -d dashboard 8080
```

The raw tables are also written as CSVs in `data/` if you want to load them into Excel / Power BI / Tableau.

## Tests

- `tests/test_stats.py` checks Welch against scipy and two-proportion z-tests against known values. It also
  checks that CUPED is unbiased and tightens the CI, **runs an A/A simulation to confirm the CUPED false-positive
  rate is ~5%**, and covers Holm, bootstrap-vs-analytic CI agreement and sample-size formulas.
- `tests/test_sql.py` runs each query on a fresh small dataset and checks invariants. Funnel rates must be
  monotonic, retention bounded, revenue must exclude failed charges, RFM gives one row per user, and the
  experiment table must have no join fan-out (lesson totals reconcile with the raw table).

## Layout

```
analysis/
  simulate.py     data generator (users, onboarding, daily activity, subs, payments, experiment, settings)
  db.py           duckdb helpers
  stats.py        SRM, Welch, z-test, CUPED, bootstrap, Holm, MDE / sample size
  experiment.py   streak_reminders readout + decision rule
  report.py       figures, reports/insights.md, dashboard/data.json
sql/              all the analysis queries
dashboard/        static Chart.js dashboard (served by nginx)
reports/          generated readout + figures
tests/
```
