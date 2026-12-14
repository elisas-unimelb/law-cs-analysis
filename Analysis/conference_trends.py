# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "openpyxl>=3.1,<4",
# ]
# ///

"""Generate the conference-level proportion and absolute-count figures.

The tracked full-corpus workbook is the sole data source. The generated CSV
contains counts, proportions, and presentation-only square-root transforms. The
generated PGFPlots sources keep proportions separate while placing venue and
all-venue counts on one shared count axis. The relative-absolute figures pair
annual counts (bars) with annual proportions (line) on twin axes, overall and
per venue, the latter with a least-squares linear fit to the proportion.
"""

from __future__ import annotations

import csv
import logging
import math
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_WORKBOOK = REPO_ROOT / "data" / "all-papers-keyword-scope.xlsx"
SOURCE_SHEET = "all_papers_with_scope"
OUTPUT_CSV = REPO_ROOT / "figures" / "conference_trends_pgfplots.csv"
OUTPUT_PROPORTIONS_TEX = REPO_ROOT / "figures" / "conference_proportions_pgfplots.tex"
OUTPUT_COUNTS_TEX = REPO_ROOT / "figures" / "conference_counts_pgfplots.tex"
OUTPUT_OVERALL_TEX = (
    REPO_ROOT / "figures" / "conference_relative_absolute_overall_pgfplots.tex"
)
OUTPUT_VENUES_TEX = (
    REPO_ROOT / "figures" / "conference_relative_absolute_venues_pgfplots.tex"
)

YEARS = tuple(range(2014, 2024))
VENUES = ("CCS", "NDSS", "SP", "USENIX", "PETS")
COLUMN_PREFIX = {
    "CCS": "ccs",
    "NDSS": "ndss",
    "SP": "sp",
    "USENIX": "usenix",
    "PETS": "pets",
}
VENUE_LABEL = {
    "CCS": "CCS",
    "NDSS": "NDSS",
    "SP": r"IEEE S\&P",
    "USENIX": "USENIX Security",
    "PETS": "PETS",
}

LOGGER = logging.getLogger(__name__)


def load_counts() -> tuple[Counter[tuple[int, str]], Counter[tuple[int, str]]]:
    """Load and validate annual venue counts from the full-corpus workbook."""
    workbook = load_workbook(SOURCE_WORKBOOK, read_only=True, data_only=True)
    try:
        sheet = workbook[SOURCE_SHEET]
        rows = sheet.iter_rows(values_only=True)
        headers = next(rows)
        column = {value: index for index, value in enumerate(headers)}
        required = {"Venue", "Year", "Title", "In Scope"}
        missing = required - set(column)
        if missing:
            raise ValueError(f"Full-corpus workbook is missing columns: {missing}")

        reviewed: Counter[tuple[int, str]] = Counter()
        engaged: Counter[tuple[int, str]] = Counter()
        scope_values: set[str] = set()
        for row in rows:
            if not row[column["Title"]]:
                continue
            year = int(row[column["Year"]])
            venue = str(row[column["Venue"]]).strip()
            in_scope = str(row[column["In Scope"]] or "").strip()
            scope_values.add(in_scope)
            if year not in YEARS or venue not in VENUES:
                raise ValueError(f"Unexpected year/venue pair: {year}, {venue!r}")
            reviewed[year, venue] += 1
            if in_scope == "Yes":
                engaged[year, venue] += 1

        if scope_values != {"Yes", "No"}:
            raise ValueError(f"Unexpected scope values: {scope_values}")
        missing_cells = [
            (year, venue)
            for year in YEARS
            for venue in VENUES
            if reviewed[year, venue] == 0
        ]
        if missing_cells:
            raise ValueError(f"Missing year/venue cells: {missing_cells}")
        return reviewed, engaged
    finally:
        workbook.close()


