# Methodology

This document describes the current analysis in the order the code runs it. The pipeline is:

1. `analysis/prep.py` builds the company table and flags bad round histories.
2. `analysis/complete.py` runs every analysis. Its tables go to `analysis/output/complete/`.
3. `analysis/complete_figures.py` draws the repository figures.
4. `doc/render_startup_funding_report.py` builds the report PDF (`output/pdf/`) and its LaTeX source (`output/latex/`) from those tables.

Every number in the report is read from the output tables. The original retrospective analysis (`analysis/analyze.py`) is summarized at the end. Its outputs, directly under `analysis/output/`, are no longer used.

**Research question.** How did follow-on funding vary across startup categories and entry cohorts from 2019 to 2024, and what can founders learn from those patterns when planning their next round? The study covers startups that had already raised a reported early round.

## Step 1. Load the data

- **Funding rounds.** `data/fliar_funding_rounds/global_startup_funding_sample.csv`: 20,227 announced rounds for 11,853 companies, January 2019 to June 12, 2026.
  - The publisher sampled 25% of companies by a hash of the company key and kept every round of each sampled company.
  - The company identifier is `company_domain`. Rounds are sorted by company, date and amount.
  - Missing values: amount 17.1%, lead investor 18.7%, city 1.2%, sector 0.8%. The stage is "Undisclosed" for 37% of rounds.
- **End of observation.** The last announcement date in the file, June 12, 2026, is the administrative censoring date.
- **Y Combinator directory.** `data/yc_companies/companies/all.json`, from yc-oss/api: 6,391 companies, each with a current status (Active, Inactive, Acquired, Public), industry, sub-industry, tags, regions and team size. It is a 2026 snapshot with no event dates.
- **Federal funds rate.** `data/fred_fed_funds_rate/FEDFUNDS.csv`, the monthly effective rate.
- **Audit record.** `data_audit.json` records:
  - SHA-256 hashes of all three inputs
  - package versions
  - the random seed (225)
  - the cleaning counts from Step 3

## Step 2. Stage ladder and entry round

- **Stage ladder.** Each stage maps to a numeric rung:

  | Stage | Rung |
  |---|---|
  | Pre-seed, Angel, Crowdfunding | 0 |
  | Seed | 1 |
  | Pre-Series A | 1.5 |
  | Series A | 2 |
  | Pre-Series B | 2.5 |
  | Series B | 3 |
  | … | … |
  | Series H | 9 |

  Debt, grants, strategic, bridge, convertible-note, Growth / PE and undisclosed-stage rounds have no rung.
- **Entry round.** A company's first observed round whose stage is Pre-seed, Angel, Seed, Pre-Series A or Series A. If several rounds share that date, the one with the smallest disclosed amount is the entry. This gives 5,590 candidate companies, one row each.

## Step 3. Clean the entry cohort

The source links rounds to companies automatically. It sometimes merges unrelated firms that share a name under one domain, and it sometimes splits one press release into several rounds on the same date. `prep.entry_flags()` flags two patterns, and `complete.py` drops the flagged companies:

| Flag | Rule | Dropped |
|---|---|---|
| Prior late stage | A Series B or later (rung ≥ 3) or Growth / PE round is dated before the entry round | 58 |
| Same-day higher stage | A round with a higher rung, or a Growth / PE round, is announced on the entry date | 213 |

The two flags overlap. Together they drop 267 companies, leaving **5,323 entry companies**.

## Step 4. Outcome labels

For an entry round on date $t_0$ with rung $r_0$ and amount $a_0$, a strictly later round with rung $r$ and amount $a$ counts toward three labels:

| Label | A later round qualifies if |
|---|---|
| **Step-up** (main) | $r > r_0$ or $a \ge 2a_0$ |
| **Rank-only** | $r > r_0$ |
| **Any follow-on** | It exists |

For each label we record the date of the first qualifying round. With horizon $h$ months,

$$Y_h = \mathbb{1}\{\text{first qualifying round} \le t_0 + h\}.$$

