"""Build a company-level modelling table from the funding-round sample.

Unit of analysis: a company's first observed early-stage round ("entry round").
Success label: within WINDOW months of the entry round the company raises a
later round that is a step up -- a higher rung on the stage ladder, or a
disclosed amount at least 2x the entry amount.

Every feature is known on the day of the entry round (no look-ahead).
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "fliar_funding_rounds" / "global_startup_funding_sample.csv"
DATA_END = pd.Timestamp("2026-06-30")
WINDOW_MONTHS = 36

LADDER = {
    "Pre-seed": 0, "Angel": 0, "Crowdfunding": 0,
    "Seed": 1, "Pre-Series A": 1.5, "Series A": 2, "Pre-Series B": 2.5,
    "Series B": 3, "Pre-Series C": 3.5, "Series C": 4, "Pre-Series D": 4.5,
    "Series D": 5, "Series E": 6, "Series F": 7, "Series G": 8, "Series H": 9,
}
EARLY = ["Pre-seed", "Angel", "Seed", "Pre-Series A", "Series A"]

# Business-model / theme flags read from the announcement sentence.
KEYWORDS = {
    "kw_ai": r"\b(?:ai|a\.i\.|artificial intelligence|machine learning|ml|llm|genai|generative|deep learning|agentic|ai-\w+)\b",
    "kw_saas_software": r"\b(?:saas|software|cloud|api|developer|no-code|low-code|automation)\b",
    "kw_platform": r"\bplatform\b",
    "kw_marketplace": r"\b(?:marketplace|e-?commerce|online store|delivery|on-demand)\b",
    "kw_b2b": r"\b(?:b2b|enterprise|enterprises|businesses|smbs?|smes?|workflow)\b",
    "kw_consumer_brand": r"\b(?:d2c|dtc|direct-to-consumer|brand|consumers?|lifestyle|beauty|fashion|snack|beverage)\b",
    "kw_hardware": r"\b(?:hardware|robot\w*|device|devices|sensor\w*|chip\w*|semiconductor\w*|drone\w*|satellite\w*|batter\w+|manufactur\w+)\b",
    "kw_bio": r"\b(?:therap\w+|clinical|biotech\w*|drug\w*|oncology|pharma\w*|diagnostic\w*|medical device)\b",
    "kw_fin": r"\b(?:payments?|lending|loans?|credit|banking|neobank|insur\w+|wealth|trading)\b",
    "kw_crypto": r"\b(?:crypto\w*|blockchain|web3|defi|nft\w*|token\w*)\b",
    "kw_climate": r"\b(?:climate|carbon|solar|renewable\w*|clean energy|sustainab\w+|ev|electric vehicle\w*|hydrogen)\b",
    "kw_data_security": r"\b(?:cybersecurity|security|data|analytics|infrastructure)\b",
}

REGION = {
    "United States": "US", "Canada": "Canada", "India": "India",
    "United Kingdom": "UK", "Israel": "Israel", "China": "China",
    **{c: "Europe" for c in [
        "Germany", "France", "Spain", "Netherlands", "Switzerland", "Sweden",
        "Italy", "Ireland", "Denmark", "Finland", "Norway", "Belgium",
        "Austria", "Portugal", "Poland", "Estonia", "Czech Republic",
        "Lithuania", "Greece", "Luxembourg", "Romania", "Hungary", "Latvia",
        "Iceland", "Bulgaria", "Croatia", "Ukraine", "Turkey"]},
    **{c: "SE Asia & Oceania" for c in [
        "Singapore", "Australia", "Indonesia", "New Zealand", "Vietnam",
        "Malaysia", "Philippines", "Thailand"]},
    **{c: "East Asia" for c in ["Japan", "South Korea", "Hong Kong", "Taiwan"]},
    **{c: "Latin America" for c in [
        "Brazil", "Mexico", "Colombia", "Argentina", "Chile", "Peru", "Uruguay"]},
    **{c: "Middle East & Africa" for c in [
        "United Arab Emirates", "Saudi Arabia", "Egypt", "Nigeria", "Kenya",
        "South Africa", "Ghana", "Pakistan", "Bahrain", "Qatar", "Jordan",
        "Morocco", "Tunisia", "Senegal", "Uganda", "Rwanda", "Kuwait"]},
}


SECTOR_MERGE = {  # the classifier splits "X" and "X Tech"; pool them for sample size
    "Food and Agriculture Tech": "Food & Agriculture", "Food and Agriculture": "Food & Agriculture",
    "Energy Tech": "Energy & Environment", "Energy": "Energy & Environment",
    "Environment Tech": "Energy & Environment", "Environment": "Energy & Environment",
    "Healthtech": "Healthtech & Healthcare", "Healthcare": "Healthtech & Healthcare",
    "Real Estate and Construction Tech": "Real Estate & Construction",
    "Real Estate and Construction": "Real Estate & Construction",
    "Edtech": "Education", "Education": "Education",
    "Retail": "Retail & Consumer Goods", "Consumer Goods": "Retail & Consumer Goods",
    "High Tech": "High Tech / AI / Semis", "AI-native": "High Tech / AI / Semis",
    "Semiconductors": "High Tech / AI / Semis",
    "Fintech": "Fintech & Financial Services", "Financial Services": "Fintech & Financial Services",
    "Investment Industry": "Fintech & Financial Services",
}

def load_rounds() -> pd.DataFrame:
    d = pd.read_csv(CSV, parse_dates=["announced_date"])
    d = d.sort_values(["company_domain", "announced_date", "amount_usd"]).reset_index(drop=True)
    d["rung"] = d["stage"].map(LADDER)
    d["region"] = d["country"].map(REGION).fillna("Other")
    return d


def lead_experience(d: pd.DataFrame) -> pd.Series:
    """How many rounds the lead investor had already led before this round."""
    s = d.sort_values("announced_date")
    exp = s.groupby("lead_investor").cumcount()
    exp[s["lead_investor"].isna()] = 0
    return exp.reindex(d.index)


def entry_flags(rounds: pd.DataFrame, entry: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Flag entries whose round history contradicts an early-stage entry.

    prior_late_stage: a Series B or later (or Growth / PE) round is dated before the entry,
    usually a domain shared by unrelated companies or a recap row.
    same_day_higher: a higher-stage round is announced on the entry date, usually one press
    release split into several rows, so the entry is not the company's real stage that day.
    """
    m = rounds[["company_domain", "announced_date", "rung", "stage"]].merge(
        entry[["company_domain", "announced_date", "rung"]], on="company_domain", suffixes=("", "_entry"))
    late = m.rung.ge(3) | m.stage.eq("Growth / PE")
    prior = m[m.announced_date.lt(m.announced_date_entry) & late].company_domain
    same = m[m.announced_date.eq(m.announced_date_entry) &
             (m.rung.gt(m.rung_entry) | m.stage.eq("Growth / PE"))].company_domain
    return entry.company_domain.isin(set(prior)), entry.company_domain.isin(set(same))


