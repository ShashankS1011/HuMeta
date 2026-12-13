# Describe Published Data (Module 7)

For a study that is already published but whose dataset has little or no
description. You bring the data and the paper; HuMeta proposes metadata for
every column; you check it; you download files to deposit with the data.

## What you upload

| What | Needed? | Details |
|---|---|---|
| **Your data file** | Required | CSV or Excel (.xlsx). One row per participant (or per unit, such as a drawing or a school), with the column names in the first row. An Excel file can have several sheets; you choose the one to describe. Summary rows (totals, percentages) are spotted and left out of the counts. |
| **The paper** | Recommended | A PDF of the article or preprint. HuMeta looks in it for the wording of your survey items, the DOIs of the scales they came from, the article's DOI, the sample size, and the ethics review. Scanned PDF, or no PDF? Paste the table of items instead. |
| **A few facts** | Required | Title, authors (ORCID iDs optional), year, the paper's and dataset's DOIs, who took part, and how ethics review, consent and sharing were handled. HuMeta fills in what it can from the paper. |

Your files stay in your browser session. HuMeta doesn't store them or send them
anywhere.

## What HuMeta proposes, column by column

| Column holds | HuMeta proposes |
|---|---|
| A participant ID | `participant_id` (standard variable) |
| Age | `age_years`, marked as an indirect identifier |
| Race and ethnicity checkboxes | `race_eth_white`, `race_eth_asian`, ... (standard variables) |
| Rating-scale items (1–7) | A name from the header, a `likertN` scale, the item wording from the paper, grouped by header prefix (`CN_`, `NR_`, ...) |
| 0/1 columns side by side | One checklist or set of codes, scale `selected` |
| Sums, totals, scores | "Derived scores", with a note to say how each was calculated |
| Free text | Marked as an indirect identifier: review before sharing |

You then **check every row** in a table: rename variables, fix labels, group
columns into the constructs your paper uses, add item wording and the source
scale, and untick columns you won't share. You also define each construct
(linking it to a HuMeta Library construct where one fits) and name the points
of each rating scale (for example 1 = Strongly agree ... 4 = Strongly disagree).

## What you get

A .zip of metadata files:

| File | What it is |
|---|---|
| `data-dictionary.csv` | One row per column: original header, HuMeta name, label, construct, type, values, item wording, sensitivity, notes. Opens in Excel. |
| `README.md` | The data described in words: files, variables by construct, anything still to confirm, privacy notes. |
| `ddi-codebook.xml` | Variable-level metadata (DDI-Codebook 2.5) for data archives and catalogs. |
| `datacite.json` / `datacite.xml` | Dataset metadata in the DataCite format (the XML needs a dataset DOI). |
| `humeta.json` | The HuMeta study record, linked to the paper. Opens in Module 1. |
| `variable-plan.json` | Constructs and measures. Opens in Module 2. |
| `codebook.csv` / `codebook.json` | The HuMeta codebook, with metadata codes linking variables across studies. |
| `crosswalk.csv` | Every original column mapped to its HuMeta name. |

Example rows of `data-dictionary.csv`:

| column | original_header | humeta_variable | construct | type | values | sensitivity |
|---|---|---|---|---|---|---|
| B | CN_1.Oneness | cn_oneness | Environmental connectedness | ordinal | 1 = Strongly agree; 2 = Agree; 3 = Disagree; 4 = Strongly disagree | none |
| T | Age | age_years | Standard variable | numeric | | quasi_identifier |
| AM | River | river | Natural environment in drawings | binary | 0 = Absent; 1 = Present | none |

Upload these with the data (for example as a new version of the dataset's
record on Knowledge Commons).

## Adding to the HuMeta Library

The last step is optional. Constructs that are new to the Library, the
published scales your items came from (with their items and response scale),
new rating scales, and your variable names can be sent to the HuMeta Library as
one suggestion. Library maintainers review it before anything is added, and
you are credited on the Contributors page. The suggestion carries metadata
only: no data. Item wording is added to the Library only where the scale's
license allows it.

## How it works

Rules, not AI: column types come from the values, names from the headers
(`oem.naming`), item wording from matching header words to sentences in the
paper, and standard variables from the HuMeta Library. Code: `oem/published.py`
(engine) and `oem/app/pages/published_data.py` (page); tests in
`tests/test_published.py`.
