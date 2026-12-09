"""Which early-stage startups go on to raise a step-up round, and can we predict it?

Run:  .venv/bin/python analysis/analyze.py
Writes tables (CSV) and figures (PNG) to analysis/output/.
"""
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

from prep import DATA_END, EARLY, KEYWORDS, SECTOR_MERGE, build, load_rounds

warnings.filterwarnings("ignore")
OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(exist_ok=True)

BLUE, ORANGE, INK, MUTED, SURFACE = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#fcfcfb"
COHORT_RAMP = ["#b7d3f6", "#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#104281", "#0d366b"]
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#c9c8c2",
    "axes.grid": True, "grid.color": "#e8e7e2", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "figure.dpi": 150,
})

HUBS = ["San Francisco", "New York", "London", "Bengaluru", "Boston", "Paris", "Berlin",
        "Singapore", "Tel Aviv", "Los Angeles", "Toronto", "Mumbai", "Austin"]


def prep_features(e: pd.DataFrame) -> pd.DataFrame:
    e = e.copy()
    s = e["sector"].replace(SECTOR_MERGE).fillna("Other")
    keep = s.value_counts()
    e["sector_g"] = s.where(s.map(keep) >= 120, "Other")
    e["city_g"] = e["city"].where(e["city"].isin(HUBS), "Non-hub city")
    e["amount_vs_peers"] = e["amount_vs_peers"].fillna(0).clip(-4, 4)
    e["log_amount"] = e["log_amount"].fillna(e["log_amount"].median())
    return e


NUMERIC = ["amount_vs_peers", "amount_disclosed", "log_investors", "has_lead", "log_lead_prior",
           "log_news", "age_at_round", "n_prior_rounds"] + list(KEYWORDS)
CATS = {"stage": "Seed", "sector_g": "Enterprise Applications", "region": "US"}


def design(e: pd.DataFrame, cats=CATS, extra_cats=None) -> pd.DataFrame:
    cats = {**cats, **(extra_cats or {})}
    X = e[NUMERIC].astype(float).copy()
    X["age_at_round"] = X["age_at_round"].clip(upper=15)
    for c, ref in cats.items():
        dm = pd.get_dummies(e[c], prefix=c, prefix_sep="=").astype(float)
        X = X.join(dm.drop(columns=f"{c}={ref}"))
    return X


def wilson_table(e, col, min_n=60):
    g = e.groupby(col)["success"].agg(["sum", "size"])
    g = g[g["size"] >= min_n]
    lo, hi = proportion_confint(g["sum"], g["size"], method="wilson")
    return pd.DataFrame({"n": g["size"], "rate": g["sum"] / g["size"], "lo": lo, "hi": hi}).sort_values("rate")


# --------------------------------------------------------------------------------------
e_all = prep_features(build())
lab = e_all[e_all.fully_observed].copy()
print(f"Entry companies: {len(e_all):,}; with a full 36-month window: {len(lab):,}; "
      f"success rate {lab.success.mean():.1%}")

# 1) Kaplan-Meier: time to step-up round by entry cohort ---------------------------------
def km(days_event, days_obs):
    t = np.where(np.isnan(days_event), days_obs, np.minimum(days_event, days_obs))
    ev = (~np.isnan(days_event)) & (days_event <= days_obs)
    order = np.argsort(t)
    t, ev = t[order], ev[order]
    at_risk = len(t) - np.arange(len(t))
    surv = np.cumprod(1 - ev / at_risk)
    return t / 30.44, 1 - surv

fig, ax = plt.subplots(figsize=(7.5, 4.4))
km_rows = []
for i, (yr, g) in enumerate(e_all[e_all.year <= 2024].groupby("year")):
    t, f = km(g["days_to_stepup"].to_numpy(float), g["days_observed"].to_numpy(float))
    m = t <= 48
    ax.step(t[m], f[m], where="post", color=COHORT_RAMP[i + 1], lw=2, label=str(yr))
    ax.text(t[m][-1] + 0.5, f[m][-1], str(yr), color=MUTED, va="center", fontsize=9)
    km_rows.append({"cohort": yr, "n": len(g),
                    **{f"by_{k}m": (f[t <= k][-1] if (t <= k).any() and g.days_observed.max() / 30.44 >= k else np.nan)
                       for k in (12, 24, 36)}})
