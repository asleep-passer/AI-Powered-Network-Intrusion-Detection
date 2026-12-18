# SCC252 local intrusion detector

This project classifies prerecorded network flows with a 14-feature random forest. The dashboard reads one local CSV. It makes no live connections to the traffic sources, accepts no uploads and takes no action on traffic.

The included data is enough to run the dashboard, retrain the model, verify the results and run the tests offline after installation. To use your own CSV files, see [Use different data](#use-different-data).

## Install dependencies

Extract the ZIP and open PowerShell in the folder containing `app.py` and `requirements.txt`. We tested on Windows with **64-bit Python 3.12.14** and the following versions pinned in [requirements.txt](requirements.txt).

| Package | Tested version |
| --- | --- |
| Flask | 3.1.2 |
| joblib | 1.5.2 |
| numpy | 2.2.6 |
| pandas | 2.3.3 |
| scikit-learn | 1.7.2 |
| scipy | 1.18.1 |

Create a local environment with Python 3.12. If `python --version` reports Python 3.12, you can use `python -m venv .venv` instead of the first command.

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python -m pip check
```

Installation needs access to a package index or a local package cache. In each new PowerShell session, open the same folder and set `$python = ".\.venv\Scripts\python.exe"` again.

## Included dataset

We prepared a small subset of the Tuesday traffic from [CIC-IDS2017](https://www.unb.ca/cic/datasets/ids-2017.html). The ZIP excludes the large raw dataset. Keep the following files in their supplied locations. The scripts read them directly.

| File | Records | Use |
| --- | ---: | --- |
| `artifacts/train.csv` | 12,000 | Fit both models using 14 features and the binary `Label` column. |
| `artifacts/test.csv` | 3,000 | Evaluate both models on the same held-out records. |
| `demo.csv` | 32 | Run the dashboard on 14 features per record, with labels removed. |
| `demo_labels.csv` | 32 | Check the dashboard predictions by record number, starting at 1. |

The training and test sets use `0` for normal traffic and `1` for attacks. The demo contains 16 records of each class, held out before the training and test split.

## Run the dashboard

```powershell
& $python app.py
```

Open [the local dashboard](http://127.0.0.1:5052/). Press Ctrl+C to stop the server before running another command in the same terminal. Load only trusted model files.

The server listens on `127.0.0.1` with debugging off. It accepts up to 100 records with exactly the named features and shows up to 20 alerts. The saved model predicts 17 normal records and 15 attacks. It flags record 2 correctly and misses record 6.

For the error demonstration, stop the server, run this command and reload the page. Expect HTTP 422 with a message identifying the missing Flow Duration column.

```powershell
& $python app.py --demo fixtures/missing_column.csv
```

## Train and evaluate

To train on the included `artifacts/train.csv` and evaluate on `artifacts/test.csv`, run the following command. It replaces the saved forest, scores, predictions and missed-attack lists in `artifacts/`. Restart the dashboard to load the new model.

```powershell
& $python train_evaluate.py
```

### Verify saved results

You can run this check immediately after setup or after training. It loads the saved forest, rebuilds the majority baseline and checks all 3,000 predictions, both lists of misses, both confusion matrices and the scores in `artifacts/metrics.json`. A successful run prints the comparison and the forest's confusion matrix.

```powershell
& $python evidence/verify_evaluation.py
```

To see how tree 32 and the full forest classify demo record 2, run `& $python trace_demo.py`. It prints the decision path and writes `artifacts/demo_trace.txt`.

## Use different data

Create a folder named `custom` beside `app.py` for your own approved, prerecorded UTF-8 CSV files. Keep this folder out of the submission ZIP. Run the commands from the folder containing `app.py`. Stop the dashboard with Ctrl+C before restarting it.

### Predict new records with the saved model

Use [demo.csv](demo.csv) as a template for `custom/demo.csv`. Keep exactly the same 14 column names, feature definitions and units. Include 1–100 data rows with finite numeric values. Keep labels and record IDs in a separate file. The first data row is record 1.

```powershell
& $python app.py --demo custom/demo.csv
```

### Train and evaluate on your own data

Choose one of the following input formats.

- **Already split data.** Save `custom/train.csv` and `custom/test.csv` using the header from [artifacts/train.csv](artifacts/train.csv). Each file needs the 14 numeric features followed by `Label`, with both 0 and 1 present. Remove invalid rows and duplicates before splitting. Keep related flows together where possible and reserve separate records for the demo.
- **One raw CIC-IDS2017 CSV.** Save it as `custom/source.csv` with the 14 named features and a `Label` column. The preparation script keeps only `BENIGN`, `FTP-Patator` and `SSH-Patator`. It drops all other labels, including numeric labels.

The raw CSV needs at least 15,034 distinct rows after cleaning, with at least 20 normal and 20 attack records. Both classes must also survive the stratified split. For smaller datasets or different attack labels, map the labels to 0 and 1 and use the already split format.

Run this step **only for the raw CSV**. It creates or replaces the splits, demo, answer key and data summary in `custom/`.

```powershell
& $python prepare_data.py custom/source.csv --output custom --demo custom/demo.csv
```

Once both splits are ready, train and evaluate with the same command for either format. The script reads the splits from `custom/` and saves the new model, metrics and predictions there.

```powershell
& $python train_evaluate.py --output custom
```

Check `custom/metrics.json` and `custom/predictions.csv` for this run. The separate verification script and Excel workbook refer to the original `artifacts/` results. To try the new model on the dashboard, supply `custom/demo.csv` as described above or use the demo generated by the preparation step.

```powershell
& $python app.py --model custom/random_forest.joblib --demo custom/demo.csv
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

Run the tests from the project folder after setup. They use Flask's test client, temporary CSVs and the bundled model and demo. The server can stay stopped.

```powershell
& $python -m unittest -v
```

Expect `Ran 7 tests` followed by `OK`. The recorded output is in `artifacts/test_results.txt`.

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Valid four-row input | HTTP 200 and total 4 | 200 and 4 | Pass |
| Missing Flow Duration | HTTP 422 with column name | 422 with column name | Pass |
| Invalid, missing or infinite duration | HTTP 422 with row and column | 422 with row and column | Pass |
| Missing port or window, or added label | HTTP 422 for each file | 422 for all three | Pass |
| Port and window bounds | Admit valid values including window -1, reject invalid values | 200 for valid, 422 for invalid | Pass |
| Saved model and demo | 14 inputs, one binary prediction per row | 14 inputs, 32 binary outputs | Pass |
| Known labels 0, 1, 0, 1 | 2 normal, 2 attacks, alerts 2 and 4 | Counts and alert numbers matched | Pass |

## Acknowledgement

OpenAI Codex assisted with the 14-feature implementation, training, reproducibility checks, Excel evidence, documentation and the bilingual presentation materials.
