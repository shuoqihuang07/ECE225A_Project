"""Typeset the report as a PDF and as LaTeX source.

Run from the project root after analysis/complete.py. Requires ReportLab.
The text comes from the team-edited Word file, output/docx/startup_funding_analysis.docx
(read by doc/docx_source.py); the figures are drawn here from the saved analysis tables.
Pass --generated to typeset the text this script writes from the analysis instead.
Writes output/pdf/startup_funding_analysis.pdf and output/latex/ (the .tex file, vector
figures, and a zip for Overleaf). Both are built from the same blocks, so they always agree.
An optional path argument overrides the destination PDF.
"""
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate,
    PageTemplate, Paragraph, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "analysis" / "output" / "complete"
DESTINATION = ROOT / "output" / "pdf" / "startup_funding_analysis.pdf"
LATEX_DIR = ROOT / "output" / "latex"
DOCX = ROOT / "output" / "docx" / "startup_funding_analysis.docx"
TITLE = "ECE 225 Project Report"
SUBTITLE = "Follow-On Funding Across Startup Categories, 2019-2024"
AUTHORS = "Shuoqi Huang, Angyang Li"
NOTE = "AI-assisted analysis draft"
PRIMARY = "Step-up, 36 months"
MARGIN, GUTTER = 45, 16
COLUMN = (letter[0] - 2 * MARGIN - GUTTER) / 2
FIG_SCALE = 0.88  # PDF figure width as a share of the column
BLUE, RUST, GREY = "#17688b", "#a34930", "#656c73"

STYLES = {
    "section": ParagraphStyle("section", fontName="Times-Roman", fontSize=10.6, leading=13,
                              alignment=TA_CENTER, spaceBefore=5, spaceAfter=6, keepWithNext=True),
    "subsection": ParagraphStyle("subsection", fontName="Times-Italic", fontSize=10.6, leading=12.5,
                                 spaceBefore=5, spaceAfter=4, keepWithNext=True),
    "body": ParagraphStyle("body", fontName="Times-Roman", fontSize=10.55, leading=12.6,
                           firstLineIndent=8, alignment=TA_JUSTIFY, spaceAfter=6),
    "equation": ParagraphStyle("equation", fontName="Times-Roman", fontSize=11.2, leading=15,
                               alignment=TA_CENTER, spaceBefore=3, spaceAfter=6),
    "caption": ParagraphStyle("caption", fontName="Times-Roman", fontSize=9.35, leading=11.1,
                              alignment=TA_CENTER, spaceBefore=4, spaceAfter=8),
    "cell": ParagraphStyle("cell", fontName="Times-Roman", fontSize=9.5, leading=11.2),
    "header": ParagraphStyle("header", fontName="Times-Bold", fontSize=9.35, leading=11),
    "cell_small": ParagraphStyle("cell_small", fontName="Times-Roman", fontSize=8.7, leading=10.2),
    "header_small": ParagraphStyle("header_small", fontName="Times-Bold", fontSize=8.7, leading=10.2),
    "lead": ParagraphStyle("lead", fontName="Times-Roman", fontSize=10.55, leading=12.6,
                           spaceBefore=4, spaceAfter=4, keepWithNext=True),
    "item": ParagraphStyle("item", fontName="Times-Roman", fontSize=10.55, leading=12.6,
                           alignment=TA_JUSTIFY, leftIndent=13, bulletIndent=0, spaceAfter=4),
    "reference": ParagraphStyle("reference", fontName="Times-Roman", fontSize=9.2, leading=10.7,
                                leftIndent=13, firstLineIndent=-13, spaceAfter=3),
    "code": ParagraphStyle("code", fontName="Courier", fontSize=8.3, leading=11,
                           leftIndent=8, spaceAfter=5),
}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#9aa3aa",
    "axes.axisbelow": True, "grid.color": "#dce2e6", "grid.linewidth": .65,
    "legend.fontsize": 7.2, "figure.dpi": 100,
})


def read(name):
    return pd.read_csv(RESULTS / f"{name}.csv")


# The report is a list of format-neutral blocks (dicts); pdf_story() and latex_document()
# turn the same blocks into ReportLab flowables and LaTeX source. Text uses ReportLab's
# small markup (<b>, <i>, <sub>, <super>, <br/>, <link href>, &lt; &gt; &nbsp;).
def paragraph(text, style="body"):
    return {"kind": "para", "text": text, "style": style}


def chart(fig, caption):
    png, pdf = BytesIO(), BytesIO()
    fig.savefig(png, format="png", dpi=300, facecolor="white")
    fig.savefig(pdf, format="pdf", facecolor="white")
    aspect = fig.get_figheight() / fig.get_figwidth()
    plt.close(fig)
    number = re.match(r"<b>Fig\. (\d+)\.</b>", caption).group(1)
    return {"kind": "figure", "png": png.getvalue(), "pdf": pdf.getvalue(), "aspect": aspect,
            "caption": caption, "name": f"fig{number}"}


def table(title, headers, rows, weights, compact=False, note=None):
    return {"kind": "table", "title": title, "headers": headers, "rows": rows,
            "weights": weights, "compact": compact, "note": note}


def pdf_table(block):
    compact, weights = block["compact"], block["weights"]
    cell = "cell_small" if compact else "cell"
    cells = [[Paragraph(h, STYLES["header_small" if compact else "header"]) for h in block["headers"]]]
    cells.extend([[Paragraph(str(v), STYLES[cell]) for v in row] for row in block["rows"]])
    tab = Table(cells, colWidths=[COLUMN * w for w in weights], spaceAfter=8)
    tab.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), .6, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), .4, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), .6, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2.5 if compact else 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2.5 if compact else 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2 if compact else 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2 if compact else 3),
    ]))
    parts = [Paragraph(block["title"], STYLES["caption"]), tab]
    if block["note"]:
        parts.append(Paragraph(block["note"], STYLES["caption"]))
    return KeepTogether(parts)


def target_figure():
    fig, ax = plt.subplots(figsize=(3.5, 1.19), layout="constrained")
    ax.set(xlim=(-8, 42), ylim=(-.8, .8))
    ax.axis("off")
    ax.plot([0, 36], [0, 0], color=GREY, lw=1.15)
    ax.scatter([0, 17, 36], [0, 0, 0], color=[BLUE, RUST, BLUE], s=30, zorder=3)
    ax.text(0, -.2, "Entry round\nMonth 0", ha="center", va="top")
    ax.text(17, .2, "Higher stage or\n≥2× entry amount", ha="center", va="bottom")
    ax.text(36, -.2, "Window closes\nMonth 36", ha="center", va="top")
    return chart(fig, "<b>Fig. 1.</b> Example follow-up window. The illustrated qualifying round would produce a positive label.")