ax.set(xlabel="Months since entry round", ylabel="Share that raised a step-up round",
       title="Later cohorts graduate far more slowly (Kaplan–Meier)", xlim=(0, 52))
ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
ax.legend(title="Entry year", frameon=False, loc="upper left", ncols=2)
fig.tight_layout(); fig.savefig(OUT / "fig1_km_by_cohort.png"); plt.close(fig)
km_tab = pd.DataFrame(km_rows).set_index("cohort")
km_tab.to_csv(OUT / "km_by_cohort.csv")
print("\nKM cumulative step-up probability by cohort\n", km_tab.round(3))

# 2) Raw success rates with Wilson intervals ---------------------------------------------
raw = {c: wilson_table(lab, c) for c in ["sector_g", "region", "city_g", "stage"]}
kw_rows = []
for k in KEYWORDS:
    for v in (1,):
        g = lab[lab[k] == v]["success"]
        lo, hi = proportion_confint(g.sum(), len(g), method="wilson")
        kw_rows.append({"flag": k, "n": len(g), "rate": g.mean(), "lo": lo, "hi": hi})
raw["keyword"] = pd.DataFrame(kw_rows).set_index("flag").sort_values("rate")
pd.concat(raw).to_csv(OUT / "raw_success_rates.csv")
for k, t in raw.items():
    print(f"\nRaw 36-month success rate by {k}\n", t.round(3))

# 3) Inference: logistic regression with cohort-year fixed effects ------------------------
Xi = design(lab, extra_cats={"year": 2021})
Xi_c = sm.add_constant(Xi)
logit = sm.Logit(lab["success"], Xi_c).fit(disp=0, maxiter=200)
ci = logit.conf_int()
orr = pd.DataFrame({"odds_ratio": np.exp(logit.params), "lo": np.exp(ci[0]), "hi": np.exp(ci[1]),
                    "p": logit.pvalues}).drop("const")
orr["p_fdr"] = multipletests(orr["p"], method="fdr_bh")[1]
orr.to_csv(OUT / "odds_ratios.csv")
print(f"\nLogit pseudo-R2 {logit.prsquared:.3f}, n={int(logit.nobs)}")
print(orr.sort_values("p").head(25).round(4))

# forest plot of the non-year effects
show = orr[~orr.index.str.startswith("year=")].copy()
show = show[(show["p"] < 0.10) | show.index.isin(["kw_ai", "kw_saas_software", "has_lead"])].sort_values("odds_ratio")
PRETTY = {
    "amount_vs_peers": "Round size: each 2× vs stage/year median", "amount_disclosed": "Amount disclosed",
    "log_investors": "Investor count (per log unit)", "has_lead": "Has a named lead investor",
    "log_lead_prior": "Lead's prior deals (per log unit)", "log_news": "News coverage (per log unit)",
    "age_at_round": "Company age at round (per year)", "n_prior_rounds": "Prior non-early rounds (each)",
    **{k: "Mentions: " + k[3:].replace("_", " / ") for k in KEYWORDS},
}
labels = [PRETTY.get(i, i.replace("sector_g=", "Sector: ").replace("region=", "Region: ").replace("stage=", "Stage: "))
          for i in show.index]
fig, ax = plt.subplots(figsize=(8, 0.33 * len(show) + 1.4))
y = np.arange(len(show))
sig = show["p_fdr"] < 0.05
ax.hlines(y, show["lo"], show["hi"], color="#9ec5f4", lw=2)
ax.scatter(show["odds_ratio"][sig], y[sig], color=BLUE, s=42, zorder=3, label="FDR-adjusted p < 0.05")
ax.scatter(show["odds_ratio"][~sig], y[~sig], facecolor=SURFACE, edgecolor=BLUE, s=42, zorder=3, lw=1.5,
           label="not significant after FDR")