def build_rows(
    reviewed: Counter[tuple[int, str]],
    engaged: Counter[tuple[int, str]],
) -> list[dict[str, Any]]:
    """Create one output row per year with venue and all-venue totals."""
    output_rows: list[dict[str, Any]] = []
    for year in YEARS:
        row: dict[str, Any] = {"year": year}
        for venue in VENUES:
            prefix = COLUMN_PREFIX[venue]
            count = engaged[year, venue]
            row[f"{prefix}_count"] = count
            row[f"{prefix}_count_sqrt"] = math.sqrt(count)
            row[f"{prefix}_prop"] = count / reviewed[year, venue]
            row[f"{prefix}_reviewed"] = reviewed[year, venue]
        row["total_count"] = sum(engaged[year, venue] for venue in VENUES)
        row["total_count_sqrt"] = math.sqrt(row["total_count"])
        row["total_label"] = row["total_count"] if year in {2014, 2023} else ""
        row["total_reviewed"] = sum(reviewed[year, venue] for venue in VENUES)
        row["total_prop"] = row["total_count"] / row["total_reviewed"]
        output_rows.append(row)
    for prefix in (*COLUMN_PREFIX.values(), "total"):
        slope, intercept = linear_fit(rows=output_rows, column=f"{prefix}_prop")
        for row in output_rows:
            row[f"{prefix}_fit"] = intercept + slope * row["year"]
    return output_rows


def linear_fit(rows: list[dict[str, Any]], column: str) -> tuple[float, float]:
    """Return the ordinary least-squares (slope, intercept) of column on year."""
    years = [row["year"] for row in rows]
    values = [row[column] for row in rows]
    mean_year = sum(years) / len(years)
    mean_value = sum(values) / len(values)
    slope = sum(
        (year - mean_year) * (value - mean_value)
        for year, value in zip(years, values, strict=True)
    ) / sum((year - mean_year) ** 2 for year in years)
    return slope, mean_value - slope * mean_year


def write_csv(rows: list[dict[str, Any]]) -> None:
    """Write PGFPlots-ready data with stable column order and precision."""
    fieldnames = ["year"]
    fieldnames.extend(f"{COLUMN_PREFIX[venue]}_count" for venue in VENUES)
    fieldnames.extend(f"{COLUMN_PREFIX[venue]}_count_sqrt" for venue in VENUES)
    fieldnames.extend(("total_count", "total_count_sqrt", "total_label"))
    fieldnames.extend(f"{COLUMN_PREFIX[venue]}_prop" for venue in VENUES)
    fieldnames.append("total_prop")
    fieldnames.extend(f"{COLUMN_PREFIX[venue]}_reviewed" for venue in VENUES)
    fieldnames.append("total_reviewed")
    fieldnames.extend(f"{COLUMN_PREFIX[venue]}_fit" for venue in VENUES)
    fieldnames.append("total_fit")

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(
            output_file,
            fieldnames=fieldnames,
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: f"{value:.6f}" if key.endswith(("_prop", "_sqrt", "_fit")) else value
                    for key, value in row.items()
                }
            )