def cohort_figure(cohort):
    fig, ax = plt.subplots(figsize=(3.5, 1.81), layout="constrained")
    for months, shift, color, marker in [(24, -.11, BLUE, "o"), (36, .11, RUST, "s")]:
        g = cohort.loc[(cohort.months == months) & (cohort.year <= 2024)]
        ax.errorbar(g.year + shift, g.rate, yerr=[g.rate - g.lo, g.hi - g.rate],
                    label=f"{months} months", fmt=marker, color=color, capsize=2, ms=4)
    ax.set(xticks=range(2019, 2025), ylim=(0, .54), ylabel="Observed step-up rate")
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="y")
    ax.legend(frameon=False, ncols=2, loc="upper right")
    return chart(fig, "<b>Fig. 2.</b> Step-up rates by entry cohort. Bars show 95% Wilson intervals. The most recent cohort at each horizon includes entries through June 12.")


def trajectory_figure(rates):
    years = rates[rates.split.isna()].assign(year=lambda d: d.cohort.astype(int))
    fig, axes = plt.subplots(2, 1, figsize=(3.5, 3.1), layout="constrained", sharex=True)
    panels = [("Stage", [("Pre-seed / angel", "#568363", "^"), ("Seed / pre-A", BLUE, "o"), ("Series A", RUST, "s")]),
              ("Theme", [("AI / ML", BLUE, "o"), ("SaaS / software", "#7b5c99", "D"),
                         ("B2B / enterprise", "#6f6c63", "s"), ("Financial products", RUST, "^")])]
    overall = years[years.dimension.eq("All")]
    for ax, (dimension, styles) in zip(axes, panels):
        ax.plot(overall.year, overall.rate, ls="--", color=GREY, lw=1.1, label="All entries")
        for level, color, marker in styles:
            g = years[years.dimension.eq(dimension) & years.level.eq(level)].set_index("year")
            g = g.rate.where(g.n >= 30).reindex(range(2019, 2025))
            ax.plot(g.index, g.values, marker=marker, ms=3, lw=1.15, color=color, label=level)
        ax.set(ylim=(0, .78), ylabel="24-month rate")
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.grid(axis="y")
        ax.legend(frameon=False, ncols=2, loc="upper right", fontsize=6.4, handlelength=1.6)
        ax.set_title(f"By entry {dimension.lower()}" if dimension == "Stage" else "By announcement theme",
                     fontsize=7.6, loc="left")
    axes[1].set_xticks(range(2019, 2025))
    return chart(fig, "<b>Fig. 3.</b> 24-month step-up rate by entry year. Points with fewer than 30 entries are hidden. The 2024 cohort covers entries through June 12, 2024.")


def period_figure(rates):
    r = rates[rates.split.eq(2022)]
    overall = r[r.dimension.eq("All")].set_index("cohort").rate
    fig, axes = plt.subplots(2, 1, figsize=(3.5, 3.85), layout="constrained",
                             gridspec_kw={"height_ratios": [13, 8]}, sharex=True)
    for ax, dimension in zip(axes, ["Sector", "Region"]):
        g = r[r.dimension.eq(dimension) & r.level.ne("Other")]
        w = g.pivot(index="level", columns="cohort", values="rate").sort_values("2019-21")
        n = g.pivot(index="level", columns="cohort", values="n").sum(axis=1)
        y = np.arange(len(w))
        ax.hlines(y, w["2022-24"], w["2019-21"], color="#c3ccd2", lw=2)
        ax.scatter(w["2019-21"], y, color=BLUE, s=14, zorder=3, label="2019-21 entrants")
        ax.scatter(w["2022-24"], y, color=RUST, s=14, zorder=3, label="2022-24 entrants")
        for period, color in [("2019-21", BLUE), ("2022-24", RUST)]:
            ax.axvline(overall[period], color=color, lw=.8, ls=":")
        ax.set_yticks(y, [f"{s.replace(' & ', ' / ')} ({int(n[s])})" for s in w.index], fontsize=6.3)
        ax.set_title(dimension, fontsize=7.6, loc="left")
        ax.grid(axis="x")
    axes[1].set(xlim=(0, .45), xlabel="24-month step-up rate")
    axes[1].xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    axes[0].legend(frameon=False, fontsize=6.4, loc="lower right")
    return chart(fig, "<b>Fig. 4.</b> Step-up rates before and after 2022 by sector and region. Dotted lines mark all entrants in each period. Counts are entries across both periods.")


def trend_figure(themes):
    fig, ax = plt.subplots(figsize=(3.5, 1.5), layout="constrained")
    for col, label, color, marker in [("kw_ai", "AI / ML", BLUE, "o"), ("kw_saas_software", "SaaS / software", RUST, "s"),
                                      ("kw_climate", "Climate / energy", "#568363", "^")]:
        ax.plot(themes.year, themes[col], marker=marker, ms=3, label=label, color=color)
    ax.set(xticks=themes.year, ylim=(0, .29), ylabel="Share of early rounds")
    ax.tick_params(axis="x", labelsize=7)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="y")
    ax.legend(frameon=False, loc="upper left", ncols=2, fontsize=6.6)
    last = themes.iloc[-1]
    return chart(fig, f"<b>Fig. 5.</b> Share of early-stage announcements matching theme keywords. The {int(last.year)} sample ends on June 12 ({int(last.n)} announcements).")


def forecast_figure(predictions, past_rate):
    monthly = predictions.groupby("origin")[["y", "baseline", "Entry logistic"]].mean()
    fig, ax = plt.subplots(figsize=(3.5, 1.6), layout="constrained")
    ax.plot(monthly.index, monthly["Entry logistic"], color=RUST, lw=1.3, label="Model prediction")
    ax.plot(monthly.index, monthly.baseline, color=GREY, lw=1.2, ls="--", label="Historical rate")
    ax.plot(monthly.index, monthly.y, color=BLUE, lw=1.3, marker="o", ms=3, label="Observed")
    ticks = monthly.index[::3]
    ax.set(xticks=ticks, xticklabels=[t.strftime("%b %y") for t in ticks], ylim=(0, .7),
           ylabel="36-month step-up rate", xlabel="Entry month of test companies")
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="y")
    ax.legend(frameon=False, ncols=3, loc="upper center", fontsize=6.6)
    return chart(fig, "<b>Fig. 6.</b> Forecasts made with only past outcomes, against what happened. Each month's model was trained on companies whose 36-month window had closed, mostly 2019-20 entrants.")


def percent(x, digits=1):
    return f"{x:.{digits}%}"


def q_text(q):
    return "n/e" if pd.isna(q) else f"{q:.2f}"