- **Complete windows only.** A company is labelled at horizon $h$ only if $t_0 + h \le$ June 12, 2026. For 36 months that means 3,686 companies (entries through mid-2023); for 24 months, 4,454 (entries through mid-2024).
- **Why the rank-only label matters.** The doubling rule needs both amounts disclosed, so disclosure changes how a company can qualify. Pre-seed also has more rungs above it than Series A. The main results are repeated with the rank-only label.
- **What the label is not.** A step-up is not profit, survival or an exit. A profitable company that never raises again and a company that shuts down both have $Y = 0$.

## Step 5. Entry features

Every feature uses only information dated strictly before the entry date.

| Feature | Definition |
|---|---|
| Round size vs. peers | $\log_2(a_0 / m)$, where $m$ is the expanding median of disclosed amounts for the same stage announced strictly before $t_0$. Clipped to $[-4, 4]$; 0 when the amount is missing |
| Amount disclosed | 1 if $a_0$ is reported |
| Investor count | $\log(1 + \text{named investors})$ |
| Has lead | 1 if a lead investor is named |
| Lead experience | $\log(1 + \text{rounds the same lead investor led on earlier dates})$ |
| Company age | Entry year minus founding year, clipped to $[0, 15]$ |
| Stage | Indicators; reference Seed |
| Sector | Related publisher labels pooled (for example "Energy", "Energy Tech", "Environment" and "Environment Tech" become "Energy & Environment"); missing becomes "Other"; reference Enterprise Applications |
| Region | Countries grouped into 12 regions, including "Other"; reference US |
| Theme flags | Twelve 0/1 regular-expression matches on the announcement sentence and company name: AI, SaaS/software, platform, marketplace, B2B, consumer brand, hardware, bio, financial, crypto, climate, data/security |

**Excluded features.**

- **Earlier-round count.** After cleaning, the earlier rows are almost all undisclosed-stage rounds, so the count reflects how the source scraped a company rather than its history.
- **Cumulative news mentions.** This is a 2026 snapshot, not known at entry.

## Step 6. Cohort rates (RQ1)

- **Fixed-window rates.** For each entry year and each horizon (12, 24 and 36 months), we report the step-up rate $\hat p = k/n$ among companies with a complete window. Each comes with a 95% Wilson score interval:

  $$\frac{\hat p + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat p(1-\hat p)}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}}, \qquad z = 1.96.$$

  Every cohort in a comparison has the same observation window, so the comparison is like for like. Output: `cohort_rates.csv`.
- **Kaplan–Meier curves.** We draw one curve per entry year (2019–2024) for time to the first step-up at any horizon. Companies are censored at the end of observation:

  $$\hat F(t) = 1 - \prod_{t_i \le t}\left(1 - \frac{d_i}{n_i}\right).$$

  Each curve stops where fewer than 20 companies remain under follow-up. Output: `fig1_cohorts.png`.

## Step 7. Category × time trends (RQ1, RQ4)

This step tests whether the change in step-up rates differed by category.

- **Categories.**
  - Stage: three groups (pre-seed / angel, seed / pre-A, Series A).
  - Sector and region: levels with fewer than 40 entries in either period are pooled into "Other". The pooling is set once, on the widest sample, so every specification uses the same groups.
  - Ten announcement themes.
- **Specifications.** Two labels (step-up, rank-only) × two horizons (24 and 36 months) × two period splits:
  - main: 2019–21 vs. 2022+
  - sensitivity: 2019–22 vs. 2023+

  That makes 8 specifications. The main one is step-up, 24 months, 2022 split.
- **Rates.** Each category gets a rate with a Wilson interval, by entry year and by period. Output: `category_trend_rates.csv`.
- **Interaction test.** For each category dimension (jointly) and each theme, we compare two logistic models with a likelihood-ratio test. Both have entry-year fixed effects and the category; the larger one adds a category × late-period interaction:

  $$\text{logit}\,P(Y=1) = \gamma_{\text{year}} + \beta^\top c \;\;\text{vs.}\;\; \gamma_{\text{year}} + \beta^\top c + \delta^\top (c \times \text{late}).$$

  - For themes we also report the odds ratio in each period, with 95% intervals.
  - A theme with fewer than 3 late-period step-ups is marked not estimable.
  - Benjamini–Hochberg correction is applied within each specification.
  - Output: `category_trend_tests.csv`.
