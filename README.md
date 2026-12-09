# Follow-On Funding Across Startup Categories (ECE 225 project)

**Question.** How did follow-on funding vary across startup categories and entry cohorts from 2019 to 2024, and what can founders learn from those patterns when planning their next round? The study covers startups that had already raised a reported early round. The project began with a broader question: what maximizes a new startup's chance of success? Answering that would need data that follows companies from formation, including those that never raise, with an outcome such as five-year survival or revenue.

The [report draft](output/pdf/startup_funding_analysis.pdf) (4 pages) answers two questions:

- **Q1:** How did the chance of raising a larger round change from 2019 to 2024 across sector, region, entry stage and business theme?
- **Q2:** What goes with raising again, how do Y Combinator exits and shutdowns compare across categories, and what can a founder act on?

It shows what happens when a historical rate is used as a forecast. It ends with two tables: guidance the data supports, centered on planning the next round under an easier and a harder funding scenario, and questions the data cannot answer. The draft is AI-assisted working material for the course's own-work write-up.

## Results

- **Cleaning.**
  - 267 of 5,590 candidate entry companies were dropped. In 58, a Series B or later round predates the entry round. In 213, a higher-stage round shares the entry date. Both usually come from merged company records or split press releases.
  - 5,323 entries remain. 3,686 have a complete 36-month window and 4,454 a complete 24-month window.
  - Three fields are not used:
    - the count of earlier rounds, because the remaining earlier rows almost all have an undisclosed stage;
    - cumulative news mentions, a 2026 snapshot;
    - YC's AI tag and current team size, because both partly record survival.
- **Q1: the decline was broad.**
  - The 36-month step-up rate fell from 44% (2019) and 43% (2020) to 21% (2022) and 22% (early 2023).
  - Every stage group, sector and region with enough entries fell.
  - The category × period tests were run 8 ways: step-up or higher-stage-only label, 24- or 36-month window, and a 2022 or 2023 split. No interaction passed FDR correction in any of them. The smallest q per specification ranged from 0.13 to 0.95.
  - AI-themed entrants moved from below to above the average rate (odds ratio 0.80 → 1.60 with a 2023 split, raw p = 0.010), but q = 0.13.
  - Series A entrants fell more than pre-seed entrants (q = 0.13 at 36 months).
- **Q2: funding data.**
  - Associated with a step-up, controlling for year, stage, sector, region and themes: an experienced lead (OR 1.24), more investors (1.39), a larger round than peers (1.18 per doubling) and a younger company (0.95 per year).
  - Stage and amount disclosure also pass correction, but they follow from how the label is defined. Every result is repeated with a higher-stage-only label.
  - Sector, region and keywords added little as groups (q = 0.19, 0.12, 0.32). Entry year dominated (likelihood ratio 213, vs 17 for sector).
- **Q2: Y Combinator outcomes.**
  - Across all 2,162 companies from 2019–22 batches, 33.5% of consumer companies (n = 260) are inactive vs 19.0% of B2B companies (n = 993). The adjusted OR for being inactive is 1.89 (q = 0.004).
  - Healthcare companies are less often inactive (OR 0.49), and 80% are still active, which points to longer timelines.
  - These are different YC-selected teams, so the comparison describes risk by category, not what would happen if a team switched customers.
  - Among the 695 resolved companies only (still-active ones set aside), consumer companies exited in 22% of cases vs 47% for B2B (OR 0.42, q = 0.044). SaaS (52%) and marketplace (17%) do not pass correction.
- **Historical rates as forecasts.**
  - Monthly models trained only on companies whose windows had closed (mostly 2019–20 entrants) predicted a 48% step-up rate for 801 entrants from July 2022 to June 2023. 21% stepped up.
  - Carrying the historical rate forward was just as far off (44%).
  - The features rank companies within a cohort (AUC 0.631, 0.588–0.684) but give no usable probabilities after the 2022 shift. The report therefore treats the 43% (2019–20) and 21% (2022–23) rates as planning scenarios, not forecasts.
- **Proxy check.** Only 37 YC companies that match the funding data have reached a terminal status. The step-up label points the right way (OR 5.1) but is not significant (95% CI 0.55–255).

## Folder layout

| Path | Contents |
|---|---|
| `data/fliar_funding_rounds/` | Main dataset: 20,227 funding rounds for 11,853 companies, Jan 2019–Jun 2026 (25% sample). Includes the publisher's report and the original zip. |
| `data/yc_companies/` | Clone of [yc-oss/api](https://github.com/yc-oss/api): 6,391 Y Combinator companies with status (Active, Inactive, Acquired, Public), industry, tags, team size and location. The file used is `companies/all.json`. |
| `data/fred_fed_funds_rate/` | Monthly effective federal funds rate from FRED (`FEDFUNDS.csv`), July 1954–October 2026. |
| `analysis/prep.py` | Builds the company-level table and the success label, and flags merged or split round histories (`entry_flags`). |
| `analysis/complete.py` | Main analysis: cleaned entry cohort, category × time trends for 2 labels × 2 horizons × 2 period splits (`category_trend_rates.csv`, `category_trend_tests.csv`), adjusted associations, time-ordered prediction check, YC outcomes. Figures come from `analysis/complete_figures.py`; `fig5`–`fig7` cover the category trends and YC exits. |
| `analysis/output/complete/` | Result tables, predictions, figures, input hashes, cleaning counts, and package versions. |
| `analysis/analyze.py` | Original retrospective analysis, with its outputs directly under `analysis/output/`. |
| `doc/render_startup_funding_report.py` | Builds the report from the result tables. It writes the PDF and the LaTeX source from the same content, and every number in the text is read from the tables. |
| `output/pdf/` | The report PDF. |
| `output/latex/` | LaTeX source of the same report (IEEEtran): `startup_funding_analysis.tex`, vector figures in `figures/`, and `startup_funding_analysis_latex.zip` for uploading to Overleaf. The renderer regenerates this folder on every run, so make lasting edits in the renderer rather than in the `.tex`. |
| `doc/methodology.md` | Step-by-step methods of the current analysis (`prep.py`, `complete.py`, the figures and the report), with output files, limitations, and a note on the original retrospective analysis. |
| `doc/project_plan.md` | Project plan, revised framing, work packages and findings to date. |

## How to run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python analysis/complete.py
```

The script reads the three local snapshots and regenerates the tables and figures in `analysis/output/complete/`.

With ReportLab installed in the same environment, run `.venv/bin/python doc/render_startup_funding_report.py`. It updates the PDF and the LaTeX folder together, so the two always match. To check that the LaTeX compiles locally, run `tectonic output/latex/startup_funding_analysis.tex` (or `pdflatex`) on a copy of the folder.

## Data sources and licences

- Fliar Research (2026), *Global Startup Funding Rounds 2019–2026* (sample release), [Kaggle](https://www.kaggle.com/datasets/fliarbi/global-startup-funding-rounds-2019-2026), CC BY-NC 4.0.
- [yc-oss/api](https://github.com/yc-oss/api), an unofficial export of the public Y Combinator company directory.
- Board of Governors of the Federal Reserve System, Federal Funds Effective Rate, [FRED series FEDFUNDS](https://fred.stlouisfed.org/series/FEDFUNDS).