TERM_LABELS = {
    "amount_vs_peers": ("Relative amount (doubling)", "Entry characteristic"),
    "log_investors": ("Investors (one log unit)", "Entry characteristic"),
    "log_lead_prior": ("Lead deals (one log unit)", "Entry characteristic"),
    "age_at_round": ("Company age (one year)", "Entry characteristic"),
    "region_India": ("India vs. US", "Entry characteristic"),
    "sector_g_Business Services": ("Business Services sector", "Entry characteristic"),
    "amount_disclosed": ("Amount disclosed", "Label mechanics"),
    "stage_Pre-seed": ("Pre-seed vs. seed", "Label mechanics"),
    "stage_Series A": ("Series A vs. seed", "Label mechanics"),
}


def report_blocks():
    audit = json.loads((RESULTS / "data_audit.json").read_text())
    cleaning = audit["entry_cleaning"]
    cohort = read("cohort_rates")
    c36 = cohort.query("months == 36").set_index("year")
    themes = read("theme_shares").set_index("year", drop=False)
    all_effects = read("funding_effects")
    effects = all_effects.query("variant == @PRIMARY").set_index("term")
    rung = all_effects.query("variant == 'Higher stage only, 36 months'").set_index("term")
    groups = read("funding_group_tests").set_index("group")
    metrics = read("replay_metrics")
    comparison = metrics.query("variant == @PRIMARY").set_index("model")
    n_test = int(comparison.loc["Entry logistic", "n"])
    markets = read("sector_momentum").set_index("sector_g")
    all_rates = read("category_trend_rates")
    all_tests = read("category_trend_tests")
    yc_groups = read("yc_groups")
    yc_effects = read("yc_effects")
    yc_years = read("yc_by_year").set_index("year")
    matched = read("matched_status").set_index("status_group")
    proxy = audit["yc_proxy_test"]

    # Main trend specification: step-up label, 24-month horizon, 2019-21 vs 2022-24.
    rates = all_rates.query("label == 'step' and months == 24")
    rates = rates[rates.split.isna() | rates.split.eq(2022)]
    tests = all_tests.set_index(["label", "months", "split", "dimension", "level"]).sort_index()
    main = tests.loc[("step", 24, 2022)]
    family_min = all_tests.groupby(["label", "months", "split"]).p_fdr.min()
    overall = rates.query("dimension == 'All'").set_index("cohort").rate
    period_rate = lambda dim, level, p: rates.query(
        "dimension == @dim and level == @level and cohort == @p").rate.iloc[0]
    ai, ai23 = main.loc[("Theme", "AI / ML")], tests.loc[("step", 24, 2023, "Theme", "AI / ML")]
    stage36 = tests.loc[("step", 36, 2022, "Stage", "joint")]

    logistic = comparison.loc["Entry logistic"]
    trees = comparison.loc["Entry gradient boosting"]
    base = comparison.loc["baseline"]
    energy = markets.loc["Energy & Environment"]
    recent = audit["recent_24_month_stepup_rate"]
    n36 = int(c36.n.sum())
    missing = {k: v / audit["funding_rounds"] for k, v in audit["funding_missing"].items()}

    yc_n = int(yc_effects.query("model == 'Snapshot characteristics'").n.iloc[0])
    resolved = yc_groups.query("status == 'Exit share of resolved'").set_index(["variable", "level"])
    status_rate = yc_groups.query("status != 'Exit share of resolved'").set_index(["variable", "level", "status"]).rate
    exit_model = yc_effects.query("model == 'Exit among resolved'").set_index("term")
    inactive_model = yc_effects.query("model == 'Snapshot characteristics' and status == 'Inactive'").set_index("term")
    predictions = read("replay_predictions").query("variant == @PRIMARY")
    predictions["origin"] = pd.to_datetime(predictions.origin)
    good_rate = c36.loc[[2019, 2020], "stepups"].sum() / c36.loc[[2019, 2020], "n"].sum()
    hard_rate = c36.loc[[2022, 2023], "stepups"].sum() / c36.loc[[2022, 2023], "n"].sum()
    yc_resolved_n = int(exit_model.n.iloc[0])
    pooled_exit = int(yc_years["Acquired or public"].sum()) / yc_resolved_n
    yc_active = int(yc_years["Active"].sum()) / yc_n
    yr = lambda v, l: resolved.loc[(v, l)]
    still_active = lambda v, l: 1 - status_rate[(v, l, "Acquired or public")] - status_rate[(v, l, "Inactive")]
    eff = lambda t, frame=effects: f"{frame.loc[t, 'odds_ratio']:.2f}"
    ci = lambda t, frame=effects: f"{frame.loc[t, 'lo']:.2f}–{frame.loc[t, 'hi']:.2f}"
    yq = lambda t: exit_model.loc[t, "p_fdr"]

    p = paragraph
    s = lambda text: p(text, "section")
    sub = lambda text: p(text, "subsection")

    theme_rows = []
    for level in ["AI / ML", "SaaS / software", "B2B / enterprise", "Financial products",
                  "Marketplace / e-commerce", "Consumer brand", "Climate / energy", "Hardware", "Bio / clinical"]:
        r = main.loc[("Theme", level)]
        theme_rows.append((level.replace("Marketplace / e-commerce", "Marketplace"),
                           f"{100 * period_rate('Theme', level, '2019-21'):.0f}→"
                           f"{100 * period_rate('Theme', level, '2022-24'):.0f}",
                           f"{r.or_early:.2f}→{r.or_late:.2f}", q_text(r.p_fdr),
                           q_text(tests.loc[("step", 24, 2023, "Theme", level), "p_fdr"]),
                           q_text(tests.loc[("rung", 24, 2022, "Theme", level), "p_fdr"])))
    for dimension in ["Stage", "Sector", "Region"]:
        theme_rows.append((f"{dimension} (joint)", "", "", q_text(main.loc[(dimension, "joint"), "p_fdr"]),
                           q_text(tests.loc[("step", 24, 2023, dimension, "joint"), "p_fdr"]),
                           q_text(tests.loc[("rung", 24, 2022, dimension, "joint"), "p_fdr"])))

    passing = [t for t in TERM_LABELS if t in effects.index and
               (effects.loc[t, "p_fdr"] < .05 or (t in rung.index and rung.loc[t, "p_fdr"] < .05))]
    star = lambda frame, t: "*" if frame.loc[t, "p_fdr"] < .05 else ""
    effect_rows = [(TERM_LABELS[t][0], f"{eff(t)}{star(effects, t)}", f"{eff(t, rung)}{star(rung, t)}",
                    TERM_LABELS[t][1]) for t in passing]

    share = lambda v, l, st: status_rate[(v, l, st)]
    iq = lambda t: inactive_model.loc[t, "p_fdr"]
    yc_rows = []
    for label, var, level, term in [
        ("B2B (reference)", "industry_g", "B2B", None),
        ("Fintech", "industry_g", "Fintech", "industry_g_Fintech"),
        ("Healthcare", "industry_g", "Healthcare", "industry_g_Healthcare"),
        ("Consumer", "industry_g", "Consumer", "industry_g_Consumer"),
        ("Tag: SaaS", "tag", "SaaS", "tag: SaaS"),
        ("Tag: Marketplace", "tag", "Marketplace", "tag: Marketplace"),
        ("US / Canada", "location", "US / Canada", "location_US / Canada"),
        ("International", "location", "International", None),
    ]:
        n_all = int(yc_groups.query("variable == @var and level == @level and status == 'Inactive'").n.iloc[0])
        odds = "—" if term is None else f"{inactive_model.loc[term, 'odds_ratio']:.2f}{'*' if iq(term) < .05 else ''}"
        yc_rows.append((label, f"{n_all:,}", percent(share(var, level, "Acquired or public"), 0),
                        percent(share(var, level, "Inactive"), 0), percent(still_active(var, level), 0), odds))
    b2b_n = int(yc_groups.query("variable == 'industry_g' and level == 'B2B' and status == 'Inactive'").n.iloc[0])
    con_n = int(yc_groups.query("variable == 'industry_g' and level == 'Consumer' and status == 'Inactive'").n.iloc[0])

    exit_snap = yc_effects.query("model == 'Snapshot characteristics' and status == 'Acquired or public'").set_index("term")
    advice = [
        f"<b>1. Plan as if the next round will be hard.</b> Assume about a {percent(hard_rate, 0)} chance of a step-up within three years, the rate for 2022-23 entrants, not the {percent(good_rate, 0)} of 2019-20 entrants. Set spending so the company can keep operating if the next round arrives late, smaller, or not at all. This is our most confident advice: the drop appeared in every stage, sector and region, and no category escaped it in any of the 8 specifications. Do not treat either rate as your company's own probability: models trained on earlier cohorts predicted {percent(logistic.mean_prediction, 0)} for 2022-23 entrants, and {percent(logistic.event_rate, 0)} stepped up.",
        f"<b>2. If you can choose, raise a larger first round from more investors, with an experienced lead.</b> A round twice its stage median went with higher odds of a step-up (OR {eff('amount_vs_peers')}), as did more investors (OR {eff('log_investors')} per log unit) and a lead with more past deals (OR {eff('log_lead_prior')}). Part of this is that strong companies attract such rounds. But these investors also bring follow-on capital and contacts, so we expect part of the effect to be real.",
        f"<b>3. Do not choose a sector because it is popular.</b> AI rose from {percent(themes.kw_ai[2022], 0)} to {percent(themes.kw_ai[themes.year.max()], 0)} of announcements and Energy / Environment roughly doubled its share, but neither had a reliably higher step-up rate (Energy {percent(energy.rate, 0)}, CI {percent(energy.lo, 0)}-{percent(energy.hi, 0)}, vs. {percent(recent, 0)} overall). Sector alone (AUC {comparison.loc['Sector', 'auc']:.2f}) and region alone (AUC {comparison.loc['Region', 'auc']:.2f}) ranked later entrants no better than chance. Choose the business you can build well.",
        f"<b>4. If undecided, lean toward B2B or SaaS over consumer; if you go consumer, keep more runway.</b> Among 2019-22 YC companies, {percent(share('industry_g', 'Consumer', 'Inactive'), 0)} of consumer and {percent(share('industry_g', 'B2B', 'Inactive'), 0)} of B2B companies are inactive (adjusted OR {eff('industry_g_Consumer', inactive_model)}), and SaaS-tagged companies had higher odds of acquisition or IPO (OR {eff('tag: SaaS', exit_snap)}). These were different YC-selected teams, so switching markets may not change a given team's outcome. This is a weaker guess than items 1-3.",
        f"<b>5. In healthcare, raise for a longer timeline.</b> {percent(still_active('industry_g', 'Healthcare'), 0)} of 2019-22 YC healthcare companies are still active. Fewer are inactive than B2B (OR {eff('industry_g_Healthcare', inactive_model)}), and fewer have been acquired or gone public (OR {eff('industry_g_Healthcare', exit_snap)}). Outcomes arrive later, so plan for more time between rounds.",
    ]
    unsupported = [
        ("How to get from zero to first revenue or funding, or whether to raise at all.",
         "Every funding-data company had already raised a reported round, and YC companies were already selected. Answering this needs data that follows companies from formation, including those that never raise."),
        ("Whether follow-on funding means a healthy business.",
         f"No revenue, profit or survival data. A profitable company that never raises again and one that shuts down both count as no step-up. Only {proxy['terminal_matches']} companies link both outcomes (OR {proxy['odds_ratio']:.1f}, 95% CI {proxy['lo']:.2f}-{proxy['hi']:.0f})."),
        ("Whether a bigger round, a different investor, business model or location would <i>cause</i> better outcomes.",
         f"All results are observational. Experienced leads (OR {eff('log_lead_prior')}) and larger syndicates (OR {eff('log_investors')}) go with step-ups, but strong companies attract them."),
        ("Whether AI's post-2022 rise or the Series A slowdown is real.",
         f"Suggestive point estimates, but <i>q</i> = {ai23.p_fdr:.2f} (AI, 2023 split) and {stage36.p_fdr:.2f} (stage, 36 months)."),
        ("Which location to choose.",
         f"Region: <i>q</i> = {groups.loc['Region', 'p_fdr']:.2f} in the funding data; US/Canada exit odds among resolved YC firms OR {eff('location_US / Canada', exit_model)}, CI {ci('location_US / Canada', exit_model)}."),
        ("A personal probability of success.",
         f"Models only rank companies within a cohort (AUC {logistic.auc:.2f}), and their probabilities failed after the 2022 shift."),
    ]

    return [
        s("I. INTRODUCTION"),
        p("This project asks how follow-on funding varied across startup categories and entry cohorts between 2019 and 2024, and what founders can learn from those patterns when planning their next round. <b>Q1:</b> how did the chance of raising a larger round change, and did the change differ by sector, region, entry stage, or business theme? <b>Q2:</b> which characteristics go with raising again, how do real exits and shutdowns compare across categories, and what can a founder act on?"),
        p("Two outcomes are used. The funding dataset records only financing, so its outcome is a <i>step-up</i>: within a fixed window after the company's first observed early-stage round, a later round at a higher stage or with a disclosed amount at least twice the entry amount (Fig. 1). A step-up is not profitability or survival. A profitable company that funds growth from customers and a company that shuts down both count as “no step-up.” The study therefore covers startups that had already raised, and what their next round looked like. The Y Combinator directory supplies a second outcome, acquisition, IPO, or shutdown, for a different set of companies."),
        target_figure(),
        s("II. DATA AND CLEANING"),
        p(f"<b>Funding records.</b> Fliar's public sample [1] contains {audit['funding_rounds']:,} announced rounds for {audit['funding_companies']:,} companies from January 2019 to June 12, 2026. Each row has a company domain, date, stage, USD amount, location, sector, founding year, investor information, and a news excerpt. {percent(missing['amount_usd'])} of rounds lack an amount and {percent(missing['lead_investor'])} lack a named lead. Rounds that were never reported in the news are missing."),
        p(f"<b>Unit of analysis and cleaning.</b> Each company contributes its first pre-seed, angel, seed, pre-Series A, or Series A round ({cleaning['entries_before_cleaning']:,} companies). The source sometimes merges unrelated firms that share a name, and some press releases are split into several rounds on one date. We drop {cleaning['dropped_prior_late_stage']} entries preceded by a Series B or later round and {cleaning['dropped_same_day_higher_stage']} with a higher-stage round on the same day, leaving {audit['entry_companies']:,}. The count of earlier rounds is not used: the remaining earlier rows almost all have an undisclosed stage, so the count reflects how a company was scraped. Cumulative news counts are a 2026 snapshot and are excluded."),
        p(f"<b>Labels and windows.</b> Only rounds strictly after the entry date count. Both amounts must be disclosed for the doubling rule, and 37% of all rounds have an undisclosed stage, so disclosure changes how a company can qualify. Each result is therefore repeated with a <i>rank-only</i> label (higher stage only). The data end on June 12, 2026, so a company is labelled only if its whole window ends by that date: {n36:,} companies for 36 months (entries from January 2019 through June 12, 2023) and {int(rates.query("dimension == 'All' and cohort in ['2019-21', '2022-24']").n.sum()):,} for 24 months (entries from January 2019 through June 12, 2024)."),
        p(f"<b>External data.</b> The YC directory export [2] gives {sum(audit['yc_status_counts'].values()):,} status records (active, inactive, acquired, public) with industry, tags, and location. Monthly U.S. federal funds rates [3] measure the financing climate."),

        s("III. HOW FOLLOW-ON FUNDING CHANGED (Q1)"),
        p(f"<b>Overall decline.</b> Among companies with a full three years of follow-up, {int(c36.stepups[2019])} of {int(c36.n[2019])} entrants in 2019 ({percent(c36.rate[2019])}) reached a higher stage or raised a round at least twice as large. For 2022 entrants, {int(c36.stepups[2022])} of {int(c36.n[2022]):,} did ({percent(c36.rate[2022])}). Every cohort has the same observation window, so the comparison is like for like (Fig. 2, Table I)."),
        cohort_figure(cohort),
        table("TABLE I. 36-MONTH STEP-UP OUTCOMES",
              ["Entry year", "Entries", "Step-ups", "Rate"],
              [(int(x.Index), f"{int(x.n):,}", int(x.stepups), percent(x.rate)) for x in c36.itertuples()],
              [.27, .24, .26, .23], compact=True),
        p("<b>Method.</b> For each entry stage, sector, region, and announcement theme we compute step-up rates by entry year and for two periods. To test whether a category's gap changed, a logistic model with entry-year fixed effects is compared with one that adds a category × late-period interaction. Likelihood-ratio <i>p</i>-values are corrected with Benjamini-Hochberg. The main specification uses the step-up label at 24 months with a 2019-21 vs. 2022-24 split. It is repeated with the rank-only label, a 36-month window, and a 2019-22 vs. 2023-24 split (8 specifications)."),
        trajectory_figure(rates),
        p(f"<b>The decline was broad.</b> The 24-month rate fell from {percent(overall['2019-21'])} for 2019-21 entrants to {percent(overall['2022-24'])} for 2022-24. Every stage group (Fig. 3), sector, and region (Fig. 4) fell. No category × period interaction passed correction in any of the 8 specifications. The smallest <i>q</i> in each ranged from {family_min.min():.2f} to {family_min.max():.2f}. The data do not show any category that escaped the 2022 downturn."),
        p(f"<b>Suggestive shifts.</b> Some point estimates moved in ways the sample cannot confirm. AI-themed entrants went from below the average rate to above it (odds ratio {ai.or_early:.2f} → {ai.or_late:.2f}). With the late period starting in 2023, the shift is larger ({ai23.or_early:.2f} → {ai23.or_late:.2f}, raw <i>p</i> = {ai23.p:.3f}) but <i>q</i> = {ai23.p_fdr:.2f}. Series A entrants fell more than pre-seed entrants ({percent(period_rate('Stage', 'Series A', '2019-21'), 0)} → {percent(period_rate('Stage', 'Series A', '2022-24'), 0)} vs. {percent(period_rate('Stage', 'Pre-seed / angel', '2019-21'), 0)} → {percent(period_rate('Stage', 'Pre-seed / angel', '2022-24'), 0)}; at 36 months <i>q</i> = {stage36.p_fdr:.2f}). B2B and financial-product themes moved the other way (Table II)."),
        period_figure(rates),
        table("TABLE II. CATEGORY GAPS BEFORE AND AFTER 2022",
              ["Group", "Rate (%)", "Odds ratio", "<i>q</i>", "<i>q</i> '23", "<i>q</i> rank"],
              theme_rows, [.31, .15, .22, .10, .11, .11], compact=True,
              note="Rates (2019-21→2022-24) and odds ratios use the main specification. <i>q</i> '23 uses the 2019-22 vs. 2023-24 split and <i>q</i> rank the rank-only label. n/e: too few late-period events."),
        p(f"<b>Deal flow is not success.</b> Shares of announcements moved more than outcomes did (Fig. 5). AI mentions rose from {percent(themes.kw_ai[2022])} in 2022 to {percent(themes.kw_ai[themes.year.max()])} in 2026. Energy and Environment rose from {percent(energy.early_share)} of early rounds in 2019-21 to {percent(energy.recent_share)} in mid-2024 to mid-2026. Its 2022-24 entrants stepped up at {percent(energy.rate)} (95% CI {percent(energy.lo)}-{percent(energy.hi)}), compared with {percent(recent)} overall."),
        trend_figure(themes),

        s("IV. HISTORICAL RATES AS FORECASTS"),
        p(f"A founder planning a raise might read the latest observed rate as their own odds. To show what goes wrong, twelve monthly L2 logistic models [4] predicted 36-month step-ups for companies entering from July 2022 to June 2023. Each used only companies whose window had already closed, mostly 2019-20 entrants, so the forecasts could have been made in real time."),
        forecast_figure(predictions, good_rate),
        p(f"For {n_test} later entrants the models predicted a {percent(logistic.mean_prediction, 0)} step-up rate; {percent(logistic.event_rate, 0)} stepped up (Fig. 6). Simply carrying forward the historical rate was just as far off ({percent(base.mean_prediction, 0)}), though its constant forecasts had lower Brier loss ({base.brier:.3f} vs. {logistic.brier:.3f}). The models still ranked companies within the cohort better than chance (AUC {logistic.auc:.3f}, 95% CI {logistic.lo:.3f}-{logistic.hi:.3f}; boosted trees [5] {trees.auc:.3f}), but sector ({comparison.loc['Sector', 'auc']:.2f}) and region ({comparison.loc['Region', 'auc']:.2f}) alone did not, and a lagged federal funds rate did not help ({comparison.loc['Entry logistic + lagged rate', 'auc']:.3f}). Past rates describe the market a cohort raised in, not the next one, so Section VII treats them as scenarios."),

        s("V. FUNDING-DATA ASSOCIATIONS (Q2)"),
        p(f"A logistic regression on all {n36:,} 36-month entries includes entry year, stage, sector, region, announcement themes, and round characteristics. Table III lists every non-year term that passes Benjamini-Hochberg correction at 5% under either label. <i>Label mechanics</i> terms follow from how the outcome is defined. Pre-seed has more rungs above it than seed, and the doubling rule requires a disclosed amount. The disclosure odds ratio falls from {eff('amount_disclosed')} to {eff('amount_disclosed', rung)} under the rank-only label."),
        table("TABLE III. ADJUSTED ODDS RATIOS (* = <i>q</i> &lt; 0.05)",
              ["Term", "Main", "Rank", "Reading"], effect_rows, [.42, .13, .13, .32], compact=True),
        p(f"Sector, region, and announcement keywords added little as groups (<i>q</i> = {groups.loc['Sector', 'p_fdr']:.2f}, {groups.loc['Region', 'p_fdr']:.2f}, {groups.loc['Announcement keywords', 'p_fdr']:.2f}). Entry year had a likelihood-ratio statistic of {groups.loc['Entry year', 'lr']:.0f}, against {groups.loc['Sector', 'lr']:.1f} for sector. Experienced leads, larger syndicates, and larger rounds go with step-ups, but strong companies attract them, so these terms mostly measure quality rather than levers."),

        s("VI. REAL OUTCOMES: Y COMBINATOR (Q2)"),
        p(f"The YC directory records whether a company was acquired, went public, or shut down. Table IV covers all {yc_n:,} companies from 2019-2022 batches, including those still active, with adjusted odds of being inactive from a logistic model with batch, industry, location, and common tags. The AI tag and current team size are excluded because surviving companies update both."),
        p(f"Consumer companies had a higher observed inactive share than B2B companies ({percent(share('industry_g', 'Consumer', 'Inactive'))} of {con_n} vs. {percent(share('industry_g', 'B2B', 'Inactive'))} of {b2b_n:,}; adjusted OR {eff('industry_g_Consumer', inactive_model)}, 95% CI {ci('industry_g_Consumer', inactive_model)}, <i>q</i> = {iq('industry_g_Consumer'):.3f}). Healthcare companies were less often inactive (OR {eff('industry_g_Healthcare', inactive_model)}) and {percent(still_active('industry_g', 'Healthcare'), 0)} were still active, pointing to longer timelines. These were different YC-selected teams, so the comparison describes risk by category, not how a founder's prospects would change if they switched customers."),
        table("TABLE IV. YC 2019-22 BATCHES: STATUS OF ALL COMPANIES",
              ["Group", "<i>n</i>", "Acquired / public", "Inactive", "Active", "Inactive adj. OR"], yc_rows,
              [.27, .10, .16, .14, .13, .20], compact=True,
              note="* <i>q</i> &lt; 0.05. Tags are compared with untagged companies."),
        p(f"<b>Resolved companies only.</b> Treating still-active companies as undecided, as the project plan proposed, leaves {yc_resolved_n} acquired, public, or inactive companies. Among them, consumer companies exited in {percent(yr('industry_g', 'Consumer').rate, 0)} of cases and B2B companies in {percent(yr('industry_g', 'B2B').rate, 0)} (adjusted OR {eff('industry_g_Consumer', exit_model)}, <i>q</i> = {yq('industry_g_Consumer'):.3f}). SaaS and marketplace differences did not pass correction. Most companies are still active, so these shares rest on a minority of each group."),
        p(f"<b>Link between outcomes.</b> Only {proxy['matched_labelled']} YC companies matched the funding data with a complete window. {matched.loc['Acquired or public', 'stepup']} of {matched.loc['Acquired or public'].sum()} acquired or public firms and {matched.loc['Inactive', 'stepup']} of {matched.loc['Inactive'].sum()} inactive firms had a step-up (OR {proxy['odds_ratio']:.1f}, 95% CI {proxy['lo']:.2f}-{proxy['hi']:.0f}): the expected direction, but too few to show that a step-up tracks real success."),

        s("VII. RECOMMENDATIONS FOR FOUNDERS AND SCOPE LIMITS"),
        p("These are our best guesses for founders who have raised a first round and are planning the next, ordered from most to least confident. Most rest on associations, not proven causes, and the evidence is given with each."),
        *[p(text) for text in advice],
        p("<b>What we cannot advise on.</b> Table V lists questions these data cannot answer."),
        table("TABLE V. WHAT THE DATA CANNOT TELL A FOUNDER", ["Question", "Why not"], unsupported, [.46, .54], compact=True),
        p("<b>What would answer the broader question.</b> Choosing which business to start is a wider question than the one these data answer. Each limit we found points to data that would be needed. Another model fitted to the current sample would leave the question open."),
        p(f"<i>Who is in the sample.</i> All {audit['funding_companies']:,} funding-data companies had already announced a round, and all {yc_n:,} YC companies had already passed YC selection. Companies that bootstrapped, never raised, or raised without press coverage are missing, so no rate here starts from formation. A sample drawn at formation, such as business registrations, would include them."),
        p(f"<i>What is measured.</i> A step-up records only financing, and even that is incomplete: {percent(missing['amount_usd'], 0)} of rounds lack an amount and 37% lack a stage. Only {proxy['terminal_matches']} companies have both a funding label and a final YC outcome, with a single shut-down company that had a step-up (OR {proxy['odds_ratio']:.1f}, 95% CI {proxy['lo']:.2f}-{proxy['hi']:.0f}). Revenue, profit, or five-year survival recorded for every company would be needed."),
        p(f"<i>How long, and in which markets.</i> {percent(yc_active, 0)} of 2019-22 YC companies are still active, so final outcomes are known for only {yc_resolved_n:,} of {yc_n:,}. The 36-month windows cover entrants from January 2019 through June 12, 2023, who raised in one boom and one downturn. Following several cohorts for five or more years, across more than one funding cycle, would separate what a company does from when it raised."),
        p(f"<i>What describes a company.</i> Sector and region alone ranked later entrants no better than chance (item 3), so a category label carries little information. Comparing business types fairly would need company measures taken at founding, such as early revenue and growth, team background, and how much capital the business needs."),

        s("REFERENCES"),
        p('[1] Fliar Research, <link href="https://fliarbi.com/datasets/"><i>Global Startup Funding Rounds 2019–2026</i></link>, public company-sampled release, 2026.', "reference"),
        p('[2] <link href="https://github.com/yc-oss/api">yc-oss/api</link>, unofficial public Y Combinator directory, local snapshot.', "reference"),
        p('[3] Board of Governors of the Federal Reserve System, <link href="https://fred.stlouisfed.org/series/FEDFUNDS"><i>Federal Funds Effective Rate</i></link>, FRED, series FEDFUNDS.', "reference"),
        p('[4] Scikit-learn developers, <link href="https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html"><i>LogisticRegression</i></link>, scikit-learn 1.9.1 documentation.', "reference"),
        p('[5] Scikit-learn developers, <link href="https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingClassifier.html"><i>HistGradientBoostingClassifier</i></link>, scikit-learn 1.9.1 documentation.', "reference"),
    ]


