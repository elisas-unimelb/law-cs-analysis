# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "openpyxl>=3.1,<4",
#   "pandas>=3,<4",
#   "scipy>=1.16,<2",
# ]
# ///

"""Prepare the workbook-derived data used by the longitudinal figures.

The workbook is authoritative for paper years, primary topics, and modes of legal
engagement. Population estimates additionally require the annual sizes of the full
law-engaged corpus and of the overall conference corpus; those counts are read from
``tex/tables/confs_table.tex``. This module performs no rendering and writes
no files.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, cast

import pandas as pd
from scipy.stats import binomtest, hypergeom

REPO_ROOT = Path(__file__).resolve().parents[1]

# Annotation classifications come directly from the repository's master workbook.
SOURCE_WORKBOOK = REPO_ROOT / "data" / "combined-sp-paper-annotations.xlsx"
SOURCE_SHEET = "Combined (edited engage with th"

# The full reviewed corpus supplies the annual population denominators and the
# counts of law-engaged papers. It is authoritative over any rendered table.
FULL_CORPUS_WORKBOOK = REPO_ROOT / "data" / "all-papers-keyword-scope.xlsx"
FULL_CORPUS_SHEET = "all_papers_with_scope"
FULL_CORPUS_YEAR_COLUMN = "Year"
FULL_CORPUS_SCOPE_COLUMN = "In Scope"
FULL_CORPUS_TITLE_COLUMN = "Title"

# The workbook contains the annotated sample. Annual law-engaged and all-paper
# population counts for the expansion estimates come from the full-corpus workbook.

YEAR_COLUMN = "Conference Year"
TOPIC_COLUMN = "What is the primary topic area of the paper?"
MODE_COLUMN = "How does the paper engage with the law? "
EXPECTED_RECORDS = 250

# These tuples define the deliberate panel order and also validate the workbook's
# category vocabulary. They contain labels, not duplicated counts: all annual and
# overall category totals are still calculated from the workbook records.
MODE_LABELS = (
    "Interprets a legal requirement",
    "Assesses legal requirements applicable to researchers themselves",
    "Assesses compliance",
    "Argues for a legal requirement",
    "Assesses public perceptions of a legal requirement",
    "Studies cybercrime/cybercrime operations",
    "Creates a tool for compliance",
    "Creates a tool for regulators",
    "Studies the security of voting systems/machines",
)
TOPIC_LABELS = (
    "Privacy",
    "Human & social aspects of privacy and security",
    "Applications of cryptography",
    "Machine learning security and privacy",
    "Law and policy research relating to security and privacy",
    "Network security",
    "Security analysis",
    "Cybercrime",
    "Hardware security",
    "Software and application security",
    "Systems security",
)

# This mapping is presentation-only: it carries the manuscript's category wording
# into panel titles without recoding or merging categories.
SHORT_TITLES = {
    "Interprets a legal requirement": "Interprets legal requirement",
    "Assesses legal requirements applicable to researchers themselves": (
        "Assesses legal compliance of researchers themselves"
    ),
    "Assesses compliance": "App/site legal compliance",
    "Argues for a legal requirement": "Argues for legal requirement",
    "Assesses public perceptions of a legal requirement": (
        "Assesses public perceptions of a legal requirement"
    ),
    "Studies cybercrime/cybercrime operations": "Studies cybercrime operations",
    "Creates a tool for compliance": "Creates a tool to aid legal compliance",
    "Creates a tool for regulators": "Regulatory enforcement tool",
    "Studies the security of voting systems/machines": (
        "Studies the security of voting systems or machines"
    ),
    "Privacy": "Privacy",
    "Human & social aspects of privacy and security": "HCI",
    "Applications of cryptography": "Crypto",
    "Machine learning security and privacy": "ML",
    "Law and policy research relating to security and privacy": "Law/policy",
    "Software and application security": "App security",
}


def split_modes(value: object) -> set[str]:
    """Parse one workbook cell containing zero or more comma-separated modes."""
    if value is None or pd.isna(value) or not str(value).strip():
        return set()
    return {part.strip() for part in str(value).split(",") if part.strip()}


def wilson_interval(
    count: int, sample_size: int, confidence_level: float = 0.95
) -> tuple[float, float]:
    """Return a Wilson score interval as percentages for an observed share."""
    interval = binomtest(count, sample_size).proportion_ci(
        confidence_level=confidence_level,
        method="wilson",
    )
    return 100 * interval.low, 100 * interval.high


def load_records() -> pd.DataFrame:
    """Read and validate the annotation records directly from the source workbook."""
    if not SOURCE_WORKBOOK.is_file():
        raise FileNotFoundError(f"Annotation workbook not found: {SOURCE_WORKBOOK}")

    try:
        records = pd.read_excel(
            SOURCE_WORKBOOK,
            sheet_name=SOURCE_SHEET,
            engine="openpyxl",
        )
    except ValueError as error:
        raise ValueError(f"Worksheet {SOURCE_SHEET!r} not found") from error

    required_columns = {"No.", YEAR_COLUMN, TOPIC_COLUMN, MODE_COLUMN}
    missing_columns = required_columns - set(records.columns)
    if missing_columns:
        raise ValueError(f"Workbook is missing required columns: {missing_columns}")

    # Paper number identifies populated annotation rows. This avoids treating
    # formatting-only or blank trailing Excel rows as observations.
    records = records.loc[records["No."].notna()].copy()

    if len(records) != EXPECTED_RECORDS:
        raise ValueError(
            f"Expected {EXPECTED_RECORDS} annotation records, found {len(records)}"
        )

    if records["No."].duplicated().any():
        raise ValueError("The annotation worksheet contains duplicate paper numbers")
    records["No."] = records["No."].astype(int)
    records[YEAR_COLUMN] = records[YEAR_COLUMN].astype(int)
    return records


def load_annual_populations(
    years: tuple[int, ...],
) -> tuple[dict[int, int], dict[int, int]]:
    """Derive annual law-engaged and all-paper sizes from the full corpus."""
    if not FULL_CORPUS_WORKBOOK.is_file():
        raise FileNotFoundError(
            f"Full-corpus workbook not found: {FULL_CORPUS_WORKBOOK}"
        )

    try:
        records = pd.read_excel(
            FULL_CORPUS_WORKBOOK,
            sheet_name=FULL_CORPUS_SHEET,
            engine="openpyxl",
        )
    except ValueError as error:
        raise ValueError(f"Worksheet {FULL_CORPUS_SHEET!r} not found") from error

    required_columns = {
        FULL_CORPUS_YEAR_COLUMN,
        FULL_CORPUS_SCOPE_COLUMN,
        FULL_CORPUS_TITLE_COLUMN,
    }
    missing_columns = required_columns - set(records.columns)
    if missing_columns:
        raise ValueError(f"Full-corpus workbook is missing columns: {missing_columns}")
    records = records.loc[records[FULL_CORPUS_TITLE_COLUMN].notna()].copy()
    records[FULL_CORPUS_YEAR_COLUMN] = records[FULL_CORPUS_YEAR_COLUMN].astype(int)
    records[FULL_CORPUS_SCOPE_COLUMN] = (
        records[FULL_CORPUS_SCOPE_COLUMN].fillna("").astype(str).str.strip()
    )

    scope_values = set(records[FULL_CORPUS_SCOPE_COLUMN].unique())
    if not scope_values <= {"Yes", "No"}:
        raise ValueError(f"Unexpected full-corpus scope values: {scope_values}")

    all_counts = records.groupby(FULL_CORPUS_YEAR_COLUMN, sort=True).size()
    law_engaged_counts = (
        records.loc[records[FULL_CORPUS_SCOPE_COLUMN].eq("Yes")]
        .groupby(FULL_CORPUS_YEAR_COLUMN, sort=True)
        .size()
    )
    missing_years = set(years) - set(all_counts.index)
    if missing_years:
        raise ValueError(f"Full-corpus workbook is missing years: {missing_years}")

    law_engaged = {year: law_engaged_counts[year] for year in years}
    all_papers = {year: all_counts[year] for year in years}
    invalid_years = {
        year for year in years if not 0 < law_engaged[year] <= all_papers[year]
    }
    if invalid_years:
        raise ValueError(f"Invalid annual populations for years: {invalid_years}")
    return law_engaged, all_papers


def prepare_data(
    records: pd.DataFrame,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[int, int],
    tuple[int, ...],
    tuple[str, ...],
    tuple[str, ...],
]:
    """Convert paper-level workbook classifications into annual category counts."""
    sample_by_year = cast(
        pd.Series, records.groupby(YEAR_COLUMN, sort=True).size().astype(int)
    )
    years = tuple(int(year) for year in sample_by_year.index)

    parsed_modes = records[MODE_COLUMN].map(split_modes)
    observed_modes = set(parsed_modes.explode().dropna())
    if observed_modes != set(MODE_LABELS):
        raise ValueError(
            "Workbook mode categories differ from the configured panel list: "
            f"missing={set(MODE_LABELS) - observed_modes}, "
            f"unexpected={observed_modes - set(MODE_LABELS)}"
        )

    # Engagement modes are non-mutually-exclusive, so each row below is a
    # paper-level binary indicator before the annual pandas groupby.
    mode_indicators = pd.DataFrame(
        {
            mode: parsed_modes.map(lambda values, label=mode: label in values)
            for mode in MODE_LABELS
        },
        index=records.index,
    )
    mode_rows = indicator_rows(
        records[YEAR_COLUMN], mode_indicators, "mode", sample_by_year
    )

    topic_values = records[TOPIC_COLUMN].fillna("").astype(str).str.strip()
    if topic_values.eq("").any():
        raise ValueError("Every annotation record must have a primary topic")
    observed_topics = set(topic_values.unique())
    if observed_topics != set(TOPIC_LABELS):
        raise ValueError(
            "Workbook topic categories differ from the configured panel list: "
            f"missing={set(TOPIC_LABELS) - observed_topics}, "
            f"unexpected={observed_topics - set(TOPIC_LABELS)}"
        )

    topic_indicators = pd.DataFrame(
        {label: topic_values.eq(label) for label in TOPIC_LABELS},
        index=records.index,
    )
    topic_rows = indicator_rows(
        records[YEAR_COLUMN], topic_indicators, "primary_topic", sample_by_year
    )

    return (
        mode_rows,
        topic_rows,
        {year: int(sample_by_year.loc[year]) for year in years},
        years,
        MODE_LABELS,
        TOPIC_LABELS,
    )


def totals_for_labels(
    rows: list[dict[str, Any]], labels: tuple[str, ...]
) -> tuple[int, ...]:
    """Calculate plot-title totals from the data rather than duplicating constants."""
    totals = Counter()
    for row in rows:
        totals[str(row["category"])] += int(row["count"])
    return tuple(totals[label] for label in labels)


def make_audit_row(
    axis: str, category: str, year: int, sample_size: int, count: int
) -> dict[str, Any]:
    """Create one paper-category-year indicator row before annual aggregation."""
    return {
        "axis": axis,
        "category": category,
        "year": year,
        "sample_size": sample_size,
        "count": count,
    }


def indicator_rows(
    years: pd.Series,
    indicators: pd.DataFrame,
    axis: str,
    sample_by_year: pd.Series,
) -> list[dict[str, Any]]:
    """Aggregate a paper-by-category indicator frame into annual audit rows."""
    frame = indicators.astype(int).copy()
    frame["year"] = years.astype(int)
    grouped = frame.groupby("year", sort=True).sum().reset_index()
    long = grouped.melt(id_vars="year", var_name="category", value_name="count")
    long["axis"] = axis
    long["sample_size"] = long["year"].map(sample_by_year).astype(int)
    return aggregate_rows(
        long[["axis", "category", "year", "sample_size", "count"]].to_dict(
            orient="records"
        )
    )


def aggregate_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate indicators by category and year and attach observed intervals."""
    frame = pd.DataFrame.from_records(rows)
    grouped = (
        frame.groupby(["axis", "category", "year"], sort=True, as_index=False)
        .agg(sample_size=("sample_size", "first"), count=("count", "sum"))
        .sort_values(["axis", "category", "year"])
    )

    result: list[dict[str, Any]] = []
    for record in grouped.to_dict(orient="records"):
        row = dict(record)
        count = int(row["count"])
        sample_size = int(row["sample_size"])
        row["year"] = int(row["year"])
        row["sample_size"] = sample_size
        row["count"] = count
        low, high = wilson_interval(count, sample_size)
        row["share_percent"] = 100 * count / sample_size
        row["wilson_low_percent"] = low
        row["wilson_high_percent"] = high
        result.append(row)
    return result


