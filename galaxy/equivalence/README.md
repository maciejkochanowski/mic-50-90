# Galaxy and the command line give the same results

The three MIC-50-90 Galaxy tools call the `mic-50-90` program, so they should return exactly what the command line returns. This folder shows that they do and lets anyone repeat the check.

## What is checked

`check_equivalence.py` runs eight analyses from the article and its appendices on a public Galaxy server:

- the ampicillin example with the added count, with and without population bounds;
- chloramphenicol with censored end categories;
- penicillin in 7133 isolates with two added counts;
- penicillin with a 10-percentage-point precision target;
- a CSV input with questions;
- the laboratory report for amikacin;
- the check of the certificate that this report produces.

Together they use all three tools and both input formats.

For every Galaxy job the script downloads the outputs and the inputs exactly as Galaxy stored them. It then runs the command that Galaxy recorded for the job, on those inputs, in the container image that Galaxy uses (`quay.io/biocontainers/mic-50-90:2.0.0--pyhdfd78af_1`). The two sets of files are compared byte for byte after removing the recorded run times, the only values that differ from run to run. As a negative control, one reported count is lowered by one isolate, and the comparison has to find the difference.

## Result

| Server | Date | Output files | Identical apart from run times | Identical byte for byte | Negative control |
|---|---|---|---|---|---|
| usegalaxy.org | 2026-12-06 | 39 | 39 | 28 | detected |
| usegalaxy.org.au | 2026-12-06 | 39 | 39 | 28 | detected |

The eleven files that are not identical byte for byte are seven `results.json` files, three HTML reports and the laboratory `results.csv`; they record how long each step took. The tables in `results/` give the SHA-256 of every file on both sides.

The same eight analyses can be inspected in published histories, with every input, parameter and output, and imported with one click:

- usegalaxy.org: <https://usegalaxy.org/published/history?id=bbd44e69cb8906b5311f6d4e68b4ee17>
- usegalaxy.org.au: <https://usegalaxy.org.au/published/history?id=a6e389a98c2d16787279ded1de292ac8>

Their inputs were loaded directly from release v2.0.0 on GitHub, and their outputs pass the same comparison: 39 of 39 files identical apart from run times, 28 byte for byte, negative control detected (`results/history-<server>.csv`).

## Repeating the check

```bash
pip install requests
python galaxy/equivalence/check_equivalence.py --server https://usegalaxy.org --runner docker
```

On a cluster, use `--runner apptainer`. usegalaxy.org and usegalaxy.org.au accept anonymous jobs; other servers need `--api-key` (or `GALAXY_API_KEY`). The script writes its table to `results/<server>.csv` and exits with status 0 only when every file agrees and the negative control is detected.

A published history is checked the same way without an account, by giving its id:

```bash
python galaxy/equivalence/check_equivalence.py --server https://usegalaxy.org.au --history a6e389a98c2d16787279ded1de292ac8 --runner docker
```

The laboratory report contains a maximum-entropy scenario computed by numerical optimisation, and its last digits follow the vector instructions that numpy and OpenBLAS use. The reference run therefore uses AVX2 kernels by default (`--vector-level avx2`), and with them it agrees with the Galaxy servers to the last digit. The bounds, counts, answers and certificates are exact and agree with either setting.
