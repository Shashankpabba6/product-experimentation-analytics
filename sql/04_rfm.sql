-- RFM-style engagement segmentation as of the last data day.
-- R = days since last lesson, F = active days in last 30, M = lifetime paid amount.
with ref as (select max(activity_date) as as_of from daily_activity),
paid as (
    select user_id, sum(amount) as monetary
    from payments where status = 'succeeded' group by 1
),
base as (
    select
        u.user_id,
        u.channel,
        date_diff('day', max(d.activity_date), ref.as_of)                   as recency_days,
        count(*) filter (where d.activity_date > ref.as_of - 30)             as active_days_30,
        coalesce(any_value(p.monetary), 0)                                   as monetary
    from users u
    join daily_activity d using (user_id)
    left join paid p using (user_id)
    cross join ref
    group by u.user_id, u.channel, ref.as_of
),
scored as (
    select *,
        6 - ntile(5) over (order by recency_days)               as r,   -- recent = 5
        ntile(5) over (order by active_days_30, recency_days desc) as f,
        case when monetary = 0 then 1
             else 1 + ntile(4) over (partition by monetary > 0 order by monetary) end as m
    from base
)
select *,
    case
        when r >= 4 and f >= 4 and m >= 3 then 'champions'
        when r >= 4 and f >= 4             then 'engaged free'
        when r >= 4 and f <= 2             then 'new / light'
        when r = 3                         then 'cooling'
        when r <= 2 and m >= 2             then 'lapsed payers'
        else 'lapsed free'
    end as segment
from scored;