def expand_to_population(
    rows: list[dict[str, Any]],
    law_engaged_population: dict[int, int],
    all_papers: dict[int, int],
) -> list[dict[str, Any]]:
    """Estimate each category's annual proportion among all conference papers.

    First estimate the category count within the law-engaged population as
    p_y * x_yc / n_y, then divide by the known all-paper total t_y. Equivalently,
    the proportion is (p_y / t_y) * (x_yc / n_y). This is a category-level
    expansion estimate, not paper-level imputation.
    """
    expanded = []
    for source in rows:
        row = dict(source)
        year = int(row["year"])
        population = law_engaged_population[year]
        overall = all_papers[year]
        factor = population / int(row["sample_size"])
        row["law_engaged_population"] = population
        row["all_papers"] = overall
        row["expansion_factor"] = factor
        row["estimated_papers"] = factor * int(row["count"])
        low, high = finite_population_interval(
            population, int(row["sample_size"]), int(row["count"])
        )
        row["estimated_low_papers"] = low
        row["estimated_high_papers"] = high
        row["estimated_proportion_all_papers"] = (
            float(row["estimated_papers"]) / overall
        )
        row["estimated_low_proportion_all_papers"] = low / overall
        row["estimated_high_proportion_all_papers"] = high / overall
        expanded.append(row)
    return expanded


