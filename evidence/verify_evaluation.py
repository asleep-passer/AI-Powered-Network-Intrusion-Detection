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
    # 按模型训练时的列名和顺序取出 14 个特征，单独保留 Label 作为核对答案。
    inputs = list(forest.feature_names_in_)
    if len(inputs) != 14 or list(test.columns) != inputs + ['Label']:
        raise ValueError('The test data and model must share all 14 input columns.')

    # 用训练集重新确定多数类，再让基线和已保存的随机森林分别预测同一批测试记录。
    actual = test['Label']
    baseline = DummyClassifier(strategy='most_frequent').fit(train[inputs], train['Label'])
    predicted = pd.DataFrame({
        'test_record': range(1, len(test) + 1),
        'csv_line': range(2, len(test) + 2),
        'actual': actual,
        'baseline_pred': baseline.predict(test[inputs]),
        'forest_pred': forest.predict(test[inputs]),
    })
    # 先逐行对照 3,000 条预测。即使总分相同，两个文件中出错的记录也可能不同。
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
        # 从复算结果筛出漏报，再核对两份清单中的记录编号、原始行号和预测值。
        misses = predicted[(actual == 1) & (column == 0)].reset_index(drop=True)
        pd.testing.assert_frame_equal(misses, pd.read_csv(source / (name + '_misses.csv')))
        matrix = confusion_matrix(actual, column, labels=[0, 1])
        if matrix.tolist() != saved[key]['confusion_matrix']:
            raise ValueError(f'Confusion matrix differs for {title}.')
        # 按行读矩阵。第一行是判对的正常流量（TN）和误报（FP），第二行是漏报（FN）和检出的攻击（TP）。
        tn, fp, fn, tp = (int(value) for value in matrix.ravel())
        # 用四个计数重新算分，再同 metrics.json 核对。准确率看所有记录里有多少判对。
        # 精确率看发出的告警里有多少是真的，召回率看实际攻击里抓到了多少。F1 取两者的调和平均。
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