def pdf_story(blocks):
    story = [NextPageTemplate("body")]
    for b in blocks:
        if b["kind"] == "para":
            # A bare URL cannot wrap; start it on a new line so the line before is not stretched.
            text = re.sub(r' (<link href="(https?://[^"]+)">\2</link>)', r"<br/>\1", b["text"])
            story.append(Paragraph(text, STYLES[b["style"]]))
        elif b["kind"] == "list":
            story += [Paragraph(item, STYLES["item"], bulletText=f"{n}.")
                      for n, item in enumerate(b["items"], 1)]
        elif b["kind"] == "figure":
            image = Image(BytesIO(b["png"]), width=COLUMN * FIG_SCALE, height=COLUMN * FIG_SCALE * b["aspect"])
            story.append(KeepTogether([image, Paragraph(b["caption"], STYLES["caption"])]))
        else:
            story.append(pdf_table(b))
    return story


def default_front():
    return {"title": TITLE, "subtitle": SUBTITLE, "note": NOTE,
            "authors": [(a.strip(), "") for a in AUTHORS.split(",")], "affiliation": []}


def draw_front(canvas, front):
    """Title and IEEE-style author blocks: one column per author, affiliation, then e-mail."""
    size = 22
    while canvas.stringWidth(front["title"], "Times-Roman", size) > letter[0] - 2 * MARGIN:
        size -= .5
    canvas.setFont("Times-Roman", size)
    canvas.drawCentredString(letter[0] / 2, 716, front["title"])
    n = len(front["authors"])
    for i, (name, email) in enumerate(front["authors"]):
        # Two authors sit over the two text columns; otherwise spread them evenly.
        x = MARGIN + COLUMN / 2 + i * (COLUMN + GUTTER) if n == 2 else letter[0] * (i + 1) / (n + 1)
        y = 690
        canvas.setFont("Times-Roman", 11)
        canvas.drawCentredString(x, y, name)
        canvas.setFont("Times-Italic", 9.5)
        for line in front["affiliation"]:
            y -= 12
            canvas.drawCentredString(x, y, line)
        if email:
            y -= 12
            canvas.setFont("Times-Roman", 9.5)
            canvas.drawCentredString(x, y, email)
            canvas.linkURL(f"mailto:{email}", (x - 60, y - 2, x + 60, y + 9), relative=0)


