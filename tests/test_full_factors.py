"""Проверки единиц, календарного сдвига М2 и доступности новых факторов."""
from io import BytesIO
import json
import unittest

import numpy as np
import pandas as pd

from inflation_pas.data import make_features, validate
from inflation_pas.full_data import parse_m2_xlsx, parse_ifs_json, parse_currency_xml


class FullFactorTests(unittest.TestCase):
    def test_m2_stock_date_is_previous_month(self):
        stream = BytesIO()
        table = pd.DataFrame([
            ['Денежные агрегаты*, млрд руб.', pd.Timestamp('2020-01-01'), pd.Timestamp('2020-02-01'), pd.Timestamp('2020-03-01')],
            ['Денежный агрегат М2', 100, 110, 121]])
        with pd.ExcelWriter(stream, engine='openpyxl') as writer:
            table.to_excel(writer, sheet_name='Денежные агрегаты', header=False, index=False)
        result = parse_m2_xlsx(stream.getvalue())
        self.assertEqual(result.index[0], pd.Timestamp('2019-12-01'))
        self.assertEqual(result.loc['2020-01-01', 'm2_bn'], 110)
        self.assertAlmostEqual(result.loc['2020-01-01', 'm2_mom'], 10)

    def test_ifs_rejects_wrong_country_and_internal_missing_month(self):
        doc = {'series_code': 'M.RU.LUR_PT', 'dimensions': {'REF_AREA': 'RU', 'FREQ': 'M'},
               'period': ['2020-01', '2020-02', '2020-03'], 'value': [4.5, 4.6, 4.7]}
        text = lambda: json.dumps({'series': {'docs': [doc]}})
        frame = parse_ifs_json(text(), 'M.RU.LUR_PT', 'unemployment_rate')
        self.assertEqual(frame.index[-1], pd.Timestamp('2020-03-01'))
        self.assertEqual(frame.unemployment_rate.iloc[-1], 4.7)
        doc['dimensions']['REF_AREA'] = 'US'
        with self.assertRaises(ValueError):
            parse_ifs_json(text(), 'M.RU.LUR_PT', 'unemployment_rate')
        doc['dimensions']['REF_AREA'] = 'RU'
        doc['period'] = ['2020-01', '2020-03']
        doc['value'] = [4.5, 4.7]
        with self.assertRaises(ValueError):
            parse_ifs_json(text(), 'M.RU.LUR_PT', 'unemployment_rate')

    def test_currency_nominal_and_monthly_mean(self):
        body = b'''<ValCurs>
        <Record Date="09.01.2020"><Nominal>10</Nominal><Value>600,0</Value></Record>
        <Record Date="10.01.2020"><Nominal>1</Nominal><Value>80,0</Value></Record>
        <Record Date="03.02.2020"><Nominal>1</Nominal><Value>77,0</Value></Record>
        </ValCurs>'''
        result = parse_currency_xml(body)
        self.assertEqual(result.eur_rub.iloc[0], 70)
        self.assertAlmostEqual(result.eur_rub_mom.iloc[1], 10)

    def test_delayed_factors_and_equal_experiment_dates(self):
        values = np.arange(96, dtype=float)
        frame = validate(pd.DataFrame({
            'date': pd.date_range('2010-01-01', periods=96, freq='MS'),
            'cpi_mom': np.sin(values / 12) + .5, 'usd_rub_mom': values,
            'brent_mom': values, 'key_rate': values, 'eur_rub_mom': values,
            'm2_mom': values, 'ppi_mom': values, 'unemployment_rate': values / 10}))
        full, _, future = make_features(frame)
        three, _, _ = make_features(frame, include_full=False)
        basic, _, _ = make_features(frame, include_macro=False)
        self.assertEqual([len(x.columns) for x in [basic, three, full]], [11, 17, 29])
        self.assertTrue(basic.index.equals(full.index) and three.index.equals(full.index))
        for col in ['m2_mom', 'ppi_mom', 'unemployment_rate']:
            self.assertEqual(future[f'{col}_lag_2'].iloc[0], frame[col].iloc[-2])
        self.assertEqual(future.eur_rub_mom_lag_1.iloc[0], frame.eur_rub_mom.iloc[-1])
        cutoff = frame.index[60]
        changed = frame.copy()
        changed.loc[cutoff:, ['m2_mom', 'ppi_mom', 'unemployment_rate']] += 100
        shifted, _, _ = make_features(changed)
        # Даже значения следующего месяца признаков не меняются: минимальный лаг равен двум.
        pd.testing.assert_frame_equal(full.loc[:frame.index[61]], shifted.loc[:frame.index[61]])


if __name__ == '__main__':
    unittest.main()
