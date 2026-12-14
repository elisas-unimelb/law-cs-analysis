# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "openpyxl>=3.1,<4",
#   "pandas>=3,<4",
#   "scipy>=1.16,<2",
# ]
# ///

"""Generate the native PGFPlots longitudinal figures used by the manuscript.

The workbook and manuscript population table remain the sources of truth. This
script performs the same population expansion as the Python-rendered figures,
writes deliberately simple wide CSV files, and generates the main-text and
appendix PGFPlots sources together with their data files. Besides the
imputed-count figures, it writes two share-based variants: each category's
share of all papers published that year (main-text and appendix figures),
showing its prevalence in the field as a whole; and each category's share of
law-engaged papers (main-text figures only), showing how the focus of
law-engaged research changed independently of the growth in its volume.
"""

from __future__ import annotations

import csv
import logging
import math
from pathlib import Path
from typing import Any

import longitudinal_data as source

LOGGER = logging.getLogger(__name__)
OUTPUT_DIR = source.REPO_ROOT / "figures" / "longitudinal"

# Match the selected Matplotlib figures. The lists are presentation-only; the
# category order and all counts still come from the workbook-backed analysis.
MODE_COLORS = (
    "264F80",
    "258EA6",
    "2E7D59",
    "A64D79",
    "C49A2C",
    "D55E00",
    "0072B2",
    "007A5E",
    "6F4E7C",
)
TOPIC_COLORS = (
    "264F80",
    "258EA6",
    "6F4E7C",
    "A64D79",
    "C49A2C",
    "007A5E",
    "D55E00",
    "0072B2",
    "7A7A7A",
    "5B6C8F",
    "7C8B51",
)

MAIN_MODE_LABELS = (
    "Interprets a legal requirement",
    "Assesses compliance",
    "Argues for a legal requirement",
    "Creates a tool for regulators",
    "Studies cybercrime/cybercrime operations",
)
MAIN_TOPIC_LABELS = (
    "Privacy",
    "Human & social aspects of privacy and security",
    "Applications of cryptography",
    "Machine learning security and privacy",
    "Law and policy research relating to security and privacy",
)


