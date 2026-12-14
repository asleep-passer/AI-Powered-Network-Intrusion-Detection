# SCC252 local intrusion detector

This project classifies prerecorded network flows with a 14-feature random forest. The dashboard reads one local CSV. It makes no live connections to the traffic sources, accepts no uploads and takes no action on traffic.

## Start the dashboard

Run these PowerShell commands in the directory containing `app.py`. The tested environment used 64-bit Python 3.12.14. The six package versions in `requirements.txt` match the test run.

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python app.py
```

Open [the local dashboard](http://127.0.0.1:5052/). Use Ctrl+C to stop the server. Installation needs PyPI access or a local package cache. After installation, the bundled model and demo run offline. Load only trusted model files. In a new shell, set `$python` again before using the commands below.

The server listens on `127.0.0.1` with debugging off. It accepts up to 100 records with exactly the named features and shows up to 20 alerts. `demo.csv` has no label column. Check the one-based record numbers against `demo_labels.csv` separately. The saved model predicts 17 normal records and 15 attacks. It flags record 2 correctly and misses record 6. The demo contains 16 records per class and is separate from the test set.

For the error demonstration, stop the server, run this command and reload the page. Expect HTTP 422 with a message identifying the missing Flow Duration column.

```powershell
& $python app.py --demo fixtures/missing_column.csv
```

## Rebuild the model and reproduce the evidence

Use `Tuesday-WorkingHours.pcap_ISCX.csv` from the SCC252 Moodle attachments, part of [CIC-IDS2017](https://www.unb.ca/cic/datasets/ids-2017.html). The raw file stays outside the ZIP. The commands look one or two directories above the project. Set `$source` to the full CSV path if stored elsewhere. Rebuilding replaces the generated demo and result files.

```powershell
$source = "..\Tuesday-WorkingHours.pcap_ISCX.csv"
if (!(Test-Path -LiteralPath $source)) { $source = "..\..\Tuesday-WorkingHours.pcap_ISCX.csv" }
& $python prepare_data.py $source
& $python feature_check.py $source
& $python train_evaluate.py
& $python trace_demo.py
& $python evidence/verify_evaluation.py
& $python -m unittest -v
```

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

The 14-feature model caught one more attack at the cost of one false alarm. The mean F1 difference was only 0.0049 percentage points. See `artifacts/folds.csv`, `fivefold.txt` and `fivefold-summary.txt`. The separate `conflicts.txt` describes input consistency across the full valid source.

### Final evaluation

`train_evaluate.py` fits the majority baseline and the 100-tree forest on all training rows. It compares both against the same 3,000 held-out rows, with attack as the positive class.

| Model | Accuracy | Precision | Recall | F1 | TN | FP | FN | TP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Majority baseline | 98.10% | Undefined | 0% | 0% | 2,943 | 0 | 57 | 0 |
| Random forest | 99.93% | 100% | 96.49% | 98.21% | 2,943 | 0 | 2 | 55 |

The baseline always predicts normal, so it raises no alerts and precision has a zero denominator. The forest missed attacks 812 and 1,880 and raised no false alarms. A missed attack receives no alert. A false alarm sends a normal record for unnecessary review.

The `artifacts` directory contains the fitted `random_forest.joblib` and automatic scores in `metrics.json`. Confusion matrix rows are actual classes and columns are predictions, both ordered 0 then 1. `predictions.csv` gives every test record. `baseline_misses.csv` and `forest_misses.csv` list false negatives. Record 1 is CSV line 2. Run `evidence/verify_evaluation.py` to replay the saved model and check each prediction, both lists of misses and all scores. The Comparison sheet in `evidence/Model-evaluation-matrices-EN.xlsx` uses COUNTIFS formulas to check the two confusion matrices. The workbook records this run. See `evidence/replay.log` for the comparison of dashboard alerts with the demo answer key. `trace_demo.py` records tree 32's decision path and the forest's mean class probabilities for demo record 2 in `artifacts/demo_trace.txt`.

Two limits matter. Without session identifiers, related flows can fall on both sides of a random split and inflate scores. Tuesday's two attack types also provide limited evidence for other attack types or network conditions.

## Automated checks

Run `& $python -m unittest -v`. The recorded output is in `artifacts/test_results.txt`.

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Valid four-row input | HTTP 200 and total 4 | 200 and 4 | Pass |
| Missing Flow Duration | HTTP 422 with column name | 422 with column name | Pass |
| Invalid, missing or infinite duration | HTTP 422 with row and column | 422 with row and column | Pass |
| Missing port or window, or added label | HTTP 422 for each file | 422 for all three | Pass |
| Port and window bounds | Admit valid values including window -1, reject invalid values | 200 for valid, 422 for invalid | Pass |
| Saved model and demo | 14 inputs, one binary prediction per row | 14 inputs, 32 binary outputs | Pass |
| Known labels 0, 1, 0, 1 | 2 normal, 2 attacks, alerts 2 and 4 | Counts and alert numbers matched | Pass |

OpenAI Codex assisted with the 14-feature implementation, training, reproducibility checks, Excel evidence, documentation and the bilingual presentation materials.
