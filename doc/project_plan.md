# Project plan

## 1. Goal

**Question.** How did follow-on funding vary across startup categories and entry cohorts from 2019 to 2024, and what can founders learn from those patterns when planning their next round?

The project began with a broader question: *if we open a startup in the next five years, what choices maximize the probability of success?* We narrowed it in December 2026 because of what the data can show:

- The funding data cover only startups that had already raised a reported round.
- Their outcome is follow-on funding, not survival or profit.

Answering the original question would need data that follows companies from formation, including those that never raise, with an outcome such as five-year survival or revenue. No such data is in scope.

## 2. Research questions

| # | Question | Answered by |
|---|---|---|
| RQ1 | How did the chance of raising a larger follow-on round change between the 2019 and 2024 entry cohorts? | Fixed-window cohort rates with Wilson intervals; Kaplan–Meier curves |
| RQ2 | Did that change differ by sector, region, entry stage or business theme? | Category × period interaction tests across 8 specifications, with Benjamini–Hochberg correction |
| RQ3 | Which characteristics known at the entry round go with raising again, after controlling for entry year? | Logistic regression with FDR correction, repeated for each label |
| RQ4 | Can historical rates or models forecast later cohorts? | Monthly replay trained only on closed outcome windows |
| RQ5 | Do growing sectors and themes also raise more often? | Deal-flow share vs. step-up rate |
| RQ6 | How do real exits and shutdowns compare across categories? | Y Combinator full-cohort and resolved-only analysis; proxy check on matched companies |
| RQ7 | How much of the change over time does the interest-rate climate explain? | Federal funds rate covariates |

## 3. Data

| Dataset | Folder | Size | Role |
|---|---|---|---|
| Fliar Global Startup Funding Rounds 2019–2026 (25% company sample) | `data/fliar_funding_rounds/` | 20,227 rounds, 11,853 companies, through June 12, 2026 | Main dataset. Every round for each sampled company, with stage, amount, sector, country, city, founding year, lead investor, investor count and the announcement sentence. |
| Y Combinator company directory (yc-oss/api) | `data/yc_companies/` | 6,391 companies; 2,162 in 2019–22 batches | Real outcomes: Active 4,416, Inactive 1,109, Acquired 843, Public 23. Also industry, tags, location and team size. It is a 2026 snapshot. |
| FRED effective federal funds rate | `data/fred_fed_funds_rate/` | Monthly, 1954–Oct 2026 | Funding climate at entry |

**Known gaps.**

- **Funding data.**
  - There are no shutdowns, acquisitions, IPOs, revenues or profits, so the outcome is follow-on funding (Section 4).
  - There is no business-model column. Theme flags come from keyword matches on the announcement sentence.
  - The data are built from news, so unreported rounds are missing and coverage favours larger, English-language deals. Rounds before 2019 are not observed.
  - The automated company linker sometimes merges unrelated firms or splits one press release into several rounds. Section 4 says how we clean this.
- **YC data.** Tags and team size reflect 2026, not the time of the batch.
- **Linking the two.** After domain normalization, 196 entry companies match a YC company one to one. 134 have a complete 36-month window, and 37 of those are acquired, public or inactive. The two datasets are therefore analysed separately.
- **Not used.** The full funding dataset (80,911 rounds) and valuations need the publisher's paid API. They are out of scope.

## 4. Definitions

- **Entry round.** A company's first observed Pre-seed, Angel, Seed, Pre-Series A or Series A round. There are 5,590 candidates.
- **Cleaning.** We drop two kinds of companies, 267 in total, leaving 5,323:
  - 58 with a Series B or later (or Growth / PE) round before the entry;
  - 213 with a higher-stage round on the entry date.
- **Funding outcome.** A *step-up* is a later round at a higher stage, or with a disclosed amount at least twice the entry amount, within 36 months (main) or 24 months. Two variants are always reported alongside it:
  - *rank-only*: higher stage only, because the doubling rule needs disclosed amounts;
  - *any follow-on*.

  A company is labelled only if its whole window is observed: 3,686 companies at 36 months, 4,454 at 24 months.
- **Y Combinator outcome.**
  - For all companies we report shares acquired or public, inactive, and still active, with adjusted odds of being inactive.
  - As a second view, among *resolved* companies only (acquired, public or inactive), we report exits vs. shutdowns, with still-active companies treated as undecided.

## 5. Work packages

All current results come from `analysis/complete.py`. Its tables and figures are in `analysis/output/complete/`. `doc/methodology.md` gives the step-by-step methods.