def render_pdf(blocks, destination, front=None):
    def header(canvas, doc):
        canvas.setFont("Times-Roman", 9)
        canvas.drawRightString(letter[0] - MARGIN, 765, str(doc.page))
        if doc.page == 1 and front:
            draw_front(canvas, front)
        elif doc.page == 1:
            canvas.setFont("Times-Roman", 25)
            canvas.drawCentredString(letter[0] / 2, 714, TITLE)
            canvas.setFont("Times-Roman", 18)
            canvas.drawCentredString(letter[0] / 2, 686, SUBTITLE)
            canvas.setFont("Times-Roman", 11)
            canvas.drawCentredString(letter[0] / 2, 663, AUTHORS)
            canvas.setFont("Times-Italic", 10.5)
            canvas.drawCentredString(letter[0] / 2, 649, NOTE)

    def frames(top):
        return [Frame(MARGIN + i * (COLUMN + GUTTER), 42, COLUMN, top - 42,
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0) for i in range(2)]

    title_top = 639
    if front:
        title_top = 690 - 12 * (len(front["affiliation"]) + 1) - 22
    authors = ", ".join(a for a, _ in front["authors"]) if front else AUTHORS
    doc = BaseDocTemplate(str(destination), pagesize=letter, title=front["title"] if front else SUBTITLE,
                          author=authors)
    doc.addPageTemplates([
        PageTemplate("title", frames(title_top), onPage=header),
        PageTemplate("body", frames(744), onPage=header),
    ])
    doc.build(pdf_story(blocks))


