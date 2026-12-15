# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "pandas>=3,<4",
#   "scipy>=1.16,<2",
# ]
# ///

"""Extract annual law and jurisdiction series from the annotation workbook.

The output is deliberately long-form and retains the workbook's labels.  This
keeps spelling variants and subnational jurisdictions visible for audit rather
than silently imposing a geographic recoding.  Bracketed governmental bodies
are removed from jurisdiction labels because they are a separate annotation
dimension (for example, ``United States[FTC]`` contributes ``United States``).

The tracked workbook does not contain the author, institution, institution
country, or study-location fields described in the manuscript's annotation
table.  This script therefore does not attempt to infer those attributes.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Any, cast

import pandas as pd

import longitudinal_data as source

LOGGER = logging.getLogger(__name__)
OUTPUT_DIR = source.REPO_ROOT / "figures" / "longitudinal"
SPECIFIC_LAWS_TABLE = source.REPO_ROOT / "tex" / "tables" / "specific_laws_table.tex"
MIN_LAW_TABLE_COUNT = 2

LAW_COLUMN = "What specific law(s) are discussed in the paper (if applicable)?"
JURISDICTION_COLUMN = (
    "What specific government agency/ies or jurisdiction(s) are discussed in the "
    "paper (if applicable)? "
)
LAW_AREA_COLUMN = (
    "What are the areas of law discussed in the paper? (Select all that apply)"
)
PAPER_TITLE_COLUMN = "Paper Title"
PRIVACY_AREA_LABELS = {"data protection", "privacy policies", "privacy laws"}
PRIVACY_LAW_LABELS = {
    "4th Amendment to the US Constitution",
    "APPI",
    "Arkansas Code Title 23, Chapter 112, Section 107. Motor vehicle event data "
    "recorder – data ownership.",
    "Australia Privacy Act",
    "BIPA",
    "CCPA",
    "CDPA",
    "COPPA",
    "CPRA",
    "CalOPPA",
    "Cable Privacy Act",
    "Chinese Personal Information Security Specification",
    "CIPSEA",
    "Connecticut General Statutes Chapter 246b. Motor vehicle event data recorders",
    "ECPA",
    "European Court of Justice decision in Schrems II",
    "FERPA",
    "FISA",
    "GDPR",
    "GLBA",
    "HIPAA",
    "HIPSSA",
    "HITECH Act",
    "India Personal Data Protection Bill",
    "LGPD",
    "Oregon Revised Statutes Chapter 105 Motor Vehicle Event Data Recorders. "
    "Retrieval or use of data for responding to medical emergency, for medical "
    "research or for vehicle servicing or repair",
    "PDPA",
    "PIPA",
    "PIPL",
    "PIPEDA",
    "Personal Data Protection Act of Singapore",
    "Right to be forgotten (Google Spain decision)",
    "Russian Federal Law on Personal Data",
    "UK GDPR",
    "VPPA",
    "ePrivacy Directive",
}
MISSING_LABELS = {
    "specific_law": "No specific law recorded",
    "jurisdiction": "No specific jurisdiction recorded",
}

OUTPUT_FIELDS = (
    "dimension",
    "category",
    "year",
    "sample_size",
    "count",
    "share_percent",
    "wilson_low_percent",
    "wilson_high_percent",
    "law_engaged_population",
    "all_papers",
    "expansion_factor",
    "estimated_papers",
    "estimated_low_papers",
    "estimated_high_papers",
    "estimated_proportion_all_papers",
    "estimated_low_proportion_all_papers",
    "estimated_high_proportion_all_papers",
)


def split_semicolon_values(value: object) -> set[str]:
    """Split one semicolon-delimited annotation cell into unique labels."""
    if value is None or pd.isna(value) or not str(value).strip():
        return set()
    return {
        part.strip().strip('"')
        for part in str(value).split(";")
        if part.strip().strip('"')
    }


def split_jurisdictions(value: object) -> set[str]:
    """Return jurisdiction labels without attached governmental-body notes."""
    labels = set()
    for part in split_semicolon_values(value):
        jurisdiction = re.sub(r"\s*\[[^]]*\]\s*$", "", part).strip()
        if jurisdiction:
            labels.add(jurisdiction)
    return labels


def split_law_areas(value: object) -> set[str]:
    """Normalize the workbook's comma/semicolon-delimited law-area labels."""
    if value is None or pd.isna(value) or not str(value).strip():
        return set()
    return {
        part.strip().casefold()
        for part in re.split(r"[,;]", str(value))
        if part.strip()
    }


