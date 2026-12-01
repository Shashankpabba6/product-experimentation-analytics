# Lingo - product & experiment readout

_Generated 2026-12-01 by `python -m analysis.report`. All numbers below are computed, not typed in._

## TL;DR

1. **Channel mix is the biggest lever on paid conversion.** Referral users convert to paid within 30 days at
   8.4%, vs 2.2% for paid_social, a 3.8x gap.
   Most of the paid_social leak happens *before* the product is experienced (onboarding completion
   51% vs 79%).
2. **Onboarding v2 (shipped Aug 3) worked.** Week-1 retention went from 53.4% to 58.8% and week-4
   from 33.3% to 38.7% for post-launch cohorts. Onboarding completion went from 59.7% to 66.0%.
3. **MRR grew from $4,671 (Jun) to $23,428 (Oct)**, and the paying share of MAU went from
   5.4% to 17.0%. Monthly subscription churn sits around
   8.2%.
4. **Champions are 4.3% of active users but 64% of revenue.**
5. **Streak reminders A/B test: SHIP WITH FIX.** +6.4% lessons per user
   (CUPED, p = 0.0001), +1.3pp free→paid conversion, **but push opt-outs
   rose from 1.6% to 9.8% on Android** with no engagement lift there.
   Excluding Android, the lift is +12.1%.

## Acquisition funnel (users with 30+ days of history)

| channel | signups | onboarded | first lesson | activated | paid ≤30d | activated→paid |
|---|---:|---:|---:|---:|---:|---:|
| organic | 10,123 | 68.3% | 58.5% | 39.0% | 4.8% | 12.3% |
| paid_social | 8,826 | 50.5% | 43.9% | 22.4% | 2.2% | 9.9% |
| search_ads | 4,898 | 61.4% | 52.4% | 34.4% | 3.5% | 10.2% |
| referral | 3,602 | 79.2% | 68.4% | 52.4% | 8.4% | 16.0% |
| influencer | 2,452 | 53.3% | 45.8% | 26.0% | 2.8% | 10.7% |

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
| May 2026 | 4,167 | 96 | $1,107 | 96 | 0 |  | $3,731 | 3.1% |
| Jun 2026 | 7,351 | 394 | $4,671 | 303 | 5 | 5.2% | $10,405 | 1.4% |
| Jul 2026 | 9,219 | 760 | $8,936 | 400 | 34 | 8.6% | $17,382 | 1.4% |
| Aug 2026 | 10,587 | 1,158 | $13,501 | 464 | 66 | 8.7% | $23,338 | 1.1% |
| Sep 2026 | 11,683 | 1,633 | $19,010 | 584 | 109 | 9.4% | $28,772 | 1.4% |
| Oct 2026 | 11,919 | 2,023 | $23,428 | 490 | 100 | 6.1% | $29,136 | 1.5% |

Cash revenue runs ahead of MRR because annual plans are charged up front.
Around 1.6% of charges fail. Dunning emails / card-updater are a cheap win there.

![revenue](figures/revenue.png)

## Engagement segments

![rfm](figures/rfm_segments.png)

The "engaged free" group is the obvious upsell target: high recency and frequency, no payments.

## Experiment: streak reminders

**Setup.** Users active in the 28 days before 2026-09-14 were split 50/50 by a hash of `user_id`. Treatment got a
daily push reminder to protect their streak. Test ran 4 weeks.

| check | result |
|---|---|
| Sample ratio (SRM) | 3,817 vs 3,749, χ² p = 0.434 → OK |
| MDE (lessons/user, 80% power) | raw 1.84 → CUPED 1.19 |
| Users/arm needed for a 10% conversion lift | 26,135 (we have 3,749, so conversion is a secondary metric) |

**Results**

| metric | control | treatment | Δ | 95% CI | p |
|---|---:|---:|---:|---|---:|
| lessons / user (raw) | 26.02 | 27.13 | +1.11 | [-0.17, 2.39] | 0.0884 |
| **lessons / user (CUPED)** | 25.76 | 27.40 | **+1.64** | [0.81, 2.46] | **0.0001** |
| active days | 10.11 | 10.62 | +0.5033 | [0.1576, 0.849] | 0.0043 |
| free to paid conversion | 0.05915 | 0.07218 | +0.01303 | [0.000994, 0.02507] | 0.0339 |
| active days 2w after test | 3.701 | 3.834 | +0.133 | [-0.04486, 0.3109] | 0.1427 |
| guardrail: push opt-out | 1.57% | 5.92% | +4.35pp | [3.50, 5.20]pp | 0 |

The raw t-test alone would have said "not significant" (p = 0.088). Pre-period lessons
explain 58% of the variance in the outcome, so CUPED tightens the interval enough to see the
effect. The bootstrap CI on the raw difference ([-0.15, 2.40]) agrees with the Welch interval.

![cuped](figures/exp_cuped.png)

**By device (Holm-corrected across 6 tests)**

| device | users | lessons lift | p (Holm) | opt-out control → treatment | p (Holm) |
|---|---:|---:|---:|---|---:|
| android | 3,469 | -0.4% | 1.0000 | 1.60% → 9.84% | 6.3e-25 |
| ios | 3,240 | 10.0% | 0.0003 | 1.53% → 2.86% | 0.028 |
| web | 857 | 20.5% | 0.0001 | 1.62% → 1.65% | 1 |

![device](figures/exp_by_device.png)

Android shows no engagement lift and a ~6x opt-out rate, while iOS and web both improve. A platform-specific
pattern like this points at an implementation problem (e.g. duplicate or mistimed notifications) rather than users
disliking reminders, so the next step is a notification-delivery log check with the Android team.
Opt-outs are costly because those users can't be reached by *any* future push campaign.

![daily](figures/exp_daily_lift.png)

Average daily difference in lessons per user, treatment vs control:

| window | Δ |
|---|---:|
| week before the test (A/A period) | -2.1% |
| test week 1 | 3.4% |
| test weeks 2-4 | 4.8% |
| two weeks after the test | 3.5% |

There is no novelty decay: the gap grows over the test instead of fading,
and part of it carries over after reminders stop. The treatment arm was slightly *behind* before the test started
(-2.1%), a chance imbalance that the raw comparison ignores and CUPED corrects. That's why the
adjusted lift is larger than the raw one.

**Decision: SHIP WITH FIX - positive primary effect, but guardrail breached on android; ship to other platforms, fix and re-test android**