# ---------------------------------------------------------------- LaTeX back end
UNICODE_TEX = {"→": r"$\rightarrow$", "×": r"$\times$", "≥": r"$\geq$", "≤": r"$\leq$", "−": "$-$",
               "–": "--", "—": "---", "μ": r"$\mu$", "Σ": r"$\Sigma$", "’": "'", "“": "``", "”": "''"}
TEX_SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
               "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
TAGS = {"b": ("\\textbf{", "}"), "i": ("\\textit{", "}"), "sub": ("\\textsubscript{", "}"),
        "super": ("\\textsuperscript{", "}"), "sup": ("\\textsuperscript{", "}")}
ENTITIES = {"&lt;": "$<$", "&gt;": "$>$", "&nbsp;": "~", "&amp;": r"\&"}
SMALL_WORDS = {"and", "or", "of", "the", "a", "an", "in", "on", "for", "to", "vs.", "with"}


def tex(text, cell=False):
    """Convert the report's ReportLab markup to LaTeX."""
    out = []
    for token in re.split(r"(<[^>]+>|&\w+;)", text):
        if not token:
            continue
        if token in ENTITIES:
            out.append(ENTITIES[token])
        elif token.startswith("<"):
            m = re.match(r"<(/?)(\w+)([^>]*)>", token)
            closing, name, attrs = m.groups()
            if name == "br":
                out.append(r"\newline " if cell else r"\\ ")
            elif name == "link":
                out.append("}" if closing else "\\href{%s}{" % re.search(r'href="([^"]+)"', attrs).group(1))
            elif name in TAGS:
                out.append(TAGS[name][1] if closing else TAGS[name][0])
        else:
            token = "".join(TEX_SPECIAL.get(c, c) for c in token)
            out.append("".join(UNICODE_TEX.get(c, c) for c in token))
    result = "".join(out)
    return re.sub(r" \[(\d)\]", lambda m: f"~\\cite{{ref{m.group(1)}}}", result)


