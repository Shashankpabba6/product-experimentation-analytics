"""Run the SQL against a small simulated dataset and check invariants."""
import duckdb
import pytest

from analysis import db, simulate


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    tables = simulate.simulate(seed=3, signups_per_day=40)
    c = duckdb.connect()
    for name, df in tables.items():
        c.register("t", df)
        c.execute(f"create table {name} as select * from t")
        c.unregister("t")
    return c


def test_funnel_rates_are_monotonic(con):
    f = db.query(con, "01_funnel.sql", group_by="channel")
    assert f.signups.sum() > 0
    for r in f.itertuples():
        assert 1 >= r.onboarding_rate >= r.first_lesson_rate >= r.activation_rate >= 0
        assert 0 <= r.paid_30d_rate <= 1


def test_retention_bounded_and_only_complete_cells(con):
    r = db.query(con, "02_cohort_retention.sql")
    assert r.retention.between(0, 1).all()
    assert (r[r.week_n == 0].retention > 0.3).all()
    last_day = con.execute("select max(activity_date) from daily_activity").fetchone()[0]
    # newest cohort can't have week-12 numbers
    assert r[r.cohort_week == r.cohort_week.max()].week_n.max() * 7 <= (last_day - r.cohort_week.max().date()).days


def test_revenue_excludes_failed_payments(con):
    rev = db.query(con, "03_revenue.sql")
    ok = con.execute("select sum(amount) from payments where status = 'succeeded'").fetchone()[0]
    assert rev.cash_revenue.sum() == pytest.approx(ok, rel=1e-6)
    assert (rev.active_subs_eom >= 0).all()


def test_rfm_one_row_per_active_user(con):
    rfm = db.query(con, "04_rfm.sql")
    assert rfm.user_id.is_unique
    assert set(rfm.r.unique()) <= {1, 2, 3, 4, 5}
    assert rfm.segment.notna().all()


def test_experiment_users_no_fanout(con):
    e = db.query(con, "05_experiment_users.sql")
    n = con.execute("select count(*) from experiment_assignment").fetchone()[0]
    assert len(e) == n and e.user_id.is_unique
    total = con.execute("""
        select sum(lessons) from daily_activity
        where activity_date between '2026-09-14' and '2026-10-11'
          and user_id in (select user_id from experiment_assignment)
    """).fetchone()[0]
    assert e.lessons.sum() == pytest.approx(total)
    assert e.opted_out.notna().all() and e.converted.notna().all()