def write_tex(rows: list[dict[str, Any]]) -> None:
    """Write separate proportion and count figures consumed by main.tex."""
    csv_path = "figures/conference_trends_pgfplots.csv"
    venue_totals = {
        COLUMN_PREFIX[venue]: sum(row[f"{COLUMN_PREFIX[venue]}_count"] for row in rows)
        for venue in VENUES
    }
    all_venues_total = sum(row["total_count"] for row in rows)
    proportions_tex = rf"""% Generated by analysis/conference_trends_pgfplots.py; do not edit.
\begin{{tikzpicture}}
\begin{{axis}}[
    width=8.4cm,
    height=4.9cm,
    axis lines=left,
    axis line style={{black!45}},
    ymajorgrids=true,
    xmajorgrids=false,
    grid style={{black!7}},
    tick label style={{font=\scriptsize}},
    symbolic x coords={{2014,2015,2016,2017,2018,2019,2020,2021,2022,2023}},
    xtick={{2014,2016,2018,2020,2022,2023}},
    enlarge x limits=0.035,
    xlabel={{Year of publication}},
    ylabel={{Proportion of papers}},
    ymin=0,
    ymax=0.45,
    ytick={{0,0.1,0.2,0.3,0.4}},
    yticklabel={{\pgfmathprintnumber[fixed,precision=1]{{\tick}}}},
    every axis plot/.append style={{thick,mark size=1.7pt}},
    legend style={{
        at={{(0.5,1.025)}},
        anchor=south,
        legend columns=3,
        draw=none,
        font=\scriptsize,
        /tikz/every even column/.append style={{column sep=4pt}}
    }},
    legend cell align={{center}},
]
\addplot[color=chartblue,mark=*] table[x=year,y=ccs_prop,col sep=comma] {{{csv_path}}};
\addlegendentry{{CCS}}
\addplot[color=chartgreen,mark=square*,dashed] table[x=year,y=ndss_prop,col sep=comma] {{{csv_path}}};
\addlegendentry{{NDSS}}
\addplot[color=chartgold!85!black,mark=triangle*] table[x=year,y=sp_prop,col sep=comma] {{{csv_path}}};
\addlegendentry{{IEEE S\&P}}
\addplot[color=chartrose,mark=diamond*,dashdotted] table[x=year,y=usenix_prop,col sep=comma] {{{csv_path}}};
\addlegendentry{{USENIX}}
\addplot[color=chartteal,mark=pentagon*,densely dotted] table[x=year,y=pets_prop,col sep=comma] {{{csv_path}}};
\addlegendentry{{PETS}}
\addplot[black,very thick,mark=none] table[x=year,y=total_prop,col sep=comma] {{{csv_path}}};
\addlegendentry{{All venues}}
\end{{axis}}
\end{{tikzpicture}}
"""
    counts_tex = rf"""% Generated by analysis/conference_trends_pgfplots.py; do not edit.
\begin{{tikzpicture}}
\begin{{axis}}[
    width=8.4cm,
    height=4.65cm,
    axis lines=left,
    axis line style={{black!45}},
    ymajorgrids=true,
    xmajorgrids=false,
    grid style={{black!7}},
    tick label style={{font=\scriptsize}},
    symbolic x coords={{2014,2015,2016,2017,2018,2019,2020,2021,2022,2023}},
    xtick={{2014,2016,2018,2020,2022,2023}},
    enlarge x limits=0.035,
    xlabel={{Year of publication}},
    ylabel={{Number of papers}},
    ymin=0,
    ymax=16.0,
    ytick={{0,3.162278,5,7.071068,10,14.142136}},
    yticklabels={{0,10,25,50,100,200}},
    every axis plot/.append style={{thick,mark size=1.5pt}},
    legend style={{
        at={{(0.5,1.025)}},
        anchor=south,
        legend columns=3,
        draw=none,
        font=\scriptsize,
        /tikz/every even column/.append style={{column sep=3pt}}
    }},
    legend cell align={{center}},
]
\addplot[color=chartblue,mark=*] table[x=year,y=ccs_count_sqrt,col sep=comma] {{{csv_path}}};
\addlegendentry{{CCS ({venue_totals["ccs"]})}}
\addplot[color=chartgreen,mark=square*,dashed] table[x=year,y=ndss_count_sqrt,col sep=comma] {{{csv_path}}};
\addlegendentry{{NDSS ({venue_totals["ndss"]})}}
\addplot[color=chartgold!85!black,mark=triangle*] table[x=year,y=sp_count_sqrt,col sep=comma] {{{csv_path}}};
\addlegendentry{{IEEE S\&P ({venue_totals["sp"]})}}
\addplot[color=chartrose,mark=diamond*,dashdotted] table[x=year,y=usenix_count_sqrt,col sep=comma] {{{csv_path}}};
\addlegendentry{{USENIX ({venue_totals["usenix"]})}}
\addplot[color=chartteal,mark=pentagon*,densely dotted] table[x=year,y=pets_count_sqrt,col sep=comma] {{{csv_path}}};
\addlegendentry{{PETS ({venue_totals["pets"]})}}
\addplot[
    black!78,
    very thick,
    mark=*,
    mark size=1.5pt,
    nodes near coords,
    point meta=explicit symbolic,
    every node near coord/.append style={{font=\scriptsize\bfseries,anchor=south,yshift=2pt}},
] table[x=year,y=total_count_sqrt,meta=total_label,col sep=comma] {{{csv_path}}};
\addlegendentry{{All venues ({all_venues_total})}}
\end{{axis}}
\end{{tikzpicture}}
"""
    OUTPUT_PROPORTIONS_TEX.write_text(proportions_tex, encoding="utf-8")
    OUTPUT_COUNTS_TEX.write_text(counts_tex, encoding="utf-8")


def percent(value: float) -> str:
    """Format a proportion as a LaTeX percentage with one decimal place."""
    return f"{value * 100:.1f}\\%"


