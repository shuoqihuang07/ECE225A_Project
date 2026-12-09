# Methodology

This document describes each step of the analysis in the order the code runs it. Steps 1–9 are implemented in `analysis/prep.py` and `analysis/analyze.py`. Steps 10–12 are planned.

## Step 1. Load the funding rounds

- Source: `data/fliar_funding_rounds/global_startup_funding_sample.csv`, 20,227 rounds for 11,853 companies, announced January 2019 to June 2026.
- The file is a 25% sample of companies chosen by a hash of the company key. It keeps **every** round of each sampled company, so each company's funding history is complete within the observation period.
- Rounds are sorted by company and announcement date. The company identifier is `company_domain`.
- Missing values: amount 17%, lead investor 19%, city 1%, sector under 1%.

## Step 2. Define the unit of analysis

- **Stage ladder.** Stages are mapped to numeric rungs: Pre-seed, Angel and Crowdfunding = 0; Seed = 1; Pre-Series A = 1.5; Series A = 2; Series B = 3; and so on to Series H = 9. Debt, grants, strategic and undisclosed-stage rounds have no rung.
- **Entry round.** For each company, the first observed round whose stage is Pre-seed, Angel, Seed, Pre-Series A or Series A. This gives 5,590 companies.
- One company contributes one observation, so observations are independent.

## Step 3. Define the success label

For an entry round on date $t_0$ with rung $r_0$ and amount $a_0$, a later round with rung $r$ and amount $a$ is a **step-up** if

$$r > r_0 \quad \text{or} \quad a \ge 2a_0 .$$

The label is

$$Y = \mathbb{1}\{\text{at least one step-up round is announced in } (t_0,\ t_0 + 36\text{ months}]\}.$$

- The amount rule lets rounds with an undisclosed stage count when they are clearly larger.
- **Censoring.** The data ends on 30 June 2026. Only companies with $t_0 \le$ 30 June 2023 have a complete 36-month window. These 3,926 companies form the labelled set; 32.3% of them succeed.
- For survival analysis we also record the number of days to the first step-up at any horizon, and the number of days each company is observed.

## Step 4. Build features known at the entry round

Every feature uses only information available on the entry date, to avoid look-ahead.

| Feature | Definition |
|---|---|
| Round size vs peers | $\log_2(a_0 / \text{median amount of the same stage and year})$, clipped to $[-4, 4]$; 0 when the amount is missing |
| Amount disclosed | 1 if the amount is reported |
| Investor count | $\log(1 + \text{number of named investors})$ |
| Has lead | 1 if a lead investor is named |
| Lead experience | $\log(1 + \text{rounds in the data led by the same investor before } t_0)$ |
| News coverage | $\log(1 + \text{articles that reported the round})$ |
| Company age | Entry year minus founding year, clipped to $[0, 15]$ |
| Prior rounds | Number of earlier non-early rounds of the company in the data |
| Stage | Indicator variables; reference = Seed |
| Sector | Related labels pooled (for example "Energy", "Energy Tech", "Environment", "Environment Tech" become "Energy & Environment"); groups under 120 labelled companies become "Other"; reference = Enterprise Applications |
| Region | Countries grouped into 12 regions (including "Other"); reference = US |
| Business-model flags | Twelve 0/1 flags from regular-expression matches on the announcement sentence and company name: AI, SaaS/software, platform, marketplace, B2B, consumer brand, hardware, bio, financial, crypto, climate, data/security |

## Step 5. Survival analysis by entry cohort

Recent cohorts are right-censored, so a simple success rate would understate them. We use the Kaplan–Meier estimator. With distinct event times $t_i$, $d_i$ step-ups at $t_i$ and $n_i$ companies still at risk just before $t_i$,

$$\hat S(t) = \prod_{t_i \le t}\left(1 - \frac{d_i}{n_i}\right), \qquad \hat F(t) = 1 - \hat S(t).$$

$\hat F(t)$ is the estimated share of a cohort that has raised a step-up round by time $t$. We plot one curve per entry year, 2019–2024.

## Step 6. Group success rates with confidence intervals

For each sector, region, city, stage and keyword flag with at least 60 labelled companies, we report the success rate $\hat p = k/n$ with a 95% **Wilson score interval**:

$$\frac{\hat p + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat p(1-\hat p)}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}}, \qquad z = 1.96 .$$

The Wilson interval behaves better than the normal approximation for small groups and for rates far from 50%. These rates are descriptive only, because groups differ in cohort mix.

## Step 7. Inference with logistic regression

To separate each feature's association from the others and from the cohort effect, we fit

$$\log\frac{P(Y=1 \mid x)}{1 - P(Y=1 \mid x)} = \beta_0 + \beta^\top x + \gamma_{\text{year}}$$

by maximum likelihood on the 3,926 labelled companies, where $\gamma_{\text{year}}$ is a fixed effect for the entry year (reference 2021).