- **Deal flow vs. outcomes.**
  - Each sector's share of early-stage announcements is compared between 2019–21 and July 2024–June 2026.
  - That change is set against the sector's 24-month step-up rate among 2022–24 entrants (sectors with at least 40 entries).
  - Theme shares of announcements are tracked by year.
  - Outputs: `sector_momentum.csv`, `theme_shares.csv`.

## Step 8. Adjusted associations (RQ2)

For each label variant, a logistic regression is fitted by maximum likelihood on companies with a complete window:

$$\log\frac{P(Y=1 \mid x)}{1 - P(Y=1 \mid x)} = \beta_0 + \beta^\top x + \gamma_{\text{year}}.$$

- **Features.** All Step 5 features plus entry-year fixed effects (reference 2021). Sectors with fewer than 100 labelled companies are pooled into "Other".
- **Reported for each term:** the odds ratio $e^{\beta_j}$, its 95% Wald interval, the Wald p-value, and a Benjamini–Hochberg q-value within each model.
- **Group tests.** For the main label, a likelihood-ratio test drops each group of terms jointly: sector, region, keywords, entry year. The four p-values are corrected together. Outputs: `funding_effects.csv`, `funding_group_tests.csv`.
- **Reading the terms.** The report labels terms that pass correction as either *entry characteristics* or *label mechanics*. Label mechanics are stage and amount disclosure, which follow from how the outcome is defined. All results are associations: experienced investors and larger rounds partly reflect company quality that we cannot observe.

## Step 9. Historical rates as forecasts (RQ3)

This step asks whether the past can forecast later cohorts, using only information that was available at the time.

- **Monthly replay.**
  - For each month from July 2022 to June 2023, a model is trained on every company whose whole 36-month window closed before that month. It then scores the companies entering that month.
  - The first model trains on 285 companies and the last on 824. 801 test companies are each scored once.
  - Assertions check that no training outcome postdates the test month and that no company is in both sets.
- **Models.**
  - Historical-rate baseline: the training set's step-up rate.
  - L2 logistic regression ($C = 0.1$) on standardized numeric features and one-hot categories.
  - Histogram gradient boosting: depth 3, learning rate 0.05, 200 iterations, L2 penalty 1.0, no early stopping.
  - Within each month, sectors with fewer than 20 training companies are pooled into "Other".
- **Feature-group runs.** The logistic model is refit on single feature groups: round and investors, stage and age, sector, region, keywords. A further run adds the two-month-lagged federal funds rate.
- **Metrics.**
  - AUC, with a 95% interval from 1,000 bootstrap resamples of whole test months.
  - The paired AUC difference against the full logistic model, on the same resamples.
  - Brier loss.
  - Mean predicted rate against the observed rate.
  - Observed rate in the top predicted decile.
- **Robustness.** Logistic replay is repeated for the 24-month step-up, any follow-on, rank-only and seed-only variants.
- **Outputs:** `replay_predictions.csv`, `replay_metrics.csv`, `variant_rates.csv`. `training_summary.csv` and `training_correlations.csv` describe the first training set.
- **Reading.** The training cohorts are mostly 2019–20 entrants. The models predicted 48% for a cohort that realized 21%, and carrying the historical rate forward predicted 44%. Rankings transfer across periods (AUC 0.63); probability levels do not. The report therefore treats past rates as planning scenarios, not forecasts.

## Step 10. Funding climate (RQ6)

- **Rate variables.** Each entry gets:
  - the effective federal funds rate in its entry month;
  - the rate two months earlier, known at entry;
  - the realized change over the next 24 months, which is not known at entry.
- **Models.** Six logistic specifications on the 36-month sample, global and US-only. They combine the features with entry-year effects, the lagged rate, and the realized rate path. Standard errors are clustered by entry month.
- **Comparison.** Fit is compared by AIC and by deviance reduction against features alone. Outputs: `rate_models.csv`, `rate_effects.csv`.
- **Result.** The lagged rate adds almost nothing. The realized path tracks the cohort effect but uses information from after entry, so it describes the downturn without being able to forecast it.

## Step 11. Y Combinator real outcomes (RQ5)

- **Sample.** Batches from 2019–2022, 2,162 companies, chosen so outcomes have had time to appear. Acquired and Public are combined.
- **Groups.**
  - Industries with fewer than 60 companies are pooled into "Other". The reference is B2B.
  - Location is "US / Canada" (any region in the US or Canada), "International", or "Other / remote". The reference is International.
  - Tags held by at least 100 companies become indicators.