def prepare_privacy_comparison(
    records: pd.DataFrame,
) -> tuple[list[dict[str, Any]], tuple[str, ...], tuple[int, ...]]:
    """Partition papers naming a law into privacy and other-law categories."""
    labels = ("Privacy/data-protection law", "Other specific law")
    sample_by_year = cast(
        pd.Series, records.groupby(source.YEAR_COLUMN, sort=True).size().astype(int)
    )
    years = tuple(int(year) for year in sample_by_year.index)
    has_specific_law = records[LAW_COLUMN].map(split_semicolon_values).map(bool)
    areas = records[LAW_AREA_COLUMN].map(split_law_areas)
    is_privacy = has_specific_law & areas.map(
        lambda values: bool(values & PRIVACY_AREA_LABELS)
    )
    indicators = pd.DataFrame(
        {
            labels[0]: is_privacy,
            labels[1]: has_specific_law & ~is_privacy,
        },
        index=records.index,
    )
    rows = source.indicator_rows(
        records[source.YEAR_COLUMN], indicators, "law_type", sample_by_year
    )
    totals = Counter()
    for row in rows:
        totals[str(row["category"])] += int(row["count"])
    named_law_count = int(has_specific_law.sum())
    if sum(totals.values()) != named_law_count:
        raise ValueError(
            "Privacy/other law partition did not reconcile to papers naming a law"
        )
    LOGGER.info(
        "Privacy/other-law reconciliation passed: %d privacy, %d other, %d named-law papers",
        totals[labels[0]],
        totals[labels[1]],
        named_law_count,
    )
    return rows, labels, years


def prepare_privacy_related_comparison(
    records: pd.DataFrame,
) -> tuple[list[dict[str, Any]], tuple[str, ...], tuple[int, ...]]:
    """Partition papers by privacy-law citation, primary topic, or title."""
    labels = ("Privacy-related", "Other law-engaged")
    sample_by_year = cast(
        pd.Series, records.groupby(source.YEAR_COLUMN, sort=True).size().astype(int)
    )
    years = tuple(int(year) for year in sample_by_year.index)
    cited_laws = records[LAW_COLUMN].map(split_semicolon_values)
    observed_laws = set().union(*cited_laws)
    missing_privacy_laws = PRIVACY_LAW_LABELS - observed_laws
    if missing_privacy_laws:
        raise ValueError(
            f"Configured privacy laws are absent from the workbook: {missing_privacy_laws}"
        )
    cites_privacy_law = cited_laws.map(lambda values: bool(values & PRIVACY_LAW_LABELS))
    has_privacy_topic = (
        records[source.TOPIC_COLUMN].fillna("").astype(str).str.strip().eq("Privacy")
    )
    has_privacy_title = (
        records[PAPER_TITLE_COLUMN]
        .fillna("")
        .astype(str)
        .str.contains(r"\bprivacy\b", case=False, regex=True)
    )
    is_privacy_related = cites_privacy_law | has_privacy_topic | has_privacy_title
    indicators = pd.DataFrame(
        {
            labels[0]: is_privacy_related,
            labels[1]: ~is_privacy_related,
        },
        index=records.index,
    )
    rows = source.indicator_rows(
        records[source.YEAR_COLUMN],
        indicators,
        "privacy_related_group",
        sample_by_year,
    )
    totals = Counter()
    for row in rows:
        totals[str(row["category"])] += int(row["count"])
    if sum(totals.values()) != len(records):
        raise ValueError(f"Privacy-related partition did not reconcile: {totals}")
    LOGGER.info(
        "Privacy-related reconciliation passed: %d privacy, %d other",
        totals[labels[0]],
        totals[labels[1]],
    )
    return rows, labels, years