def title_case(text):
    words = text.lower().split()
    fixed = []
    for i, w in enumerate(words):
        if re.fullmatch(r"\(?q\d\)?", w) or w.startswith("(q"):
            fixed.append(w.upper())
        elif w in {"yc", "y"}:
            fixed.append(w.upper())
        elif i and w in SMALL_WORDS:
            fixed.append(w)
        else:
            fixed.append(w[:1].upper() + w[1:])
    return " ".join(fixed)


def tex_table(b):
    total, gaps = sum(b["weights"]), 6 * (len(b["weights"]) - 1)  # 2 x 3pt padding between columns
    cols = "".join(r">{\raggedright\arraybackslash}p{\dimexpr %.4f\columnwidth-%.2fpt\relax}"
                   % (w / total, gaps * w / total) for w in b["weights"])
    caption = re.sub(r"^TABLE [IVX]+\.\s*", "", b["title"])
    lines = [r"\begin{table}[!htb]", r"\centering", r"\caption{%s}" % tex(caption),
             r"\label{tab:%s}" % re.sub(r"\W+", "-", caption.lower()).strip("-")[:30],
             r"\footnotesize" if b["compact"] else r"\small",
             r"\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{@{}%s@{}}" % cols, r"\toprule",
             " & ".join(r"\textbf{%s}" % tex(h, cell=True) for h in b["headers"]) + r" \\", r"\midrule"]
    spaced = any(len(str(v)) > 60 for row in b["rows"] for v in row)  # separate multi-line rows
    end = r" \\ \addlinespace[3pt]" if spaced else r" \\"
    lines += [" & ".join(tex(str(v), cell=True) for v in row) + end for row in b["rows"]]
    lines += [r"\bottomrule", r"\end{tabular}"]
    if b["note"]:
        lines += [r"\par\smallskip\parbox{\columnwidth}{\scriptsize %s}" % tex(b["note"])]
    lines.append(r"\end{table}")
    return "\n".join(lines)


