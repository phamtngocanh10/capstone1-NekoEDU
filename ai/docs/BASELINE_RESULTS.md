# AI02 - Baseline evaluation (84 Months)

Evaluation method: expanding-window walk-forward validation. The first 12 months
form the minimum history, then each following month (72 out-of-sample months) is
forecast using only prior observations.

Data period: October 2019 through September 2026, 84 continuous months (`2019-10` → `2026-09`).

| Strategy | Test months | MAE | RMSE | WAPE |
|---|---:|---:|---:|---:|
| Same month last year (`seasonal_naive`) | 72 | **6.6806** | **8.7011** | **0.2364** |
| Last month (`last_month`) | 72 | 6.8194 | 9.1051 | 0.2413 |
| Drift (`drift`) | 72 | 6.9061 | 9.1882 | 0.2443 |
| WMA 3 months (`wma_3_month`) | 72 | 7.5162 | 9.3824 | 0.2659 |
| Rolling mean 3 months (`rolling_3_month`) | 72 | 8.1944 | 10.1480 | 0.2899 |
| WMA 6 months (`wma_6_month`) | 72 | 8.6462 | 10.8543 | 0.3059 |
| Rolling mean 6 months (`rolling_6_month`) | 72 | 9.6574 | 12.3571 | 0.3417 |

Selected baseline: `seasonal_naive` (WAPE **23.64%**, MAE **6.6806**). Production ML
models in `MODEL_SELECTION_RESULTS.md` must beat all 7 baselines on the untouched
12-month chronological test window (`2025-10` → `2026-09`) and pass the Anti-Overfitting
Gate (`Generalization Gap <= 5%`) before promotion.
