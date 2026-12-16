"""Сравнение факторов на одинаковой истории и экспорт расширенной модели для Power BI."""
import argparse
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
from inflation_pas.data import load_csv, MACRO_COLUMNS, FULL_COLUMNS
from inflation_pas.service import run_analysis, export_zip


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data/reference/monthly_full.csv')
    parser.add_argument('--test-months', type=int, default=36)
    parser.add_argument('--output', type=Path, default=ROOT / 'reports/generated/full_comparison')
    args = parser.parse_args()
    history = load_csv(args.input)
    if not set(MACRO_COLUMNS).issubset(history.columns):
        parser.error('Нужны usd_rub_mom, brent_mom и key_rate')
    args.output.mkdir(parents=True, exist_ok=True)
    metrics = []
    modes = [('baseline', False, False), ('three_factors', True, False)]
    if set(FULL_COLUMNS).issubset(history.columns):
        modes.append(('full_factors', True, True))
    for label, include_macro, include_full in modes:
        result = run_analysis(history, args.test_months, include_macro=include_macro, include_full=include_full)
        summary = result['metrics'].assign(factor_set=label, n_features=len(result['features']))
        metrics.append(summary)
        result['backtest'].to_csv(args.output / f'{label}_backtest.csv', index=False)
        result['coefficients'].to_csv(args.output / f'{label}_coefficients.csv', index=False)
        result['forecasts'].to_csv(args.output / f'{label}_forecast.csv', index=False)
        if label == modes[-1][0]:
            (args.output / 'inflation_powerbi.zip').write_bytes(export_zip(result))
            (args.output / 'features.json').write_text(json.dumps(result['features'], indent=2))
    comparison = pd.concat(metrics, ignore_index=True)
    comparison.to_csv(args.output / 'comparison.csv', index=False)
    print(comparison[['factor_set', 'model', 'MAE', 'RMSE', 'MASE', 'n_test', 'n_features']].to_string(index=False))
    print(f'Результаты: {args.output}')


if __name__ == '__main__':
    main()
