"""Run the extended ECE 225 analysis on the three local data snapshots.

From the project root: .venv/bin/python analysis/complete.py
"""
import hashlib
import json
import platform
from importlib.metadata import version
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2, fisher_exact
from scipy.stats.contingency import odds_ratio
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

from prep import CSV, EARLY, KEYWORDS, ROOT, SECTOR_MERGE, build, load_rounds

OUT = ROOT / "analysis" / "output" / "complete"
YC = ROOT / "data" / "yc_companies" / "companies" / "all.json"
FRED = ROOT / "data" / "fred_fed_funds_rate" / "FEDFUNDS.csv"
# n_prior_rounds is not used: after cleaning, earlier rows are almost all undisclosed-stage
# rounds, so the count measures how the source scraped a company rather than its history.
ROUND_FIELDS = ["amount_vs_peers", "amount_disclosed", "log_investors", "has_lead", "log_lead_prior"]
NUM = ROUND_FIELDS + ["age_at_round"]
CATS = ["stage", "sector_g", "region"]
CORE = NUM + list(KEYWORDS) + CATS
PRIMARY = "Step-up, 36 months"
VARIANTS = [
    (PRIMARY, "step", 36, False),
    ("Step-up, 24 months", "step", 24, False),
    ("Any follow-on, 36 months", "any", 36, False),
    ("Higher stage only, 36 months", "rung", 36, False),
    ("Seed entries only, 36 months", "step", 36, True),
]
SEED = 225
FIRST_REPLAY_MONTH = pd.Timestamp("2022-07-01")


def funding_data():
    rounds = load_rounds()
    entry = build().drop(columns=["success", "any_followon", "days_to_stepup",
                                  "fully_observed", "days_observed", "n_prior_rounds"])
    end = rounds.announced_date.max()
    cleaning = {"entries_before_cleaning": len(entry),
                "dropped_prior_late_stage": int(entry.flag_prior_late_stage.sum()),
                "dropped_same_day_higher_stage": int(entry.flag_same_day_higher.sum()),
                "dropped_total": int(entry.flagged.sum())}
    entry = entry[~entry.flagged].copy()
    for col, group_cols in {
        "lead_prior_rounds": ["lead_investor"],
    }.items():
        dates = (rounds.groupby(group_cols + ["announced_date"]).size()
                 .rename("count").reset_index().sort_values("announced_date"))
        dates[col] = dates.groupby(group_cols)["count"].cumsum() - dates["count"]
        lookup = dates.set_index(group_cols + ["announced_date"])[col]
        keys = pd.MultiIndex.from_frame(entry[group_cols + ["announced_date"]])
        entry[col] = lookup.reindex(keys).fillna(0).to_numpy()
    entry["log_lead_prior"] = np.log1p(entry.lead_prior_rounds)

    # Use only earlier dates, including for peer medians on the first day of a month.
    for stage, companies in entry.groupby("stage"):
        amounts = rounds.loc[(rounds.stage == stage) & (rounds.amount_usd > 0),
                             ["announced_date", "amount_usd"]].sort_values("announced_date")
        amounts["median"] = amounts.amount_usd.expanding().median()
        daily = amounts.drop_duplicates("announced_date", keep="last")
        left = companies[["announced_date"]].rename_axis("entry_idx").reset_index()
        history = pd.merge_asof(left.sort_values("announced_date"),
                                daily[["announced_date", "median"]],
                                on="announced_date", allow_exact_matches=False)
        entry.loc[history.entry_idx, "peer_median"] = history["median"].to_numpy()
    entry["amount_vs_peers"] = np.log2(entry.amount_usd / entry.peer_median).fillna(0).clip(-4, 4)
    entry["age_at_round"] = entry.age_at_round.clip(upper=15)
    entry["sector_g"] = entry.sector.replace(SECTOR_MERGE).fillna("Other")

    after = rounds[["company_domain", "announced_date", "rung", "amount_usd"]].merge(
        entry[["company_domain", "announced_date", "rung", "amount_usd"]],
        on="company_domain", suffixes=("_next", "_entry"), validate="many_to_one",
    )
    after = after[after.announced_date_next > after.announced_date_entry]
    rung = after.rung_next > after.rung_entry
    amount = after.amount_usd_next >= 2 * after.amount_usd_entry
    for label, rows in {"any": after, "rung": after[rung], "step": after[rung | amount]}.items():
        entry[f"first_{label}"] = entry.company_domain.map(
            rows.groupby("company_domain").announced_date_next.min()
        )
    assert entry.company_domain.is_unique
    assert entry.first_any.dropna().gt(entry.announced_date.loc[entry.first_any.notna()]).all()
    assert np.isfinite(entry[NUM].to_numpy()).all()
    return rounds, entry, end, cleaning