def signed_points(value: float) -> str:
    """Format a proportion-per-year slope as signed percentage points."""
    points = f"{abs(value) * 100:.1f}"
    return f"+{points}" if value >= 0 else f"$-${points}"


X_ENLARGE = 0.06
BAR_FRACTION = 0.7
SYMBOLIC_YEARS = ",".join(str(year) for year in YEARS)


def twin_axis_options(
    *,
    count_max: int,
    count_step: int,
    prop_max: float,
    prop_step: float,
    prop_precision: int,
    xticks: str,
    width_cm: float,
    height_cm: float,
    at: str,
    xticklabels: str | None = None,
    count_color: str | None = None,
    prop_color: str | None = None,
    percent_ticks: bool = False,
) -> tuple[str, str]:
    """Return the options of the paired count (left) and proportion (right) axes.

    ``count_color`` and ``prop_color`` colour each y axis to match its series,
    ``percent_ticks`` labels the proportion axis in percent, and
    ``xticklabels`` overrides the year labels shown at ``xticks``.
    """
    # Symbolic x coordinates reject unitless bar widths, so convert the bar
    # width from category units to an absolute length.
    x_units = (len(YEARS) - 1) * (1 + 2 * X_ENLARGE)
    bar_width_cm = BAR_FRACTION * width_cm / x_units
    shared = rf"""    at={{{at}}},
    anchor=origin,
    width={width_cm:g}cm,
    height={height_cm:g}cm,
    scale only axis,
    symbolic x coords={{{SYMBOLIC_YEARS}}},
    enlarge x limits={X_ENLARGE:g},
    axis line style={{black!45}},
    tick label style={{font=\scriptsize}},
    label style={{font=\scriptsize}},"""
    count_ticks = ",".join(str(t) for t in range(0, count_max + 1, count_step))
    xtick_labels = f"\n    xticklabels={{{xticklabels}}}," if xticklabels else ""

    def axis_style(color: str | None) -> str:
        if not color:
            return ""
        return (
            f"\n    y axis line style={{{color}}},"
            f"\n    ylabel style={{text={color}}},"
        )

    count_axis_style = axis_style(count_color)
    prop_axis_style = axis_style(prop_color)
    if percent_ticks:
        prop_tick_label = (
            r"\pgfmathparse{\tick*100}"
            r"\pgfmathprintnumber[fixed,precision=0]{\pgfmathresult}\%"
        )
    else:
        prop_tick_label = (
            rf"\pgfmathprintnumber[fixed,fixed zerofill,precision={prop_precision}]{{\tick}}"
        )
    steps = round(prop_max / prop_step)
    prop_ticks = ",".join(f"{i * prop_step:g}" for i in range(steps + 1))
    count_options = rf"""{shared}
    axis x line*=bottom,
    axis y line*=left,
    ybar,
    bar width={bar_width_cm:.4f}cm,
    xtick={{{xticks}}},{xtick_labels}
    xlabel={{Year of publication}},{count_axis_style}
    ylabel={{Number of papers}},
    ymin=0,
    ymax={count_max},
    ytick={{{count_ticks}}},
    ymajorgrids=true,
    grid style={{black!7}},"""
    prop_options = rf"""{shared}
    axis x line=none,
    axis y line*=right,
    ylabel={{Proportion of papers}},{prop_axis_style}
    ymin=0,
    ymax={prop_max:g},
    ytick={{{prop_ticks}}},
    yticklabel={{{prop_tick_label}}},"""
    return count_options, prop_options


FIT_STYLE = r"black!55,thick,dashed,mark=none"
# Figure 1 and the per-venue appendix figure use a colourblind-safe blue/orange
# pair (Okabe-Ito): the bars and the left axis in blue, the proportion line and
# the right axis in orange. The colours are defined inside each figure so they
# do not depend on main.tex.
OVERALL_COUNT_COLOR = "fig1blue"
OVERALL_PROP_COLOR = "fig1orange"
OVERALL_COLOR_DEFINITIONS = (
    rf"\definecolor{{{OVERALL_COUNT_COLOR}}}{{HTML}}{{0072B2}}" "\n"
    rf"\definecolor{{{OVERALL_PROP_COLOR}}}{{HTML}}{{D55E00}}"
)
OVERALL_BAR_STYLE = rf"fill={OVERALL_COUNT_COLOR}!45,draw=none"
OVERALL_LINE_STYLE = rf"{OVERALL_PROP_COLOR},very thick,mark=*,mark size=2pt"
# A borderless square swatch for the bars in the legends.
OVERALL_BAR_LEGEND = (
    r"legend image code/.code={\fill["
    + OVERALL_COUNT_COLOR
    + r"!45] (0cm,-0.11cm) rectangle (0.22cm,0.11cm);}"
)


