# Project plan

## 1. Goal

Answer one practical question with data: **if we open a startup in the next five years, what choices maximize the probability of success?** The choices we can study are industry, business model, location, and how the company raises money (round size, investors, timing).

**Revised framing (December 2026).** The data cover only startups that had already raised, and their outcome is follow-on funding, not survival or profit. The final report therefore asks: *how did follow-on funding vary across startup categories and entry cohorts, and what can founders learn from those patterns when planning their next round?* The original question would need data that follows companies from formation, including those that never raise, with an outcome such as five-year survival or revenue.

## 2. Research questions

| # | Question | Answered by |
|---|---|---|
| RQ1 | How often do early-stage startups succeed, and how has that rate changed between 2019 and 2026? | Cohort survival curves |
| RQ2 | Which characteristics known at an early round are associated with success, after controlling for the year of entry? | Logistic regression with multiple-testing correction |
| RQ3 | How well can success be predicted for companies the model has never seen, from a later period? | Out-of-time validation |
| RQ4 | Which sectors and themes are growing, and do the growing ones also succeed more often? | Sector momentum analysis |
| RQ5 | Do the conclusions hold when success is measured by real outcomes (acquired, public, inactive) instead of follow-on funding? | Y Combinator analysis |
| RQ6 | How much of the change in success rates over time is explained by the interest-rate climate? | Federal funds rate as a covariate |

## 3. Data

| Dataset | Folder | Size | Role |
|---|---|---|---|
| Fliar Global Startup Funding Rounds 2019–2026 (25% sample) | `data/fliar_funding_rounds/` | 20,227 rounds, 11,853 companies | Main dataset. Every round for each sampled company, with stage, amount, sector, country, city, founding year, lead investor, investor count and the announcement sentence. |
| Y Combinator company directory (yc-oss/api) | `data/yc_companies/` | 6,391 companies | Real outcomes (Active 4,416; Inactive 1,109; Acquired 843; Public 23) plus industry, business-model tags, team size and location. |
| FRED effective federal funds rate | `data/fred_fed_funds_rate/` | Monthly, 1954–Oct 2026 | Measure of the funding climate at the time of each round. |

**Known gaps.**

- The funding data has no shutdowns, acquisitions or IPOs, so success there is a proxy (Section 4).
- It has no business-model column; we derive keyword flags from the announcement sentence.
- It is built from news, so unreported rounds are missing and coverage favours larger, English-language deals.
- Only 290 funding-sample companies match a Y Combinator company by website domain (144 with a success label), so the two datasets are analysed mostly separately.
- The full funding dataset (80,911 rounds) and valuations need the publisher's paid Radar API. This is deferred; we may add it later if tighter estimates are needed.

## 4. Definition of success

- **Funding data (proxy).** A company's *entry round* is its first observed round at Pre-seed, Angel, Seed, Pre-Series A or Series A. The company *succeeds* if, within 36 months, it raises a later round that is at a higher stage or at least twice the entry amount.
- **Y Combinator data (real outcome).** Positive outcome: Acquired or Public. Negative outcome: Inactive. Active companies are still undecided and are treated as censored.

## 5. Work packages