def cohort_table(entry, end):
    records = []
    for months in (12, 24, 36):
        deadline = entry.announced_date + pd.DateOffset(months=months)
        eligible = entry[deadline <= end].assign(y=entry.first_step.le(deadline))
        for year, group in eligible.groupby("year"):
            n, k = len(group), int(group.y.sum())
            lo, hi = proportion_confint(k, n, method="wilson")
            records.append({"year": year, "months": months, "n": n, "stepups": k,
                            "rate": k / n, "lo": lo, "hi": hi})
    return pd.DataFrame(records)


def training_profile(entry):
    """Describe features and labels available for the first 36-month model."""
    deadline = entry.announced_date + pd.DateOffset(months=36)
    train = entry[deadline.lt(FIRST_REPLAY_MONTH)]
    fields = train[NUM].assign(stepup=train.first_step.le(deadline).astype(int))
    summary = fields.agg(["mean", "std", "min", "median", "max"]).T.rename_axis("feature")
    return summary, fields.corr().rename_axis("feature")


def design(entry, columns, extra=()):
    categorical = [c for c in columns if c in (*CATS, "year", "batch", "industry_g", "location")]
    numeric = [c for c in columns if c not in categorical]
    dummies = pd.get_dummies(entry[categorical], columns=categorical, drop_first=True, dtype=float)
    return sm.add_constant(pd.concat([entry[numeric + list(extra)].astype(float), dummies], axis=1))


def fit_logit(y, x, clusters=None):
    x = x.loc[:, x.nunique().ne(1) | (x.columns == "const")]
    model = sm.GLM(y.astype(float), x, family=sm.families.Binomial())
    fit = model.fit() if clusters is None else model.fit(cov_type="cluster", cov_kwds={"groups": clusters})
    if not fit.converged or not np.isfinite(fit.bse).all():
        raise RuntimeError("Logistic regression did not converge with finite standard errors")
    return fit


def effect_table(fit):
    ci = fit.conf_int()
    return pd.DataFrame({"term": fit.params.index, "odds_ratio": np.exp(fit.params),
                         "lo": np.exp(ci.iloc[:, 0]), "hi": np.exp(ci.iloc[:, 1]),
                         "p": fit.pvalues}).reset_index(drop=True).query("term != 'const'")


def pool_sectors(entry, min_n=100):
    result = entry.copy()
    s = result.sector_g
    result["sector_g"] = s.where(s.map(s.value_counts()) >= min_n, "Other")
    return result


