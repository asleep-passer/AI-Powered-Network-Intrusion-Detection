# FlowLens | SCC252 local intrusion detector

FlowLens classifies prerecorded network flows with a 14-feature random forest. The Flask dashboard starts with a fixed demo and lets you import another CSV on this computer. It runs on the loopback interface with debugging off. It does not capture traffic, connect to traffic sources or block connections.

After installation, the files in this project are enough to run the demo, retrain both models, verify the scores and run all 12 tests offline. The original raw dataset is optional.

## Install dependencies

Open PowerShell in the folder containing `app.py` and `requirements.txt`. We tested on Windows with **64-bit Python 3.12.14** and the following versions pinned in [requirements.txt](requirements.txt).

| Package | Tested version |
| --- | --- |
| Flask | 3.1.2 |
| joblib | 1.5.2 |
| numpy | 2.2.6 |
| pandas | 2.3.3 |
| scikit-learn | 1.7.2 |
| scipy | 1.18.1 |

**Step 1. Create the virtual environment once.**

Use 64-bit Python 3.12 (tested) or 3.13. If `python --version` shows another version or the command is unavailable, [install Python 3.12](https://www.python.org/downloads/release/python-31210/) and reopen PowerShell.

```powershell
python -m venv .venv
```

**Step 2. Activate the virtual environment.**

Run this command in the project folder each time you open a new PowerShell session.

```powershell
.\.venv\Scripts\Activate.ps1
```

**Step 3. Install and check the packages.**

Install the dependencies once using a package index or a local package cache.

```powershell
python -m pip install -r requirements.txt
python -m pip check
```

## Run the dashboard

After setup, double-click **Start Dashboard.cmd** on Windows or run the following command in PowerShell.

```powershell
python app.py
```

The launcher opens the browser automatically. For the command above, open [FlowLens](http://127.0.0.1:5052/) in a browser on the same computer. Keep the terminal open and press Ctrl+C to stop the server. To use a different port, run `python app.py --port 5053` and open [port 5053](http://127.0.0.1:5053/). Load only trusted model files.

The bundled demo shows **32 flows, 17 predicted normal and 15 flagged as attacks**. Record 2 is a correct alert. Record 6 is the one missed attack. Use `demo_labels.csv` to check the answers separately.

- **Overview** lists all flows in file order. **Normal traffic** and **Attack alerts** filter the results. Enter an exact **Record ID** within the selected filter. Lists show 50 rows per page.
- Select a row to inspect its 14 features. Expand the details to see the original column names and values.
- To try a larger file, select **Import CSV** and choose `artifacts/test.csv`. Expect 2,945 normal predictions and 55 alerts. Select **Demo file** to switch back. Refresh the page to clear the last import.

## Included dataset

We prepared a small subset of the Tuesday traffic from [CIC-IDS2017](https://www.unb.ca/cic/datasets/ids-2017.html). The large raw file is excluded from the project. Keep the following files in their supplied locations. The scripts read them directly.

| File | Records | Use |
| --- | ---: | --- |
| `artifacts/train.csv` | 12,000 | Fit both models using 14 features and the binary `Label` column. |
| `artifacts/test.csv` | 3,000 | Evaluate both models on the same held-out records. |
| `demo.csv` | 32 | Run the dashboard on 14 features per record, with labels removed. |
| `demo_labels.csv` | 32 | Check the dashboard predictions by record number, starting at 1. |

The training and test sets use `0` for normal traffic and `1` for attacks. The demo contains 16 records of each class, held out before the training and test split.

## Train and evaluate

To train on the included `artifacts/train.csv` and evaluate on `artifacts/test.csv`, run the following command. It replaces the saved forest, scores, predictions and missed-attack lists in `artifacts/`. Restart the dashboard to load the new model.

```powershell
python train_evaluate.py
```

### Verify saved results

You can run this check immediately after setup or after training. It loads the saved forest, rebuilds the majority baseline and checks all 3,000 predictions, both lists of misses, both confusion matrices and the scores in `artifacts/metrics.json`. A successful run prints the comparison and the forest's confusion matrix.

```powershell
python evidence/verify_evaluation.py
```

To see how tree 32 and the full forest classify demo record 2, run `python trace_demo.py`. It prints the decision path and writes `artifacts/demo_trace.txt`.

## Use different data

### Predict with the saved model

Use approved, prerecorded data. Open **CSV format** on the dashboard to download the template or copy the header from `demo.csv`. Both input modes require a comma-separated UTF-8 CSV with each of the 14 required feature names exactly once. Column order may vary. Use the same units as the training data.

| Input mode | Limits | Additional columns | Invalid rows |
| --- | --- | --- | --- |
| **Import CSV** or drag and drop a local `.csv` file | 1–500,000 records, up to 160 MiB | Ignored, including `Label` | Reject by default. **Skip invalid rows and retry** skips only invalid numeric rows and preserves original record IDs. |
| Fixed startup file via `--demo` | 1–100 records | Rejected, including `Label` | Reject the file. |

The browser sends imports to the local Flask process for prediction. The server does not save the file or update the model. Record IDs start at 1 after the header. Invalid file structure, missing or duplicate required headers, or no valid rows remaining cause rejection even in skip mode.

**Check error handling.** Import `fixtures/missing_column.csv`. The server returns HTTP 422 and the message names `Flow Duration`. The previous results remain on screen. To check startup validation instead, stop the server and run `python app.py --demo fixtures/missing_column.csv`.

### Train and evaluate on your own data

Keep your data and generated files in a separate `custom` folder so the supplied results stay intact. Exclude this folder and any virtual environment from submissions.

```powershell
New-Item -ItemType Directory -Path custom -Force
```

Choose one input format.

- **Prepared splits.** Save `custom/train.csv` and `custom/test.csv` with the header from `artifacts/train.csv`, including the final binary `Label` column. Include both classes in each split. Clean and deduplicate before splitting and keep related flows together where possible. Skip the preparation command below.
- **Raw CIC-IDS2017 data.** Supply your own approved CSV as `custom/source.csv`. It must contain the 14 features and `Label`. The preparation script recognises only `BENIGN`, `FTP-Patator` and `SSH-Patator`. It drops other labels, including numeric labels. After cleaning, it needs at least 15,034 distinct rows, including at least 20 per class. This leaves room for the 32-row demo, the 15,000-row sample and at least one unused row per class. Both splits must contain both classes. For smaller datasets or different attack labels, prepare the two binary splits yourself.

For the raw input option only, create the train, test and demo files.

```powershell
python prepare_data.py custom/source.csv --output custom --demo custom/demo.csv
```

To repeat the optional five-fold feature comparison with the matching raw file, run `python feature_check.py custom/source.csv --output custom` after preparation. This also needs `Fwd Header Length` and `Init_Win_bytes_backward`. The bundled splits contain only the 14 final inputs.

Once both splits are ready, train and evaluate in the separate folder.

```powershell
python train_evaluate.py --output custom
```

Read `custom/metrics.json` and `custom/predictions.csv`. The verification script and workbook check the original results in `artifacts/`. For prepared splits, supply a separate unlabelled `custom/demo.csv` that follows the startup rules. For raw input, the preparation step already creates it. Start the dashboard with the new model.

```powershell
python app.py --model custom/random_forest.joblib --demo custom/demo.csv
```

## How we prepared the data and selected features

We used `prepare_data.py` and `feature_check.py` with the original dataset during development. The following sections describe those experiments. The prepared files and recorded results are included in `artifacts/`.

### Data preparation

`schema.py` lists the 14 inputs. Timing, counts, sizes, rates and TCP flags describe a flow. Destination Port adds service context. Init_Win_bytes_forward records the initial advertised forward TCP window. Both fields accept whole numbers from 0 to 65,535. Only the window accepts the source's `-1` marker for unavailable values. All inputs must be finite. The classifier never receives the label.

`prepare_data.py` maps BENIGN to 0 and both FTP-Patator and SSH-Patator to 1. Of 445,909 input rows, 281 failed validation. No 14-feature vector had conflicting binary labels. Removing 54,293 duplicates left 391,335 rows, including 7,406 attacks. After reserving 32 demo rows, the script samples 15,000 records and splits them 80/20. Seed 252 makes the split repeatable. Stratification keeps the proportions close, with 226 attacks in 12,000 training rows and 57 in 3,000 test rows. `artifacts/data_summary.json` contains all counts.

### Feature comparison

`feature_check.py` compares three sets on identical stratified training folds. Each round fits 100 trees on 9,600 records and validates on 2,400. It uses no test or demo records for fitting or scoring. The comparison with 15 inputs uses the 12 flow fields, forward header length and both initial windows. To recover those extra columns, the script retains the same first occurrence of each 14-field vector as the preparation step. Only the 14-feature model serves the dashboard.

| Inputs | Mean attack F1 | False alarms | Missed attacks |
| ---: | ---: | ---: | ---: |
| 12 | 98.4165% | 0 | 7 |
| 14 | 98.4214% | 1 | 6 |
| 15 | 98.4165% | 0 | 7 |

The 14-feature model caught one more attack at the cost of one false alarm. The mean F1 difference was only 0.0049 percentage points. See `artifacts/folds.csv`, `artifacts/fivefold.txt` and `artifacts/fivefold-summary.txt`. The file `artifacts/conflicts.txt` describes input consistency across the full valid source.

## Expected evaluation results

`train_evaluate.py` fits the majority baseline and the 100-tree forest on all training rows. It compares both against the same 3,000 held-out rows, with attack as the positive class.

| Model | Accuracy | Precision | Recall | F1 | TN | FP | FN | TP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Majority baseline | 98.10% | Undefined | 0% | 0% | 2,943 | 0 | 57 | 0 |
| Random forest | 99.93% | 100% | 96.49% | 98.21% | 2,943 | 0 | 2 | 55 |

The baseline always predicts normal, so it raises no alerts and precision has a zero denominator. The forest missed attacks 812 and 1,880 and raised no false alarms. A missed attack receives no alert. A false alarm sends a normal record for unnecessary review.

The `artifacts` directory contains the fitted `random_forest.joblib` and scores in `metrics.json`. Confusion matrix rows are actual classes and columns are predictions, both ordered 0 then 1. `predictions.csv` gives every test record. `baseline_misses.csv` and `forest_misses.csv` list false negatives. Record 1 is CSV line 2. The Comparison sheet in `evidence/Model-evaluation-matrices-EN.xlsx` uses COUNTIFS formulas to check both confusion matrices for the submitted run.

Two limits matter. Without session identifiers, related flows can fall on both sides of a random split and inflate scores. Tuesday's two attack types also provide limited evidence for other attack types or network conditions.

## Run the tests

From the project folder, run the seven core tests in `test_ids.py` and the five import and record-list tests in `test_import.py`. The tests use Flask's test client, temporary files and the saved model. No running server is required.

```powershell
python -m unittest -v
```

Expect `Ran 12 tests` followed by `OK`. The recorded output is in [artifacts/test_results.txt](artifacts/test_results.txt).

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Valid four-row input | HTTP 200 and total 4 | 200 and 4 | Pass |
| Missing Flow Duration | HTTP 422 with column name | 422 with column name | Pass |
| Invalid, missing or infinite duration | HTTP 422 with row and column | 422 with row and column | Pass |
| Fixed demo with missing port or window, or added label | HTTP 422 for each file | 422 for all three | Pass |
| Port and window bounds | Admit valid values including window -1, reject invalid values | 200 for valid, 422 for invalid | Pass |
| Saved model and demo | 14 inputs, one binary prediction per row | 14 inputs, 32 binary outputs | Pass |
| Known labels 0, 1, 0, 1 | 2 normal, 2 attacks, alerts 2 and 4 | Counts and alert numbers matched | Pass |
| Mixed demo results | All three IDs, only ID 2 flagged | All IDs present and only ID 2 flagged | Pass |
| Reordered import with answer column | Pass only the 14 ordered inputs to the model | All inputs and predictions matched | Pass |
| Empty, malformed, duplicate or missing fields | Reject the file even in skip mode | HTTP 422 | Pass |
| Invalid numeric values | Reject by default, preserve IDs when skipping | HTTP 422, then IDs 1 and 3. All-invalid input rejected | Pass |
| Import access and type | Reject remote clients, missing local header and non-CSV MIME type | HTTP 403, 403 and 415 | Pass |

## Acknowledgement

OpenAI Codex assisted with the 14-feature implementation, training, reproducibility checks, Excel evidence, documentation and the bilingual presentation materials.

On 16 December 2026, OpenAI Codex assisted with the request to show both prediction classes, expand each record and import local CSV files. This affected `app.py`, the dashboard template and static files, the Windows launcher, `test_import.py` and this README. Checks included the automated suite, a browser walkthrough, and a row-by-row comparison of the 3,000 predictions with `artifacts/predictions.csv`.