ax.axvline(1, color=MUTED, lw=1)
ax.set_xscale("log"); ax.set_yticks(y, labels)
ax.set_xticks([0.4, 0.6, 1, 1.5, 2.5], ["0.4", "0.6", "1", "1.5", "2.5"]); ax.minorticks_off()
ax.set(xlabel="Odds ratio for a step-up round within 36 months (95% CI)",
       title="What moves the odds (cohort year held fixed)")
ax.grid(axis="y", visible=False)
ax.legend(frameon=False, loc="lower right", fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "fig2_odds_ratios.png"); plt.close(fig)

# 4) Prediction with an honest temporal split ---------------------------------------------
Xp = design(lab)
train, test = lab.year <= 2021, lab.year >= 2022
ytr, yte = lab.success[train], lab.success[test]
models = {
    "Logistic (L2)": make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000)),
    "Gradient boosting": HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                                        l2_regularization=1.0, random_state=0),
}
rng = np.random.default_rng(0)
res, preds = [], {}
for name, m in models.items():
    m.fit(Xp[train], ytr)
    p = m.predict_proba(Xp[test])[:, 1]
    preds[name] = p
    boots = []
    for _ in range(1000):
        i = rng.integers(0, len(p), len(p))
        if yte.to_numpy()[i].min() != yte.to_numpy()[i].max():
            boots.append(roc_auc_score(yte.to_numpy()[i], p[i]))
    top = np.argsort(-p)[: len(p) // 10]
    res.append({"model": name, "test_auc": roc_auc_score(yte, p), "auc_lo": np.percentile(boots, 2.5),
                "auc_hi": np.percentile(boots, 97.5), "brier": brier_score_loss(yte, p),
                "base_rate_test": yte.mean(), "top_decile_rate": yte.to_numpy()[top].mean(),
                "mean_pred": p.mean()})
res = pd.DataFrame(res).set_index("model")
res.to_csv(OUT / "model_performance.csv")
print(f"\nTemporal validation: train 2019-21 (n={train.sum()}), test 2022-mid 2023 (n={test.sum()})")
print(res.round(3))

# feature-group ablation on the logistic model: how much signal lives where?
groups = {
    "round & investors": ["amount_vs_peers", "amount_disclosed", "log_investors", "has_lead", "log_lead_prior",
                          "log_news", "n_prior_rounds"],
    "stage & age": ["age_at_round"] + [c for c in Xp if c.startswith("stage=")],
    "sector": [c for c in Xp if c.startswith("sector_g=")],
    "location": [c for c in Xp if c.startswith("region=")],
    "business-model keywords": list(KEYWORDS),
}
abl = []
for gname, cols in groups.items():
    m = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000)).fit(Xp.loc[train, cols], ytr)
    abl.append({"feature_group": gname, "auc_alone": roc_auc_score(yte, m.predict_proba(Xp.loc[test, cols])[:, 1])})
abl = pd.DataFrame(abl).set_index("feature_group").sort_values("auc_alone", ascending=False)
abl.to_csv(OUT / "feature_group_auc.csv")
print("\nTest AUC using one feature group alone\n", abl.round(3))

pi = permutation_importance(models["Logistic (L2)"], Xp[test], yte, scoring="roc_auc", n_repeats=30, random_state=0)
imp = pd.Series(pi.importances_mean, index=Xp.columns).sort_values(ascending=False)
imp.head(15).to_csv(OUT / "permutation_importance.csv")
print("\nPermutation importance (drop in test AUC), top 12\n", imp.head(12).round(4))

# decile lift chart
p = preds["Logistic (L2)"]
dec = pd.qcut(pd.Series(p).rank(method="first"), 10, labels=False)
lift = pd.Series(yte.to_numpy()).groupby(dec.to_numpy()).mean()
fig, ax = plt.subplots(figsize=(7, 3.8))
ax.bar(lift.index + 1, lift.values, color=BLUE, width=0.72)
ax.axhline(yte.mean(), color=MUTED, lw=1, ls="--")
ax.text(1.0, yte.mean() + 0.008, f"test-set average {yte.mean():.0%}", color=MUTED, fontsize=9)
for x, v in zip(lift.index + 1, lift.values):
    if x in (1, 10):
        ax.text(x, v + 0.008, f"{v:.0%}", ha="center", fontsize=9)