def infer_and_replay(entry, end):
    estimates, group_rows, predictions, summaries = [], [], [], []
    for name, event, months, seed_only in VARIANTS:
        deadline = entry.announced_date + pd.DateOffset(months=months)
        keep = deadline.le(end) & (entry.stage.eq("Seed") if seed_only else True)
        data = entry.loc[keep].assign(deadline=deadline, y=entry[f"first_{event}"].le(deadline))
        d = pool_sectors(data)
        # Put substantive reference levels first before one-hot encoding.
        for c, ref in {"stage": "Seed", "sector_g": "Enterprise Applications", "region": "US", "year": 2021}.items():
            levels = d[c].unique().tolist()
            if ref in levels:
                d[c] = pd.Categorical(d[c], [ref] + sorted(set(levels) - {ref}))
        x = design(d, CORE + ["year"])  # cumulative news counts postdate entry; excluded
        fit = fit_logit(d.y, x)
        coef = effect_table(fit).assign(variant=name)
        coef["p_fdr"] = multipletests(coef.p, method="fdr_bh")[1]
        estimates.append(coef)
        if name == PRIMARY:
            groups = {
                "Sector": [c for c in x if c.startswith("sector_g_")],
                "Region": [c for c in x if c.startswith("region_")],
                "Announcement keywords": list(KEYWORDS),
                "Entry year": [c for c in x if c.startswith("year_")],
            }
            for group, terms in groups.items():
                reduced = fit_logit(d.y, x.drop(columns=terms))
                df = fit.df_model - reduced.df_model
                lr = 2 * (fit.llf - reduced.llf)
                group_rows.append({"group": group, "df": df, "lr": lr, "p": chi2.sf(lr, df)})
        # Compare raw label rates over the same entry dates as the primary label.
        common = data[data.announced_date + pd.DateOffset(months=36) <= end]
        summaries.append({"variant": name, "n_inference": len(d), "n_common_dates": len(common),
                          "rate_common_dates": common.y.mean()})
        predictions.append(replay(data, name))
    group_tests = pd.DataFrame(group_rows)
    group_tests["p_fdr"] = multipletests(group_tests.p, method="fdr_bh")[1]
    return pd.concat(estimates), group_tests, pd.concat(predictions), pd.DataFrame(summaries)


def replay(data, variant):
    feature_groups = {
        "Entry logistic": CORE,
        "Round and investors": ROUND_FIELDS,
        "Sector": ["sector_g"],
        "Region": ["region"],
        "Stage and age": ["stage", "age_at_round"],
        "Keywords": list(KEYWORDS),
        "Entry logistic + lagged rate": CORE + ["fed_lag2"],
    }
    if variant != PRIMARY:
        feature_groups = {"Entry logistic": CORE}
    output = []
    for origin in pd.date_range(FIRST_REPLAY_MONTH, "2023-06-01", freq="MS"):
        train = data[data.deadline < origin]
        test = data[data.announced_date.ge(origin) &
                    data.announced_date.lt(origin + pd.offsets.MonthBegin())]
        if test.empty:
            continue
        assert len(train) >= 100 and train.y.nunique() == 2
        assert train.deadline.max() < test.announced_date.min()
        assert not train.company_domain.isin(test.company_domain).any()
        results = test[["company_domain", "y"]].assign(
            variant=variant, origin=origin, n_train=len(train),
            max_train_outcome_date=train.deadline.max(), baseline=train.y.mean(),
        )
        # Pool rare sectors using only companies eligible for training at this origin.
        keep = set(train.sector_g.value_counts().loc[lambda n: n >= 20].index)
        train = train.assign(sector_g=train.sector_g.where(train.sector_g.isin(keep), "Other"))
        test = test.assign(sector_g=test.sector_g.where(test.sector_g.isin(keep), "Other"))
        for name, cols in feature_groups.items():
            numeric = [c for c in cols if c not in CATS]
            categorical = [c for c in cols if c in CATS]
            transform = ColumnTransformer([
                ("numeric", StandardScaler(), numeric),
                ("category", OneHotEncoder(handle_unknown="ignore"), categorical),
            ])
            model = make_pipeline(transform, LogisticRegression(C=0.1, max_iter=2000))
            model.fit(train[cols], train.y)
            results[name] = model.predict_proba(test[cols])[:, 1]
        if variant == PRIMARY:
            transform = ColumnTransformer([
                ("numeric", "passthrough", [c for c in CORE if c not in CATS]),
                ("category", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATS),
            ])
            model = make_pipeline(
                transform,
                HistGradientBoostingClassifier(
                    max_depth=3, learning_rate=.05, max_iter=200,
                    l2_regularization=1.0, early_stopping=False, random_state=SEED,
                ),
            )
            model.fit(train[CORE], train.y)
            results["Entry gradient boosting"] = model.predict_proba(test[CORE])[:, 1]
        output.append(results)
    return pd.concat(output)


