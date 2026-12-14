"""Replay the saved model and verify all prediction, miss and metric files."""
import json
from math import isclose
from pathlib import Path

import joblib
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.metrics import confusion_matrix


def verify(source):
    forest = joblib.load(source / 'random_forest.joblib')
    train = pd.read_csv(source / 'train.csv', float_precision='round_trip')
    test = pd.read_csv(source / 'test.csv', float_precision='round_trip')
    # Keep the model's 14 inputs in training order and set aside Label as the answer key.
    inputs = list(forest.feature_names_in_)
    if len(inputs) != 14 or list(test.columns) != inputs + ['Label']:
        raise ValueError('The test data and model must share all 14 input columns.')

    # Rebuild the baseline from training labels and score both models on the same test rows.
    actual = test['Label']
    baseline = DummyClassifier(strategy='most_frequent').fit(train[inputs], train['Label'])
    predicted = pd.DataFrame({
        'test_record': range(1, len(test) + 1),
        'csv_line': range(2, len(test) + 2),
        'actual': actual,
        'baseline_pred': baseline.predict(test[inputs]),
        'forest_pred': forest.predict(test[inputs]),
    })
    # Check all 3,000 rows first. Identical totals can hide errors on different records.
    pd.testing.assert_frame_equal(predicted, pd.read_csv(source / 'predictions.csv'))
    saved = json.loads((source / 'metrics.json').read_text(encoding='utf-8'))['models']
    lines = [
        f'MODEL EVALUATION    {len(inputs)} inputs    Positive class = attack',
        f'Test flows: {len(test):,}    Attacks: {actual.sum():,}    Normal: {(actual == 0).sum():,}',
        '',
        f'{"Model":18}{"Accuracy":>10}{"Precision":>11}{"Recall":>10}{"F1":>10}',
    ]
    for key, name, title in [('majority_baseline', 'baseline', 'Majority baseline'),
                             ('random_forest', 'forest', 'Random forest')]:
        column = predicted[name + '_pred']
        # Check each missed attack against the saved list, including its record ID and CSV line.
        misses = predicted[(actual == 1) & (column == 0)].reset_index(drop=True)
        pd.testing.assert_frame_equal(misses, pd.read_csv(source / (name + '_misses.csv')))
        matrix = confusion_matrix(actual, column, labels=[0, 1])
        if matrix.tolist() != saved[key]['confusion_matrix']:
            raise ValueError(f'Confusion matrix differs for {title}.')
        # Read by row: correct normal (TN), false alarm (FP), missed attack (FN), detected attack (TP).
        tn, fp, fn, tp = (int(value) for value in matrix.ravel())
        # Recalculate scores from the four counts before checking metrics.json. Accuracy covers all rows.
        # Precision asks how many alerts were correct, recall asks how many attacks were caught, and F1 is their harmonic mean.
        scores = {
            'accuracy': (tn + tp) / len(test),
            'precision': tp / (tp + fp) if tp + fp else None,
            'recall': tp / (tp + fn),
            'f1': 2 * tp / (2 * tp + fp + fn),
        }
        for measure, result in scores.items():
            original = saved[key]['scores'][measure]
            if original == result:
                continue
            if original is None or result is None or not isclose(original, result, abs_tol=1e-12):
                raise ValueError(f'{measure} differs for {title}.')
        acc, prec, rec, f1 = ['n.a.' if v is None else f'{v:.2%}' for v in scores.values()]
        lines.append(f'{title:18}{acc:>10}{prec:>11}{rec:>10}{f1:>10}')
        if key == 'random_forest':
            lines.extend([
                '',
                f'{"Random forest":<22}{"Predicted normal":>18}{"Predicted attack":>18}',
                f'{"Actual normal":<22}{tn:18,}{fp:18,}',
                f'{"Actual attack":<22}{fn:18,}{tp:18,}',
            ])
    if saved['majority_baseline']['scores']['precision'] is None:
        lines.append('Baseline precision is undefined because it raised no alerts.')
    return '\n'.join(lines)


if __name__ == '__main__':
    print(verify(Path(__file__).resolve().parents[1] / 'artifacts'))