ax.set_xticks(range(1, 11))
ax.set(xlabel="Decile of predicted probability (model trained on 2019–21 only)", ylabel="Actual step-up rate",
       title=f"Out-of-time test, 2022–23 entrants (AUC {res.loc['Logistic (L2)', 'test_auc']:.2f})")
ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}"); ax.grid(axis="x", visible=False)
fig.tight_layout(); fig.savefig(OUT / "fig3_lift.png"); plt.close(fig)

# 5) Where is the market going? sector momentum vs graduation rate ------------------------
d = load_rounds()
d["sector_g"] = d["sector"].replace(SECTOR_MERGE).fillna("Other")
ee = d[d["stage"].isin(EARLY)]
early_p, late_p = ee[ee.year.isin([2019, 2020, 2021])], ee[ee.announced_date >= "2024-07-01"]
mom = pd.DataFrame({"n_2019_21": early_p.sector_g.value_counts(), "n_last24m": late_p.sector_g.value_counts()}).fillna(0)
mom["share_2019_21"] = mom.n_2019_21 / mom.n_2019_21.sum()
mom["share_last24m"] = mom.n_last24m / mom.n_last24m.sum()
mom["share_change_pct"] = (mom.share_last24m / mom.share_2019_21 - 1) * 100
# recent graduation: entrants Jan 2022 - Jun 2024, 24-month window (fully observed)
e24 = prep_features(build(window_months=24))
e24["sector_g2"] = e24["sector"].replace(SECTOR_MERGE).fillna("Other")
rec = e24[(e24.announced_date >= "2022-01-01") & e24.fully_observed]
g = rec.groupby("sector_g2")["success"].agg(["sum", "size"])
lo, hi = proportion_confint(g["sum"], g["size"], method="wilson")
mom["recent_n"], mom["recent_grad_rate"], mom["recent_lo"], mom["recent_hi"] = g["size"], g["sum"] / g["size"], lo, hi
mom = mom[(mom.recent_n >= 40) & (mom.index != "Other")].sort_values("share_change_pct", ascending=False)
mom.to_csv(OUT / "sector_momentum.csv")
print(f"\nSector momentum (share of early-stage rounds) and recent 24-month graduation rate "
      f"(2022-mid 2024 entrants, overall {rec.success.mean():.1%})")
print(mom[["n_2019_21", "n_last24m", "share_change_pct", "recent_n", "recent_grad_rate", "recent_lo", "recent_hi"]].round(3))

LABEL_OFFSET = {"Retail & Consumer Goods": (-4, 10, "center"), "Fintech & Financial Services": (10, -12, "left"),
                "Consumer": (-10, 6, "right"), "Healthtech & Healthcare": (4, 9, "left"),
                "Enterprise Applications": (10, -12, "left")}
fig, ax = plt.subplots(figsize=(8.2, 5.2))
ax.axhline(rec.success.mean(), color=MUTED, lw=1, ls="--"); ax.axvline(0, color=MUTED, lw=1, ls="--")
ax.scatter(mom.share_change_pct, mom.recent_grad_rate, s=mom.n_last24m * 1.6 + 20, color=BLUE, alpha=0.85,
           edgecolor=SURFACE, lw=2)
for name, r in mom.iterrows():
    dx, dy, ha = LABEL_OFFSET.get(name, (7, 5, "left"))
    ax.annotate(name, (r.share_change_pct, r.recent_grad_rate), xytext=(dx, dy), textcoords="offset points",
                fontsize=8, color=INK, ha=ha)
ax.set_yticks(np.arange(0.05, 0.23, 0.05))
ax.set(xlabel="Change in share of early-stage rounds, 2019–21 → Jul 2024–Jun 2026 (%)",
       ylabel="Step-up within 24 months (2022–mid 2024 entrants)",
       title="Sector momentum vs. recent graduation rate (bubble = recent early rounds)")
ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
ax.text(0.99, 0.02, "dashed lines: no change in share / all-sector average", transform=ax.transAxes,
        ha="right", fontsize=8, color=MUTED)
