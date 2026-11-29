-- Weekly signup cohorts x weeks since signup. A user is retained in week k if they did
-- at least one lesson on days [7k, 7k+6] after signup. Only fully observed cells are shown.
with cohort as (
    select user_id, signup_date, date_trunc('week', signup_date) as cohort_week
    from users
),
activity_weeks as (
    select distinct d.user_id, (d.activity_date - c.signup_date) // 7 as week_n
    from daily_activity d
    join cohort c using (user_id)
    where d.activity_date >= c.signup_date
),
sizes as (
    select cohort_week, count(*) as cohort_size, max(signup_date) as last_signup
    from cohort group by 1
)
select
    s.cohort_week,
    s.cohort_size,
    w.week_n,
    count(distinct a.user_id)                         as retained_users,
    count(distinct a.user_id) / s.cohort_size         as retention
from sizes s
cross join range(0, 13) w(week_n)
left join cohort c on c.cohort_week = s.cohort_week
left join activity_weeks a on a.user_id = c.user_id and a.week_n = w.week_n
where s.last_signup + (w.week_n * 7 + 6) * interval 1 day <= (select max(activity_date) from daily_activity)
group by s.cohort_week, s.cohort_size, w.week_n
order by 1, 3;
