# Legal Engagement Annotation Dataset (2014–2023)

This repository contains the research artifacts accompanying our submission to the 2027 USENIX Security Symposium.

We provide the dataset and annotations collected as part of our study examining legal engagement in security and privacy research published at five leading security and privacy venues (CCS, NDSS, S&P, USENIX, and PETS) between 2014 and 2023.

The dataset includes:

- A corpus of all 5,487 papers published at these venues during the study period.
- Scoping results identifying the 771 papers determined to be within the study scope.
- Annotations produced during the initial broad review phase of 250 sampled papers.
- Annotations produced during a focused review phase of a 50-paper subsample drawn from the 250-paper set.
- Supplementary coding relating to author affiliations and legal expertise.

The dataset is provided in CSV format.

## File Registry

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
 
- analysis/conference_trends.py
  - Python script for reproducing the annual publication trends reported in Figures 1 and F.1 of the paper.

## Notes

This repository contains annotation data and metadata only. The underlying research papers are not redistributed.

This repository has been anonymized for double-blind peer review. No information identifying the authors of the present submission is included in the repository.