def finite_population_interval(
    population: int, sample_size: int, observed: int, alpha: float = 0.05
) -> tuple[int, int]:
    """Invert equal-tailed hypergeometric tests for the unknown corpus count.

    ``successes`` is each possible integer number of category papers in the full
    annual corpus. Values are retained when the observed sample count is not in
    either alpha/2 tail. Discreteness makes this interval conservative: its
    sampling coverage is at least the nominal level under the random-sample model.
    """
    # Feasibility alone rules out fewer successes than we observed and more
    # successes than could coexist with the observed sample failures.
    minimum = observed
    maximum = population - (sample_size - observed)

    # the first non-rejected candidate is the lower endpoint.
    lower = minimum
    for successes in range(minimum, maximum + 1):
        # sf(x - 1) evaluates P(X >= x) directly and is more numerically stable
        # than subtracting the CDF from one.
        upper_tail = hypergeom.sf(observed - 1, population, successes, sample_size)
        if upper_tail >= alpha / 2:
            lower = successes
            break

    # search downward for the first non-rejected candidate.
    upper = maximum
    for successes in range(maximum, minimum - 1, -1):
        lower_tail = hypergeom.cdf(observed, population, successes, sample_size)
        if lower_tail >= alpha / 2:
            upper = successes
            break
    return lower, upper


def series_for(
    rows: list[dict[str, Any]],
    category: str,
    field: str,
    years: tuple[int, ...],
) -> list[float]:
    """Return one category's values in chronological order."""
    lookup = {
        (str(row["category"]), int(row["year"])): float(row[field]) for row in rows
    }
    return [lookup[(category, year)] for year in years]
