"""Проверки временной причинности, единиц измерения и целостности данных."""
import unittest
import numpy as np
import pandas as pd
from inflation_pas.data import validate, make_features, parse_cpi_html, parse_brent_csv, parse_key_rate_html
from inflation_pas.analysis import evaluate, interval


def fixture():
    rng = np.random.default_rng(42)
    return pd.DataFrame({'date': pd.date_range('2010-01-01', periods=96, freq='MS'),
                         'cpi_mom': rng.normal(0.5, 0.2, 96), 'usd_rub_mom': rng.normal(0, 2, 96)})


class PipelineTests(unittest.TestCase):
    def test_brent_aggregation_and_missing_days(self):
        text = ('observation_date,DCOILBRENTEU\n2020-01-02,50\n2020-01-03,70\n'
                '2020-01-04,.\n2020-02-03,66\n2020-03-02,33\n')
        monthly = parse_brent_csv(text)
        self.assertEqual(monthly.brent_usd.iloc[0], 60)
        self.assertAlmostEqual(monthly.brent_mom.iloc[1], 10)
        self.assertAlmostEqual(monthly.brent_mom.iloc[2], -50)

    def test_key_rate_is_month_end_not_average(self):
        text = ('<table><tr><th>Дата</th><th>Ставка</th></tr>'
                '<tr><td>28.02.2020</td><td>6,00</td></tr>'
                '<tr><td>31.01.2020</td><td>6,25</td></tr>'
                '<tr><td>10.01.2020</td><td>6,50</td></tr></table>')
        monthly = parse_key_rate_html(text)
        self.assertEqual(monthly.key_rate.tolist(), [6.25, 6.0])

    def test_macro_lags_and_baseline_ablation(self):
        frame = validate(fixture().assign(brent_mom=np.arange(96), key_rate=np.arange(96) / 10))
        x, _, future = make_features(frame)
        self.assertEqual(len(x.columns), 17)
        self.assertEqual(future.brent_change_lag_1.iloc[0], 95)
        self.assertEqual(future.key_rate_lag_6.iloc[0], 9.0)
        basic, _, _ = make_features(frame, include_macro=False)
        self.assertEqual(len(basic.columns), 11)
        self.assertTrue(basic.index.equals(x.index))
        cutoff = frame.index[60]
        changed = frame.copy()
        changed.loc[cutoff:, ['brent_mom', 'key_rate']] += 100
        z, _, _ = make_features(changed)
        pd.testing.assert_frame_equal(x.loc[:cutoff], z.loc[:cutoff])

    def test_invalid_history(self):
        for frame in [fixture().drop(index=20), pd.concat([fixture(), fixture().iloc[[0]]]),
                      fixture().assign(cpi_mom=100.5), fixture().assign(cpi_mom=np.nan)]:
            with self.assertRaises(ValueError):
                validate(frame)

    def test_future_cannot_change_past_features(self):
        original = validate(fixture())
        modified = original.copy()
        cutoff = original.index[60]
        modified.loc[cutoff:, :] += 5
        x, _, _ = make_features(original)
        z, _, _ = make_features(modified)
        pd.testing.assert_frame_equal(x.loc[:cutoff], z.loc[:cutoff])
        self.assertEqual(x.loc[cutoff, 'cpi_lag_12'], original.cpi_mom.iloc[48])

    def test_forecast_month_and_lag(self):
        original = validate(fixture())
        _, _, future = make_features(original)
        self.assertEqual(future.index[0], original.index[-1] + pd.offsets.MonthBegin())
        self.assertEqual(future.cpi_lag_1.iloc[0], original.cpi_mom.iloc[-1])

    def test_html_units(self):
        html = '<table><tr><th>Месяц</th><th>2020</th></tr><tr><td>январь</td><td>100,4</td></tr></table>'
        self.assertAlmostEqual(parse_cpi_html(html).cpi_mom.iloc[0], 0.4)

    def test_outer_test_does_not_change_previous_predictions(self):
        original = validate(fixture())
        x, y, _ = make_features(original)
        first, _ = evaluate(x, y, original.cpi_mom, 24)
        changed = original.copy()
        changed.iloc[-1, 0] += 3
        z, target, _ = make_features(changed)
        second, _ = evaluate(z, target, changed.cpi_mom, 24)
        np.testing.assert_allclose(first.prediction, second.prediction)
        np.testing.assert_allclose(first.lower_95, second.lower_95, equal_nan=True)
        for _, group in first.groupby("model"):
            self.assertTrue(group.lower_95.iloc[:12].isna().all())
            self.assertTrue(group.lower_95.iloc[12:].notna().all())

    def test_intervals_need_past_errors(self):
        self.assertTrue(np.isnan(interval([1, 2], 0, .95)[0]))
        low, high = interval(list(range(-6, 6)), 1, .95)
        self.assertLessEqual(low, 1)
        self.assertGreaterEqual(high, 1)


if __name__ == '__main__':
    unittest.main()