def evaluate(predictions):
    metrics = []
    for variant, g in predictions.groupby("variant", sort=False):
        y = g.y.to_numpy(dtype=bool)
        columns = g.columns[g.columns.get_loc("baseline"):]
        # Resample entire entry months to preserve dependence within months.
        blocks = [np.flatnonzero(g.origin.to_numpy() == m) for m in g.origin.unique()]
        rng = np.random.default_rng(SEED)
        samples = [np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
                   for _ in range(1000)]
        samples = [idx for idx in samples if np.unique(y[idx]).size == 2]
        reference = g["Entry logistic"].to_numpy()
        reference_auc = roc_auc_score(y, reference)
        reference_boot = np.array([roc_auc_score(y[idx], reference[idx]) for idx in samples])
        for model in columns:
            if g[model].isna().all():
                continue
            p = g[model].to_numpy()
            if np.isnan(p).any():
                raise ValueError(f"Missing predictions for {variant} / {model}")
            auc = roc_auc_score(y, p)
            boot = np.array([roc_auc_score(y[idx], p[idx]) for idx in samples])
            lo, hi = np.percentile(boot, [2.5, 97.5])
            diff_lo, diff_hi = np.percentile(boot - reference_boot, [2.5, 97.5])
            top = np.argsort(-p, kind="stable")[:len(y) // 10]
            brier = brier_score_loss(y, p)
            hindsight_brier = y.mean() * (1 - y.mean())
            metrics.append({"variant": variant, "model": model, "n": len(y), "n_months": len(blocks),
                            "event_rate": y.mean(), "mean_prediction": p.mean(), "auc": auc, "lo": lo, "hi": hi,
                            "auc_diff_vs_logistic": auc - reference_auc, "auc_diff_lo": diff_lo, "auc_diff_hi": diff_hi,
                            "brier": brier, "hindsight_base_rate_brier": hindsight_brier,
                            "top_decile_rate": y[top].mean() if model != "baseline" else np.nan})
    return pd.DataFrame(metrics)


def add_fed_data(entry):
    rates = pd.read_csv(FRED, parse_dates=["observation_date"]).set_index("observation_date").FEDFUNDS
    rates.index = rates.index.to_period("M")
    month = entry.announced_date.dt.to_period("M")
    entry["fed_entry"] = month.map(rates)
    entry["fed_lag2"] = (month - 2).map(rates)
    entry["fed_delta24"] = (month + 24).map(rates) - entry.fed_entry
    return entry


def rate_analysis(entry, end):
    records, effects = [], []
    deadline = entry.announced_date + pd.DateOffset(months=36)
    labelled = entry[deadline <= end].assign(y=entry.first_step.le(deadline))
    samples = {"Global": labelled, "United States": labelled[labelled.region.eq("US")]}
    for sample, group in samples.items():
        d = pool_sectors(group)
        models = {
            "Features": (False, []),
            "Features + cohort year": (True, []),
            "Features + lagged rate": (False, ["fed_lag2"]),
            "Features + observed rate path": (False, ["fed_entry", "fed_delta24"]),
            "Features + cohort year + lagged rate": (True, ["fed_lag2"]),
            "Features + cohort year + observed rate path": (True, ["fed_entry", "fed_delta24"]),
        }
        for name, (with_year, rate_terms) in models.items():
            cols = [c for c in CORE if d[c].nunique() > 1]
            x = design(d, cols + (["year"] if with_year else []), rate_terms)
            month = d.announced_date.dt.to_period("M").astype(str)
            fit = fit_logit(d.y, x, month)
            records.append({"sample": sample, "model": name, "n": len(d), "months": month.nunique(),
                            "aic": fit.aic, "log_likelihood": fit.llf, "deviance": fit.deviance})
            effects.append(effect_table(fit).loc[lambda r: r.term.isin(rate_terms)].assign(sample=sample, model=name))
    fits = pd.DataFrame(records)
    fits["deviance_reduction_vs_features"] = fits.groupby("sample").deviance.transform("first") - fits.deviance
    return fits, pd.concat(effects)


def normalized_host(value):
    s = str(value or "").strip().lower()
    if not s:
        return None
    try:
        host = urlsplit(s if "://" in s else "//" + s).hostname
    except ValueError:
        return None
    if not host or "." not in host:
        return None
    return host.rstrip(".").removeprefix("www.")


def yc_analysis(entry, end):
    yc = pd.read_json(YC)
    yc["year"] = pd.to_numeric(yc.batch.str.extract(r"(\d{4})$")[0])
    yc["status_group"] = yc.status.replace({"Acquired": "Acquired or public", "Public": "Acquired or public"})
    mature = yc[yc.year.between(2019, 2022)].copy()
    maturity = pd.crosstab(mature.year.astype(int), mature.status_group)

    mature["industry_g"] = mature.industry.where(mature.industry.map(mature.industry.value_counts()) >= 60, "Other")
    mature["location"] = mature.regions.map(
        lambda r: "US / Canada" if "United States of America" in r or "Canada" in r
        else "Other / remote" if set(r) <= {"Remote", "Partly Remote", "Fully Remote", "Unspecified"} else "International"
    )
    regions = mature.regions.explode().value_counts()
    if not ({"United States of America", "Canada"} & set(regions.index)):
        raise ValueError("YC locations do not use expected region names")
    tags = mature.tags.explode().value_counts()
    all_tag_cols = [f"tag: {tag}" for tag in tags[tags.ge(100)].index]
    for col in all_tag_cols:
        mature[col] = mature.tags.map(lambda tags: col[5:] in tags)
    # The directory is a 2026 snapshot: surviving companies relabel themselves as AI,
    # so the AI tag partly encodes survival. Keep it descriptive, out of the models.
    tag_cols = [c for c in all_tag_cols if c != "tag: AI"]
    # Current team size is also a 2026 snapshot that records survival, so it is not used.

    descriptive = []
    groups = [(c, str(level), g) for c in ("industry_g", "subindustry", "location")
              for level, g in mature.groupby(c, observed=True) if len(g) >= 50]
    groups += [("tag", c[5:], mature[mature[c]]) for c in all_tag_cols]
    for c, level, group in groups:
        resolved = group[group.status_group.ne("Active")]
        k, n = int(resolved.status_group.eq("Acquired or public").sum()), len(resolved)
        lo, hi = proportion_confint(k, n, method="wilson") if n else (np.nan, np.nan)
        descriptive.append({"variable": c, "level": level, "status": "Exit share of resolved",
                            "n": n, "events": k, "rate": k / n if n else np.nan, "lo": lo, "hi": hi})
        for status in ("Acquired or public", "Inactive"):
            n, k = len(group), int(group.status_group.eq(status).sum())
            lo, hi = proportion_confint(k, n, method="wilson")
            descriptive.append({"variable": c, "level": level, "status": status,
                                "n": n, "events": k, "rate": k / n, "lo": lo, "hi": hi})
    models = []
    for status in ("Acquired or public", "Inactive"):
        for model, sample, extra in [
            ("Snapshot characteristics", mature, []),
        ]:
            x = design(sample, ["batch", "industry_g", "location"] + tag_cols, extra)
            fit = fit_logit(sample.status_group.eq(status), x)
            table = effect_table(fit).assign(status=status, model=model, n=len(sample))
            models.append(table[~table.term.str.startswith("batch_")])
    # Plan definition: exits are successes, shutdowns failures, still-active companies censored.
    resolved = mature[mature.status_group.ne("Active")]
    x = design(resolved, ["batch", "industry_g", "location"] + tag_cols)
    fit = fit_logit(resolved.status_group.eq("Acquired or public"), x)
    table = effect_table(fit).assign(status="Acquired or public vs inactive",
                                     model="Exit among resolved", n=len(resolved))
    models.append(table[~table.term.str.startswith("batch_")])
    model_results = pd.concat(models, ignore_index=True)
    model_results["p_fdr"] = model_results.groupby("model").p.transform(
        lambda p: multipletests(p, method="fdr_bh")[1]
    )

    yc["host"] = yc.website.map(normalized_host)
    e = entry.assign(host=entry.company_domain.map(normalized_host))
    e = e[e.host.notna() & ~e.host.duplicated(keep=False)]
    unique_yc = yc[yc.host.notna() & ~yc.host.duplicated(keep=False)]
    linked = e.merge(unique_yc[["host", "status_group"]], on="host", validate="one_to_one")
    deadline = linked.announced_date + pd.DateOffset(months=36)
    matched = linked.loc[deadline <= end].assign(label=linked.first_step.le(deadline))
    tab = pd.crosstab(matched.status_group, matched.label).reindex(
        index=["Acquired or public", "Inactive", "Active"], columns=[True, False], fill_value=0
    )
    counts = tab.iloc[:2].to_numpy()
    point = odds_ratio(counts, kind="conditional")
    ci = point.confidence_interval()
    proxy = {"matched_entries": len(linked), "matched_labelled": len(matched),
             "terminal_matches": int(counts.sum()), "odds_ratio": point.statistic,
             "lo": ci.low, "hi": ci.high, "p": fisher_exact(counts).pvalue}
    tab.columns = ["stepup", "no_stepup"]
    return maturity, pd.DataFrame(descriptive), model_results, tab, proxy, yc.status.value_counts()


def momentum(rounds, entry, end):
    deals = rounds[rounds.stage.isin(EARLY)].copy()
    deals["sector_g"] = deals.sector.replace(SECTOR_MERGE).fillna("Other")
    before = deals[deals.year.le(2021)]
    after = deals[deals.announced_date.ge("2024-07-01")]
    deadline = entry.announced_date + pd.DateOffset(months=24)
    mature = entry[entry.announced_date.ge("2022-01-01") & deadline.le(end)].assign(
        y=entry.first_step.le(deadline)
    )
    sectors = mature.groupby("sector_g").y.agg(["size", "sum"])
    sectors = sectors[sectors["size"].ge(40)].drop(index="Other", errors="ignore")
    sectors["early_share"] = before.sector_g.value_counts().reindex(sectors.index, fill_value=0) / len(before)
    sectors["recent_share"] = after.sector_g.value_counts().reindex(sectors.index, fill_value=0) / len(after)
    sectors["share_change_pp"] = 100 * (sectors.recent_share - sectors.early_share)
    sectors["rate"] = sectors["sum"] / sectors["size"]
    sectors["lo"], sectors["hi"] = proportion_confint(sectors["sum"], sectors["size"], method="wilson")
    text = (deals.news_excerpt.fillna("") + " " + deals.company_name.fillna("")).str.lower()
    flags = pd.DataFrame({k: text.str.contains(pattern, regex=True) for k, pattern in KEYWORDS.items()})
    themes = flags.groupby(deals.year).mean().assign(n=deals.groupby("year").size())
    return sectors.sort_values("share_change_pp", ascending=False), themes, mature.y.mean()


TREND_THEMES = {"kw_ai": "AI / ML", "kw_saas_software": "SaaS / software", "kw_b2b": "B2B / enterprise",
                "kw_consumer_brand": "Consumer brand", "kw_marketplace": "Marketplace / e-commerce",
                "kw_fin": "Financial products", "kw_hardware": "Hardware", "kw_bio": "Bio / clinical",
                "kw_climate": "Climate / energy", "kw_crypto": "Crypto / Web3"}
TREND_SPECS = [("step", 24), ("rung", 24), ("step", 36), ("rung", 36)]  # (label, horizon in months)
TREND_SPLITS = [2022, 2023]  # first year of the late period; 2022 is the main test, 2023 a sensitivity check


def period_names(split, last_year):
    late = str(split) if split == last_year else f"{split}-{last_year % 100:02d}"
    return f"2019-{(split - 1) % 100:02d}", late


def category_trends(entry, end, min_n=80):
    """Step-up rates by category and entry year, and tests of whether category gaps changed.

    Run for both labels (step-up and rank-only) and both horizons. The 24-month horizon covers
    2019 to mid-2024 entrants, the 36-month horizon 2019 to mid-2023. For each split year the
    interaction test asks whether a category's log-odds gap differs between the early and late
    entry periods, holding entry-year fixed effects in both models. Benjamini-Hochberg
    correction is applied within each label x horizon x split family.
    """
    e = entry.copy()
    e["stage_g"] = e.stage.replace({"Angel": "Pre-seed / angel", "Pre-seed": "Pre-seed / angel",
                                    "Pre-Series A": "Seed / pre-A", "Seed": "Seed / pre-A"})
    # Pool small sectors and regions once, on the widest sample, so every run uses the same groups.
    widest = e[e.announced_date + pd.DateOffset(months=24) <= end]
    early_late = np.where(widest.year <= 2021, "early", "late")
    for c in ("sector_g", "region"):
        counts = widest.groupby([widest[c], early_late]).size().unstack(fill_value=0).min(axis=1)
        e[c] = e[c].where(e[c].map(counts).fillna(0) >= min_n // 2, "Other")
    dims = {"Stage": "stage_g", "Sector": "sector_g", "Region": "region"}
    masks = {("All", "All entries"): pd.Series(True, index=e.index)}
    for dimension, col in dims.items():
        for level in sorted(e[col].unique()):
            masks[(dimension, level)] = e[col].eq(level)
    for col, label in TREND_THEMES.items():
        masks[("Theme", label)] = e[col].eq(1)
        masks[("Theme", f"Not {label}")] = e[col].eq(0)

    rows, tests = [], []
    for label, months in TREND_SPECS:
        deadline = e.announced_date + pd.DateOffset(months=months)
        keep = deadline <= end
        d = e[keep].assign(y=e[f"first_{label}"].le(deadline)[keep])
        last = int(d.year.max())
        spec = {"label": label, "months": months}

        def add(cohort, split, rows_mask):
            for (dimension, level), mask in masks.items():
                g = d[mask[keep] & rows_mask]
                n, k = len(g), int(g.y.sum())
                if n == 0:
                    continue
                lo, hi = proportion_confint(k, n, method="wilson")
                rows.append({**spec, "split": split, "dimension": dimension, "level": level, "cohort": cohort,
                             "n": n, "stepups": k, "rate": k / n, "lo": lo, "hi": hi})
        for year in sorted(d.year.unique()):
            add(str(year), np.nan, d.year.eq(year))

        year_fe = pd.get_dummies(d.year, prefix="year", drop_first=True, dtype=float)
        for split in TREND_SPLITS:
            early, late_name = period_names(split, last)
            late = d.year.ge(split).astype(float)
            add(early, split, late.eq(0))
            add(late_name, split, late.eq(1))
            family = []

            def lr_test(dimension, level, main, indicator=None):
                row = {**spec, "split": split, "early": early, "late": late_name,
                       "dimension": dimension, "level": level}
                base = sm.add_constant(pd.concat([year_fe, main], axis=1))
                inter = main.mul(late, axis=0).add_suffix(" x late")
                if indicator and int(inter.iloc[:, 0].mul(d.y).sum()) < 3:  # too few late events to estimate
                    family.append({**row, "df": np.nan, "lr": np.nan, "p": np.nan,
                                   "n_late_with_theme": int(inter.iloc[:, 0].sum())})
                    return
                try:
                    reduced = fit_logit(d.y, base)
                    full = fit_logit(d.y, pd.concat([base, inter], axis=1))
                except RuntimeError:  # separation in a small late-period cell
                    family.append({**row, "df": np.nan, "lr": np.nan, "p": np.nan})
                    return
                lr, df = 2 * (full.llf - reduced.llf), full.df_model - reduced.df_model
                row.update({"df": df, "lr": lr, "p": chi2.sf(lr, df)})
                if indicator:
                    b, cov = full.params, full.cov_params()
                    lin = b[indicator] + b[f"{indicator} x late"]
                    se = np.sqrt(cov.loc[indicator, indicator] + cov.loc[f"{indicator} x late", f"{indicator} x late"]
                                 + 2 * cov.loc[indicator, f"{indicator} x late"])
                    row.update({"or_early": np.exp(b[indicator]),
                                "or_early_lo": np.exp(b[indicator] - 1.96 * full.bse[indicator]),
                                "or_early_hi": np.exp(b[indicator] + 1.96 * full.bse[indicator]),
                                "or_late": np.exp(lin), "or_late_lo": np.exp(lin - 1.96 * se),
                                "or_late_hi": np.exp(lin + 1.96 * se),
                                "n_late_with_theme": int(main.iloc[:, 0].mul(late).sum())})
                family.append(row)
            for dimension, col in dims.items():
                lr_test(dimension, "joint", pd.get_dummies(d[col], prefix=col, drop_first=True, dtype=float))
            for col, theme in TREND_THEMES.items():
                lr_test("Theme", theme, d[[col]].astype(float), indicator=col)
            family = pd.DataFrame(family)
            ok = family.p.notna()
            family.loc[ok, "p_fdr"] = multipletests(family.p[ok], method="fdr_bh")[1]
            tests.append(family)
    return pd.DataFrame(rows), pd.concat(tests, ignore_index=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rounds, entry, end, cleaning = funding_data()
    entry = add_fed_data(entry)
    labelled = entry.announced_date + pd.DateOffset(months=36) <= end
    assert not entry.loc[labelled, ["fed_lag2", "fed_entry", "fed_delta24"]].isna().any().any()
    cohort = cohort_table(entry, end)
    training_summary, training_correlations = training_profile(entry)
    effects, groups, predictions, variants = infer_and_replay(entry, end)
    metrics = evaluate(predictions)
    rate_fits, rate_effects = rate_analysis(entry, end)
    yc_years, yc_groups, yc_effects, match_counts, match_test, yc_status = yc_analysis(entry, end)
    markets, themes, recent_base = momentum(rounds, entry, end)
    trend_rates, trend_tests = category_trends(entry, end)
    tables = {
        "cohort_rates": cohort, "funding_effects": effects, "funding_group_tests": groups,
        "replay_predictions": predictions, "replay_metrics": metrics, "variant_rates": variants,
        "rate_models": rate_fits, "rate_effects": rate_effects,
        "yc_by_year": yc_years, "yc_groups": yc_groups, "yc_effects": yc_effects,
        "matched_status": match_counts, "sector_momentum": markets, "theme_shares": themes,
        "training_summary": training_summary, "training_correlations": training_correlations,
        "category_trend_rates": trend_rates, "category_trend_tests": trend_tests,
    }
    indexed = {"yc_by_year", "matched_status", "sector_momentum", "theme_shares",
               "training_summary", "training_correlations"}
    for name, table in tables.items():
        table.to_csv(OUT / f"{name}.csv", index=name in indexed)
    audit = {
        "funding_rounds": len(rounds), "funding_companies": int(rounds.company_domain.nunique()),
        "entry_cleaning": cleaning, "entry_companies": len(entry), "last_announcement": str(end.date()),
        "funding_missing": rounds[["amount_usd", "lead_investor", "city", "sector"]].isna().sum().to_dict(),
        "same_company_day_extra_rows": int(rounds.duplicated(["company_domain", "announced_date"]).sum()),
        "recent_24_month_stepup_rate": recent_base, "yc_status_counts": yc_status.to_dict(),
        "yc_proxy_test": match_test, "random_seed": SEED, "python": platform.python_version(),
        "packages": {p: version(p) for p in ["numpy", "pandas", "scipy", "statsmodels", "scikit-learn", "matplotlib"]},
        "input_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (CSV, YC, FRED)},
    }
    (OUT / "data_audit.json").write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n")
    from complete_figures import render, render_trends
    render(entry, end, cohort, predictions, markets, recent_base, yc_years, fit_table=rate_fits)
    render_trends(trend_rates, yc_groups)
    print(f"{len(rounds):,} rounds, {len(entry):,} entry companies, last observed {end.date()}")
    print(metrics.round(3).to_string(index=False))
    print("YC proxy check", match_test)
    print(f"Tables and figures saved to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
