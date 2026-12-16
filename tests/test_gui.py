import sys
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import pandas as pd
from streamlit.testing.v1 import AppTest
from inflation_pas.service import export_zip

ROOT = Path(__file__).resolve().parents[1]

class GuiTests(unittest.TestCase):
    def test_user_flow_and_export(self):
        app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=60).run()
        self.assertEqual(len(app.exception), 0)
        self.assertGreater(len(app.info), 0)
        app.button[0].click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 3)
        self.assertIn('result', app.session_state)
        result = app.session_state['result']
        self.assertIn('brent_change_lag_1', result['features'])
        self.assertIn('key_rate_lag_6', result['features'])
        self.assertEqual(len(result['features']), 29)
        self.assertIn('m2_mom_lag_2', result['features'])
        self.assertIn('ppi_mom_lag_2', result['features'])
        self.assertIn('unemployment_rate_lag_2', result['features'])
        self.assertIn('eur_rub_mom_lag_1', result['features'])
        raw = export_zip(result)
        with ZipFile(BytesIO(raw)) as z:
            self.assertEqual(len(z.namelist()), 8)
            b = pd.read_csv(z.open('Backtest.csv'))
            c = pd.read_csv(z.open('Calendar.csv'))
            history = pd.read_csv(z.open('History.csv'))
            self.assertTrue({'brent_mom', 'key_rate', 'm2_mom', 'ppi_mom', 'unemployment_rate', 'eur_rub_mom'}.issubset(history.columns))
            self.assertEqual(len(b), 108)
            self.assertFalse(c.date.duplicated().any())
            for model, g in b.groupby('model'):
                expected = result['metrics'].set_index('model').loc[model, 'MAE']
                self.assertAlmostEqual(g.absolute_error.mean(), expected)
        next(w for w in app.selectbox if w.label == 'Модель для просмотра').select('linear').run()
        self.assertEqual(len(app.exception), 0)
        for factors, count in [('USD/RUB + Brent + ключевая ставка', 17), ('Базовая: USD/RUB', 11)]:
            next(w for w in app.selectbox if w.label == 'Факторы регрессии').select(factors).run()
            app.button[0].click().run()
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.session_state['result']['features']), count)
        # CSV выбран, но файл не указан: явная ошибка, старый результат очищен.
        app.radio[0].set_value('Загрузить CSV').run()
        app.button[0].click().run()
        self.assertGreater(len(app.error), 0)
        self.assertNotIn('result', app.session_state)

if __name__ == '__main__':
    unittest.main()