| WP | Task | Output | Status |
|---|---|---|---|
| 1 | Profile and clean the funding data | Data summary | Done |
| 2 | Build the company-level table, success label and features | `analysis/prep.py`, `output/entry_rounds.csv` | Done |
| 3 | Cohort survival analysis (RQ1) | `fig1_km_by_cohort.png`, `km_by_cohort.csv` | Done |
| 4 | Group success rates with confidence intervals; logistic regression with year fixed effects and FDR correction (RQ2) | `raw_success_rates.csv`, `odds_ratios.csv`, `fig2_odds_ratios.png` | Done |
| 5 | Predictive models with out-of-time validation (RQ3) | `model_performance.csv`, `feature_group_auc.csv`, `fig3_lift.png` | Done |
| 6 | Sector momentum and theme trends (RQ4) | `sector_momentum.csv`, `fig4_sector_momentum.png`, `fig5_themes.png` | Done |
| 7 | Y Combinator outcome analysis by batch, industry, tags, location and team size; check the proxy against real status for the matched companies (RQ5) | `yc_groups.csv`, `yc_effects.csv` (incl. exit among resolved), `matched_status.csv` | Done |
| 8 | Add the federal funds rate at the entry month and its change over the following 24 months; test whether it replaces the year effects (RQ6) | `rate_models.csv`, `rate_effects.csv` | Done |
| 9 | Robustness: 24-month window, "any follow-on round" label, rung-only label (no 2× rule), seed-only subsample | `funding_effects.csv`, `replay_metrics.csv` | Done |
| 9b | Entry cleaning (merged domains, same-day split rounds) and category × period trend tests (RQ1, RQ4) | `data_audit.json`, `category_trend_rates.csv`, `category_trend_tests.csv`, `fig5_category_trends.png` | Done |
| 10 | Synthesis: founder recommendations, limitations, final report and slides | Report Section VII (supported guidance / what the data cannot answer) done; slides to do | In progress |

## 6. Findings to date

Figures from `analysis/complete.py`, after the cleaning described in the README.

1. **RQ1.** The 36-month step-up rate fell from 44% (2019–20 entrants) to 32% (2021) and 21–22% (2022–23). Every stage, sector and region fell. No category × period interaction passes FDR in any of 8 specifications (2 labels × 2 windows × 2 splits). The smallest q is 0.13: AI themes under the 2023 split, and stage at 36 months.
2. **RQ2.** Significant after correction, with year, stage, sector, region and theme controls: a lead investor with more prior deals (OR 1.24 per log unit), more investors (1.39), a larger round than peers (1.18 per doubling), and a younger company (0.95 per year). Stage and amount disclosure follow from how the label is defined. The count of earlier rounds and news counts are no longer used.
3. **RQ2.** Sector, region and keyword groups do not pass correction (q = 0.19, 0.12, 0.32).
4. **RQ3.** Out-of-time AUC is 0.63 (95% CI 0.59–0.68). Gradient boosting does no better (0.60). Predicted probabilities (48%) and the carried-forward historical rate (44%) far exceed the observed rate (21%). The report uses this to show why historical rates are scenarios, not forecasts.
5. **RQ4.** Energy & Environment roughly doubled its share of early-stage rounds, but its 24-month rate (20%, CI 14–28%) is not reliably above the 16% overall rate. AI mentions rose from 7% to 23% of announcements.
6. **RQ5.** Across all 2019–22 YC companies, 33.5% of consumer and 19.0% of B2B companies are inactive (adjusted OR 1.89, q = 0.004). Healthcare is less often inactive (OR 0.49) and mostly still active (80%). Among resolved companies only: B2B 47% exits vs Consumer 22% (OR 0.42, q = 0.044). SaaS and Marketplace do not pass correction. Location is not significant. These compare different YC-selected teams, not the effect of switching business model.
7. **RQ6.** The lagged federal funds rate adds almost nothing beyond the features. Entry-year effects carry the regime shift.

## 7. Risks and how we handle them

| Risk | Handling |
|---|---|
| Follow-on funding is not the same as business success | Validate against Y Combinator status (WP7); state the proxy clearly in every result |
| Survivorship: every company already raised a reported round | Restrict claims to "conditional on having raised"; use BLS/YC base rates for context |
| Results are associations, not causal effects | Phrase recommendations as associations; control for cohort, stage and age |
| The label's 2× rule favours companies with a disclosed, small entry amount | Rung-only label in WP9 |
| Funding regimes shift, so past patterns may not hold for five years | Out-of-time validation; model the rate climate (WP8); report rankings, not absolute probabilities |
| Small samples for sectors and cities | Pool related sectors; report confidence intervals; treat non-significant effects as undetermined |

## 8. Deliverables

1. Reproducible code (`analysis/`) and result tables and figures (`analysis/output/`).
2. Methodology document ([methodology.md](methodology.md)).
3. Final report and presentation with founder recommendations and limitations.