- We report the odds ratio $e^{\beta_j}$, its 95% Wald confidence interval, and the Wald p-value for $H_0: \beta_j = 0$.
- **Multiple testing.** The model tests 52 coefficients, so we control the false discovery rate at 5% with the **Benjamini–Hochberg** procedure: sort the p-values $p_{(1)} \le \dots \le p_{(m)}$ and reject the hypotheses up to the largest $k$ with $p_{(k)} \le \frac{k}{m}\,0.05$.
- An effect is called significant only if it passes this correction.

## Step 8. Prediction with out-of-time validation

A random train/test split would let the model learn each year's funding climate. To imitate real forecasting we split by time.

- **Train:** entry years 2019–2021 (2,409 companies). **Test:** entry years 2022–mid 2023 (1,517 companies).
- The entry year is **not** a feature, because a future year's effect is unknown at prediction time.
- **Models:** L2-regularized logistic regression on standardized features ($C = 0.1$), and gradient-boosted trees (depth 3, learning rate 0.05, 200 iterations).
- **Metrics on the test set:**
  - AUC, the probability that a randomly chosen success is ranked above a randomly chosen failure. A 95% interval comes from 1,000 bootstrap resamples of the test set.
  - Brier score, $\frac{1}{n}\sum_i (\hat p_i - y_i)^2$.
  - Decile lift: the actual success rate in each tenth of companies ordered by predicted probability.
  - Calibration: the mean predicted probability compared with the actual rate.
- **Where the signal lives.** We refit the logistic model on one feature group at a time (round and investors; stage and age; sector; location; keywords) and report each group's test AUC. We also compute permutation importance: the drop in test AUC when one feature's values are shuffled (30 repeats).

## Step 9. Market direction

- **Sector momentum.** For each sector, the share of all early-stage rounds in 2019–21 is compared with its share in July 2024–June 2026; we report the percentage change in share.
- **Recent graduation rate.** For companies entering between January 2022 and June 2024, the share with a step-up within 24 months, with Wilson intervals. The shorter window keeps recent entrants fully observed.
- The two measures are plotted against each other to show sectors that are both growing and graduating above average.
- **Themes.** The share of early-stage announcements matching each keyword flag is tracked by year.
- **Scenarios.** The logistic model is refit on all labelled companies and used to compute the predicted probability for concrete founder profiles (baseline, stronger round, weak profile).

## Step 10. Planned: Y Combinator outcome analysis

- Source: `data/yc_companies/companies/all.json`, 6,391 companies with status Active, Inactive, Acquired or Public.
- Restrict to batches old enough for outcomes to appear (for example 2019–2022), and model two outcomes: $P(\text{Inactive})$ and $P(\text{Acquired or Public})$.
- Predictors: batch year, industry and sub-industry, tags (business model), location, team size.
- Same tools as Steps 6–7: Wilson intervals, logistic regression with batch fixed effects, Benjamini–Hochberg correction.
- **Proxy check.** Companies are matched to the funding data by normalized website domain (290 matches, 144 labelled). We compare the step-up label with the real status using a contingency table and Fisher's exact test. Early counts: 49 of 106 Active, 9 of 26 Acquired and 2 of 12 Inactive companies raised a step-up round.

## Step 11. Planned: funding climate

- Source: `data/fred_fed_funds_rate/FEDFUNDS.csv`.
- Add the federal funds rate in the entry month and its change over the following 24 months.
- Refit the Step 7 model with these in place of the year fixed effects and compare fit using a likelihood-ratio test and AIC. If the rate variables capture most of the year effect, the model can be applied to future years under an assumed rate path.

## Step 12. Planned: robustness checks

Repeat Steps 7–8 with: a 24-month window; the label "any follow-on round"; a rung-only label without the 2× amount rule; and the Seed-only subsample. Conclusions that change across these variants will be reported as fragile.

## Limitations

1. **Proxy outcome.** A follow-on round is not profit, exit or survival.
2. **Label artefacts.** The 2× rule can only fire when the entry amount is disclosed, which inflates the "amount disclosed" effect. Pre-seed rounds have more rungs above them than Series A rounds, which favours earlier stages.
3. **Selection.** Every company has already raised a round that was reported in the news. Nothing here describes how to get the first round.
4. **Association, not causation.** Coverage, lead experience and round size partly reflect company quality that we cannot observe.
5. **Regime shift.** The model trained on 2019–21 predicted 41% on average for a test cohort that realized 21%. Rankings transfer across periods; probability levels do not.
6. **Left truncation.** Rounds before 2019 are not observed, so an "entry round" may not be a company's true first round. Company age partly accounts for this.
7. **Sample size.** With 3,926 labelled companies, sector and location effects of moderate size cannot be distinguished from zero.
8. **Classifier noise.** Sector labels come from the publisher's classifier, and the business-model flags are keyword matches on a single sentence.
