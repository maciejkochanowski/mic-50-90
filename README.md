# MIC-50-90

[![PyPI](https://img.shields.io/pypi/v/mic-50-90)](https://pypi.org/project/mic-50-90/)
[![Bioconda](https://img.shields.io/conda/vn/bioconda/mic-50-90)](https://bioconda.github.io/recipes/mic-50-90/README.html)
[![Tests](https://github.com/maciejkochanowski/mic-50-90/actions/workflows/tests.yml/badge.svg)](https://github.com/maciejkochanowski/mic-50-90/actions/workflows/tests.yml)
[![Reproduce](https://github.com/maciejkochanowski/mic-50-90/actions/workflows/reproduce.yml/badge.svg)](https://github.com/maciejkochanowski/mic-50-90/actions/workflows/reproduce.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23297915.svg)](https://doi.org/10.5281/zenodo.23297915)
[![License](https://img.shields.io/pypi/l/mic-50-90)](https://github.com/maciejkochanowski/mic-50-90/blob/main/LICENSE.txt)

**Exact bounds on MIC distributions from incomplete susceptibility reports.**

Many antimicrobial susceptibility studies report minimum inhibitory concentrations (MICs) only as MIC50 and MIC90. Such a report does not say how many isolates exceed a breakpoint: when the breakpoint lies between the two values, the answer is anywhere from 10% to 50%. MIC-50-90 computes exactly what a report does establish. It

- gives the smallest and largest number of isolates the report allows in every MIC category and range,
- names the one further count that would narrow an open question most,
- tells a laboratory which few counts to publish so that readers can check its conclusions,
- adds confidence bounds for the source population when the isolates were sampled independently.

The bounds assume no distributional model. They hold for every complete table that agrees with the report. A Python interface, a command line and three Galaxy tools share one calculation engine.

## Example

[Brookshire et al.](https://doi.org/10.3389/fvets.2024.1512582) tested 67 canine staphylococci against ampicillin and report MIC50 ≤0.12 mg/L, MIC90 0.5 mg/L and a highest value above 1 mg/L. How many isolates had each MIC?

| MIC (mg/L) | ≤0.12 | 0.25 | 0.5 | 1 | >1 |
|---|---|---|---|---|---|
| Isolates, from the summaries alone | 34–60 | 0–26 | 1–32 | 0–5 | 1–6 |
| Isolates, with one further count | 34–59 | 0–25 | 2–7 | 0–5 | 1–6 |

Asked about the 0.5 mg/L category, the program names the count to request: the number of isolates at or below 0.25 mg/L. The paper prints it (59), and the category narrows from 1–32 to 2–7 isolates.

Both rows come from the inputs in `examples/`. Each run writes `report.html` with the results as CSV and JSON beside it:

```console
mic-50-90 distribution examples/biological_cases/ampicillin-67-summaries.json --output-dir out/summaries
mic-50-90 distribution examples/biological_cases/ampicillin-67-with-count.json --output-dir out/with-count
```

The same calculation in Python:

```python
from mic_50_90.distribution_workflow import analyse_distribution

report = {
    "n": 67, "unit": "mg/L",
    "panel": {"levels": [0.12, 0.25, 0.5, 1]},
    "summaries": {
        "minimum": "<=0.12", "maximum": ">1",
        # "ceiling": MIC50 is result number ceil(n/2) in increasing order
        "quantiles": [
            {"probability": 0.5, "category": "<=0.12", "convention": "ceiling"},
            {"probability": 0.9, "category": "0.5", "convention": "ceiling"},
        ],
    },
}
for c in analyse_distribution(report)["sample"]["categories"]:
    print(c["label"], c["count_lower"], c["count_upper"])
# <=0.12 34 60
# 0.25 0 26
# 0.5 1 32
# 1 0 5
# >1 1 6
```

## Installation

MIC-50-90 runs on Python 3.11 to 3.13 and needs only NumPy and SciPy.

| Source | Command |
|---|---|
| PyPI | `python -m pip install mic-50-90` |
| Bioconda | `conda install -c conda-forge -c bioconda mic-50-90` |
| Container | `docker run --rm ghcr.io/maciejkochanowski/mic-50-90:2.0.0 mic-50-90 --help` |

To use the container on files in the current folder, add `-v "$PWD:/data" -w /data`.

**Galaxy, with nothing to install.** The tools *MIC-50-90 distribution bounds*, *laboratory report* and *check a received report* run in a web browser on [usegalaxy.org](https://usegalaxy.org/?tool_id=mic_50_90_distribution), [usegalaxy.org.au](https://usegalaxy.org.au/?tool_id=mic_50_90_distribution), [usegalaxy.eu](https://usegalaxy.eu/?tool_id=mic_50_90_distribution) and [usegalaxy.ca](https://usegalaxy.ca/?tool_id=mic_50_90_distribution). The first two need no account; usegalaxy.eu and usegalaxy.ca ask for a free one. The tools give the same results as the command line, file for file apart from the recorded run times; [galaxy/equivalence](galaxy/equivalence) holds the check and published Galaxy histories that show it. They are published in the Galaxy Tool Shed by the Intergalactic Utilities Commission as [suite_mic_50_90](https://toolshed.g2.bx.psu.edu/view/iuc/suite_mic_50_90); the wrappers are maintained in [galaxyproject/tools-iuc](https://github.com/galaxyproject/tools-iuc/tree/main/tools/mic_50_90).

## Choosing the analysis

| You want to | You provide | Use |
|---|---|---|
| know how many isolates lie above a breakpoint or in any MIC category | sample size, MIC categories, MIC50, MIC90, range and any printed counts | [`distribution`](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/distribution-user-guide.md) for one report, [`batch`](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/CSV_WORKFLOWS.md) for a CSV of many |
| decide what to ask the authors for | the same report and your question | the count named in the report, or [`batch --acquisition-plan`](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/ACQUIRING_COUNTS.md) for several questions |
| publish a short table that readers can verify | the complete counts and the questions readers will ask | [`reporting-audit --reporting-plan`](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/SUFFICIENT_REPORTING.md) |
| check a report you received | its certificate | [`verify-report`](https://github.com/maciejkochanowski/mic-50-90/blob/main/examples/received_report/README.md) |
| describe the population the isolates came from | isolates sampled independently, a confidence level | `"iid": true` in the input of [`distribution`](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/distribution-user-guide.md) |
| describe a new farm, plant, state or year | complete data from comparable units | [`calibration-prepare`](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/CALIBRATION_PREPARATION.md), then `batch --calibrations` |

A count can be exact, a range or a rounded percentage. If a source does not say how it computed MIC50 and MIC90, several rules can be entered side by side and the bounds cover all of them.

## Guarantees and evaluation

The bounds for the tested isolates are exact: each one is reached by a complete table that agrees with the report. The population bounds hold for all such tables together, so under independent sampling their coverage is at least the stated level.

An endpoint theorem makes the population bounds for single categories and ranges fast to compute. Under a condition that the program verifies for the sample size at hand, at most one table per MIC category gives exactly the bounds of all compatible tables together. In the example above, five tables replace 7938. The theorem has a written proof and independent numerical checks, and the algebraic core of the proof is checked in the Lean proof assistant.

Every function of version 2.0.0 was evaluated separately. Three of the results:

- All 17,658 intervals for tested isolates agreed with an independent probability-bounds implementation.
- In 601 public surveillance collections reduced to MIC50, MIC90 and range, one named count narrowed an open category by a median of 84%.
- In 180 reporting tasks from 60 surveillance collections, 115 published counts instead of 405 kept all 1809 answers checkable.

## Every result of the article can be checked

Version 2.0.0 is the version described in the [article](https://doi.org/10.64898/2026.11.29.769956). Every figure, every number of the worked examples, every Galaxy result and every number of the evaluation can be checked from public material. Each check compares its output with the recorded result and reports any difference, and negative controls show that a change of a single isolate does not go unnoticed.

| What you can check | How | Time | Result |
|---|---|---|---|
| The analyses of the article, in a browser | Two published Galaxy histories | 5 min | Every input, parameter and output of eight analyses |
| All 31 figures and the 122 numbers of the worked examples | One command | about 10 min | 31 of 31 figures identical, 122 of 122 numbers match |
| That the comparison catches an error | Two negative controls | 1 to 5 min | A change of one isolate is reported |
| Galaxy against the command line | `galaxy/equivalence` | | 39 of 39 output files identical apart from run times, on two public servers |
| The evaluation (Section 2.5, Appendix D) | `evaluation/` | 5 min to 1 h on a laptop | 267 of 282 numbers identical, the other 15 are run times |
| The cluster runs | Reproduction package on Zenodo | | 9731 of 9731 files match their SHA-256 |
| The code | Tests, mutation testing, Lean | | 1607 of 1607 tests passed, 1294 of 1327 mutations detected, 29 theorems checked |

### 1. See the analyses without installing anything

Two published Galaxy histories, on [usegalaxy.org](https://usegalaxy.org/published/history?id=bbd44e69cb8906b5311f6d4e68b4ee17) and [usegalaxy.org.au](https://usegalaxy.org.au/published/history?id=a6e389a98c2d16787279ded1de292ac8), hold eight analyses from the article and its appendices, with every input, parameter and output; one click imports them into your own account. One of them is the ampicillin example above, in which category 0.5 mg/L holds 1–32 of 67 isolates from the summaries alone and 2–7 once the published count is added (Figure 3 of the article).

### 2. Reproduce every figure and number with one command

In a fresh Python 3.11–3.13 environment:

```console
git clone https://github.com/maciejkochanowski/mic-50-90
cd mic-50-90
python -m pip install -r figures/requirements-figures.txt
python -m pip install --no-deps --require-hashes -r reproducibility/released-package.txt
python reproducibility/reproduce_article.py --out reproduction-output
```

The second install takes this release from PyPI and verifies its SHA-256. The last command redraws all 31 figures of the article, its supplements and the Technical Archive, recomputes the 122 numbers of the worked examples, compares each with the recorded figure or printed value, and ends with

```text
REPRODUCED: 31 of 31 figures identical to the recorded figures, 122 of 122 numbers match
```

The same run gives the same 122 numbers on Linux, Windows and macOS, and PDF files of all 31 figures identical byte for byte (Appendix D.12, Table D.5). GitHub repeats it, together with the Lean check, after every change and once a week.

### 3. Try to break it

`python reproducibility/negative_controls.py figures` adds one isolate to a published count and the comparison reports that Figure 1 differs (under a minute). `python reproducibility/negative_controls.py numbers` removes one isolate from the ampicillin count and the comparison reports that 8 of the 122 numbers differ (about 5 minutes).

### 4. Galaxy gives the same results as the command line

[`galaxy/equivalence`](galaxy/equivalence) runs the eight analyses with all three Galaxy tools and both input formats, downloads every input and output exactly as Galaxy stored it, and repeats each job on the command line in the container that Galaxy uses. On usegalaxy.org and usegalaxy.org.au all 39 output files agree apart from the recorded run times, 28 of them byte for byte, and a negative control that changes one count by one isolate is detected. The check can be repeated on a published history without an account:

```console
python galaxy/equivalence/check_equivalence.py --server https://usegalaxy.org.au --history a6e389a98c2d16787279ded1de292ac8 --runner docker
```

### 5. The evaluation behind Section 2.5 and Appendix D

[`evaluation/`](https://github.com/maciejkochanowski/mic-50-90/tree/main/evaluation) holds the protocol, public inputs, scripts and results of every comparison, with one command each in `evaluation/README.md`; the settings were chosen on development data and then tested, unchanged, on confirmation data. `evaluation/results/tables/article_numbers.csv` sets 282 reported numbers beside the values the scripts produce. On a laptop, `python evaluation/examples_check.py` reruns the worked examples (5 to 10 minutes) and `python evaluation/verify_subsets.py` recomputes seeded subsets of every simulation (about an hour on two cores). The cluster jobs and their records are in the [reproduction package](https://doi.org/10.5281/zenodo.24455780), whose files `sha256sum -c MANIFEST.sha256` checks.

The test counts, coverage and the mutation record are in `evaluation/results/software_checks/`, and `formal/` checks the algebraic core of the endpoint theorem in Lean 4. [`README_REVIEWER.md`](https://github.com/maciejkochanowski/mic-50-90/blob/main/README_REVIEWER.md) gathers all of this in one place.

## Documentation

- [Distribution guide](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/distribution-user-guide.md): one analysis from input to interpretation.
- [CLI reference](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/CLI_REFERENCE.md) and [Python interface](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/PYTHON_INTERFACE.md): every command, option and function.
- [CSV workflows](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/CSV_WORKFLOWS.md): many collections at once from summary and count tables.
- [Public functions](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/PUBLIC_FUNCTIONS.md): each task, the function that performs it and the tests that check it.
- [Report contents](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/REPORT_CONTENTS.md): what the HTML, CSV and JSON outputs hold.
- [Reproducing the results](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/REPRODUCING_RESULTS.md) and the [formal proof files](https://github.com/maciejkochanowski/mic-50-90/blob/main/formal/README.md).

Changes between versions are listed in [`CHANGELOG.md`](https://github.com/maciejkochanowski/mic-50-90/blob/main/CHANGELOG.md).

## Citation

> Kochanowski M. MIC-50-90: A Python package for bounding MIC distributions from incomplete susceptibility reports. Version 2.0.0 [software]. Zenodo; 2026. https://doi.org/10.5281/zenodo.24442629

[`CITATION.cff`](https://github.com/maciejkochanowski/mic-50-90/blob/main/CITATION.cff) holds the same record for reference managers. All archived versions share [doi:10.5281/zenodo.23297915](https://doi.org/10.5281/zenodo.23297915).

The article that describes version 2.0.0 is available as a preprint:

> Kochanowski M. MIC-50-90: A Python package for bounding MIC distributions from incomplete susceptibility reports [preprint]. bioRxiv; 2026. https://doi.org/10.64898/2026.11.29.769956

## License and contact

MIC-50-90 is a tool for research, surveillance and reporting audits. It is distributed under the MIT license. Example data and bundled fonts keep the terms of their sources, listed in [`docs/DATA_TERMS.md`](https://github.com/maciejkochanowski/mic-50-90/blob/main/docs/DATA_TERMS.md) and [`data/LICENSES.md`](https://github.com/maciejkochanowski/mic-50-90/blob/main/data/LICENSES.md).

Maciej Kochanowski ([ORCID 0000-0002-9982-3028](https://orcid.org/0000-0002-9982-3028)), Department of Bacteriology and Bacterial Animal Diseases, National Veterinary Research Institute, Puławy, Poland. Questions and problems are welcome in the [issue tracker](https://github.com/maciejkochanowski/mic-50-90/issues).