def prepare_dimension(
    records: pd.DataFrame,
    *,
    dimension: str,
    column: str,
) -> tuple[list[dict[str, Any]], tuple[str, ...], tuple[int, ...]]:
    """Create a complete category-by-year grid of paper-level indicators."""
    parser = (
        split_jurisdictions if dimension == "jurisdiction" else split_semicolon_values
    )
    missing_label = MISSING_LABELS[dimension]
    sample_by_year = cast(
        pd.Series, records.groupby(source.YEAR_COLUMN, sort=True).size().astype(int)
    )
    years = tuple(int(year) for year in sample_by_year.index)
    values_by_record = records[column].map(parser)
    labels = tuple(sorted(set(values_by_record.explode().dropna().astype(str))))
    indicators = pd.DataFrame(
        {
            label: values_by_record.map(
                lambda values, category=label: category in values
            )
            for label in labels
        },
        index=records.index,
    )
    indicators[missing_label] = ~indicators.any(axis=1)
    rows = source.indicator_rows(
        records[source.YEAR_COLUMN], indicators, dimension, sample_by_year
    )
    return rows, (*labels, missing_label), years


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write a stable, human-readable long-form CSV."""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            {"dimension" if key == "axis" else key: value for key, value in row.items()}
            for row in rows
        )
    LOGGER.info("Wrote %s", path)


def latex_escape(value: str) -> str:
    """Escape workbook labels for use as ordinary LaTeX text."""
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "–": "--",
        "—": "---",
        "“": "``",
        "”": "''",
        "’": "'",
    }
    return "".join(replacements.get(character, character) for character in value)


def write_specific_laws_table(
    path: Path,
    rows: list[dict[str, Any]],
    missing_label: str,
) -> None:
    """Write the appendix table of paper counts for every named law."""
    counts: Counter[str] = Counter()
    for row in rows:
        counts[str(row["category"])] += int(row["count"])
    missing_count = counts.pop(missing_label)
    omitted_count = sum(count < MIN_LAW_TABLE_COUNT for count in counts.values())
    ordered = sorted(
        (
            (label, count)
            for label, count in counts.items()
            if count >= MIN_LAW_TABLE_COUNT
        ),
        key=lambda item: (-item[1], item[0].casefold()),
    )
    named_law_papers = source.EXPECTED_RECORDS - missing_count

    lines = [
        "% Generated by analysis/geographic_timeseries.py; do not edit by hand.",
        r"\begingroup",
        r"\footnotesize",
        r"\renewcommand{\arraystretch}{1.05}",
        r"\begin{longtable}{@{}>{\RaggedRight\arraybackslash}p{0.86\textwidth}>{\Centering\arraybackslash}p{0.10\textwidth}@{}}",
        r"\caption{Specific laws referenced by at least two of the 250 annotated papers.}",
        r"\label{tab:specific-laws} \\",
        r"\toprule",
        r"\textbf{Law} & \textbf{Papers} \\",
        r"\midrule",
        r"\endfirsthead",
        r"\multicolumn{2}{@{}l}{\footnotesize\textit{Table \thetable\ continued}} \\",
        r"\addlinespace[2pt]",
        r"\toprule",
        r"\textbf{Law} & \textbf{Papers} \\",
        r"\midrule",
        r"\endhead",
        r"\midrule",
        r"\multicolumn{2}{r@{}}{\footnotesize\textit{Continued on next page}} \\",
        r"\endfoot",
        r"\bottomrule",
        r"\endlastfoot",
    ]
    lines.extend(f"{latex_escape(label)} & {count} \\\\" for label, count in ordered)
    lines.extend(
        [
            r"\end{longtable}",
            r"\vspace{-0.6\baselineskip}",
            r"\noindent\footnotesize\RaggedRight "
            + f"{named_law_papers} papers referenced at least one specific law. "
            + "A paper could reference multiple laws and therefore contribute to multiple rows; "
            + "counts represent papers, not the number of textual mentions. "
            + f"An additional {omitted_count} laws were each referenced by one paper.",
            r"\endgroup",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    LOGGER.info("Wrote %s", path)


def validate_totals(
    rows: list[dict[str, Any]],
    records: pd.DataFrame,
    labels: tuple[str, ...],
    *,
    column: str,
    dimension: str,
) -> None:
    """Reconcile generated totals to independent paper-level parsing."""
    parser = (
        split_jurisdictions if dimension == "jurisdiction" else split_semicolon_values
    )
    missing_label = MISSING_LABELS[dimension]
    values = records[column].map(parser)
    expected = Counter(values.explode().dropna().astype(str))
    expected[missing_label] = int(values.map(len).eq(0).sum())

    actual = Counter()
    for row in rows:
        actual[str(row["category"])] += int(row["count"])
    configured = set(labels)
    if actual != expected or set(actual) != configured:
        raise ValueError(
            f"{dimension} totals did not reconcile: actual={actual}, expected={expected}"
        )
    LOGGER.info(
        "%s reconciliation passed: %d papers, %d categories, %d missing",
        dimension.capitalize(),
        len(records),
        len(labels) - 1,
        expected[missing_label],
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    records = source.load_records()
    required_columns = {LAW_COLUMN, JURISDICTION_COLUMN}
    missing_columns = required_columns - set(records.columns)
    if missing_columns:
        raise ValueError(f"Annotation dataset is missing columns: {missing_columns}")

    prepared = []
    all_years: set[int] = set()
    for dimension, column, filename in (
        ("specific_law", LAW_COLUMN, "specific_laws_over_time.csv"),
        ("jurisdiction", JURISDICTION_COLUMN, "jurisdictions_over_time.csv"),
    ):
        rows, labels, years = prepare_dimension(
            records, dimension=dimension, column=column
        )
        validate_totals(
            rows,
            records,
            labels,
            column=column,
            dimension=dimension,
        )
        if dimension == "specific_law":
            write_specific_laws_table(
                SPECIFIC_LAWS_TABLE,
                rows,
                MISSING_LABELS[dimension],
            )
        prepared.append((rows, filename))
        all_years.update(years)

    # The privacy-law versus other-law comparison needs the areas-of-law
    # annotation, which is not part of the released dataset. The paper does not
    # use it (Figure 4 is the privacy-related comparison below), so skip it.
    if LAW_AREA_COLUMN in records.columns:
        privacy_rows, _privacy_labels, privacy_years = prepare_privacy_comparison(
            records
        )
        prepared.append((privacy_rows, "privacy_vs_other_laws_over_time.csv"))
        all_years.update(privacy_years)
    else:
        LOGGER.info(
            "Skipped the privacy-law versus other-law comparison: the dataset has "
            "no areas-of-law column (not used in the paper)."
        )

    privacy_rows, _privacy_labels, privacy_years = prepare_privacy_related_comparison(
        records
    )
    prepared.append((privacy_rows, "privacy_related_comparison_over_time.csv"))
    all_years.update(privacy_years)

    years = tuple(sorted(all_years))
    law_engaged, all_papers = source.load_annual_populations(years)
    for rows, filename in prepared:
        expanded = source.expand_to_population(rows, law_engaged, all_papers)
        write_rows(OUTPUT_DIR / filename, expanded)



if __name__ == "__main__":
    main()