def build(window_months: int = WINDOW_MONTHS) -> pd.DataFrame:
    d = load_rounds()
    d["lead_prior_rounds"] = lead_experience(d)

    # Median round size per stage and year, to express "raised more than peers".
    med = d.groupby(["stage", "year"])["amount_usd"].median().rename("peer_median")
    d = d.join(med, on=["stage", "year"])

    d["n_prior_rounds"] = d.groupby("company_domain").cumcount()
    early = d[d["stage"].isin(EARLY)]
    entry = early.groupby("company_domain").head(1).copy()

    window = pd.DateOffset(months=window_months)
    rows = []
    by_co = {k: g for k, g in d.groupby("company_domain")}
    for r in entry.itertuples():
        later = by_co[r.company_domain]
        later = later[later["announced_date"] > r.announced_date]
        in_win = later[later["announced_date"] <= r.announced_date + window]
        step = (in_win["rung"] > r.rung) | (
            in_win["amount_usd"] >= 2 * r.amount_usd if pd.notna(r.amount_usd) else False
        )
        # time to first step-up at any horizon (for survival curves)
        step_all = (later["rung"] > r.rung) | (
            later["amount_usd"] >= 2 * r.amount_usd if pd.notna(r.amount_usd) else False
        )
        t_event = (later.loc[step_all, "announced_date"].min() - r.announced_date).days if step_all.any() else np.nan
        rows.append((r.Index, int(step.any()), int(len(in_win) > 0), t_event))
    lab = pd.DataFrame(rows, columns=["idx", "success", "any_followon", "days_to_stepup"]).set_index("idx")
    e = entry.join(lab)
    e["flag_prior_late_stage"], e["flag_same_day_higher"] = entry_flags(d, e)
    e["flagged"] = e.flag_prior_late_stage | e.flag_same_day_higher

    e["days_observed"] = (DATA_END - e["announced_date"]).dt.days
    e["fully_observed"] = e["announced_date"] + window <= DATA_END
    e["age_at_round"] = (e["year"] - e["founded_year"]).clip(lower=0)
    e["amount_disclosed"] = e["amount_usd"].notna().astype(int)
    e["log_amount"] = np.log10(e["amount_usd"])
    e["amount_vs_peers"] = np.log2(e["amount_usd"] / e["peer_median"])
    e["has_lead"] = e["lead_investor"].notna().astype(int)
    e["log_lead_prior"] = np.log1p(e["lead_prior_rounds"])
    e["log_investors"] = np.log1p(e["investor_count"])
    e["log_news"] = np.log1p(e["news_mentions"])
    text = (e["news_excerpt"].fillna("") + " " + e["company_name"].fillna("")).str.lower()
    for k, pat in KEYWORDS.items():
        e[k] = text.str.contains(pat, regex=True).astype(int)
    return e


if __name__ == "__main__":
    e = build()
    out = ROOT / "analysis" / "output"
    out.mkdir(parents=True, exist_ok=True)
    e.to_csv(out / "entry_rounds.csv", index=False)
    print("entry companies:", len(e), "| fully observed:", int(e.fully_observed.sum()),
          "| flagged:", int(e.flagged.sum()))
    f = e[e.fully_observed]
    print(f.groupby("year")[["success", "any_followon"]].agg(["mean", "size"]).round(3))
    print(f.groupby("stage")["success"].agg(["mean", "size"]).round(3))
    print(e[list(KEYWORDS)].mean().round(3))
    print(f.n_prior_rounds.value_counts().head())