def latex_document(blocks, front=None):
    body, refs = [], []
    for b in blocks:
        if b["kind"] == "figure":
            caption = re.sub(r"^<b>Fig\. \d+\.</b>\s*", "", b["caption"])
            body.append("\n".join([r"\begin{figure}[!htb]", r"\centering",
                                    r"\includegraphics[width=\columnwidth]{figures/%s.pdf}" % b["name"],
                                    r"\caption{%s}" % tex(caption), r"\label{fig:%s}" % b["name"],
                                    r"\end{figure}"]))
        elif b["kind"] == "table":
            body.append(tex_table(b))
        elif b["kind"] == "list":
            body.append("\n".join([r"\begin{enumerate}", *[r"\item " + tex(i) for i in b["items"]],
                                    r"\end{enumerate}"]))
        elif b["style"] == "section":
            heading = re.sub(r"^[IVX]+\.\s*", "", b["text"])
            if heading == "REFERENCES":
                continue
            body.append(r"\section{%s}" % tex(title_case(heading)))
        elif b["style"] == "subsection":
            body.append(r"\subsection{%s}" % tex(b["text"]))
        elif b["style"] == "reference":
            m = re.match(r"\[(\d+)\]\s*(.*)", b["text"])
            refs.append(r"\bibitem{ref%s} %s" % (m.group(1), tex(m.group(2))))
        elif b["style"] == "caption":
            body.append(r"{\footnotesize %s\par}" % tex(b["text"]))
        elif b["style"] == "lead":
            body.append(r"\noindent %s" % tex(b["text"]))
        else:
            body.append(tex(b["text"]))
    preamble = r"""%% Generated by doc/render_startup_funding_report.py from analysis/output/complete.
%% Edits here are overwritten on the next run: change the renderer, then rerun it.
\documentclass[conference]{IEEEtran}
\usepackage[T1]{fontenc}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{array}
\usepackage{placeins}
\usepackage{textcomp}
\usepackage[hidelinks]{hyperref}

%s

\begin{document}
\maketitle
""" % latex_front(front)
    bibliography = "\n".join([r"\FloatBarrier", r"\begin{thebibliography}{9}", *refs, r"\end{thebibliography}"])
    return preamble + "\n\n".join(body) + "\n\n" + bibliography + "\n\\end{document}\n"


def latex_front(front):
    if front is None:
        return (r"\title{%s\\[2pt]\Large %s}" % (TITLE, tex(SUBTITLE)) + "\n" +
                r"\author{\IEEEauthorblockN{%s}\\\IEEEauthorblockA{\textit{%s}}}" % (tex(AUTHORS), tex(NOTE)))
    blocks = []
    for name, email in front["authors"]:
        lines = [r"\textit{%s}" % tex(a) for a in front["affiliation"]] + ([tex(email)] if email else [])
        blocks.append(r"\IEEEauthorblockN{%s}" % tex(name) + "\n" + r"\IEEEauthorblockA{%s}" % r" \\ ".join(lines))
    return r"\title{%s}" % tex(front["title"]) + "\n" + r"\author{%s}" % "\n\\and\n".join(blocks)


def render_latex(blocks, directory, front=None):
    if directory.exists():
        shutil.rmtree(directory)
    (directory / "figures").mkdir(parents=True)
    for b in blocks:
        if b["kind"] == "figure":
            (directory / "figures" / f"{b['name']}.pdf").write_bytes(b["pdf"])
    (directory / "startup_funding_analysis.tex").write_text(latex_document(blocks, front))
    archive = shutil.make_archive(str(directory.parent / "startup_funding_analysis_latex"), "zip", directory)
    shutil.move(archive, directory / "startup_funding_analysis_latex.zip")


# A table that is in the Word file but no longer among the generated blocks.
EXTRA_TABLE_LAYOUT = {"SUPPORTED BY THE DATA": ([.42, .58], True)}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    destination = Path(args[0]) if args else DESTINATION
    destination.parent.mkdir(parents=True, exist_ok=True)
    generated = report_blocks()
    if "--generated" in sys.argv:
        blocks, front = generated, None
    else:
        from docx_source import docx_blocks
        figures = [b for b in generated if b["kind"] == "figure"]
        layout = {**EXTRA_TABLE_LAYOUT, **{re.sub(r"^TABLE [IVX]+\.\s*", "", b["title"]): (b["weights"], b["compact"])
                                           for b in generated if b["kind"] == "table"}}
        blocks, front = docx_blocks(DOCX, figures, layout)
    render_pdf(blocks, destination, front)
    render_latex(blocks, LATEX_DIR, front)
