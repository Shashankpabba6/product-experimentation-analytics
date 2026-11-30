-- One row per user in the streak_reminders experiment, with pre-period covariates
-- (for CUPED) and in-test outcomes. Test window: 2026-09-14 .. 2026-10-11 (28 days).
-- Each source is aggregated to user level *before* joining so nothing fans out.
with params as (
    select date '2026-09-14' as t0, date '2026-10-11' as t1
),
a as (
    select user_id, variant from experiment_assignment where experiment = 'streak_reminders'
),
act as (
    select
        d.user_id,
        sum(d.lessons) filter (where d.activity_date between p.t0 - 28 and p.t0 - 1)    as pre_lessons,
        count(*)       filter (where d.activity_date between p.t0 - 28 and p.t0 - 1)    as pre_active_days,
        sum(d.lessons) filter (where d.activity_date between p.t0 and p.t1)             as lessons,
        count(*)       filter (where d.activity_date between p.t0 and p.t1)             as active_days,
        count(*)       filter (where d.activity_date between p.t1 + 1 and p.t1 + 14)   as active_days_post
    from daily_activity d
    cross join params p
    where d.user_id in (select user_id from a)
    group by 1
),
subs as (
    select
        s.user_id,
        bool_or(s.start_date < p.t0)                    as was_paid_at_start,
        bool_or(s.start_date between p.t0 and p.t1)     as converted
    from subscriptions s
    cross join params p
    group by 1
),
opt as (
    select distinct sc.user_id
    from settings_changes sc
    cross join params p
    where sc.setting = 'push_notifications' and sc.new_value = 'off'
      and sc.changed_at between p.t0 and p.t1
)
select
    a.user_id,
    a.variant,
    u.device,
    u.channel,
    u.country,
    coalesce(act.pre_lessons, 0)                 as pre_lessons,
    coalesce(act.pre_active_days, 0)             as pre_active_days,
    coalesce(act.lessons, 0)                     as lessons,
    coalesce(act.active_days, 0)                 as active_days,
    coalesce(act.active_days_post, 0)            as active_days_post,
    coalesce(subs.was_paid_at_start, false)      as was_paid_at_start,
    -- conversion is only defined for users who were free when the test started
    coalesce(subs.converted, false)              as converted,
    opt.user_id is not null                      as opted_out
from a
join users u using (user_id)
left join act using (user_id)
left join subs using (user_id)
left join opt using (user_id);
