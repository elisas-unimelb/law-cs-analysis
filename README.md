# Legal Engagement Annotation Dataset (2014–2023)

This repository contains the research artifacts accompanying our submission to the 2027 USENIX Security Symposium.

We provide the dataset and annotations collected as part of our study examining legal engagement in security and privacy research published at five leading security and privacy venues (CCS, NDSS, S&P, USENIX, and PETS) between 2014 and 2023. The dataset is provided in CSV format. We also provide the analysis scripts used in the paper to produce tables and key numerical results. 

## File Registry

### Datasets

- **`all_papers_scoping.csv`**
  - List of all 5,487 papers initially reviewed. The dataset indicates whether each paper was determined to be within the study scope (771 papers) and whether it was selected for the broad review phase (250 papers) or the focused review phase (50 papers).

- **`Broad250_Annotations.csv`**
  - Annotations collected during the broad review phase assessing the nature of legal engagement.

- **`Broad250_Author_Affiliations.csv`**
  - Author affiliation data for authors of papers included in the 250-paper set.

- **`Focused50_Annotations.csv`**
  - Annotations collected during the focused review phase assessing the quality of legal engagement.

- **`Focused50_AuthorLegalBackground.csv`**
  - Information regarding any legal education, appointments, or publications among authors of papers included in the 50-paper set.

### Analysis Scripts

- **`Analysis/conference_trends.py`**: Computes annual counts and proportions of law-engaged papers by venue and generates PGFPlots sources for Figures 1 and F.1.
- **`Analysis/longitudinal_data.py`**: Shared data preparation, category aggregation, population expansion, and confidence-interval calculations.
- **`Analysis/longitudinal_pgfplots.py`**: Generates PGFPlots sources and data for Figures 3, 5, E.1, and E.2, plus alternative share-based visualizations.
- **`Analysis/geographic_timeseries.py`**: Processes annotations on specific laws and jurisdictions and constructs privacy-related comparisons.
- **`Analysis/geographic_timeseries_pgfplots.py`**: Generates PGFPlots visualizations for laws, jurisdictions, and the privacy-related comparison in Figure 4.
- **`Analysis/legal_background_outcomes.ipynb`**: Jupyter notebook reproducing Table 1, comparing four legal-analysis outcomes across papers with and without identified author legal backgrounds. Calculates proportions and 95% Wilson confidence intervals and generates a LaTeX table.


## Notes

This repository contains annotation data, metadata, and analysis scripts only. The underlying research papers are not redistributed.