| WP | Task | Output | Status |
|---|---|---|---|
| 1 | Profile the funding data; build the company table, labels and entry features | `analysis/prep.py`, `data_audit.json` | Done |
| 2 | Clean the entry cohort: merged domains and same-day split rounds; drop the earlier-round count and news mentions as features | `prep.entry_flags()`, `data_audit.json` | Done |
| 3 | Cohort rates and Kaplan–Meier curves (RQ1) | `cohort_rates.csv`, `fig1_cohorts.png` | Done |
| 4 | Category × time trends: 2 labels × 2 horizons × 2 period splits (RQ2) | `category_trend_rates.csv`, `category_trend_tests.csv`, `fig5_category_trends.png`, `fig5b_category_trends_rank_only.png`, `fig6_sector_region_periods.png` | Done |
| 5 | Adjusted associations with FDR correction, for every label variant (RQ3) | `funding_effects.csv`, `funding_group_tests.csv` | Done |
| 6 | Monthly forecast replay and feature-group comparison (RQ4) | `replay_predictions.csv`, `replay_metrics.csv`, `fig2_replay.png` | Done |
| 7 | Deal-flow momentum and theme shares (RQ5) | `sector_momentum.csv`, `theme_shares.csv`, `fig3_market.png` | Done |
| 8 | YC outcomes: full cohort, resolved-only and proxy check, excluding the leaked AI tag and team size (RQ6) | `yc_by_year.csv`, `yc_groups.csv`, `yc_effects.csv`, `matched_status.csv`, `fig4_yc_rates.png`, `fig7_yc_exit_share.png` | Done |
| 9 | Federal funds rate models (RQ7) | `rate_models.csv`, `rate_effects.csv` | Done |
| 10 | Robustness: 24-month window, any follow-on, rank-only label, seed-only subsample | `funding_effects.csv`, `replay_metrics.csv`, `variant_rates.csv` | Done |
| 11 | Report: 4-page PDF and matching LaTeX from one renderer, with founder takeaways and scope limits | `doc/render_startup_funding_report.py`, `output/pdf/`, `output/latex/` | Done; revised as feedback comes in |
| 12 | Documentation | `README.md`, `doc/methodology.md`, this plan | Done |

## 6. Findings

Figures from `analysis/complete.py` after cleaning.

1. **RQ1.**
   - Among companies with a full three-year window, 248 of 569 entrants in 2019 stepped up (43.6%), against 224 of 1,095 in 2022 (20.5%).
   - The rates for 2019–20 and 2022–23 entrants are 43% and 21%.
   - Entry year dominates the regression (likelihood ratio 213, vs 17 for sector).
2. **RQ2.**
   - Every stage, sector and region fell.
   - No category × period interaction passes FDR in any of the 8 specifications. The smallest q is 0.13: AI themes under the 2023 split (odds ratio 0.80 → 1.60), and stage at 36 months.
   - These shifts are suggestive, not established.
3. **RQ3.**
   - Significant after correction, with year, stage, sector, region and theme controls: a lead investor with more prior deals (OR 1.24 per log unit), more investors (1.39), a larger round than peers (1.18 per doubling), and a younger company (0.95 per year).
   - Stage and amount disclosure also pass, but they follow from how the label is defined.
   - Sector, region and keyword groups do not pass (q = 0.19, 0.12, 0.32).
   - All of these are associations that partly reflect company quality.
4. **RQ4.**
   - Models trained on closed windows (mostly 2019–20 entrants) predicted a 48% step-up rate for 801 entrants from July 2022 to June 2023; 21% stepped up.
   - Carrying the historical rate forward predicted 44%.
   - The models rank companies within a cohort (AUC 0.63, 95% CI 0.59–0.68; gradient boosting 0.60), but their probabilities do not transfer across the 2022 shift.
5. **RQ5.**
   - Energy & Environment roughly doubled its share of early-stage rounds, but its 24-month rate (20%, CI 14–28%) is not reliably above the 16% overall rate.
   - AI mentions rose from 7% to 23% of announcements without a reliable gain in step-up rates.
6. **RQ6.**
   - Across all 2019–22 YC companies, 33.5% of consumer and 19.0% of B2B companies are inactive (adjusted OR 1.89, q = 0.004).
   - Healthcare is less often inactive (OR 0.49), and 80% are still active.
   - Among resolved companies only, B2B companies exited in 47% of cases and consumer companies in 22% (OR 0.42, q = 0.044). SaaS and Marketplace do not pass correction.
   - Location is not significant.
   - These compare different YC-selected teams, not the effect of switching business model.
   - Proxy check: the 37 matched terminal companies point the expected way (OR 5.1, 95% CI 0.55–255), but they are too few to validate the step-up label.
7. **RQ7.** The lagged federal funds rate adds almost nothing beyond the features (deviance reduction 0.06). The realized rate path tracks the cohort effect but uses information from after entry.

## 7. Risks and how we handle them

| Risk | Handling |
|---|---|
| Follow-on funding is not business success | Narrowed question (Section 1). The YC outcomes are reported alongside, and the proxy check's limits are stated. The report lists what the data cannot answer. |
| Survivorship: every company already raised, and YC companies were selected | Claims are limited to "conditional on having raised". No advice on reaching a first round. |
| Results are associations, not causal effects | Takeaways are framed as risks to plan for, not levers. YC comparisons are described as different teams. |
| Label mechanics: the doubling rule and the stage ladder | Rank-only label reported with every result. Stage and disclosure terms are marked as label mechanics. |
| Data errors in the funding source | Entry cleaning (WP2), with counts in `data_audit.json`. Scraping-dependent features removed. |
| Snapshot leakage in YC fields | AI tag kept only in descriptive tables; team size not used. |
| Regime shifts | Monthly replay on closed windows only. Past rates presented as planning scenarios, not forecasts. |
| Small samples and many tests | Pooled sectors and regions, Wilson intervals, Benjamini–Hochberg correction within each family, and 8 trend specifications. Non-significant shifts are reported as undetermined. |

## 8. Deliverables

1. Reproducible code (`analysis/`) and result tables and figures (`analysis/output/complete/`). Input hashes and package versions are in `data_audit.json`.
2. Methodology document ([methodology.md](methodology.md)).
3. Final report: `output/pdf/startup_funding_analysis.pdf` (4 pages) and its LaTeX source in `output/latex/` (with an Overleaf zip). Both are regenerated together by `doc/render_startup_funding_report.py`. The project has no presentation.
