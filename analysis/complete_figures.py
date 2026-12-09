"""Figures for the extended analysis. All marks come from computed results."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
from statsmodels.duration.survfunc import SurvfuncRight

OUT = Path(__file__).resolve().parent / "output" / "complete"
BLUE, RUST, GREY, INK = "#166b90", "#ae5033", "#747d88", "#182934"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
    "axes.labelcolor": INK, "axes.titlecolor": INK, "axes.spines.top": False,
    "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": "#aab7be", "axes.axisbelow": True,
    "xtick.color": INK, "ytick.color": INK, "ytick.major.size": 0,
    "grid.color": "#dce4e8", "grid.linewidth": 0.7,
    "savefig.facecolor": "white",
})


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=240, bbox_inches="tight", pad_inches=.08)
    plt.close(fig)


def render(entry, end, cohort, predictions, markets, recent_base, yc_years, fit_table):
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.0), layout="constrained")
    curves, fixed = axes
    cohorts = entry.loc[entry.year.between(2019, 2024)].groupby("year")
    colors = ["#22577a", "#5c7d97", "#358273", "#8865a4", "#ae5033", "#75736a"]
    for (year, g), color in zip(cohorts, colors):
        days = (g.first_step.fillna(end) - g.announced_date).dt.days
        surv = SurvfuncRight(days.to_numpy(), g.first_step.notna().astype(int).to_numpy())
        # End each curve where fewer than 20 observations remain under follow-up.
        right = min(float(np.sort(days)[-20]) / 30.4375, 36)
        t = surv.surv_times / 30.4375
        mask = t <= right
        curves.step(np.r_[0, t[mask], right], np.r_[0, 1 - surv.surv_prob[mask],
                    1 - surv.surv_prob[mask][-1]], where="post", lw=1.7,
                    label=str(year), color=color)
    curves.set(xlim=(0, 36), xticks=[0, 12, 24, 36], xlabel="Months since entry",
               title="Time to first observed step-up")
    curves.legend(frameon=False, ncols=3, fontsize=8, loc="upper left")
    for months, shift, color, marker in [(24, -.12, BLUE, "o"), (36, .12, RUST, "s")]:
        g = cohort[(cohort.months == months) & (cohort.year <= 2024)]
        fixed.errorbar(g.year + shift, g.rate, yerr=[g.rate - g.lo, g.hi - g.rate],
                       fmt=marker, color=color, capsize=2.5, label=f"{months} months")
    fixed.set(xticks=range(2019, 2025), xlabel="Entry cohort",
              title="Rates among fully observed entries")
    fixed.legend(frameon=False, fontsize=8, loc="upper right")
    for ax in axes:
        ax.set_ylim(0, .55)
        ax.grid(axis="y")
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    save(fig, "fig1_cohorts")

    g = predictions.loc[predictions.variant.eq("Step-up, 36 months")].sort_values(
        "Entry logistic", ascending=False, kind="stable"
    )
    bins = np.linspace(0, len(g), 11, dtype=int)
    g["decile"] = np.repeat(np.arange(10, 0, -1), np.diff(bins))
    lift = g.groupby("decile").y.mean()
    monthly = g.groupby("origin")[["Entry logistic", "y", "baseline"]].mean()
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 2.85), layout="constrained")
    ax, bx = axes
    ax.bar(lift.index, lift.values, color=BLUE, width=.72)
    ax.axhline(g.y.mean(), ls="--", lw=1, color=GREY, label="Pooled observed rate")
    ax.set(xlabel="Predicted step-up decile", xticks=range(1, 11), title="Ranking across test entries", ylim=(0, .57))
    ax.legend(frameon=False, fontsize=8)
    bx.plot(monthly.index, monthly["Entry logistic"], marker="s", ms=3, color=RUST, label="Logistic mean")
    bx.plot(monthly.index, monthly.y, marker="o", ms=3, color=BLUE, label="Observed")
    bx.plot(monthly.index, monthly.baseline, ls="--", lw=1.25, color=GREY, label="Historical mean")
    ticks = monthly.index[::3]
    bx.set(xticks=ticks, xticklabels=[t.strftime("%b %y") for t in ticks], ylim=(0, .57),
           xlabel="Entry month", title="Predicted and observed rates")
    bx.legend(frameon=False, fontsize=7.5, ncols=3, loc="center", bbox_to_anchor=(.5, .66))
    for a in axes:
        a.grid(axis="y")
        a.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    save(fig, "fig2_replay")

    # Show the largest absolute changes in share and their separate outcome uncertainty.
    data = markets.loc[markets.share_change_pp.abs().nlargest(7).index].sort_values("share_change_pp")
    labels = data.index.str.replace(" & ", " / ", regex=False)
    y = np.arange(len(data))
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(9.4, 2.85), sharey=True,
                                 gridspec_kw={"width_ratios": [1.1, 1]}, layout="constrained")
    ax.barh(y, data.share_change_pp, color=[BLUE if x > 0 else RUST for x in data.share_change_pp], height=.58)
    ax.axvline(0, color=GREY, lw=.8)
    ax.set(yticks=y, yticklabels=labels, xlabel="Change in share (percentage points)",
           title="Early-stage funding mix")
    bx.errorbar(data.rate, y, xerr=[data.rate - data.lo, data.hi - data.rate], fmt="o", capsize=2.5, color=BLUE)
    bx.axvline(recent_base, ls="--", lw=.9, color=GREY)
    bx.set(title="24-month step-up rate", xlabel="Share of fully observed companies")
    bx.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    bx.grid(axis="x")
    save(fig, "fig3_market")

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(9.4, 2.75), layout="constrained")
    y = np.arange(len(yc_years))
    p = yc_years.div(yc_years.sum(axis=1), axis=0)
    left = np.zeros(len(p))
    for status, color in [("Acquired or public", BLUE), ("Inactive", RUST), ("Active", "#bbc7cf")]:
        ax.barh(y, p[status], left=left, color=color, height=.65, label=status)
        left += p[status].to_numpy()
    ax.set(yticks=y, yticklabels=[f"{int(i)} (n={n:,})" for i, n in yc_years.sum(axis=1).items()],
           title="YC status by batch year", xlim=(0, 1))
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.legend(frameon=False, fontsize=7.5, loc="upper center", bbox_to_anchor=(.5, -.15), ncols=3)
    models = ["Features + cohort year", "Features + observed rate path", "Features + lagged rate"]
    fitted = fit_table[fit_table["sample"].eq("Global")].set_index("model").loc[models]
    bx.barh(range(len(models)), fitted.deviance_reduction_vs_features, color=[BLUE, "#7a969d", RUST], height=.55)
    reductions = fitted.deviance_reduction_vs_features
    x_max = max(1, reductions.max())
    for i, delta in enumerate(reductions):
        bx.text(delta + .02 * x_max, i, f"{delta:.1f}", va="center", fontsize=8)
    bx.set(yticks=range(len(models)), yticklabels=["Cohort year", "Observed rate path", "Lagged rate"],
           title="Added in-sample fit", xlabel="Deviance reduction vs. features alone", xlim=(0, 1.16 * x_max))
    bx.invert_yaxis()
    bx.grid(axis="x")
    save(fig, "fig4_yc_rates")


STAGE_COLORS = [("Pre-seed / angel", "#358273"), ("Seed / pre-A", BLUE), ("Series A", RUST)]
THEME_COLORS = [("AI / ML", BLUE), ("SaaS / software", "#8865a4"), ("Financial products", RUST),
                ("B2B / enterprise", "#75736a")]


def _yearly(rates, label, months):
    r = rates[rates.label.eq(label) & rates.months.eq(months) & rates.split.isna()]
    return r.assign(year=r.cohort.astype(int))


def _trajectories(rates, label, name, title):
    """Rows: 24- and 36-month horizons. Columns: entry stage and announcement theme."""
    fig, axes = plt.subplots(2, 2, figsize=(9.4, 5.6), layout="constrained", sharex=True, sharey=True)
    for row, months in zip(axes, (24, 36)):
        years = _yearly(rates, label, months)
        overall = years[years.dimension.eq("All")]
        for ax, dimension, colors in [(row[0], "Stage", STAGE_COLORS), (row[1], "Theme", THEME_COLORS)]:
            ax.plot(overall.year, overall.rate, ls="--", color=GREY, lw=1.2, label="All entries")
            for level, color in colors:
                g = years[years.dimension.eq(dimension) & years.level.eq(level)].set_index("year")
                g = g.rate.where(g.n >= 30).reindex(range(2019, 2025))  # hide cells under 30 entries
                ax.plot(g.index, g.values, marker="o", ms=3.5, color=color, label=level)
            ax.set_ylim(0, .8)
            ax.grid(axis="y")
            ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        row[0].set_ylabel(f"{months}-month {title} rate")
    axes[0, 0].set_title("By entry stage")
    axes[0, 1].set_title("By announcement theme")
    for ax in axes[1]:
        ax.set(xticks=range(2019, 2025), xlabel="Entry cohort (cells under 30 entries hidden)")
    for ax in axes[0]:
        ax.legend(frameon=False, fontsize=7.5, ncols=2, loc="upper right")
    save(fig, name)


def _dumbbell(ax, rates, dimension, label, months, split):
    r = rates[rates.label.eq(label) & rates.months.eq(months) & rates.split.eq(split)]
    early, late = sorted(r.cohort.unique())
    g = r[r.dimension.eq(dimension) & r.level.ne("Other")]
    w = g.pivot(index="level", columns="cohort", values="rate").sort_values(early)
    n = g.pivot(index="level", columns="cohort", values="n").sum(axis=1)
    overall = r[r.dimension.eq("All")].set_index("cohort").rate
    y = np.arange(len(w))
    ax.hlines(y, w[late], w[early], color="#c3ccd2", lw=2.2)
    ax.scatter(w[early], y, color=BLUE, s=22, zorder=3, label=f"{early} entrants")
    ax.scatter(w[late], y, color=RUST, s=22, zorder=3, label=f"{late} entrants")
    for cohort, color in [(early, BLUE), (late, RUST)]:
        ax.axvline(overall[cohort], color=color, lw=.8, ls=":")
    ax.set_yticks(y, [f"{lvl.replace(' & ', ' / ')} ({int(n[lvl])})" for lvl in w.index], fontsize=8)
    ax.set(xlim=(0, .5), title=dimension)
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="x")


def render_trends(rates, yc_groups):
    _trajectories(rates, "step", "fig5_category_trends", "step-up")
    _trajectories(rates, "rung", "fig5b_category_trends_rank_only", "higher-stage")

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(9.4, 3.6), layout="constrained",
                                 gridspec_kw={"width_ratios": [1.15, 1]})
    _dumbbell(ax, rates, "Sector", "step", 24, 2022)
    _dumbbell(bx, rates, "Region", "step", 24, 2022)
    for a in (ax, bx):
        a.set_xlabel("24-month step-up rate")
    bx.legend(frameon=False, fontsize=7.5, loc="lower right")
    save(fig, "fig6_sector_region_periods")

    # YC real outcomes: exit share among resolved companies, with the still-active share as context.
    rows = [("Industry", "industry_g", lvl) for lvl in ["B2B", "Fintech", "Industrials", "Healthcare",
                                                        "Real Estate and Construction", "Consumer"]]
    rows += [("Tag", "tag", lvl) for lvl in ["SaaS", "Developer Tools", "B2B", "Fintech", "E-commerce",
                                             "Consumer", "Marketplace"]]
    rows += [("Location", "location", lvl) for lvl in ["US / Canada", "International"]]
    resolved = yc_groups[yc_groups.status.eq("Exit share of resolved")].set_index(["variable", "level"])
    status = yc_groups[yc_groups.status.ne("Exit share of resolved")].set_index(["variable", "level", "status"])
    all_exit = resolved.loc[resolved.index.get_level_values(0) == "industry_g"]
    pooled = all_exit.events.sum() / all_exit.n.sum()
    fig, ax = plt.subplots(figsize=(7.2, 4.4), layout="constrained")
    y, labels, colors = [], [], {"Industry": BLUE, "Tag": "#8865a4", "Location": RUST}
    for i, (kind, var, lvl) in enumerate(rows):
        r = resolved.loc[(var, lvl)]
        active = 1 - status.loc[(var, lvl, "Acquired or public"), "rate"] - status.loc[(var, lvl, "Inactive"), "rate"]
        pos = i + {"Industry": 0, "Tag": 1, "Location": 2}[kind]
        ax.errorbar(r.rate, pos, xerr=[[r.rate - r.lo], [r.hi - r.rate]], fmt="o", ms=4.5,
                    color=colors[kind], capsize=2.5)
        ax.text(.93, pos, f"{active:.0%}", va="center", ha="right", fontsize=8, color=GREY)
        y.append(pos)
        labels.append(f"{kind}: {lvl.replace(' and ', ' & ')} (n={int(r.n)})")
    ax.text(.93, -1, "Still active", va="center", ha="right", fontsize=8, color=GREY)
    ax.axvline(pooled, color=GREY, lw=.9, ls="--")
    ax.set_yticks(y, labels, fontsize=8)
    ax.set(xlim=(0, .95), ylim=(max(y) + .8, -1.6),
           xlabel="Exit share among resolved companies (acquired or public vs. inactive)",
           title="YC 2019-22 batches: real outcomes by category")
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="x")
    save(fig, "fig7_yc_exit_share")
