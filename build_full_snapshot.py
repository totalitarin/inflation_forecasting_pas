"""Сборка воспроизводимого снимка с семью внешними факторами."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
from inflation_pas.data import load_csv
from inflation_pas.full_data import add_full_data, M2_URL, IFS_ROOT, PPI_SERIES, UNEMPLOYMENT_SERIES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data/reference/monthly_macro.csv')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/reference/monthly_full.csv')
    args = parser.parse_args()
    raw = ROOT / 'data/raw/full'
    history = add_full_data(load_csv(args.input), raw)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    history.to_csv(args.output, float_format='%.12g')
    provenance = {
        'created_at': str(pd.Timestamp.now(tz='UTC')),
        'start': str(history.index[0].date()), 'end': str(history.index[-1].date()), 'rows': len(history),
        'sha256': hashlib.sha256(args.output.read_bytes()).hexdigest(),
        'base_history': str(args.input.name),
        'sources': {'m2': M2_URL, 'eur': 'https://www.cbr.ru/scripts/XML_dynamic.asp; R01239',
                    'ppi': IFS_ROOT + PPI_SERIES + '?observations=1',
                    'unemployment': IFS_ROOT + UNEMPLOYMENT_SERIES + '?observations=1'},
        'raw_sha256': {name: hashlib.sha256((raw / name).read_bytes()).hexdigest()
                       for name in ['m2.xlsx', 'eur.xml', 'ppi_ifs.json', 'unemployment_ifs.json']},
        'units': {'cpi_mom': 'percent month-on-month', 'usd_rub_mom': 'percent month-on-month',
                  'brent_usd': 'USD/barrel', 'brent_mom': 'percent month-on-month',
                  'key_rate': 'percent per annum', 'eur_rub': 'RUB per EUR monthly mean',
                  'eur_rub_mom': 'percent month-on-month', 'm2_bn': 'billion RUB, end of reference month',
                  'm2_mom': 'percent month-on-month', 'ppi_index': 'IMF IFS all-commodities producer price index',
                  'ppi_mom': 'percent month-on-month', 'unemployment_rate': 'percent of labour force'},
        'transforms': {'m2': 'CBR stock on day 1 assigned to END OF PREVIOUS MONTH; then pct_change * 100',
                       'eur': 'Daily value / nominal; mean of published daily rates; pct_change * 100',
                       'ppi': 'All Commodities index, IMF IFS PPPI_IX; pct_change * 100',
                       'unemployment': 'IMF IFS LUR_PT, monthly percentage, untransformed'},
        'limitations': ['Rosstat direct downloads returned HTTP 503; PPI and unemployment from IMF IFS via DBnomics',
                        'IFS series end September 2024; no imputed extension to 2026',
                        'Current vintages of different sources; historical publication/revision archive not reconstructed',
                        'M2, PPI and unemployment use lags 2, 3, 6 as a publication-delay assumption, not verified historical release dates',
                        'Original CPI, FX and macro snapshots preserved on common period']}
    args.output.with_name('provenance_full.json').write_text(json.dumps(provenance, indent=2, ensure_ascii=False))
    print(f'Saved {len(history)} months: {history.index[0]:%Y-%m} — {history.index[-1]:%Y-%m}')
    print(history.tail(2).to_string())


if __name__ == '__main__':
    main()