def write_relative_absolute_tex(rows: list[dict[str, Any]]) -> None:
    """Write the overall and per-venue twin-axis count/proportion figures."""
    csv_path = "figures/conference_trends_pgfplots.csv"
    first, last = rows[0], rows[-1]
    all_venues_total = sum(row["total_count"] for row in rows)

    count_options, prop_options = twin_axis_options(
        count_max=250,
        count_step=50,
        # A 0-20% proportion axis keeps the line above the bars, so the
        # endpoint labels do not sit on the 2023 bar.
        prop_max=0.2,
        prop_step=0.05,
        prop_precision=2,
        xticks=SYMBOLIC_YEARS,
        xticklabels="2014,,2016,,2018,,2020,,2022,",
        width_cm=6.4,
        height_cm=3.9,
        at="(0,0)",
        count_color=OVERALL_COUNT_COLOR,
        prop_color=OVERALL_PROP_COLOR,
        percent_ticks=True,
    )
    overall_tex = rf"""% Generated by analysis/conference_trends_pgfplots.py; do not edit.
\begin{{tikzpicture}}
{OVERALL_COLOR_DEFINITIONS}
\begin{{axis}}[
{count_options}
]
\addplot[{OVERALL_BAR_STYLE}] table[x=year,y=total_count,col sep=comma] {{{csv_path}}};
\node[font=\scriptsize,anchor=south,inner sep=1.5pt] at (axis cs:{first["year"]},{first["total_count"]}) {{{first["total_count"]}}};
\node[font=\scriptsize,anchor=south,inner sep=1.5pt] at (axis cs:{last["year"]},{last["total_count"]}) {{{last["total_count"]}}};
\end{{axis}}
\begin{{axis}}[
{prop_options}
    legend style={{
        at={{(0.5,1.03)}},
        anchor=south,
        legend columns=2,
        draw=none,
        font=\scriptsize,
        /tikz/every even column/.append style={{column sep=8pt}}
    }},
]
\addlegendimage{{{OVERALL_BAR_LEGEND}}}
\addlegendentry{{Papers engaging with law ({all_venues_total})}}
\addplot[{OVERALL_LINE_STYLE}] table[x=year,y=total_prop,col sep=comma] {{{csv_path}}};
\addlegendentry{{Proportion of all papers}}
\node[font=\scriptsize,text={OVERALL_PROP_COLOR},anchor=south,xshift=4pt,yshift=2pt] at (axis cs:{first["year"]},{first["total_prop"]:.6f}) {{{percent(first["total_prop"])}}};
\node[font=\scriptsize,text={OVERALL_PROP_COLOR},anchor=south,xshift=-4pt,yshift=2pt] at (axis cs:{last["year"]},{last["total_prop"]:.6f}) {{{percent(last["total_prop"])}}};
\end{{axis}}
\end{{tikzpicture}}
"""

    # Three panels on the first row, two centred on the second.
    panel_width, panel_height = 4.6, 3.3
    column_step, row_step = 7.0, 6.3
    positions = [
        (0.0, 0.0),
        (column_step, 0.0),
        (2 * column_step, 0.0),
        (column_step / 2, -row_step),
        (1.5 * column_step, -row_step),
    ]
    panels: list[str] = []
    for venue, (x, y) in zip(VENUES, positions, strict=True):
        prefix = COLUMN_PREFIX[venue]
        engaged = sum(row[f"{prefix}_count"] for row in rows)
        reviewed = sum(row[f"{prefix}_reviewed"] for row in rows)
        slope, _ = linear_fit(rows=rows, column=f"{prefix}_prop")
        title = (
            rf"{VENUE_LABEL[venue]} ({engaged:,} of {reviewed:,} papers)\\"
            rf"{first['year']}: {first[f'{prefix}_count']} "
            rf"({percent(first[f'{prefix}_prop'])})\quad "
            rf"{last['year']}: {last[f'{prefix}_count']} "
            rf"({percent(last[f'{prefix}_prop'])})\\"
            rf"Linear trend: {signed_points(slope)} points per year"
        )
        count_options, prop_options = twin_axis_options(
            count_max=100,
            count_step=20,
            # PETS peaks just above 40% (40.7% in 2021, 40.6% in 2022); the
            # proportion axis turns clipping off so those points still show.
            prop_max=0.4,
            prop_step=0.1,
            prop_precision=1,
            xticks="2014,2017,2020,2023",
            width_cm=panel_width,
            height_cm=panel_height,
            at=f"({x:g}cm,{y:g}cm)",
            count_color=OVERALL_COUNT_COLOR,
            prop_color=OVERALL_PROP_COLOR,
            percent_ticks=True,
        )
        legend = ""
        legend_entries = ""
        if venue == VENUES[0]:
            legend = r"""
    legend to name=relativeabsolutevenueslegend,
    legend style={
        legend columns=3,
        draw=none,
        font=\scriptsize,
        /tikz/every even column/.append style={column sep=24pt}
    },"""
            legend_entries = rf"""\addlegendimage{{{OVERALL_BAR_LEGEND}}}
\addlegendentry{{Papers engaging with law}}
"""
        panels.append(
            rf"""% {VENUE_LABEL[venue]}
\begin{{axis}}[
{count_options}
    title={{{title}}},
    title style={{font=\scriptsize,align=center,yshift=2pt}},
]
\addplot[{OVERALL_BAR_STYLE}] table[x=year,y={prefix}_count,col sep=comma] {{{csv_path}}};
\end{{axis}}
\begin{{axis}}[
{prop_options}
    clip=false,{legend}
]
{legend_entries}\addplot[{OVERALL_LINE_STYLE}] table[x=year,y={prefix}_prop,col sep=comma] {{{csv_path}}};
""" + (r"\addlegendentry{Proportion of the venue's papers}" + "\n" if legend else "")
            + rf"""\addplot[{FIT_STYLE}] table[x=year,y={prefix}_fit,col sep=comma] {{{csv_path}}};
""" + (r"\addlegendentry{Linear fit to the proportion}" + "\n" if legend else "")
            + r"""\end{axis}
"""
        )
    legend_x = (2 * column_step + panel_width) / 2
    legend_y = panel_height + 1.45
    venues_tex = (
        "% Generated by analysis/conference_trends_pgfplots.py; do not edit.\n"
        "\\begin{tikzpicture}\n"
        + OVERALL_COLOR_DEFINITIONS
        + "\n"
        + "".join(panels)
        + rf"""\node[anchor=south] at ({legend_x:g}cm,{legend_y:g}cm) {{\pgfplotslegendfromname{{relativeabsolutevenueslegend}}}};
\end{{tikzpicture}}
"""
    )
    OUTPUT_OVERALL_TEX.write_text(overall_tex, encoding="utf-8")
    OUTPUT_VENUES_TEX.write_text(venues_tex, encoding="utf-8")


def main() -> None:
    """Generate and validate the conference-trend figure inputs."""
    reviewed, engaged = load_counts()
    rows = build_rows(reviewed, engaged)
    engaged_total = sum(row["total_count"] for row in rows)
    reviewed_total = sum(reviewed.values())
    if (engaged_total, reviewed_total) != (771, 5487):
        raise ValueError(
            "Full-corpus totals differ from the manuscript: "
            f"{engaged_total}/{reviewed_total}"
        )
    endpoint_percentages = tuple(
        round(rows[index]["total_prop"] * 100, 1) for index in (0, -1)
    )
    if endpoint_percentages != (10.5, 17.8):
        raise ValueError(
            "Annual all-venue proportions differ from the manuscript: "
            f"{endpoint_percentages}"
        )
    write_csv(rows)
    write_tex(rows)
    write_relative_absolute_tex(rows)
    LOGGER.info(
        "Generated conference trends for %d years (%d/%d papers in scope)",
        len(rows),
        engaged_total,
        reviewed_total,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
