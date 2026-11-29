-- Activation funnel for users with at least 30 days of history.
-- signup -> onboarding complete -> first lesson -> activated (3+ active days in days 1-7) -> paid within 30 days
with eligible as (
    select *
    from users
    where signup_date <= (select max(activity_date) from daily_activity) - interval 30 day
),
steps as (
    select
        u.user_id,
        u.channel,
        u.device,
        date_trunc('month', u.signup_date)                                            as signup_month,
        u.signup_date >= date '2026-08-03'                                             as onboarding_v2,
        exists (select 1 from onboarding_events o
                where o.user_id = u.user_id and o.event = 'onboarding_complete')       as onboarded,
        exists (select 1 from onboarding_events o
                where o.user_id = u.user_id and o.event = 'first_lesson')              as first_lesson,
        (select count(*) from daily_activity d
         where d.user_id = u.user_id
           and d.activity_date between u.signup_date + 1 and u.signup_date + 7) >= 3   as activated,
        exists (select 1 from subscriptions s
                where s.user_id = u.user_id and s.start_date <= u.signup_date + 30)    as paid_30d
    from eligible u
)
select
    {group_by}                                         as segment,
    count(*)                                           as signups,
    avg(onboarded::int)                                as onboarding_rate,
    avg(first_lesson::int)                             as first_lesson_rate,
    avg(activated::int)                                as activation_rate,
    avg(paid_30d::int)                                 as paid_30d_rate,
    -- step-to-step conversion, which is what tells you *where* a channel leaks
    sum(first_lesson::int) / nullif(sum(onboarded::int), 0)   as onboarded_to_lesson,
    sum(activated::int)    / nullif(sum(first_lesson::int), 0) as lesson_to_activated,
    sum(paid_30d::int)     / nullif(sum(activated::int), 0)    as activated_to_paid
from steps
group by 1
order by signups desc;
