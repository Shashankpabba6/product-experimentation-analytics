-- Lessons per assigned user per day, by variant - used to look for novelty effects.
with a as (select user_id, variant from experiment_assignment where experiment = 'streak_reminders'),
n as (select variant, count(*) as users from a group by 1)
select
    d.activity_date,
    a.variant,
    sum(d.lessons) / any_value(n.users)              as lessons_per_user,
    count(*) / any_value(n.users)                    as dau_rate
from daily_activity d
join a using (user_id)
join n using (variant)
where d.activity_date between date '2026-09-07' and date '2026-10-25'
group by all
order by 1, 2;