def add_law_engaged_shares(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach each category's estimated share of that year's law-engaged papers.

    Dividing the expanded count and its finite-population interval by the
    law-engaged population gives the share and its interval. The point
    estimate equals the observed sample share x_yc / n_y, so it does not
    depend on the expansion step.
    """
    shared = []
    for source_row in rows:
        row = dict(source_row)
        population = int(row["law_engaged_population"])
        row["share_law_engaged"] = float(row["estimated_papers"]) / population
        row["share_law_engaged_low"] = float(row["estimated_low_papers"]) / population
        row["share_law_engaged_high"] = (
            float(row["estimated_high_papers"]) / population
        )
        shared.append(row)
    return shared


def nice_ceiling(value: float) -> float:
    """Round a series maximum upward to the same compact limit as the PDF plot."""
    padded = value * 1.08
    exponent = math.floor(math.log10(padded))
    unit = 10**exponent
    scaled = padded / unit
    for candidate in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.5, 10.0):
        if scaled <= candidate:
            return candidate * unit
    raise AssertionError("unreachable")


def format_proportion(value: float) -> str:
    """Format axis endpoints as proportions rather than percentages."""
    if value == 0:
        return "0"
    return f"{value:.3f}" if value < 0.01 else f"{value:.2f}"


def tex_escape(text: str) -> str:
    """Escape the workbook-derived characters that are special in LaTeX."""
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "#": r"\#",
        "_": r"\_",
    }
    return "".join(replacements.get(character, character) for character in text)


def write_wide_csv(
    rows: list[dict[str, Any]],
    labels: tuple[str, ...],
    years: tuple[int, ...],
    filename: str,
    value_field: str = "estimated_proportion_all_papers",
    low_field: str = "estimated_low_proportion_all_papers",
    high_field: str = "estimated_high_proportion_all_papers",
) -> tuple[Path, tuple[tuple[str, str, str], ...]]:
    """Write estimate and interval columns for each PGFPlots panel.

    The low and high values are the exact finite-population interval endpoints
    already calculated by the workbook-backed analysis. Keeping them in the
    generated CSV makes the plotting layer purely presentational.
    """
    output_path = OUTPUT_DIR / filename
    column_names = tuple(
        (
            f"series_{index:02d}",
            f"low_{index:02d}",
            f"high_{index:02d}",
        )
        for index in range(1, len(labels) + 1)
    )
    values = {
        (int(row["year"]), str(row["category"])): (
            float(row[value_field]),
            float(row[low_field]),
            float(row[high_field]),
        )
        for row in rows
    }
    fieldnames = ("year", *(name for names in column_names for name in names))
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for year in years:
            row: dict[str, int | str] = {"year": year}
            for names, label in zip(column_names, labels, strict=True):
                estimate, low, high = values[(year, label)]
                row.update(
                    {
                        names[0]: f"{estimate:.9f}",
                        names[1]: f"{low:.9f}",
                        names[2]: f"{high:.9f}",
                    }
                )
            writer.writerow(row)
    LOGGER.info("Wrote %s", output_path)
    return output_path, column_names


def last_populated_indices(label_count: int, columns: int) -> set[int]:
    """Find the final real panel in each column of an incomplete grid."""
    return {
        tuple(range(column, label_count, columns))[-1]
        for column in range(columns)
        if column < label_count
    }


def axis_source(
    *,
    index: int,
    label: str,
    total: int,
    column_name: str,
    low_column_name: str,
    high_column_name: str,
    color_name: str,
    ceiling: float,
    csv_relative_path: str,
    show_years: bool,
    format_as_count: bool,
    y_label: str | None,
    columns: int,
    title_width: str,
    single_line_title: bool,
) -> str:
    """Return one small-multiple axis with interval, estimate, and point layers."""
    # Keep individual words intact while still allowing ordinary line breaks at
    # spaces. This avoids TeX's distracting emergency hyphenation in the narrow
    # four-column topic panels.
    short_title = " ".join(
        rf"\mbox{{{tex_escape(word)}}}"
        for word in source.SHORT_TITLES.get(label, label).split()
    )
    if single_line_title:
        # Topic labels are deliberately abbreviated, so keep each heading and
        # sample size together on one line.
        title = rf"\mbox{{{short_title}\hspace{{0.45em}}($n={total}$)}}"
        title_style = (
            r"font=\fontsize{7.2}{8.3}\selectfont,"
            rf"text width={title_width},align=center,inner sep=0pt,"
            r"at={(axis description cs:0.5,1.05)},anchor=south"
        )
    else:
        title = rf"{short_title}\nobreak\hspace{{0.45em}}\mbox{{($n={total}$)}}"
        title_font = (
            r"\fontsize{7.2}{8.3}\selectfont" if columns >= 4 else r"\footnotesize"
        )
        title_style = (
            rf"font={title_font},"
            rf"text width={title_width},align=center,inner sep=0pt,"
            r"at={(axis description cs:0.5,1.05)},anchor=south"
        )
    # Anchor the endpoint labels inward so adjacent four-column panels do not
    # collide at the shared gutter.
    x_tick_labels = (
        r"{{\makebox[0pt][l]{2014}},{\makebox[0pt][r]{2023}}}" if show_years else "{}"
    )
    y_label_option = rf"ylabel={{{y_label}}}," if y_label else ""
    formatted_ceiling = (
        f"{ceiling:.0f}" if format_as_count else format_proportion(ceiling)
    )
    return rf"""\nextgroupplot[
  title={{{title}}},
  title style={{{title_style}}},
  ymin=0, ymax={ceiling:.6f},
  ytick={{0,{ceiling:.6f}}},
  yticklabels={{0,{{}}}},
  xtick={{2014,2023}}, xticklabels={x_tick_labels},{y_label_option}
]
\addplot[name path=low{index},draw=none] table[x=year,y={low_column_name},col sep=comma] {{{csv_relative_path}}};
\addplot[name path=high{index},draw=none] table[x=year,y={high_column_name},col sep=comma] {{{csv_relative_path}}};
\addplot[draw=none,fill={color_name},fill opacity=0.16] fill between[of=low{index} and high{index}];
\addplot[color={color_name},line width=0.85pt,mark=*,mark size=1.35pt] table[x=year,y={column_name},col sep=comma] {{{csv_relative_path}}};
\node[anchor=north west,font=\scriptsize,text=black!62,fill=white,inner sep=0.6pt] at (rel axis cs:0.012,0.988) {{{formatted_ceiling}}};
"""


def write_plot_tex(
    *,
    rows: list[dict[str, Any]],
    labels: tuple[str, ...],
    totals: tuple[int, ...],
    years: tuple[int, ...],
    csv_path: Path,
    column_names: tuple[tuple[str, str, str], ...],
    colors: tuple[str, ...],
    columns: int,
    title: str | None,
    filename: str,
    shared_x_label: bool = False,
    horizontal_sep_override: str | None = None,
    value_field: str = "estimated_proportion_all_papers",
    high_field: str = "estimated_high_proportion_all_papers",
    axis_as_count: bool = False,
    single_line_titles: bool = False,
    y_label: str | None = None,
    max_ceiling: float | None = None,
) -> Path:
    """Write a complete TikZ picture sized for the manuscript's text width.

    ``y_label`` replaces the default first-panel axis label, and
    ``max_ceiling`` caps the rounded axis limit (e.g. at 1 for shares).
    """
    row_count = math.ceil(len(labels) / columns)
    last_indices = last_populated_indices(len(labels), columns)
    csv_relative_path = csv_path.relative_to(source.REPO_ROOT).as_posix()
    color_definitions = "\n".join(
        rf"\definecolor{{spark{index}}}{{HTML}}{{{color}}}"
        for index, color in enumerate(colors, start=1)
    )
    if columns == 6:
        axis_width = "0.92in"
        axis_height = "0.88in"
        horizontal_sep = "0.15in"
        vertical_sep = "0.60in"
    elif columns == 5:
        axis_width = "1.12in"
        axis_height = "0.88in"
        horizontal_sep = "0.17in"
        vertical_sep = "0.60in"
    elif columns == 4:
        axis_width = "1.48in"
        axis_height = "0.88in"
        horizontal_sep = "0.18in"
        vertical_sep = "0.60in"
    elif columns == 3:
        axis_width = "2.06in"
        axis_height = "0.88in"
        horizontal_sep = "0.17in"
        vertical_sep = "0.46in"
    else:
        axis_width = "3.12in"
        axis_height = "0.88in"
        horizontal_sep = "0.22in"
        vertical_sep = "0.46in"
    if horizontal_sep_override is not None:
        horizontal_sep = horizontal_sep_override

    axes = []
    for index, (label, total, names) in enumerate(
        zip(labels, totals, column_names, strict=True)
    ):
        estimates = source.series_for(rows, label, value_field, years)
        highs = source.series_for(rows, label, high_field, years)
        ceiling = nice_ceiling(max(max(estimates), max(highs)))
        if max_ceiling is not None:
            ceiling = min(ceiling, max_ceiling)
        if index != 0:
            panel_y_label = None
        elif y_label is not None:
            panel_y_label = y_label
        else:
            panel_y_label = "Imputed papers" if axis_as_count else None
        axes.append(
            axis_source(
                index=index + 1,
                label=label,
                total=total,
                column_name=names[0],
                low_column_name=names[1],
                high_column_name=names[2],
                color_name=f"spark{index + 1}",
                # Scale to the interval, not only the point estimates, so the
                # ribbon is never clipped even for sparse annual categories.
                ceiling=ceiling,
                csv_relative_path=csv_relative_path,
                show_years=index in last_indices,
                format_as_count=axis_as_count,
                y_label=panel_y_label,
                columns=columns,
                title_width=axis_width,
                single_line_title=single_line_titles,
            )
        )
    for _ in range(columns * row_count - len(labels)):
        axes.append(r"\nextgroupplot[hide axis,ymin=0,ymax=1]")

    # The manuscript caption can supply the figure-level title. Retain the
    # option for standalone previews, but omit the node entirely when no title
    # is requested so the bounding box reclaims the space.
    title_node = (
        rf"\node[anchor=west,font=\large\bfseries] at "
        rf"([yshift=39pt]group c1r1.north west) {{{tex_escape(title)}}};"
        if title
        else ""
    )
    shared_x_label_node = ""
    if shared_x_label:
        center_column = (columns + 1) // 2
        anchor = "south east" if columns % 2 == 0 else "south"
        xshift = "0.09in" if columns % 2 == 0 else "0pt"
        shared_x_label_node = (
            rf"\node[anchor=north,font=\scriptsize,xshift={xshift},yshift=-18pt] "
            rf"at (group c{center_column}r{row_count}.{anchor}) "
            r"{Publication year};"
        )
    shared_x_label_line = f"\n{shared_x_label_node}" if shared_x_label_node else ""

    output_path = OUTPUT_DIR / filename
    content = rf"""% Generated by analysis/longitudinal_pgfplots.py; do not edit by hand.
\begingroup
{color_definitions}
\begin{{tikzpicture}}
\begin{{groupplot}}[
  group style={{group size={columns} by {row_count},horizontal sep={horizontal_sep},vertical sep={vertical_sep}}},
  width={axis_width},height={axis_height},
  scale only axis,
  xmin=2013.75,xmax=2023.25,
  axis line style={{draw=gray!28,line width=0.4pt}},
  axis x line*=bottom,axis y line*=left,
  tick style={{draw=none}},
  tick label style={{font=\scriptsize,color=black!62}},
  scaled y ticks=false,
  label style={{font=\scriptsize}},
  title style={{at={{(axis description cs:0,1.05)}},anchor=south west}},
  ymajorgrids=true,xmajorgrids=false,grid style={{draw=gray!24,line width=0.35pt}},
  clip=false,
  enlargelimits=false,
]
{"".join(axes)}
\end{{groupplot}}
{title_node}{shared_x_label_line}
\end{{tikzpicture}}
\endgroup
"""
    output_path.write_text(content, encoding="utf-8")
    LOGGER.info("Wrote %s", output_path)
    return output_path


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    records = source.load_records()
    mode_rows, topic_rows, _sample_by_year, years, mode_labels, topic_labels = (
        source.prepare_data(records)
    )
    law_engaged, all_papers = source.load_annual_populations(years)
    expanded_modes = source.expand_to_population(mode_rows, law_engaged, all_papers)
    expanded_topics = source.expand_to_population(topic_rows, law_engaged, all_papers)
    mode_totals = source.totals_for_labels(mode_rows, mode_labels)
    topic_totals = source.totals_for_labels(topic_rows, topic_labels)

    appendix_mode_labels = tuple(
        label for label in mode_labels if label not in MAIN_MODE_LABELS
    )
    appendix_topic_labels = tuple(
        label for label in topic_labels if label not in MAIN_TOPIC_LABELS
    )

    def selected_totals(
        selected_labels: tuple[str, ...],
        all_labels: tuple[str, ...],
        all_totals: tuple[int, ...],
    ) -> tuple[int, ...]:
        totals_by_label = dict(zip(all_labels, all_totals, strict=True))
        return tuple(totals_by_label[label] for label in selected_labels)

    def selected_colors(
        selected_labels: tuple[str, ...],
        all_labels: tuple[str, ...],
        all_colors: tuple[str, ...],
    ) -> tuple[str, ...]:
        colors_by_label = dict(zip(all_labels, all_colors, strict=True))
        return tuple(colors_by_label[label] for label in selected_labels)

    mode_csv, mode_columns = write_wide_csv(
        expanded_modes,
        MAIN_MODE_LABELS,
        years,
        "engagement_modes_pgfplots.csv",
        value_field="estimated_papers",
        low_field="estimated_low_papers",
        high_field="estimated_high_papers",
    )
    topic_csv, topic_columns = write_wide_csv(
        expanded_topics,
        MAIN_TOPIC_LABELS,
        years,
        "primary_topics_pgfplots.csv",
        value_field="estimated_papers",
        low_field="estimated_low_papers",
        high_field="estimated_high_papers",
    )
    appendix_mode_csv, appendix_mode_columns = write_wide_csv(
        expanded_modes,
        appendix_mode_labels,
        years,
        "engagement_modes_appendix_pgfplots.csv",
        value_field="estimated_papers",
        low_field="estimated_low_papers",
        high_field="estimated_high_papers",
    )
    appendix_topic_csv, appendix_topic_columns = write_wide_csv(
        expanded_topics,
        appendix_topic_labels,
        years,
        "primary_topics_appendix_pgfplots.csv",
        value_field="estimated_papers",
        low_field="estimated_low_papers",
        high_field="estimated_high_papers",
    )
    write_plot_tex(
        rows=expanded_modes,
        labels=MAIN_MODE_LABELS,
        totals=selected_totals(MAIN_MODE_LABELS, mode_labels, mode_totals),
        years=years,
        csv_path=mode_csv,
        column_names=mode_columns,
        colors=selected_colors(MAIN_MODE_LABELS, mode_labels, MODE_COLORS),
        columns=5,
        title=None,
        filename="engagement_modes_over_time_pgfplots.tex",
        shared_x_label=True,
        value_field="estimated_papers",
        high_field="estimated_high_papers",
        axis_as_count=True,
    )
    write_plot_tex(
        rows=expanded_topics,
        labels=MAIN_TOPIC_LABELS,
        totals=selected_totals(MAIN_TOPIC_LABELS, topic_labels, topic_totals),
        years=years,
        csv_path=topic_csv,
        column_names=topic_columns,
        colors=selected_colors(MAIN_TOPIC_LABELS, topic_labels, TOPIC_COLORS),
        columns=5,
        title=None,
        filename="primary_topics_over_time_pgfplots.tex",
        shared_x_label=True,
        value_field="estimated_papers",
        high_field="estimated_high_papers",
        axis_as_count=True,
        single_line_titles=True,
    )

    # Variants of the two main-text figures that plot each category's share of
    # law-engaged papers rather than imputed counts.
    share_modes = add_law_engaged_shares(expanded_modes)
    share_topics = add_law_engaged_shares(expanded_topics)
    share_fields = {
        "value_field": "share_law_engaged",
        "low_field": "share_law_engaged_low",
        "high_field": "share_law_engaged_high",
    }
    share_mode_csv, share_mode_columns = write_wide_csv(
        share_modes,
        MAIN_MODE_LABELS,
        years,
        "engagement_modes_share_law_engaged_pgfplots.csv",
        **share_fields,
    )
    share_topic_csv, share_topic_columns = write_wide_csv(
        share_topics,
        MAIN_TOPIC_LABELS,
        years,
        "primary_topics_share_law_engaged_pgfplots.csv",
        **share_fields,
    )
    write_plot_tex(
        rows=share_modes,
        labels=MAIN_MODE_LABELS,
        totals=selected_totals(MAIN_MODE_LABELS, mode_labels, mode_totals),
        years=years,
        csv_path=share_mode_csv,
        column_names=share_mode_columns,
        colors=selected_colors(MAIN_MODE_LABELS, mode_labels, MODE_COLORS),
        columns=5,
        title=None,
        filename="engagement_modes_share_law_engaged_pgfplots.tex",
        shared_x_label=True,
        value_field=share_fields["value_field"],
        high_field=share_fields["high_field"],
        y_label="Share of law-engaged papers",
        max_ceiling=1.0,
    )
    write_plot_tex(
        rows=share_topics,
        labels=MAIN_TOPIC_LABELS,
        totals=selected_totals(MAIN_TOPIC_LABELS, topic_labels, topic_totals),
        years=years,
        csv_path=share_topic_csv,
        column_names=share_topic_columns,
        colors=selected_colors(MAIN_TOPIC_LABELS, topic_labels, TOPIC_COLORS),
        columns=5,
        title=None,
        filename="primary_topics_share_law_engaged_pgfplots.tex",
        shared_x_label=True,
        value_field=share_fields["value_field"],
        high_field=share_fields["high_field"],
        single_line_titles=True,
        y_label="Share of law-engaged papers",
        max_ceiling=1.0,
    )

    # Variants of the two main-text figures that plot each category's share of
    # all papers published that year (law-engaged or not).
    all_paper_fields = {
        "value_field": "estimated_proportion_all_papers",
        "low_field": "estimated_low_proportion_all_papers",
        "high_field": "estimated_high_proportion_all_papers",
    }
    all_mode_csv, all_mode_columns = write_wide_csv(
        expanded_modes,
        MAIN_MODE_LABELS,
        years,
        "engagement_modes_share_all_papers_pgfplots.csv",
        **all_paper_fields,
    )
    all_topic_csv, all_topic_columns = write_wide_csv(
        expanded_topics,
        MAIN_TOPIC_LABELS,
        years,
        "primary_topics_share_all_papers_pgfplots.csv",
        **all_paper_fields,
    )
    write_plot_tex(
        rows=expanded_modes,
        labels=MAIN_MODE_LABELS,
        totals=selected_totals(MAIN_MODE_LABELS, mode_labels, mode_totals),
        years=years,
        csv_path=all_mode_csv,
        column_names=all_mode_columns,
        colors=selected_colors(MAIN_MODE_LABELS, mode_labels, MODE_COLORS),
        columns=5,
        title=None,
        filename="engagement_modes_share_all_papers_pgfplots.tex",
        shared_x_label=True,
        value_field=all_paper_fields["value_field"],
        high_field=all_paper_fields["high_field"],
        y_label="Share of all papers",
        max_ceiling=1.0,
    )
    write_plot_tex(
        rows=expanded_topics,
        labels=MAIN_TOPIC_LABELS,
        totals=selected_totals(MAIN_TOPIC_LABELS, topic_labels, topic_totals),
        years=years,
        csv_path=all_topic_csv,
        column_names=all_topic_columns,
        colors=selected_colors(MAIN_TOPIC_LABELS, topic_labels, TOPIC_COLORS),
        columns=5,
        title=None,
        filename="primary_topics_share_all_papers_pgfplots.tex",
        shared_x_label=True,
        value_field=all_paper_fields["value_field"],
        high_field=all_paper_fields["high_field"],
        single_line_titles=True,
        y_label="Share of all papers",
        max_ceiling=1.0,
    )

    write_plot_tex(
        rows=expanded_modes,
        labels=appendix_mode_labels,
        totals=selected_totals(appendix_mode_labels, mode_labels, mode_totals),
        years=years,
        csv_path=appendix_mode_csv,
        column_names=appendix_mode_columns,
        colors=selected_colors(appendix_mode_labels, mode_labels, MODE_COLORS),
        columns=4,
        title=None,
        filename="engagement_modes_appendix_pgfplots.tex",
        shared_x_label=True,
        value_field="estimated_papers",
        high_field="estimated_high_papers",
        axis_as_count=True,
    )
    write_plot_tex(
        rows=expanded_topics,
        labels=appendix_topic_labels,
        totals=selected_totals(appendix_topic_labels, topic_labels, topic_totals),
        years=years,
        csv_path=appendix_topic_csv,
        column_names=appendix_topic_columns,
        colors=selected_colors(appendix_topic_labels, topic_labels, TOPIC_COLORS),
        columns=3,
        title=None,
        filename="primary_topics_appendix_pgfplots.tex",
        shared_x_label=True,
        value_field="estimated_papers",
        high_field="estimated_high_papers",
        axis_as_count=True,
    )

    # Share-of-all-papers variants of the appendix figures, matching the
    # main-text share-of-all-papers figures.
    all_appendix_mode_csv, all_appendix_mode_columns = write_wide_csv(
        expanded_modes,
        appendix_mode_labels,
        years,
        "engagement_modes_appendix_share_all_papers_pgfplots.csv",
        **all_paper_fields,
    )
    all_appendix_topic_csv, all_appendix_topic_columns = write_wide_csv(
        expanded_topics,
        appendix_topic_labels,
        years,
        "primary_topics_appendix_share_all_papers_pgfplots.csv",
        **all_paper_fields,
    )
    write_plot_tex(
        rows=expanded_modes,
        labels=appendix_mode_labels,
        totals=selected_totals(appendix_mode_labels, mode_labels, mode_totals),
        years=years,
        csv_path=all_appendix_mode_csv,
        column_names=all_appendix_mode_columns,
        colors=selected_colors(appendix_mode_labels, mode_labels, MODE_COLORS),
        columns=4,
        title=None,
        filename="engagement_modes_appendix_share_all_papers_pgfplots.tex",
        shared_x_label=True,
        value_field=all_paper_fields["value_field"],
        high_field=all_paper_fields["high_field"],
        y_label="Share of all papers",
        max_ceiling=1.0,
    )
    write_plot_tex(
        rows=expanded_topics,
        labels=appendix_topic_labels,
        totals=selected_totals(appendix_topic_labels, topic_labels, topic_totals),
        years=years,
        csv_path=all_appendix_topic_csv,
        column_names=all_appendix_topic_columns,
        colors=selected_colors(appendix_topic_labels, topic_labels, TOPIC_COLORS),
        # One row of six panels, like Figure 3, to keep the appendix figure short.
        columns=6,
        title=None,
        filename="primary_topics_appendix_share_all_papers_pgfplots.tex",
        shared_x_label=True,
        value_field=all_paper_fields["value_field"],
        high_field=all_paper_fields["high_field"],
        y_label="Share of all papers",
        max_ceiling=1.0,
    )


if __name__ == "__main__":
    main()
