# AI02 - Feature contract

## Monthly source table

One row represents one calendar month. Missing months are inserted with count 0.

| Column | Definition |
|---|---|
| `month` | Calendar month in `YYYY-MM` format |
| `lead_count` | Leads created during the month |
| `resolved_count` | Leads created during the month currently in `ENROLLED` or `LOST` |
| `cohort_enrolled_count` | Leads created during the month currently in `ENROLLED` |
| `enrollment_count` | Enrollments whose `converted_at` occurs during the month |
| `conversion_rate` | `cohort_enrolled_count / resolved_count`; null when denominator is 0 |

## Forecast features

Target: `enrollment_count` of month `t`.

| Feature | Information available before month `t` |
|---|---|
| `lag_1` | Enrollment count at `t-1` |
| `lag_2` | Enrollment count at `t-2` |
| `lag_3` | Enrollment count at `t-3` |
| `rolling_mean_3` | Mean of `t-1..t-3` |
| `rolling_mean_6` | Mean of `t-1..t-6` |
| `lag_12` | Enrollment count at `t-12` |
| `month_sin`, `month_cos` | Cyclical representation of calendar month |

`lead_count` and conversion metrics of month `t` are not model inputs because
they are not fully known at the beginning of the forecast month. This prevents
future-data leakage.