- **Snapshot leakage.** The directory reflects 2026, not the time of the batch. Surviving companies add the AI tag and grow their teams. So the **AI tag** is kept only in the descriptive tables, and **current team size** is not used at all.
- **Full cohort (reported first).**
  - Each industry, sub-industry, location and tag gets its share of companies that are acquired or public, inactive, or still active, with Wilson intervals.
  - Logistic models of $P(\text{Inactive})$ and $P(\text{Acquired or public})$ over all companies have batch fixed effects, industry, location and tags. BH correction is applied within each model.
- **Resolved companies only.** Following the plan's original definition, still-active companies are treated as undecided. Among the 695 acquired, public or inactive companies:
  - the exit share for each group gets a Wilson interval;
  - a logistic model of exit vs. shutdown uses the same covariates.
- **Interpretation.** These compare different YC-selected teams. They describe risk by category, not what would happen if a team changed its business model.
- **Outputs:** `yc_by_year.csv`, `yc_groups.csv`, `yc_effects.csv`.
- **Proxy check.**
  - Matching: YC websites and funding-data domains are normalized (lower case, no scheme, no `www.`). Only hosts that are unique on both sides are matched one to one.
  - Among the 134 matches with a complete 36-month window, the step-up label is cross-tabulated against YC status.
  - For the 37 acquired, public or inactive companies we report a conditional odds ratio with an exact interval and Fisher's exact test.
  - Output: `matched_status.csv`.

## Step 12. Figures and report

- **Repository figures** (`analysis/output/complete/`):
  - `fig1_cohorts.png`: Kaplan–Meier curves and cohort rates.
  - `fig2_replay.png`: replay lift and calibration.
  - `fig3_market.png`: deal flow vs. step-up rate.
  - `fig4_yc_rates.png`: YC status by batch and funding-climate fit.
  - `fig5_category_trends.png` and `fig5b_category_trends_rank_only.png`: rates by year, stage and theme at 24 and 36 months. Points with fewer than 30 entries are hidden.
  - `fig6_sector_region_periods.png`: sector and region before vs. after 2022.
  - `fig7_yc_exit_share.png`: YC exit share among resolved companies.
- **Report.** `doc/render_startup_funding_report.py` builds the report as format-neutral blocks. It writes them both as the PDF and as IEEEtran LaTeX, with vector figures and an Overleaf zip, so the two always match. The `.tex` is regenerated on every run, so lasting edits belong in the renderer.

## Limitations

1. **Proxy outcome.** A step-up measures fundraising, not profit, survival or an exit. Only 37 companies link the funding label to real YC outcomes, too few to validate it.
2. **Selection.** Every funding-data company had already raised a reported round, and YC companies were selected by YC. Nothing here describes how to reach a first round or revenue, or whether to raise at all. That question needs data that follows companies from formation, including those that never raise, with an outcome such as five-year survival or revenue.
3. **Association, not causation.** Investor experience, syndicate size and round size partly reflect company quality that we cannot observe. The YC category differences compare different teams.
4. **Regime shift.** Models trained on earlier cohorts rank later companies modestly but badly overestimate their probability of raising again.
5. **Label mechanics.** Disclosure and the stage ladder shape who can qualify for a step-up. The rank-only label limits but does not remove this.
6. **Data quality.** Reported rounds only, with English-language and larger deals likely overrepresented. Some company linkage errors may remain after cleaning. Rounds before 2019 are not observed, so an entry round may not be a company's true first round. Sector labels come from the publisher's classifier, and themes are keyword matches on one sentence.
7. **Power.** Category × period interactions of moderate size cannot be distinguished from zero. The smallest q across the 8 specifications is 0.13.

## Original retrospective analysis

`analysis/analyze.py` was the first version, and its outputs sit directly under `analysis/output/`. `complete.py` replaced it. The original:

- used a fixed train/test split by year (2019–21 vs. 2022–mid 2023);
- set the end of data at June 30, 2026;
- computed peer medians over each full calendar year, which let later rounds in the same year leak in;
- used no entry cleaning, the earlier-round count, and news mentions;
- included founder "playbook" scenarios built on those features.

Those choices allowed look-ahead or artifacts, so they are not used in the report.
