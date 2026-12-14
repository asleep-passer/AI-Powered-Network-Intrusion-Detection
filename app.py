"""Run a read-only local dashboard against one configured small CSV."""

import argparse
import csv
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from flask import Flask, render_template

from schema import FEATURES, invalid_cells

# 项目根目录，用于定位默认的 demo 数据文件与模型文件
PROJECT = Path(__file__).resolve().parent
# demo CSV 允许读取的最大记录数，防止一次性读入过大文件
DEMO_ROW_LIMIT = 100
# 仪表盘最多展示的攻击告警条数
ALERT_DISPLAY_LIMIT = 20


class DemoInputError(ValueError):
    """A local demo file could not be used."""
    # 自定义异常：当本地 demo 数据文件无法被正确读取时抛出


def read_demo_file(path):
    """读取并校验本地 demo CSV，返回数值型的特征 DataFrame。"""
    rows = []
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            # 读取表头并对每个列名去除首尾空白
            header = [name.strip() for name in next(reader, [])]
            if not header:
                raise DemoInputError("The demo CSV is empty.")
            # 表头不允许出现重复列名
            if len(set(header)) != len(header):
                raise DemoInputError("The demo CSV has duplicate column names.")
            # 校验 CSV 列名与模型要求的特征完全一致（不允许缺失或多余）
            required = set(FEATURES)
            missing = required.difference(header)
            if missing:
                raise DemoInputError("Missing columns: " + ", ".join(sorted(missing)))
            extra = set(header).difference(required)
            if extra:
                raise DemoInputError("Unexpected columns: " + ", ".join(sorted(extra)))

            for record_number, row in enumerate(reader, start=1):
                # 记录条数不能超过上限
                if record_number > DEMO_ROW_LIMIT:
                    raise DemoInputError(f"Use a demo file with at most {DEMO_ROW_LIMIT} records.")
                # 每行字段数必须与表头一致
                if len(row) != len(header):
                    raise DemoInputError(f"Record {record_number} has the wrong number of values.")
                rows.append(row)
    except (OSError, UnicodeError, csv.Error) as error:
        raise DemoInputError("The demo file could not be read as UTF-8 CSV.") from error

    if not rows:
        raise DemoInputError("The demo CSV has no records.")
    # 按 FEATURES 定义的特征顺序取列，并强制转换为数值（无法转换的记为 NaN）
    frame = pd.DataFrame(rows, columns=header).loc[:, list(FEATURES)]
    numeric = frame.apply(pd.to_numeric, errors="coerce")
    bad_values = invalid_cells(numeric)
    if bad_values.any():
        row, column = np.argwhere(bad_values)[0]
        raise DemoInputError(f"Invalid value in record {row + 1}, column {FEATURES[column]}.")
    return numeric


def create_app(demo_path, model):
    """创建 Flask 应用，对外提供只读的入侵检测仪表盘。"""
    app = Flask(__name__)

    @app.get("/")
    def dashboard():
        # 读取并校验 demo 数据，失败时返回 422 和错误信息
        try:
            features = read_demo_file(demo_path)
        except DemoInputError as error:
            return render_template("dashboard.html", error=str(error), source=demo_path.name), 422

        # 使用模型对每条记录做预测（0=正常，1=攻击）
        predictions = np.asarray(model.predict(features))
        # 校验预测结果的形状与取值，异常时返回 500
        if predictions.shape != (len(features),) or not np.isin(predictions, [0, 1]).all():
            return render_template(
                "dashboard.html", error="The model returned invalid predictions.", source=demo_path.name
            ), 500
        # 提取被判定为攻击的记录序号（从 1 开始计数）
        alerts = np.flatnonzero(predictions == 1) + 1
        return render_template(
            "dashboard.html",
            source=demo_path.name,
            feature_count=len(FEATURES),
            total=len(features),
            normal=len(features) - len(alerts),
            attack=len(alerts),
            alerts=alerts[:ALERT_DISPLAY_LIMIT].tolist(),
        )

    return app


if __name__ == "__main__":
    # 定义命令行参数：demo 数据路径、模型路径、服务端口
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, default=PROJECT / "demo.csv")
    parser.add_argument("--model", type=Path, default=PROJECT / "artifacts" / "random_forest.joblib")
    parser.add_argument("--port", type=int, default=5052)
    args = parser.parse_args()
    # 模型文件不存在时直接报错退出
    if not args.model.is_file():
        parser.exit(2, "Model file missing. Run prepare_data.py and train_evaluate.py first.\n")
    model = joblib.load(args.model)
    # 以只读、关闭调试模式在本地启动服务
    create_app(args.demo, model).run(host="127.0.0.1", port=args.port, debug=False)
