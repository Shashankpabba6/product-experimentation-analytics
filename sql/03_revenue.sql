-- Monthly revenue + subscription health. Annual plans are spread over 12 months for MRR,
-- while cash revenue counts them when charged. Failed charges are excluded.
with months as (
    select unnest(range(date '2026-05-01', date '2026-11-01', interval 1 month))::date as month
),
mrr as (
    select
        m.month,
        count(*) filter (where s.start_date < m.month + interval 1 month
                           and (s.end_date is null or s.end_date >= m.month + interval 1 month))   as active_subs_eom,
        sum(case when s.plan = 'annual' then s.price / 12 else s.price end)
            filter (where s.start_date < m.month + interval 1 month
                      and (s.end_date is null or s.end_date >= m.month + interval 1 month))        as mrr_eom,
        count(*) filter (where date_trunc('month', s.start_date) = m.month)                         as new_subs,
        count(*) filter (where date_trunc('month', s.end_date) = m.month)                           as churned_subs
    from months m
    cross join subscriptions s
    group by 1
),
cash as (
    select date_trunc('month', paid_at)::date as month,
           sum(amount) filter (where status = 'succeeded')               as cash_revenue,
           count(*) filter (where status = 'failed')                     as failed_charges,
           count(*)                                                      as charges
    from payments
    group by 1
),
mau as (
    select date_trunc('month', activity_date)::date as month, count(distinct user_id) as mau
    from daily_activity group by 1
)
select
    m.month,
    mau.mau,
    m.active_subs_eom,
    round(m.mrr_eom, 2)                                                 as mrr_eom,
    m.new_subs,
    m.churned_subs,
    round(m.churned_subs / nullif(lag(m.active_subs_eom) over (order by m.month), 0), 4) as sub_churn_rate,
    round(c.cash_revenue, 2)                                            as cash_revenue,
    round(c.failed_charges / c.charges, 4)                              as failed_charge_rate,
    round(m.active_subs_eom / mau.mau, 4)                               as paying_share_of_mau,
    round(m.mrr_eom / nullif(m.active_subs_eom, 0), 2)                  as arppu
from mrr m
left join cash c using (month)
left join mau using (month)
order by 1;
