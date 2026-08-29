# Legal Engagement Dataset

## Evaluation Artifacts: Systematic Annotation Dataset (2014–2023)

This repository contains the research artifacts accompanying our anonymous submission to the 2027 USENIX Security Symposium.

We provide the complete dataset and annotations collected as part of our study examining legal engagement in security and privacy research published at five leading security and privacy venues (CCS, NDSS, S&P, USENIX, and PETS) between 2014 and 2023.

The dataset includes:

- A corpus of all 5,487 papers published at these venues during the study period.
- Scoping results identifying the 771 papers determined to be within the study scope.
- Annotations produced during the initial broad review phase of 250 sampled papers.
- Annotations produced during a focused review phase of a 50-paper subsample drawn from the 250-paper set.
- Supplementary coding relating to author affiliations and legal expertise.

To facilitate both manual inspection and computational analysis, the dataset is provided as:

- A master Excel workbook containing the complete dataset and annotation sheets.
- CSV exports of each worksheet.

## File Registry

- `S&P_Legal_Engagement_Annotations.xlsx`
  - Master workbook containing the complete dataset and annotations across five worksheets.

- `S&P_All_Scoping.csv`
  - List of all 5,487 papers initially reviewed. The dataset indicates whether each paper was determined to be within the study scope (771 papers) and whether it was selected for the broad review phase (250 papers) or the focused review phase (50 papers).

- `Broad250_Annotations.csv`
  - Annotations collected during the broad review phase assessing the nature of legal engagement.

- `Broad250_Author_Affiliations.csv`
  - Author affiliation data for authors of papers included in the 250-paper set.

- `Focused50_Annotations.csv`
  - Annotations collected during the focused review phase assessing the quality of legal engagement.

- `Focused50_AuthorLegalBackground.csv`
  - Information regarding any legal education, appointments, or publications among authors of papers included in the 50-paper set.

## Notes

This repository contains annotation data and metadata only. The underlying research papers are not redistributed and should be obtained from their original publishers or conference proceedings.

This repository has been anonymized for double-blind peer review. Author names, institutional affiliations, and other identifying information have been removed where necessary to preserve anonymity during the review process.