fig.tight_layout(); fig.savefig(OUT / "fig4_sector_momentum.png"); plt.close(fig)

# 6) Theme trend: share of early-stage announcements that mention each theme, by year -----
text = (ee["news_excerpt"].fillna("") + " " + ee["company_name"].fillna("")).str.lower()
kw_year = pd.DataFrame({k: text.str.contains(p, regex=True).groupby(ee.year).mean() for k, p in KEYWORDS.items()})
kw_year["n"] = ee.groupby("year").size()
kw_year.to_csv(OUT / "keyword_share_by_year.csv")
print("\nShare of early-stage announcements mentioning each theme\n", kw_year.round(3))
# AI-mention graduation, within cohort
ai = e24[e24.fully_observed].assign(period=lambda x: np.where(x.year <= 2021, "2019-21", "2022-mid 2024"))
print("\n24-month step-up rate, AI-mention vs not\n",
      ai.groupby(["period", "kw_ai"])["success"].agg(["mean", "size"]).round(3))

fig, ax = plt.subplots(figsize=(7.2, 4))
series = [("kw_ai", "AI / ML", BLUE), ("kw_saas_software", "SaaS / software", ORANGE),
          ("kw_crypto", "Crypto / web3", "#1baf7a"), ("kw_climate", "Climate / energy", "#eda100")]
for k, name, c in series:
    ax.plot(kw_year.index, kw_year[k], color=c, lw=2, marker="o", ms=5, label=name)
    ax.text(2026.15, kw_year[k].iloc[-1], name, color=INK, va="center", fontsize=9)
ax.set(xlim=(2018.8, 2027.9), ylabel="Share of early-stage announcements",
       title="Themes named in early-stage funding announcements")
ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
ax.legend(frameon=False, loc="upper left", fontsize=8)
ax.text(0.99, -0.16, "2026 = Jan–Jun only", transform=ax.transAxes, ha="right", fontsize=8, color=MUTED)
fig.tight_layout(); fig.savefig(OUT / "fig5_themes.png"); plt.close(fig)

# 7) Playbook: predicted probability for concrete founder profiles ------------------------
# Refit the logistic model on every labelled cohort (year excluded) and score scenarios.
final = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000)).fit(Xp, lab.success)
base = pd.Series(0.0, index=Xp.columns)
base[["amount_disclosed", "has_lead"]] = 1
base["log_investors"], base["log_news"], base["age_at_round"] = np.log1p(2), np.log1p(2), 2


def scen(**kw):
    s = base.copy()
    for k, v in kw.items():
        s[k.replace("__", "=")] = v
    return s


sc = {
    "Baseline: US enterprise-app seed, median size, 2 investors, unknown lead": scen(),
    "+ raise 2x the stage median": scen(amount_vs_peers=1),
    "+ 6 investors in the round": scen(amount_vs_peers=1, log_investors=np.log1p(6)),
    "+ lead with 20 prior deals": scen(amount_vs_peers=1, log_investors=np.log1p(6), log_lead_prior=np.log1p(20)),
    "+ heavy news coverage (10 articles)": scen(amount_vs_peers=1, log_investors=np.log1p(6),
                                               log_lead_prior=np.log1p(20), log_news=np.log1p(10)),
    "Weak profile: half-median raise, 1 investor, no lead, 7 years old": scen(
        amount_vs_peers=-1, log_investors=np.log1p(1), has_lead=0, age_at_round=7, log_news=np.log1p(1)),
}
play = pd.Series({k: final.predict_proba(pd.DataFrame([v]))[0, 1] for k, v in sc.items()}, name="p_stepup_36m")
play.to_csv(OUT / "playbook_scenarios.csv")
print("\nScenario probabilities (pooled 2019-23 cohorts; recent cohorts run lower)\n", play.round(3))
print("\nData end:", DATA_END.date(), "| outputs in", OUT)
